<script setup>
import { onMounted, onBeforeUnmount, computed, watch, ref, nextTick } from 'vue';
import { useDesk } from './store';
import { mainNav, auxNav, routes, role, fileTitle, people, matches, age } from './common';
import Finance from './components/Finance.vue';
import Studio from './components/Studio.vue';
import Dashboard from './components/Dashboard.vue';
import Directory from './components/Directory.vue';
import Intake from './components/Intake.vue';
import Workspace from './components/Workspace.vue';
import Preview from './components/Preview.vue';
import brand from './brand.svg';
import Toolroom from './link/Toolroom.vue';
import { localTools, tools } from './link/transfer.js';
const s = useDesk(),
  query = ref(''),
  sel = ref(0),
  login = ref(''),
  pwd = ref('');
const hits = computed(() => s.files.filter((f) => matches(f, query.value)).slice(0, 30));
const accounts = computed(() =>
  s.users
    .filter((u) => u.office === s.switchOffice && (!s.reauth || u.login === s.user.login))
    .sort(
      (a, b) =>
        ({ writer: 1, reviewer: 2, reader: 3 })[a.duty] - { writer: 1, reviewer: 2, reader: 3 }[b.duty],
    ),
);
const selected = computed(() =>
  s.page === 'file' && s.tab === 'money' ? 'finance' : ['intake', 'file'].includes(s.page) ? 'files' : s.page,
);
function openSearch() {
  query.value = '';
  s.popup = '';
  s.search = true;
  sel.value = 0;
}
watch(query, () => (sel.value = 0));
function move(d) {
  sel.value = Math.max(0, Math.min(hits.value.length - 1, sel.value + d));
  nextTick(() => document.querySelector('.hit.selected')?.scrollIntoView({ block: 'nearest' }));
}
async function popup(type) {
  s.popup = s.popup === type ? '' : type;
  if (s.popup === 'bell') await s.reload().catch((e) => s.error(e));
}
function outside(e) {
  if (!e.target.closest('.hasdrop')) s.popup = '';
}
function hot(e) {
  if (tools.current) return;
  if (s.modal || s.search || s.dialog || !s.user || e.isComposing) return;
  if (e.key === 'Escape') {
    s.drawer = false;
    s.popup = '';
    s.sideOpen = false;
    return;
  }
  if (!(e.ctrlKey || e.metaKey)) return;
  if (s.switching || s.loading || s.commandPending) {
    if (['KeyS', 'KeyK', 'KeyY', 'KeyZ'].includes(e.code)) e.preventDefault();
    return;
  }
  if (e.code === 'KeyK') {
    e.preventDefault();
    openSearch();
  }
  if (e.code === 'KeyS' && s.page === 'models' && s.designer) {
    e.preventDefault();
    document.querySelector('.design-save:not(:disabled)')?.click();
  }
  if (e.code === 'KeyS' && s.page === 'file') {
    e.preventDefault();
    if (s.editable) s.flush(true);
  }
  if (
    s.inEditor &&
    s.tab === 'edit' &&
    (e.code === 'KeyZ' || e.code === 'KeyY') &&
    !e.target.closest('input,textarea')
  ) {
    e.preventDefault();
    s.undo(e.shiftKey || e.code === 'KeyY');
  }
}
function unload(e) {
  if (
    tools.stored ||
    s.dirty ||
    s.saving ||
    s.formDirty ||
    s.formSaving ||
    s.studioDirty ||
    s.commandPending
  ) {
    e.preventDefault();
    e.returnValue = '';
  }
}
const goBack = () => {
  if (tools.current || s.reauth) {
    s.updateUrl(true);
    return;
  }
  if (s.user) s.fromUrl();
};
let clock;
onMounted(() => {
  s.start();
  window.addEventListener('popstate', goBack);
  window.addEventListener('keydown', hot, true);
  window.addEventListener('beforeunload', unload);
  document.addEventListener('click', outside, true);
  clock = setInterval(() => (s.now = Date.now()), 30000);
});
onBeforeUnmount(() => {
  window.removeEventListener('popstate', goBack);
  window.removeEventListener('keydown', hot, true);
  window.removeEventListener('beforeunload', unload);
  document.removeEventListener('click', outside, true);
  clearInterval(clock);
});
</script>
<template>
  <div v-if="!s.loaded || s.fatal || !s.user" class="startscreen">
    <div class="panel login-card">
      <div class="brand">
        <img :src="brand" alt="" /><b dir="ltr">Acta<span>Next</span></b>
      </div>
      <template v-if="s.fatal"
        ><p>{{ s.fatal }}</p>
        <button class="btn solid" @click="s.start">إعادة الاتصال</button></template
      >
      <template v-else-if="!s.loaded"><I class="spin" name="LoaderCircle" /></template>
      <template v-else
        ><h2>{{ s.demo ? 'اختر حساب التدريب' : 'تسجيل الدخول' }}</h2>
        <p v-if="s.loginError" class="bad">{{ s.loginError }}</p>
        <template v-if="s.demo"
          ><div class="segmented">
            <button
              v-for="(o, k) in { oran: 'وهران', tlemcen: 'تلمسان' }"
              :class="{ on: s.switchOffice === k }"
              @click="s.switchOffice = k"
            >
              {{ o }}
            </button>
          </div>
          <button v-for="u in accounts" class="userrow" @click="s.changeIdentity(u.login)">
            <Avatar :person="u.name" /><b>{{ u.name }}</b
            ><small>{{ role[u.duty] }}</small>
          </button></template
        >
        <form v-else @submit.prevent="s.changeIdentity(login, pwd)">
          <label class="label">اسم الحساب<input dir="ltr" v-model="login" required /></label
          ><label class="label">كلمة المرور<input type="password" v-model="pwd" required /></label
          ><button class="btn solid">دخول</button>
        </form>
      </template>
    </div>
  </div>
  <div
    v-else
    class="shell"
    :class="{ narrow: s.inEditor, editing: s.inEditor && s.tab === 'edit', opened: s.drawer }"
  >
    <div class="shade" v-if="s.drawer" @click="s.drawer = false"></div>
    <aside class="rail">
      <button class="brand" @click="s.go('home')" aria-label="ActaNext الرئيسية">
        <img :src="brand" alt="" /><b dir="ltr">Acta<span>Next</span></b>
      </button>
      <button class="iconbtn close-rail" @click="s.drawer = false" aria-label="إغلاق القائمة">
        <I name="X" />
      </button>
      <button
        class="office-switch"
        @click="s.demo ? s.openSwitch() : s.go('team')"
        :title="s.user.officeLabel"
      >
        <span class="office-icon"><I name="Landmark" :size="20" /></span
        ><span
          ><b>{{ s.user.officeLabel }}</b
          ><small
            ><i></i>{{ s.portable ? (s.persistent ? 'تجربة محلية' : 'جلسة مؤقتة') : 'بيئة تجريبية' }}</small
          ></span
        ><I name="ChevronsUpDown" :size="16" />
      </button>
      <div class="navgroups">
        <nav
          v-for="(list, i) in [mainNav.filter(([k]) => k !== 'finance' || !s.reader), auxNav]"
          :aria-label="i ? 'الإدارة' : 'مساحة العمل'"
        >
          <small class="eyebrow">{{ i ? 'الإدارة' : 'مساحة العمل' }}</small>
          <button
            v-for="[key, icon] of list"
            :key="key"
            class="navlink"
            :class="{ active: selected === key }"
            :aria-current="selected === key ? 'page' : undefined"
            :title="routes[key]"
            @click="s.go(key)"
          >
            <I :name="icon" :size="20" /><span>{{ key === 'models' ? 'النماذج والبنود' : routes[key] }}</span
            ><b v-if="key === 'review' && s.reviewList.length" class="count">{{ s.reviewList.length }}</b
            ><b class="count" v-if="key === 'models' && s.studioQueue.length">{{ s.studioQueue.length }}</b>
          </button>
          <button
            class="navlink docs-center"
            title="الطباعة والمطابقة"
            v-if="i === 0 && !s.reader"
            :disabled="!!s.wordBusy || !!s.busy || s.loading || s.switching"
            @click="localTools(s)"
          >
            <I name="Printer" :size="20" /><span>الطباعة والمطابقة</span
            ><b v-if="tools.stored" class="count">{{ tools.stored }}</b>
          </button>
        </nav>
      </div>
      <div class="navfoot">
        <button
          class="navlink"
          title="دليل الاستخدام"
          :class="{ active: s.page === 'help' }"
          @click="s.go('help')"
        >
          <I name="CircleHelp" /><span>دليل الاستخدام</span>
        </button>
        <button v-if="s.demo" class="navlink" title="تبديل الحساب" @click="s.openSwitch">
          <I name="ArrowLeftRight" /><span>تبديل الحساب</span>
        </button>
      </div>
    </aside>
    <div class="appstage">
      <header class="topbar">
        <button class="iconbtn mobile-menu" @click="s.drawer = true" title="القائمة الرئيسية">
          <I name="Menu" :size="23" />
        </button>
        <button class="mobile-brand" @click="s.go('home')"><img :src="brand" alt="ActaNext" /></button>
        <template v-if="s.page === 'file' || s.page === 'intake'"
          ><div class="crumbs">
            <button @click="s.go('files')"><I name="Folders" :size="18" />الملفات</button
            ><I name="ChevronLeft" :size="14" /><bdi>{{ s.file?.ref || 'فتح ملف جديد' }}</bdi>
          </div></template
        >
        <button v-else class="search-trigger" @click="openSearch">
          <I name="Search" :size="20" /><span>ابحث عن ملف، طرف أو مرجع...</span
          ><kbd dir="ltr">Ctrl&nbsp; K</kbd>
        </button>
        <div class="barleft">
          <button
            class="iconbtn mini-search"
            :class="{ show: s.page === 'file' || s.page === 'intake' }"
            title="بحث سريع"
            @click="openSearch"
          >
            <I name="Search" />
          </button>
          <button
            v-if="s.page === 'file' || s.page === 'intake'"
            class="iconbtn back-home"
            title="الرئيسية"
            @click="s.go('home')"
          >
            <I name="LayoutGrid" />
          </button>
          <button
            v-if="s.page !== 'intake'"
            class="iconbtn reload"
            title="تحديث البيانات"
            :disabled="s.busy > 0"
            @click="s.refresh"
          >
            <I name="RefreshCw" :size="18" />
          </button>
          <div class="hasdrop">
            <button
              class="iconbtn bell"
              :class="{ dot: s.reviewList.length || s.reminders.length }"
              title="التنبيهات"
              @click="popup('bell')"
            >
              <I name="Bell" :size="21" />
            </button>
            <div v-if="s.popup === 'bell'" class="popover alerts">
              <template v-if="s.reminders.length && !s.reader"
                ><div class="block-title">
                  <h3>صكوك مستحقة أو خلال أسبوع</h3>
                  <I name="CalendarClock" />
                </div>
                <button
                  v-for="item in s.reminders.slice(0, 4)"
                  class="hit due-alert"
                  @click="s.go('file', item.id, 'money')"
                >
                  <I name="NotebookPen" :size="17" /><bdi>{{ item.ref }}</bdi
                  ><bdi class="push">{{ item.due }}</bdi>
                </button>
                <button class="textbtn" @click="s.go('finance')">
                  الانتقال إلى المالية<I name="ArrowLeft" :size="15" /></button
              ></template>
              <div class="block-title">
                <h3>بانتظار المراجعة</h3>
                <span class="num">{{ s.reviewList.length }}</span>
              </div>
              <button class="hit" v-for="f of s.reviewList.slice(0, 5)" @click="s.open(f, 'review')">
                <FileMark :type="f.form.type" /><span
                  ><b>{{ fileTitle(f) }}</b
                  ><small>{{ f.ref }}</small></span
                ><small>{{ age(f.updated, s.now) }}</small></button
              ><Empty v-if="!s.reviewList.length" text="لا مراجعات معلّقة" icon="CheckCheck" /><button
                class="textbtn"
                @click="s.go('review')"
              >
                عرض جميع المراجعات<I name="ArrowLeft" :size="15" />
              </button>
            </div>
          </div>
          <span class="vert"></span>
          <div class="hasdrop">
            <button class="account-trigger" @click="popup('profile')" title="قائمة الحساب">
              <Avatar :person="s.user.name" /><span
                ><b>{{ s.user.name }}</b
                ><small>{{ role[s.user.duty] }}</small></span
              ><I name="ChevronDown" :size="16" />
            </button>
            <div v-if="s.popup === 'profile'" class="popover profmenu">
              <div class="account-name">
                <b>{{ s.user.name }}</b
                ><small>{{ s.user.officeLabel }} · {{ role[s.user.duty] }}</small>
              </div>
              <button v-if="s.demo" @click="s.openSwitch"><I name="ArrowLeftRight" />تبديل الحساب</button
              ><button @click="s.go('team')"><I name="Users" />فريق المكتب</button
              ><button @click="s.go('help')"><I name="CircleHelp" />دليل الاستخدام</button
              ><button @click="s.logout"><I name="LogOut" />تسجيل الخروج</button>
            </div>
          </div>
        </div>
      </header>
      <main
        class="page-main"
        id="page"
        :inert="s.loading || s.switching || s.commandPending"
        :class="{ 'file-main': s.page === 'file' }"
      >
        <div class="loadingline" v-if="s.loading || s.busy"></div>
        <Dashboard v-if="['home', 'files', 'archive', 'review'].includes(s.page)" :key="s.page" />
        <template v-else-if="s.page === 'finance' && !s.reader">
          <Finance v-if="!s.reauth && !s.switching && !s.loading" :key="s.user.login + ':' + s.scope" />
        </template>
        <Intake v-else-if="s.page === 'intake' && s.newFile" />
        <Workspace v-else-if="s.page === 'file' && s.file" :key="s.file.id" />
        <Studio v-else-if="s.page === 'models'" :key="s.user.login" />
        <Directory v-else :key="s.page" />
      </main>
    </div>
  </div>
  <Modal v-if="s.search" title="البحث في ملفات المكتب" :width="660" @close="s.search = false">
    <div class="text-search big">
      <I name="Search" /><input
        autofocus
        type="search"
        placeholder="رقم ملف أو اسم أو عنوان العقار أو مرجع السند"
        v-model="query"
        @keydown.down.prevent="move(1)"
        @keydown.up.prevent="move(-1)"
        @keydown.enter.prevent="hits[sel] && s.open(hits[sel])"
      />
    </div>
    <div class="results">
      <button v-for="(f, i) of hits" :class="['hit', { selected: sel === i }]" @click="s.open(f)">
        <FileMark :type="f.form.type" /><span
          ><b
            >{{ fileTitle(f) }} <bdi>{{ f.ref }}</bdi></b
          ><small>{{ people(f) }}</small></span
        ><Status :state="f.archived ? 'archived' : f.state" /></button
      ><Empty v-if="!hits.length" sub="جرّب عبارة أقصر أو ابحث برقم الملف." />
    </div>
  </Modal>
  <Modal v-if="s.modal === 'accounts'" title="تبديل الحساب" :fixed="s.reauth" @close="s.modal = ''">
    <p class="soft note">
      حسابات تدريبية لتجربة الصلاحيات. تُحفظ الملفات في مكتبها ولا تنتقل بين المكتبين. لا تدخل معلومات حقيقية.
    </p>
    <div class="segmented wide" v-if="!s.reauth">
      <button
        v-for="(o, k) of { oran: 'مكتب وهران', tlemcen: 'مكتب تلمسان' }"
        :class="{ on: s.switchOffice === k }"
        @click="s.switchOffice = k"
      >
        {{ o }}
      </button>
    </div>
    <p v-if="s.loginError" class="bad">{{ s.loginError }}</p>
    <button
      v-for="u in accounts"
      class="userrow"
      :class="{ picked: u.login === s.user.login }"
      @click="s.changeIdentity(u.login)"
      :disabled="s.busy || (!s.reauth && u.login === s.user.login)"
      :data-login="u.login"
    >
      <Avatar :person="u.name" :tone="u.duty" /><span
        ><b>{{ u.name }}</b
        ><small>{{ role[u.duty] }}</small></span
      ><I :name="u.login === s.user.login ? 'Check' : 'ChevronLeft'" />
    </button>
    <form v-if="s.reauth && !s.demo" @submit.prevent="s.changeIdentity(s.user.login, pwd)">
      <input v-model="pwd" type="password" placeholder="كلمة المرور" /><button class="btn solid">
        تجديد الجلسة
      </button>
    </form>
  </Modal>
  <Modal
    v-if="s.modal === 'template' && s.previewModel"
    :title="'معاينة النموذج'"
    :width="835"
    @close="s.modal = ''"
  >
    <Preview :doc="s.previewModel" ordinal="1" />
    <template #footer
      ><button
        v-if="s.writer && s.page !== 'intake'"
        class="btn solid"
        @click="s.go('intake', '', s.previewModel.templateVersionId)"
      >
        استخدام النموذج<I name="ArrowLeft" /></button
      ><button class="btn plain" @click="s.modal = ''">إغلاق</button></template
    >
  </Modal>
  <Modal
    v-if="s.modal === 'conflict' && s.conflict"
    title="وصل إصدار أحدث أثناء التحرير"
    :width="790"
    @close="s.modal = ''"
  >
    <p class="note">
      لم نكتب فوق تعديل زميلك. قارن نسختك بالإصدار {{ s.conflict.remote.act.ordinal }}. اختر القيمة التي تريد
      إبقاءها لكل اختلاف قبل الحفظ.
    </p>
    <div v-if="s.conflict.remote.act.state !== 'draft' || s.conflict.remote.archived" class="notice warning">
      <I name="Lock" />توقّف التحرير لأن حالة الملف تغيّرت. نزّل تعديلاتك قبل الانتقال.
    </div>
    <section class="compare-option" v-for="c of s.conflict.choices">
      <h4>{{ c.label }} <small v-if="c.conflict" class="bad"> · عُدّلت في الجانبين</small></h4>
      <div class="two">
        <button
          v-for="(l, k) in { mine: 'تعديلي', server: 'المحفوظ في المكتب' }"
          :class="{ chosen: c.choice === k }"
          @click="c.choice = k"
        >
          <b>{{ l }}<I v-if="c.choice === k" name="CircleCheck" :size="15" /></b
          ><span>{{ c[k] || 'فارغ' }}</span>
        </button>
      </div>
    </section>
    <p v-if="!s.conflict.choices.length">لا اختلاف ظاهر في الحقول والنص.</p>
    <template #footer
      ><button
        v-if="s.conflict.remote.act.state === 'draft' && !s.conflict.remote.archived"
        class="btn solid"
        :disabled="s.conflict.choices.some((c) => !c.choice)"
        @click="s.reconcile()"
      >
        حفظ الاختيارات</button
      ><button class="btn" @click="s.keepCopy"><I name="Download" />تنزيل نسختي</button
      ><button class="btn plain" @click="s.reconcile(true)">استعمال إصدار الخادم</button></template
    >
  </Modal>
  <Modal v-if="s.dialog" :title="s.dialog.title" @close="s.answer(null)">
    <p class="note">{{ s.dialog.body }}</p>
    <label v-if="s.dialog.reason" class="label"
      >{{ s.dialog.label }}<textarea autofocus rows="3" v-model="s.dialog.text" maxlength="300"></textarea>
    </label>
    <template #footer
      ><button
        class="btn"
        :class="s.dialog.danger ? 'danger' : 'solid'"
        :disabled="s.dialog.reason && !s.dialog.text.trim()"
        @click="s.answer(s.dialog.reason ? s.dialog.text.trim() : true)"
      >
        {{ s.dialog.ok }}</button
      ><button class="btn plain" @click="s.answer(null)">إلغاء</button></template
    >
  </Modal>
  <Toolroom />
  <Transition name="toast"
    ><div v-if="s.toast" class="toast" :class="s.toast.type" role="status">
      <I
        :name="s.toast.type === 'error' ? 'CircleAlert' : s.toast.type === 'info' ? 'Info' : 'CheckCheck'"
      /><span>{{ s.toast.message }}</span
      ><button @click="s.toast = null" aria-label="إغلاق التنبيه"><I name="X" :size="16" /></button></div
  ></Transition>
</template>
