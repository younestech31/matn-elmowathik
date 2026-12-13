<script setup>
import { ref, computed, watch } from 'vue';
import { useDesk } from '../store';
import {
  role,
  states,
  routes,
  fileTitle,
  sell,
  people,
  stampTime,
  events,
  age,
  fmtDay,
  matches,
} from '../common';
import { catalog } from '../../domain/document.mjs';
const s = useDesk(),
  home = computed(() => s.page === 'home'),
  archived = computed(() => s.page === 'archive'),
  review = computed(() => s.page === 'review');
const hour = Number(
  new Intl.DateTimeFormat('en-US', { timeZone: 'Africa/Algiers', hourCycle: 'h23', hour: '2-digit' }).format(
    new Date(),
  ),
);
const search = ref(''),
  filter = ref('all'),
  kind = ref('all'),
  sort = ref('updated'),
  pageNo = ref(1);
const groups = computed(() =>
  archived.value ? s.files.filter((x) => x.archived) : review.value ? s.reviewList : s.active,
);
const stats = computed(() => [
  { label: 'الملفات النشطة', count: s.active.length, icon: 'Folders', color: 'pine', key: 'all' },
  {
    label: 'المسودات',
    count: s.active.filter((f) => f.state === 'draft').length,
    icon: 'FilePenLine',
    color: 'blue',
    key: 'draft',
  },
  { label: 'قيد المراجعة', count: s.reviewList.length, icon: 'Clock3', color: 'ochre', key: 'review' },
  {
    label: 'معتمدة داخليًا',
    count: s.active.filter((f) => f.state === 'approved').length,
    icon: 'BadgeCheck',
    color: 'violet',
    key: 'approved',
  },
]);
const subset = computed(() =>
  groups.value
    .filter(
      (f) =>
        (filter.value === 'all' || f.state === filter.value) &&
        (kind.value === 'all' || kind.value === f.form.type) &&
        matches(f, search.value),
    )
    .sort((a, b) =>
      sort.value === 'old'
        ? new Date(a.updated) - new Date(b.updated)
        : sort.value === 'created'
          ? new Date(b.created) - new Date(a.created)
          : new Date(b.updated) - new Date(a.updated),
    ),
);
watch([search, kind, sort, filter], () => (pageNo.value = 1));
const size = 8,
  visible = computed(() =>
    home.value
      ? subset.value.slice(0, 6)
      : subset.value.slice((pageNo.value - 1) * size, pageNo.value * size),
  );
const pages = computed(() => Math.ceil(subset.value.length / size));
const recent = computed(() => {
  let map = new Map();
  for (let e of s.events) {
    if (map.has(e.dossier)) continue;
    const f = s.files.find((x) => x.id === e.dossier);
    if (!f) continue;
    map.set(e.dossier, { ...e, f, meta: events[e.action] });
    if (map.size >= 5) break;
  }
  return [...map.values()];
});
function clear() {
  filter.value = kind.value = 'all';
  search.value = '';
  sort.value = 'updated';
}
</script>
<template>
  <section class="desk-body" :class="{ home }">
    <template v-if="home">
      <div class="hero">
        <div class="hero-date"><I name="CalendarDays" :size="16" />{{ fmtDay(s.now) }}</div>
        <h1>{{ hour < 12 ? 'صباح الخير' : 'مساء الخير' }}، {{ s.user.name.split(' ')[0] }}</h1>
        <div class="hero-actions">
          <button v-if="s.writer" class="btn gold" @click="s.go('intake')">
            <I name="Plus" :size="19" :stroke="2.3" />فتح ملف جديد
          </button>
          <button v-else class="btn gold" @click="s.go(s.reviewer ? 'review' : 'files')">
            <I :name="s.reviewer ? 'ClipboardCheck' : 'Folders'" />{{
              s.reviewer ? 'مراجعة العقود' : 'استعراض الملفات'
            }}
          </button>
          <button class="goto-studio" @click="s.go('models')">
            <I name="BookOpen" :size="18" />استوديو النماذج
          </button>
        </div>
      </div>
      <div class="stat-grid">
        <button
          v-for="st of stats"
          class="stat panel"
          :class="{ picked: filter === st.key && filter !== 'all' }"
          @click="st.key === 'all' ? s.go('files') : (filter = filter === st.key ? 'all' : st.key)"
          :title="'تصفية أحدث الملفات: ' + st.label"
        >
          <span class="svbox" :class="st.color"><I :name="st.icon" :size="24" /></span
          ><span
            ><small>{{ st.label }}</small
            ><b>{{ st.count }}</b></span
          ><I class="stat-go" name="ChevronLeft" :size="17" />
        </button>
      </div>
    </template>
    <header v-else class="page-title">
      <div>
        <h1>
          {{ review ? 'قائمة المراجعة' : archived ? 'الأرشيف' : 'ملفات المكتب'
          }}<span class="num">{{ groups.length }}</span>
        </h1>
        <p>
          {{
            review
              ? 'العقود المرسلة بانتظار قرار مراجع مستقل.'
              : archived
                ? 'ملفات أُبعدت عن قائمة العمل دون حذف سجلها.'
                : 'جميع ملفات البيع المكلّف بها في ' + s.user.officeLabel + '.'
          }}
        </p>
      </div>
      <button v-if="s.writer && !review && !archived" class="btn solid" @click="s.go('intake')">
        <I name="Plus" />فتح ملف جديد
      </button>
      <button v-if="review && !s.reviewer && s.demo" class="btn" @click="s.openSwitch">
        <I name="ArrowLeftRight" />تبديل الحساب
      </button>
    </header>
    <section
      class="power-queue panel pad"
      v-if="(review || home) && !s.reader && (s.powerQueue.length || s.studioQueue.length)"
    >
      <div class="between allow-wrap">
        <h3 class="flex"><I name="ClipboardCheck" class="good" /> بانتظار الفحص</h3>
        <button v-if="s.studioQueue.length" class="textbtn" @click="s.go('models', '', 'queue')">
          مراجعة قوالب وبنود المكتب ({{ s.studioQueue.length }})<I name="ArrowLeft" :size="16" />
        </button>
      </div>
      <div v-if="s.powerQueue.length" class="flex allow-wrap">
        <button
          v-for="item in s.powerQueue.slice(0, review ? 100 : 3)"
          class="queue-chip"
          @click="s.open(item, 'info')"
        >
          <I name="ShieldCheck" :size="16" />فحص التمثيل <bdi>{{ item.ref }}</bdi
          ><span>{{ item.pending }}</span></button
        ><button v-if="home && s.powerQueue.length > 3" class="textbtn" @click="s.go('review')">
          كل الطلبات
        </button>
      </div>
    </section>

    <div :class="{ panes: home }">
      <section class="panel files-box" :class="{ compact: home }">
        <div class="box-head" v-if="home">
          <h2>أحدث الملفات</h2>
          <button v-if="filter !== 'all'" class="tiny-tag" @click="filter = 'all'">
            {{ states[filter] }}<I name="X" :size="13" /></button
          ><button class="textbtn push" @click="s.go('files')">
            عرض الكل<I name="ArrowLeft" :size="16" />
          </button>
        </div>
        <template v-else>
          <div class="filters">
            <label class="text-search"
              ><I name="Search" /><input
                type="search"
                v-model="search"
                placeholder="بحث بالاسم، المرجع أو العنوان..."
                aria-label="بحث في الملفات"
            /></label>
            <label class="selectwrap"
              ><I name="SlidersHorizontal" :size="16" /><select v-model="kind" aria-label="نوع العقار">
                <option value="all">كل العقارات</option>
                <option v-for="t of catalog" :value="t.id">{{ t.label }}</option></select
              ><I name="ChevronDown" :size="15"
            /></label>
            <label class="selectwrap"
              ><I name="ArrowDownUp" :size="16" /><select v-model="sort" aria-label="ترتيب الملفات">
                <option value="updated">آخر تعديل</option>
                <option value="created">أحدث إنشاء</option>
                <option value="old">الأقدم أولًا</option></select
              ><I name="ChevronDown" :size="15"
            /></label>
          </div>
          <div class="filter-tabs" v-if="!review && !archived">
            <button
              v-for="(label, k) in {
                all: 'الكل',
                intake: 'وارد',
                draft: 'مسودة',
                review: 'قيد المراجعة',
                approved: 'معتمد داخليًا',
              }"
              :class="{ on: filter === k }"
              @click="filter = k"
            >
              {{ label }} <b>{{ groups.filter((f) => k === 'all' || f.state === k).length }}</b>
            </button>
          </div>
        </template>
        <div v-if="visible.length" class="filegrid" role="table" aria-label="قائمة الملفات">
          <div role="row" class="file-row headings">
            <span>الملف</span><span class="names">الأطراف</span><span class="who" v-if="!home">المسؤول</span
            ><span>الحالة</span><span class="last">آخر تعديل</span><span></span>
          </div>
          <button
            role="row"
            v-for="f in visible"
            :key="f.id"
            class="file-row entry"
            :data-ref="f.ref"
            @click="s.open(f, review ? 'review' : '')"
          >
            <span class="kind"
              ><FileMark :type="f.form.type" /><span
                ><b>{{ fileTitle(f) }}</b
                ><bdi class="ref-code">{{ f.ref }}</bdi></span
              ></span
            >
            <span class="names" :title="people(f)"
              ><span
                >{{ sell(f.form)
                }}<small v-if="f.form.sellers.length > 1"> +{{ f.form.sellers.length - 1 }}</small></span
              ><I name="ArrowLeft" :size="14" /><span>{{ f.form.buyer.name || 'دون اسم' }}</span></span
            >
            <span v-if="!home" class="who"
              ><Avatar :person="s.person(f.owner)" :tone="f.owner === 'writer2' ? 'lavender' : ''" />{{
                s.person(f.owner)
              }}</span
            >
            <span><Status :state="archived ? 'archived' : f.state" /></span>
            <span class="last" :title="stampTime(f.updated)">{{ age(f.updated, s.now) }}</span
            ><I class="rowleft" name="ChevronLeft" :size="16" />
          </button>
        </div>
        <Empty
          v-else
          :text="
            groups.length
              ? 'لا توجد ملفات مطابقة'
              : review
                ? 'لا توجد عقود بانتظار المراجعة'
                : archived
                  ? 'لا ملفات مؤرشفة'
                  : 'لا توجد ملفات مكلّف بها'
          "
          :sub="!groups.length && s.reader ? 'يستطيع المراجع تكليفك من بيانات الملف.' : ''"
          ><button class="textbtn" v-if="groups.length" @click="clear">مسح التصفية</button></Empty
        >
        <div class="pager" v-if="!home && subset.length">
          <small
            >عرض {{ Math.min((pageNo - 1) * size + 1, subset.length) }} –
            {{ Math.min(pageNo * size, subset.length) }} من {{ subset.length }}</small
          ><button class="iconbtn" :disabled="pageNo <= 1" @click="--pageNo" title="السابق">
            <I name="ChevronRight" /></button
          ><b>{{ pageNo }} / {{ pages }}</b
          ><button class="iconbtn" :disabled="pageNo >= pages" @click="++pageNo" title="التالي">
            <I name="ChevronLeft" />
          </button>
        </div>
      </section>
      <section v-if="home" class="panel recent">
        <div class="box-head">
          <h2>نشاط المكتب</h2>
          <button class="iconbtn push" title="فتح سجل النشاط" @click="s.go('activity')">
            <I name="History" :size="19" />
          </button>
        </div>
        <div class="timeline">
          <button v-for="e of recent" class="timeline-item" @click="s.open(e.f, 'events')">
            <span class="minisv" :class="e.meta[2]"><I :name="e.meta[1]" :size="17" /></span
            ><span
              ><b>{{ e.meta[0] }}</b
              ><small
                >{{ s.person(e.actor).split(' ')[0] }} · <bdi>{{ e.f.ref }}</bdi></small
              ><time>{{ age(e.at, s.now) }}</time></span
            >
          </button>
        </div>
        <Empty v-if="!recent.length" icon="History" text="لا نشاط بعد" />
        <button class="textbtn" @click="s.go('activity')">
          عرض سجل النشاط<I name="ArrowLeft" :size="16" />
        </button>
      </section>
    </div>
    <div class="foot-note">
      <I name="ShieldCheck" :size="15" />{{
        s.portable
          ? s.persistent
            ? 'محاكاة على هذا الجهاز فقط، بلا اتصال بمكتب مشترك. لا تُدخل معلومات حقيقية.'
            : 'المعاينة مؤقتة. نزّل ملف HTML وافتحه في متصفحك لتجربة الحفظ والتنزيل.'
          : 'بيئة تدريبية ببيانات مصطنعة فقط. لا تُدخل بيانات شخصية أو وثائق حقيقية.'
      }}
    </div>
  </section>
</template>
