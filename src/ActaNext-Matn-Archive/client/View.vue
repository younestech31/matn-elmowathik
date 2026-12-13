<script setup>
import { onMounted, onBeforeUnmount, computed, ref, nextTick, watch } from 'vue';
import brand from '../assets/brand.svg';
import { roles, officeName, documents, pageLabel, prettyState, languages, types, short } from './labels.mjs';
import {
  s,
  start,
  dispose,
  card,
  view,
  visible,
  folderOf,
  activeFilters,
  choicesInk,
  waiting,
  inbox,
  missing,
  dir,
  isWork,
  unsaved,
  allowLeave,
  refresh,
  modal,
  dismiss,
  login,
  go,
  pick,
  search,
  typeQuery,
  status,
  resetSearch,
  filter,
  addDialog,
  onLeave,
} from './state.mjs';
import Reader from './Reader.vue';
import Dialogs from './Dialogs.vue';
import Groups from './Groups.vue';
const pages = [
  ['documents', 'archive', 'الوثائق'],
  ['folders', 'files', 'ملفات العقود'],
  ['tasks', 'tasks', 'المهام'],
  ['vault', 'shield', 'الحفظ والتصدير'],
];
const qInput = ref(null),
  compact = ref(false);
const initials = computed(() =>
  s.actor?.name
    ?.split(' ')
    .map((x) => x[0])
    .filter(Boolean)
    .slice(0, 2)
    .join(' '),
);
const pagesCount = computed(() => s.cards.reduce((n, c) => n + c.count, 0));
const valid = computed(() => s.cards.filter((c) => prettyState(c) === 'approved').length);
const headline = computed(
  () =>
    ({ documents: 'أرشيف الوثائق', folders: 'ملفات العقود', tasks: 'صندوق المهام', vault: 'الحفظ والتصدير' })[
      s.point
    ],
);
const subtitle = computed(
  () =>
    ({
      documents: documents(s.cards.length) + ' · ' + pageLabel(pagesCount.value),
      folders: 'قائمة الإيداع وما ارتبط بها من وثائق',
      tasks: 'بحسب الدور والتكليف الحالي',
      vault: 'سلامة الأصول وإمكانية الاسترجاع',
    })[s.point],
);
function keydown(e) {
  if (s.dialog || !s.ready || !s.actor || e.ctrlKey || e.metaKey || e.altKey) return;
  if (
    e.key === '/' &&
    s.point === 'documents' &&
    qInput.value &&
    !/^(?:TEXTAREA|INPUT|SELECT)$/.test(e.target.nodeName)
  ) {
    e.preventDefault();
    qInput.value.focus();
    qInput.value.select();
  }
  if (e.key === 'Escape' && s.term && e.target === qInput.value) typeQuery('');
}
function reload() {
  allowLeave(() => refresh());
}
function back() {
  if (!s.device) location.reload();
}
function restored(e) {
  if (e.persisted) location.reload();
}
function offline() {
  if (!s.device && s.actor && !s.dialog && !s.edit && !s.loading && !s.saving)
    refresh(s.selected, false, false, true);
}
onMounted(() => {
  start();
  window.addEventListener('keydown', keydown);
  window.addEventListener('beforeunload', onLeave);
  window.addEventListener('pageshow', restored);
  window.addEventListener('online', offline);
});
onBeforeUnmount(() => {
  window.removeEventListener('keydown', keydown);
  window.removeEventListener('beforeunload', onLeave);
  window.removeEventListener('pageshow', restored);
  window.removeEventListener('online', offline);
  dispose();
});
watch(
  () => s.point,
  () => {
    compact.value = false;
  },
);
</script>
<template>
  <div class="shell" :class="{ 'can-read': !!s.actor && s.actor.duty !== 'reader', device: s.device }">
    <header class="appbar">
      <div class="bar-inner">
        <div class="brand">
          <img :src="brand" width="43" height="43" alt="" />
          <div><strong>مَتْن</strong><small lang="en">ActaNext</small></div>
        </div>
        <nav v-if="s.actor && s.actor.duty !== 'reader'" class="tabs" aria-label="الأرشيف">
          <button
            v-for="[key, ic, title] of pages"
            :key="key"
            :data-nav="key"
            :class="{ active: s.point === key }"
            :aria-current="s.point === key ? 'page' : null"
            :disabled="s.loading || s.saving"
            @click="go(key)"
          >
            <I :n="ic" :z="19" /><span>{{ title }}</span
            ><b v-if="key === 'tasks' && inbox.length" class="pin">{{ inbox.length }}</b>
          </button>
        </nav>
        <div class="toptools">
          <button v-if="!s.device && s.actor" data-id="office" class="btn soft office-go" @click="go('office')">
            <I n="homeLink" :z="16" /> <span>المكتب</span>
          </button>
          <button
            v-if="s.actor"
            data-id="help"
            class="ico help-button"
            aria-label="دليل الاستخدام"
            title="دليل الاستخدام"
            @click="modal('help')"
          >
            <I n="help" :z="21" />
          </button>
          <button
            v-if="s.actor"
            data-id="accounts"
            @click="allowLeave(() => modal('accounts'))"
            class="person"
            :disabled="s.loading || s.saving"
            aria-label="تغيير الحساب والمكتب"
          >
            <span class="avatar">{{ initials }}</span
            ><span class="who"
              ><b>{{ s.actor.name }}</b
              ><small>{{ officeName(s.actor.office) }} <span>·</span> {{ roles[s.actor.duty] }}</small></span
            ><I n="down" :z="16" />
          </button>
        </div>
      </div>
    </header>
    <main
      class="wide"
      :class="{ 'docs-page': s.point === 'documents' }"
      v-if="s.ready && s.actor && s.actor.duty !== 'reader'"
    >
      <div class="heading">
        <div class="h-title">
          <h1>{{ headline }}</h1>
          <div class="subtitle">{{ subtitle }}</div>
        </div>
        <div class="h-tools">
          <div v-if="s.job || waiting.length" class="pulse small">
            <I n="spinner" class="turn" :z="15" /> جارٍ القراءة
          </div>
          <button
            v-if="s.point === 'documents' || s.point === 'tasks'"
            class="btn quick-tasks"
            title="ملفات تنقصها وثائق إيداع"
            data-id="missing"
            @click="go('folders', 'missing')"
          >
            <I n="checkList" :z="17" /><span>نواقص الإيداع</span> <b>{{ missing.length }}</b>
          </button>
          <button
            :disabled="s.saving || s.loading || s.detailBusy"
            class="btn square"
            aria-label="تحديث البيانات"
            title="تحديث البيانات"
            data-id="refresh"
            @click="reload"
          >
            <I n="refresh" :class="{ turn: s.searchBusy }" :z="17" />
          </button>
          <button
            v-if="s.actor.duty === 'writer' && s.point === 'documents'"
            class="btn primary"
            data-id="new"
            :disabled="s.saving || !!s.job || s.loading"
            @click="addDialog(s.folder)"
          >
            <I n="add" :z="19" />إضافة وثيقة
          </button>
          <button
            v-if="s.actor.duty === 'writer' && s.point === 'folders'"
            class="btn primary"
            data-id="new-folder"
            :disabled="s.saving || !!s.job || s.loading"
            @click="s.device ? modal('local') : go('office')"
          >
            <I :n="s.device ? 'folderPlus' : 'homeLink'" />{{ s.device ? 'إدراج مرجع' : 'فتح المكتب' }}
          </button>
        </div>
      </div>
      <div v-if="s.error" class="warnbar" role="alert">
        <I n="alert" /><span>{{ s.error }}</span
        ><button class="link" @click="resetSearch">تحديث</button>
      </div>
      <template v-if="s.point === 'documents'">
        <div class="board" :class="{ writing: s.edit }">
          <aside class="shelf panel" aria-label="فهرس الوثائق">
            <div class="search-block">
              <div class="search-line">
                <label class="find"
                  ><I n="search" :z="19" /><input
                    dir="auto"
                    ref="qInput"
                    data-id="search"
                    type="text"
                    inputmode="search"
                    :disabled="s.saving || s.loading || s.edit"
                    autocomplete="off"
                    maxlength="110"
                    placeholder="ابحث في العناوين والنصوص…"
                    aria-label="بحث داخل الوثائق"
                    :value="s.term"
                    @input="typeQuery($event.target.value)"
                    @keydown.enter.prevent="search()"
                  /><button
                    class="ico tiny"
                    v-if="s.term"
                    :disabled="s.edit || s.saving"
                    @click.prevent="typeQuery('')"
                    aria-label="مسح البحث"
                  >
                    <I n="x" :z="15" /></button
                  ><kbd v-else>/</kbd></label
                >
                <button
                  data-id="filters"
                  class="btn square"
                  :class="{ on: activeFilters }"
                  title="التصفية والترتيب"
                  aria-label="التصفية والترتيب"
                  @click="allowLeave(() => modal('filter'))"
                >
                  <I n="sliders" :z="18" /><span v-if="activeFilters" class="mark-mini"></span>
                </button>
                <button
                  class="ico fold-list"
                  :aria-expanded="!compact"
                  @click="compact = !compact"
                  aria-label="طي قائمة الوثائق"
                >
                  <I n="down" :class="{ up: !compact }" />
                </button>
              </div>
              <div
                class="scope-line"
                v-if="s.term || (s.status && !['mine', 'approved'].includes(s.status)) || activeFilters"
              >
                <span aria-live="polite"
                  ><b>{{ visible.length }}</b> نتيجة <bdi v-if="s.folder">· {{ folderOf(s.folder)?.ref }}</bdi>
                  {{ s.phrase ? ' · عبارة' : '' }}</span
                ><button class="link" @click="resetSearch">مسح الكل <I n="x" :z="14" /></button>
              </div>
              <div v-else class="switch-counts">
                <button
                  v-for="[k, name, n] of [
                    ['', 'الكل', s.cards.length],
                    ['mine', 'بانتظاري', inbox.length],
                    ['approved', 'معتمد', valid],
                  ]"
                  :data-scope="k || 'all'"
                  :aria-pressed="s.status === k"
                  :class="{ on: s.status === k }"
                  @click="status(k)"
                >
                  {{ name }} <b>{{ n }}</b>
                </button>
              </div>
            </div>
            <div class="results" :class="{ collapsed: compact }" :aria-busy="s.searchBusy">
              <button
                v-for="z of visible"
                :key="z.id"
                :data-doc="z.source.key"
                :aria-current="z.id === s.selected ? 'true' : null"
                class="result"
                :class="{ current: z.id === s.selected }"
                @click="pick(z)"
              >
                <span class="file-pic" :class="z.type"
                  ><I :n="z.type === 'pdf' ? 'doc' : 'image'" :z="18" /><b>{{ z.type.toUpperCase() }}</b></span
                >
                <span class="card-text"
                  ><b class="card-title" dir="auto"><Paint :text="z.title" :q="s.searched" /></b
                  ><span class="card-info"
                    ><bdi class="ref-code">{{ z.ref }}</bdi
                    ><Badge :state="prettyState(z)"
                  /></span>
                  <span v-if="z.snippet" class="snippet"
                    ><small>ص {{ z.page + 1 }}</small>
                    <bdi dir="auto"><Paint :text="z.snippet" :q="s.searched" /></bdi></span
                ></span>
              </button>
              <div v-if="!visible.length && !s.searchBusy" class="empty mini">
                <I n="search" :z="26" /><strong>لا توجد نتائج</strong
                ><button class="link" @click="resetSearch">عرض جميع الوثائق</button>
              </div>
            </div>
            <div class="shelf-foot">
              <span
                ><span class="spot" :class="{ amber: s.device && !s.persist }"></span
                >{{
                  s.device ? (s.persist ? 'محفوظ على هذا الجهاز' : 'جلسة مؤقتة · بلا حفظ') : 'متصل بخادم المكتب'
                }}</span
              ><button class="link" @click="go('vault')" aria-label="الحفظ والتصدير">
                <I :n="s.device ? 'device' : 'net'" :z="16" />
              </button>
            </div>
          </aside>
          <Reader v-if="s.now && card" :inert="s.detailBusy || s.searchBusy || s.saving" :key="s.now.v.tag" />
          <div v-else-if="!s.now && (s.searchBusy || s.detailBusy || s.loading)" class="panel empty">
            <I n="spinner" class="turn" :z="28" />جارٍ فحص الوثائق…
          </div>
          <div v-else class="panel empty">
            <span class="round-illus"><I :n="s.panelError ? 'alert' : 'loupe'" :z="35" /></span>
            <h2>
              {{
                s.panelError
                  ? 'تعذّر فتح الوثيقة'
                  : s.cards.length
                    ? 'لا توجد وثيقة مطابقة'
                    : 'لا وثائق في النطاق الحالي'
              }}
            </h2>
            <p>{{ s.panelError || 'جرّب كلمة أقصر أو ارفع التصفية. يمكنك البحث بالعربية والفرنسية.' }}</p>
            <button v-if="s.cards.length" class="btn" @click="resetSearch">العودة إلى الفهرس</button
            ><button v-if="s.actor.duty === 'writer'" class="link" @click="addDialog(s.folder)">
              إضافة وثيقة <I n="add" />
            </button>
          </div>
        </div>
      </template>
      <Groups v-else />
      <footer class="app-foot">
        <span><I n="info" :z="14" /> مختبر تدريبي · بيانات مصطنعة فقط. اعتماد النص لا يعني اعتماد العقد.</span
        ><span v-if="s.device && !s.persist" class="ephemeral">الجلسة مؤقتة؛ نزّل الصفحة للحفظ والتصدير.</span
        ><span v-else dir="ltr">ActaNext <b>×</b> مَتْن <em>/</em> AXR 01</span>
      </footer>
    </main>
    <main v-else class="entry">
      <section class="panel empty" v-if="s.ready && !s.loading">
        <I n="lock" :z="34" />
        <h1>{{ s.timeout ? 'سجّل الدخول' : 'أرشيف التدريب' }}</h1>
        <p role="alert">{{ s.error }}</p>
        <button v-if="s.users.length" data-id="resume" class="btn primary" @click="modal('accounts')">
          اختيار حساب تجريبي</button
        ><button v-if="s.actor && !s.device" class="btn" @click="go('office')">العودة إلى المكتب</button
        ><button class="link" @click="back" v-else-if="!s.device">إعادة الفتح</button>
      </section>
      <div v-else class="empty"><I n="spinner" :z="26" class="turn" />جارٍ فتح الفهرس…</div>
    </main>
    <Dialogs v-if="s.dialog" :key="s.dialog" />
    <div v-if="s.notice && !s.dialog" class="toast" :class="s.notice.tone" role="status" aria-live="polite">
      <I :n="s.notice.tone === 'success' ? 'circle' : 'alert'" /><span>{{ s.notice.text }}</span
      ><button class="ico tiny" @click="s.notice = null" aria-label="إخفاء التنبيه"><I n="x" :z="14" /></button>
    </div>
  </div>
</template>
