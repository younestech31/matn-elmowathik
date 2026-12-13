<script setup>
import { computed, ref } from 'vue';
import { useDesk } from '../store';
import { stampTime, typeIcon, ar } from '../common';
import { catalog, getTemplate } from '../../domain/document.mjs';
import {
  actionNames,
  blankSnippet,
  latestReleases,
  libraryItems,
  newRecipe,
  stateLabels,
} from '../../domain/studio.mjs';
import Library from './Library.vue';
import Designer from './Designer.vue';
const s = useDesk(),
  search = ref(''),
  type = ref('flat'),
  filter = ref('');
const templates = computed(() => latestReleases(s.studio, 'template'));
const tabs = computed(() => [
  ['models', 'القوالب', 'PanelsTopLeft', templates.value.length + catalog.length],
  ['library', 'مكتبة البنود', 'BookOpen', libraryItems(s.studio).length],
  ...(s.reader
    ? []
    : [
        [
          'queue',
          'المسودات والمراجعة',
          'ClipboardCheck',
          s.studio.items.filter((x) => x.state !== 'published').length,
        ],
        ['log', 'السجل', 'History', null],
      ]),
]);
const work = computed(() =>
  s.studio.items
    .filter(
      (i) =>
        (!filter.value || i.state === filter.value) &&
        ar([i.recipe.name, s.person(i.creator)].join(' ')).includes(ar(search.value)),
    )
    .slice()
    .sort(
      (a, b) =>
        ['review', 'draft', 'published'].indexOf(a.state) - ['review', 'draft', 'published'].indexOf(b.state),
    ),
);
const mostRecent = (id) => s.studio.items.find((o) => o.id === id);
function inspect(e) {
  const latest = mostRecent(e.id);
  s.go('models', latest?.seq === e.seq ? e.id : e.releaseId, s.studioTab);
}
function openNew() {
  type.value = 'flat';
  s.modal = 'new-model';
}
function select(tab) {
  s.studioTab = tab;
  filter.value = search.value = '';
}
</script>
<template>
  <Designer v-if="s.designer" :key="s.designer.key" />
  <section class="studio desk-body" v-else>
    <header class="page-title">
      <div>
        <h1>استوديو النماذج</h1>
        <p>قوالب {{ s.user.officeLabel }} وبنوده لبيع العقار · مساحة تدريب ببيانات افتراضية</p>
      </div>
      <div class="actions" v-if="s.writer">
        <button class="btn new-snippet" @click="s.newRecipe(blankSnippet())">
          <I name="ListPlus" />بند جديد
        </button>
        <button class="btn solid new-model" @click="openNew"><I name="Plus" />قالب جديد</button>
      </div>
      <button class="btn" v-else-if="s.demo" @click="s.openSwitch">
        <I name="ArrowLeftRight" />تبديل الحساب
      </button>
    </header>
    <nav class="studio-tabs" aria-label="أقسام الاستوديو">
      <button
        v-for="[k, label, icon, count] of tabs"
        :data-studio="k"
        :aria-pressed="s.studioTab === k"
        :class="{ on: s.studioTab === k }"
        @click="select(k)"
      >
        <I :name="icon" :size="18" />{{ label
        }}<span v-if="count !== null" :class="{ highlight: k === 'queue' && s.studioQueue.length }">{{
          count
        }}</span>
      </button>
    </nav>
    <template v-if="s.studioTab === 'models'">
      <button
        v-if="s.studioQueue.length"
        class="studio-pending"
        @click="
          select('queue');
          filter = 'review';
        "
      >
        <I name="Clock3" :size="19" />بانتظار المراجعة المستقلة · {{ s.studioQueue.length
        }}<I class="push" name="ChevronLeft" :size="16" />
      </button>
      <div class="studio-sub">
        <h2>قوالب المكتب</h2>
        <small>أحدث إصدار منشور من كل قالب</small>
      </div>
      <div class="office-models" v-if="templates.length">
        <article
          class="office-model panel"
          v-for="e of templates"
          :key="e.releaseId"
          :data-published="e.releaseId"
        >
          <div class="book-graphic" aria-hidden="true">
            <div class="page-art">
              <div class="line-art"><I :name="typeIcon[e.recipe.type]" :size="33" :stroke="1.55" /></div>
              <i></i><i></i><i></i><i></i><i></i><i></i
              ><span><I name="Check" :size="21" :stroke="2.7" /></span>
            </div>
          </div>
          <div class="office-details fill">
            <div class="flex allow-wrap">
              <span class="live-tag"><i></i>منشور داخليًا</span
              ><bdi class="mini-version">v{{ e.version }}</bdi
              ><small>{{ getTemplate(e.recipe.type).label }}</small>
            </div>
            <h2>{{ e.recipe.name }}</h2>
            <div class="model-facts">
              <span><I name="ListOrdered" />البنود: {{ e.recipe.clauses.length }}</span>
              <span><I name="Braces" />حقول إضافية: {{ e.recipe.fields.length }}</span>
              <span
                ><I name="Workflow" />شروط الظهور:
                {{ e.recipe.clauses.filter((c) => c.when !== 'always').length }}</span
              >
            </div>
            <button
              v-if="mostRecent(e.id) && mostRecent(e.id).state !== 'published'"
              class="textbtn inc-progress"
              @click="s.go('models', e.id, 'queue')"
            >
              <I name="FilePenLine" :size="15" />فتح النسخة التالية ·
              {{ stateLabels[mostRecent(e.id).state] }}
            </button>
          </div>
          <div class="office-tools">
            <button v-if="s.writer" class="btn solid studio-use" @click="s.go('intake', '', e.releaseId)">
              استخدام القالب<I name="ArrowLeft" :size="16" />
            </button>
            <button class="btn studio-inspect" @click="inspect(e)">
              <I name="Eye" :size="17" />معاينة وإصدارات
            </button>
          </div>
        </article>
      </div>
      <Empty
        v-else
        text="لا قوالب منشورة بعد"
        sub="أنشئ نسخة من أحد القوالب الأساسية ثم أحِلها إلى المراجع."
      />
      <div class="studio-sub">
        <h2>القوالب الأساسية</h2>
        <small>صيغة ثابتة يمكنك تخصيص نسخة منها</small>
      </div>
      <div class="models">
        <article class="panel" v-for="t in catalog" :key="t.id">
          <div class="model-ill" :class="t.id">
            <span><I :name="typeIcon[t.id]" :size="43" :stroke="1.35" /></span>
          </div>
          <div class="pad">
            <div class="flex">
              <h2>{{ t.title }}</h2>
              <bdi class="version">v{{ t.version }}</bdi>
            </div>
            <p>{{ t.intro }}</p>
            <div class="actions">
              <button class="btn solid" v-if="s.writer" @click="s.go('intake', '', t.id)">
                <I name="Plus" :size="17" />استخدام</button
              ><button class="btn" @click="s.previewTemplate(t)"><I name="Eye" :size="17" />معاينة</button>
            </div>
            <button class="textbtn copy-recipe" v-if="s.writer" @click="s.newRecipe(newRecipe(t.id))">
              <I name="CopyPlus" :size="16" />تخصيص نسخة للمكتب
            </button>
          </div>
        </article>
      </div>
      <p class="studio-footer">
        <I name="LockKeyhole" :size="15" />العقود تحتفظ بإصدار القالب الذي أُنشئت منه. النشر لا يغيّر عقودًا
        سابقة ولا يعني إجازة الصياغة مهنيًا.
      </p>
    </template>
    <Library v-if="s.studioTab === 'library'" />
    <div class="panel studio-queue" v-if="s.studioTab === 'queue'">
      <div class="filters">
        <label class="text-search"
          ><I name="Search" /><input
            v-model="search"
            type="search"
            placeholder="ابحث باسم القالب أو البند أو الكاتب…"
        /></label>
        <div class="segmented allow-wrap">
          <button
            v-for="(v, k) of { '': 'الكل', draft: 'مسودات', review: 'للمراجعة', published: 'منشور' }"
            :class="{ on: filter === k }"
            @click="filter = k"
          >
            {{ v }}
          </button>
        </div>
      </div>
      <button
        class="work-row"
        v-for="i in work"
        :key="i.id"
        :data-work="i.id"
        @click="s.go('models', i.id, 'queue')"
      >
        <span class="mini-book" :class="{ group2: i.kind === 'clause' }"
          ><I :name="i.kind === 'template' ? 'Layers3' : 'BookOpen'"
        /></span>
        <span class="fill"
          ><b>{{ i.recipe.name }}</b
          ><small
            >{{ i.kind === 'template' ? 'قالب' : 'بند' }} · <bdi>v{{ i.version }}</bdi> · إعداد
            {{ s.person(i.creator) }}</small
          ></span
        >
        <span v-if="i.reason" class="return-reason">{{ i.reason }}</span>
        <span class="mini-state" :class="i.state">{{ stateLabels[i.state] }}</span
        ><I name="ChevronLeft" :size="16" />
      </button>
      <Empty v-if="!work.length" text="لا نتائج لهذه التصفية" />
    </div>
    <div v-if="s.studioTab === 'log'" class="panel studio-history">
      <header class="box-head between">
        <h2>سجل الاستوديو</h2>
        <small>آخر 120 عملية</small>
      </header>
      <button
        v-for="e of s.studio.log"
        :key="e.eventSha"
        class="work-row"
        @click="s.go('models', e.releaseId || e.id, 'log')"
      >
        <span class="mini-book"
          ><I
            :name="
              e.action === 'publish'
                ? 'BadgeCheck'
                : e.action === 'save'
                  ? 'Save'
                  : e.action === 'return'
                    ? 'Undo2'
                    : 'History'
            "
        /></span>
        <span class="fill"
          ><b>{{ actionNames[e.action] }} · {{ e.name }}</b
          ><small
            >{{ s.person(e.by) }} · {{ stampTime(e.at) }} · <bdi>v{{ e.version }}</bdi></small
          ></span
        >
        <code :title="e.eventSha">{{ e.eventSha.slice(0, 12) }}</code
        ><I name="ChevronLeft" :size="16" />
      </button>
    </div>
  </section>
  <Modal title="إنشاء قالب للمكتب" :width="620" v-if="s.modal === 'new-model'" @close="s.modal = ''">
    <p class="note">اختر صنف العقار للبدء بنسخة قابلة للتحرير. يبقى القالب الأساسي كما هو.</p>
    <div class="tselect">
      <button v-for="t of catalog" :class="{ chosen: type === t.id }" @click="type = t.id">
        <I :name="typeIcon[t.id]" :size="27" /><b>{{ t.label }}</b
        ><I class="radio" :name="type === t.id ? 'CircleCheck' : 'CircleDashed'" :size="16" />
      </button>
    </div>
    <template #footer
      ><button class="btn solid" @click="s.newRecipe(newRecipe(type))">
        بدء التحرير<I name="ArrowLeft" /></button
      ><button class="btn plain" @click="s.modal = ''">إلغاء</button></template
    >
  </Modal>
</template>
