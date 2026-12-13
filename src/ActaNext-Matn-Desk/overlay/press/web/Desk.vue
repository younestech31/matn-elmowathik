<script setup>
import { computed, ref, shallowRef, onMounted, onUnmounted, nextTick, watch } from 'vue';
import { acceptSelection, state } from './inbox.js';
import { equal } from '../src/inputs.mjs';
import {
  FileText,
  Archive,
  ChevronLeft,
  ChevronRight,
  ChevronDown,
  FolderOpen,
  ShieldCheck,
  Files,
  ArrowUpRight,
  RotateCcw,
  ReceiptText,
  CircleCheck,
  Layers3,
  ZoomIn,
  ZoomOut,
  Maximize,
  Minimize,
  Eye,
  AlignRight,
  Download,
  FileArchive,
  Fingerprint,
  Upload,
  ArrowRight,
  X,
  Copy,
  AlertCircle,
  FileJson2,
  ClipboardList,
  FileSearch,
  History,
  LockKeyhole,
  HelpCircle,
  FlaskConical,
  Paperclip,
  FileType2,
  MoreHorizontal,
  Trash2,
  ScrollText,
  RectangleVertical,
  ArrowLeft,
} from 'lucide-vue-next';
import brand from '../assets/brand.svg';
import { displayMinor } from '../bridge/domain/amount.mjs';
import { limits, assert } from '../src/inputs.mjs';
import { WIDTH, HEIGHT } from '../src/pages.mjs';
import Paper from './Paper.vue';
import FileMark from './FileMark.vue';
import Reading from './Reading.vue';
import Vault from './Vault.vue';
const props = defineProps({ engine: Object });
const engine = props.engine;
const sales = [
  { id: 'sale', title: 'بيع شقّة', note: 'صيغة أساسية', rev: 2 },
  { id: 'agents', title: 'بيع بالتمثيل', note: 'شركة ووكيل', rev: 6 },
];
const demo = engine.demo('finance');
const src = shallowRef(demo),
  activity = ref('finance'),
  selected = ref('collection');
const result = shallowRef(engine.render(demo, selected.value));
const inputName = ref('');
const shelf = shallowRef([]);
const vaultBusy = ref(false);
const page = ref(0),
  mode = ref('view'),
  zoom = ref('auto'),
  width = ref(670),
  height = ref(738),
  tray = ref('');
const stage = ref(null),
  selector = ref(null),
  downloadArea = ref(null);
const panel = ref(null),
  display = ref(''),
  toast = ref(''),
  loading = ref(false),
  err = ref('');
const checkFile = ref(null),
  match = ref(null),
  fileInput = ref(null),
  pending = shallowRef(null),
  pin = ref(''),
  invalid = ref(''),
  inputBusy = ref(false);
const dragged = ref(false),
  dragCheck = ref(false);
const narrow = ref(innerWidth < 920),
  mid = ref(innerWidth < 1140);
const isFinance = computed(() => src.value.kind === 'finance');
const imported = computed(() => ['local', 'shelf'].includes(activity.value));
const rightSource = computed(() => (imported.value ? src.value : demo));
const financial = computed(() => rightSource.value.kind === 'finance');
const viewing = computed(() => result.value.plan.sheets[page.value] || result.value.plan.sheets[0]);
const current = computed(() => result.value.docs[viewing.value.doc]);
const totalPages = computed(() => result.value.plan.sheets.length);
const proof = computed(() => result.value.proof);
const allCards = computed(() => rightSource.value.choices.filter((x) => x.type === 'card'));
const allSlips = computed(() =>
  rightSource.value.choices.filter((x) => ['receipt', 'reversal'].includes(x.type)).reverse(),
);
const group = computed(() => rightSource.value.choices.find((x) => x.type === 'collection'));
const inGroup = computed(() => selected.value === 'collection');
const docName = (t) =>
  ({
    collection: 'حافظة التحصيل',
    card: 'بطاقة الدفع',
    receipt: 'وصل تجريبي',
    contract: 'مسودة العقد',
    reversal: 'إشعار العكس',
  })[t];
const actionName = (t) =>
  ({ post: 'ترحيل المصاريف', pay: 'تسجيل دفعة', settle: 'تسوية', reject: 'رفض', reverse: 'عكس التسوية' })[
    t
  ] || t;
const receiptName = (r) =>
  r.type === 'reversal'
    ? 'إشعار عكس التسوية'
    : { cash: 'وصل نقدي', cheque: 'وصل الصكّ', transfer: 'وصل التحويل' }[r.method] || 'وصل';
const headline = computed(() =>
  inGroup.value
    ? docName('collection')
    : isFinance.value
      ? docName(current.value.type)
      : current.value.snap.view.title,
);
const fileGroup = computed(() =>
  result.value.docs.map((doc, i) => ({ ...result.value.trace.documents[i], doc })),
);
const dataPdf = computed(() => result.value.trace.pdf);
const keyForCard = computed(() =>
  isFinance.value && selected.value.startsWith('card:') ? selected.value : allCards.value[0]?.key,
);
const amounts = (v) => (v.startsWith('-') ? '− ' : '') + displayMinor(v.replace('-', '')).replace(',00', '');
const sizeText = (b) => (b >= 1e6 ? (b / 1e6).toFixed(1) + ' MB' : (b / 1000).toFixed(0) + ' kB');

const marker = computed(() => (src.value.kind === 'contract' ? 'بصمة مستند Word' : 'بصمة آخر حركة'));
let timer,
  work = 0,
  checkVersion = 0,
  sourceVersion = 0,
  priorFocus = null,
  observer;
const message = (t) => {
  clearTimeout(timer);
  toast.value = t;
  timer = setTimeout(() => (toast.value = ''), 5000);
};
const available = computed(() => Math.max(220, width.value - (width.value < 520 ? 24 : 60)));
const scale = computed(() => {
  if (typeof zoom.value === 'number') return zoom.value;
  const fit = available.value / WIDTH;
  if (zoom.value === 'page') return Math.max(0.23, Math.min(fit, (height.value - 36) / HEIGHT));
  if (zoom.value === 'auto') return Math.min(1.18, fit);
  return Math.min(2.4, fit);
});
function zoomBy(dir) {
  zoom.value = Math.min(2.4, Math.max(0.3, Math.round((scale.value + dir * 0.15) * 100) / 100));
  center();
}
function center() {
  nextTick(() => {
    const a = stage.value;
    if (a) a.scrollLeft = Math.max(0, (a.scrollWidth - a.clientWidth) / 2);
  });
}
function reset() {
  nextTick(() => {
    const a = stage.value;
    if (a) {
      a.scrollTop = 0;
      a.scrollLeft = Math.max(0, (a.scrollWidth - a.clientWidth) / 2);
    }
  });
}
function to(n) {
  if (n >= 0 && n < totalPages.value) {
    page.value = n;
    reset();
  }
}
function gotoMode(v) {
  mode.value = v;
  reset();
}
function closeTray() {
  const was = tray.value;
  tray.value = '';
  if (was) nextTick(() => priorFocus?.focus?.({ preventScroll: true }));
}
function drawer(which) {
  priorFocus = document.activeElement;
  tray.value = which;
  nextTick(() => {
    const scope = which === 'sources' ? selector.value : downloadArea.value;
    scope.querySelector('.close-tray')?.focus();
  });
}
const modalHeading = computed(
  () =>
    ({
      source: 'فتح مصدر من جهازك',
      details: 'سجل المطابقة',
      help: 'استخدام مركز الطباعة',
      vault: 'خزانة المراجعة',
    })[display.value],
);
function openDialog(k) {
  dragged.value = false;
  display.value = k;
  pending.value = null;
  invalid.value = '';
  pin.value = '';
  nextTick(() => {
    panel.value?.showModal();
    if (panel.value) panel.value.scrollTop = 0;
  });
}
function shut() {
  if (vaultBusy.value) return;
  if (panel.value?.open) panel.value.close();
}
function onClose() {
  display.value = '';
  vaultBusy.value = false;
  pending.value = null;
  pin.value = '';
  dragged.value = false;
  invalid.value = '';
  sourceVersion++;
  inputBusy.value = false;
}
function problem(e) {
  const code = e?.press || '';
  if (code.startsWith('GLYPH:'))
    return 'لا يغطي الخطّ المحرف ' + code.slice(6) + '، فتوقّف الإخراج بدل استبداله.';
  return (
    {
      SIZE: 'حجم الملف غير مناسب. راجع حدود الاختيار.',
      PIN: 'البصمة المختارة لا تطابق المصدر، أو ليست 64 رمزًا سداسيًا.',
      JSON: 'صيغة JSON ليست صيغة التنزيل الأصلية. لا تغيّر التنسيق أو الترميز.',
      FORMAT: 'اختر سجل المالية من زر «البيانات» أو عقد Word نزّله مَتْن.',
      REPLAY: 'لم تتطابق الحركات أو القواعد أو الرصيد عند إعادة الحساب.',
      NOT_POSTED: 'لم تُرحّل مصاريف هذا الملف. لا بطاقة أو وصولات بعد.',
      MONEY_NEEDS_JSON:
        'هذا مستند مالي. افتح سجل JSON الذي أنتجه، ثم استخدم «مقارنة ملف» على المستند المطلوب.',
      WORD_PROFILE: 'لا يطابق هذا الملف صيغة مسودة مَتْن. لا تُعِد حفظه في برنامج آخر.',
      WORD_MISMATCH: 'تعذّرت إعادة إنشاء ملف Word بالبايت نفسه.',
      CHARACTER: 'يتضمن المصدر محرف تحكّم أو تسلسلًا غير مدعوم.',
      CAPACITY: 'يزيد المحتوى على حدود المختبر. جرّب مستندًا واحدًا.',
      SELECTION: 'لا توجد هذه الوثيقة في السجل الحالي.',
      COUNT: 'اختر ملفًا واحدًا فقط.',
      FROZEN: 'يسمح هذا العارض بالعيّنات فقط. افتح ملف HTML خارج العارض.',
      IMPORT: 'اختر ملف DOCX أو JSON صالحًا.',
    }[code] || 'تعذّر تجهيز هذه النسخة بمحتواها الحالي. لم يتم تصدير ملف ناقص.'
  );
}
function forgetMatch() {
  match.value = null;
  dragCheck.value = false;
  checkVersion++;
}
function apply(s, code, label, name, build) {
  forgetMatch();
  err.value = '';
  page.value = 0;
  mode.value = 'view';
  zoom.value = 'auto';
  src.value = s;
  activity.value = label;
  selected.value = code;
  inputName.value = name;
  result.value = build;
  closeTray();
  reset();
}
async function change(code, label = activity.value) {
  if (loading.value || inputBusy.value) return;
  if (code === selected.value && label === activity.value) {
    closeTray();
    to(0);
    return;
  }
  const id = ++work;
  loading.value = true;
  err.value = '';
  try {
    await new Promise((ok) => setTimeout(ok, 10));
    const s =
      label === 'finance' ? demo : ['local', 'shelf'].includes(label) ? src.value : engine.demo(label);
    const build = engine.render(s, code);
    if (id !== work) return;
    apply(s, code, label, ['local', 'shelf'].includes(label) ? inputName.value : '', build);
  } catch (e) {
    err.value = problem(e) + ' ما زال المستند السابق محدّدًا.';
  } finally {
    if (id === work) loading.value = false;
  }
}
function currency(code) {
  change(code, imported.value ? activity.value : 'finance');
}
function review(s, out, no, doc) {
  apply(s, out.trace.selection, 'shelf', `من الخزانة · الحزمة ${no}`, out);
  to(out.plan.parts[doc].first - 1);
  nextTick(shut);
}
function updateShelf(items) {
  shelf.value = items;
  if (!items.length && activity.value === 'shelf')
    apply(demo, 'collection', 'finance', '', engine.render(demo, 'collection'));
}
let handoff = null;
function inform() {
  state(
    shelf.value.length,
    display.value || vaultBusy.value || loading.value || inputBusy.value,
    !handoff || (src.value.sourceSha === handoff.sha && selected.value === handoff.key),
  );
}
watch([shelf, src, selected, display, vaultBusy, loading, inputBusy], inform);
onMounted(() =>
  acceptSelection(async (item) => {
    if (!item) {
      inform();
      return;
    }
    assert(!engine.limited, 'NO_WASM');
    assert(!inputBusy.value && !display.value && !loading.value && !vaultBusy.value, 'BUSY');
    const financial = item.type === 'finance';
    const file = financial ? item.book : item.doc;
    assert(
      file instanceof File &&
        item.doc instanceof File &&
        file.size > 0 &&
        file.size <= limits[financial ? 'json' : 'docx'] &&
        item.doc.size <= limits.docx,
      'SIZE',
    );
    const raw = new Uint8Array(await file.arrayBuffer());
    const s = engine.open(raw);
    assert(s.ref === item.ref && s.kind === item.type && s.revision === item.revision, 'SOURCE');
    // The in-session tip prevents accidental hand-off of another snapshot. It is
    // deliberately NOT represented as a trusted external pin to the user.
    if (financial)
      assert(s.office === item.office && item.tip === s.last && item.count === s.journal.length, 'SOURCE');
    const prepared = engine.render(s, item.key);
    assert(
      prepared.docs.length === 1 &&
        equal(prepared.docs[0].word, financial ? new Uint8Array(await item.doc.arrayBuffer()) : raw),
      'WORD_MISMATCH',
    );
    assert(!display.value && !vaultBusy.value && !loading.value && !inputBusy.value, 'BUSY');
    handoff = { sha: s.sourceSha, key: item.key };
    apply(s, item.key, 'local', safeName(file.name), prepared);
    await nextTick();
    resize();
    inform();
  }),
);
function accept(files) {
  if (inputBusy.value) return;
  dragged.value = false;
  invalid.value = '';
  pending.value = null;
  if (files.length !== 1) {
    invalid.value = problem({ press: 'COUNT' });
    return;
  }
  const f = files[0],
    ext = f.name.split('.').at(-1).toLowerCase();
  if (!['json', 'docx'].includes(ext) || !f.name.includes('.')) {
    invalid.value = problem({ press: 'IMPORT' });
    return;
  }
  if (!f.size || f.size > limits[ext]) {
    invalid.value = problem({ press: 'SIZE' });
    return;
  }
  pending.value = f;
}
function onInput(ev, cb) {
  const files = [...ev.target.files];
  ev.target.value = '';
  if (files.length) cb(files);
}
const safeName = (v) => v.replace(/[\p{C}\u2028\u2029]/gu, '').slice(0, 128);
async function openLocal() {
  const file = pending.value;
  if (!file || inputBusy.value || engine.limited) return;
  const id = ++sourceVersion;
  inputBusy.value = true;
  invalid.value = '';
  try {
    const raw = new Uint8Array(await file.arrayBuffer());
    if (id !== sourceVersion) return;
    const s = engine.open(raw, pin.value.trim().toLowerCase() || null);
    assert((s.kind === 'finance') === /\.json$/i.test(file.name), 'FORMAT');
    const key = s.defaultKey;
    const prepared = engine.render(s, key);
    if (id !== sourceVersion) return;
    apply(s, key, 'local', safeName(file.name), prepared);
    shut();
  } catch (e) {
    if (id === sourceVersion) invalid.value = problem(e);
  } finally {
    if (id === sourceVersion) inputBusy.value = false;
  }
}
async function compare(files) {
  forgetMatch();
  const id = checkVersion;
  try {
    assert(files.length === 1, 'COUNT');
    const [f] = files;
    if (!/\.(pdf|docx|txt|zip|json)$/i.test(f.name) || !f.size || f.size > limits.pdf) throw Error('TYPE');
    const data = new Uint8Array(await f.arrayBuffer());
    if (id !== checkVersion) return;
    const rec = result.value.recognize(data);
    match.value = rec
      ? { ok: true, name: rec.file }
      : { ok: false, text: 'تختلف البايتات عن مخرجات الاختيار الحالي. تأكّد من المصدر والحركة.' };
  } catch (e) {
    if (id === checkVersion)
      match.value = {
        ok: false,
        text: e.press ? problem(e) : 'اختر ملفًا واحدًا من أنواع المقارنة، حتى 36 ميغابايت.',
      };
  }
}
const mime = {
  docx: 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
  txt: 'text/plain;charset=utf-8',
  pdf: 'application/pdf',
  json: 'application/json',
  zip: 'application/zip',
  axv: 'application/octet-stream',
};
function download(name, raw) {
  if (loading.value) return;
  try {
    const bytes = raw || result.value.files[name];
    assert(bytes?.length, 'SIZE');
    const url = URL.createObjectURL(new Blob([bytes], { type: mime[name.split('.').at(-1)] }));
    const el = document.createElement('a');
    el.href = url;
    el.download = name;
    document.body.appendChild(el);
    el.click();
    el.remove();
    setTimeout(() => URL.revokeObjectURL(url), 30000);
    if (window.self !== window.top) message('إذا منع العارض التنزيل، افتح صفحة HTML في متصفح مستقل.');
  } catch {
    message('تعذّر التنزيل. جرّب فتح الصفحة في نافذة مستقلة.');
  }
}
function saveZip() {
  download(result.value.label + '-AXP.zip', result.value.bundle());
}
async function copyHash(e, value) {
  const cell = e.currentTarget.closest('.digest')?.querySelector('code');
  try {
    if (window.parent !== window) throw new Error('Clipboard not requested in this frame');
    await navigator.clipboard.writeText(value);
    message('نُسخت البصمة.');
  } catch {
    if (cell) {
      const r = document.createRange();
      r.selectNodeContents(cell);
      const sel = window.getSelection();
      sel.removeAllRanges();
      sel.addRange(r);
      message('حُدّدت البصمة. استخدم أمر النسخ في جهازك.');
    }
  }
}
const digests = computed(() => [
  { role: 'ملف PDF', hash: dataPdf.value.sha256 },
  ...(isFinance.value
    ? result.value.docs.map((d) => ({
        role: 'Word · ' + docName(d.type) + (d.seq ? ' ' + d.seq : ''),
        hash: d.wordSha,
      }))
    : []),
  { role: marker.value + (src.value.pinned ? ' · مطابقة لمرجعك' : ''), hash: src.value.last },
  ...(isFinance.value ? [{ role: 'ملف JSON الأصلي', hash: src.value.sourceSha }] : []),
]);
function resize() {
  mid.value = innerWidth < 1140;
  narrow.value = innerWidth < 920;
  if ((!mid.value && tray.value === 'export') || (!narrow.value && tray.value === 'sources')) closeTray();
}
function keys(e) {
  if (display.value) return;
  if (tray.value) {
    if (e.key === 'Escape') {
      e.preventDefault();
      closeTray();
    }
    return;
  }
  if (
    e.altKey ||
    e.ctrlKey ||
    e.metaKey ||
    e.shiftKey ||
    e.target.closest?.('input,select,textarea,[contenteditable]')
  )
    return;
  if (e.key === 'ArrowRight') {
    e.preventDefault();
    to(page.value - 1);
  }
  if (e.key === 'ArrowLeft') {
    e.preventDefault();
    to(page.value + 1);
  }
}
function noDrop(e) {
  e.preventDefault();
}
onMounted(() => {
  observer = new ResizeObserver((rows) => {
    for (const row of rows) {
      width.value = row.contentRect.width;
      height.value = row.contentRect.height;
    }
    center();
  });
  observer.observe(stage.value);
  window.addEventListener('resize', resize);
  window.addEventListener('keydown', keys);
  window.addEventListener('drop', noDrop);
  window.addEventListener('dragover', noDrop);
});
onUnmounted(() => {
  observer?.disconnect();
  clearTimeout(timer);
  window.removeEventListener('resize', resize);
  window.removeEventListener('keydown', keys);
  window.removeEventListener('drop', noDrop);
  window.removeEventListener('dragover', noDrop);
});
</script>
<template>
  <div class="studio" :class="{ busy: loading }">
    <header class="top" :inert="!!tray">
      <div class="brand">
        <img :src="brand" alt="" /><b dir="ltr">Acta<span>Next</span></b>
      </div>
      <i class="separator"></i>
      <h1>مركز الطباعة</h1>
      <span class="study"><FlaskConical :size="14" />تدريب</span>
      <div class="spacer"></div>
      <span class="local"><i></i>{{ engine.limited ? 'وضع العيّنات' : 'يعمل بلا شبكة' }}</span>
      <button class="ic help" aria-label="دليل الاستخدام" title="دليل الاستخدام" @click="openDialog('help')">
        <HelpCircle :size="20" />
      </button>
      <button
        class="btn ghost shelf-btn"
        aria-label="خزانة المراجعة"
        title="خزانة المراجعة"
        @click="openDialog('vault')"
        :disabled="loading"
      >
        <Archive :size="17" /><span>الخزانة</span><b v-if="shelf.length">{{ shelf.length }}</b>
      </button>
      <button v-if="!engine.limited" class="btn upload" :disabled="loading" @click="openDialog('source')">
        <FolderOpen :size="18" />فتح ملف
      </button>
    </header>
    <div class="workspace" :aria-busy="loading">
      <button v-if="tray" class="scrim" tabindex="-1" aria-label="إغلاق اللوحة" @click="closeTray"></button>
      <aside
        class="sources"
        ref="selector"
        :class="{ unfold: tray === 'sources' }"
        :inert="narrow ? tray !== 'sources' : !!tray"
        aria-label="المستندات"
      >
        <div class="tray-title">
          <h2>{{ imported ? 'ملفك' : 'المستندات' }}</h2>
          <button class="ic close-tray" aria-label="إغلاق المستندات" @click="closeTray">
            <X :size="20" />
          </button>
          <span class="mini-badge" v-if="!imported">عيّنات</span
          ><button class="link clear-source" v-else @click="change('collection', 'finance')">
            <Trash2 :size="15" />إغلاق الملف
          </button>
        </div>
        <div class="cover">
          <FileMark />
          <div class="cover-info">
            <span>{{ financial ? (isFinance ? 'ملف التحصيل' : 'مثال مالي مستقل') : 'مسودة بيع' }}</span
            ><bdi>{{ rightSource.ref }}</bdi>
            <small
              ><template v-if="financial"
                >{{
                  rightSource.office === 'oran'
                    ? 'وهران'
                    : rightSource.office === 'tlemcen'
                      ? 'تلمسان'
                      : rightSource.office
                }}<i></i>{{ allCards[0]?.seq }} حركة</template
              ><template v-else>مراجعة {{ rightSource.revision }}</template></small
            >
          </div>
        </div>
        <div class="opened-name" v-if="imported">
          <Paperclip :size="15" /><bdi>{{ inputName }}</bdi>
        </div>
        <template v-if="financial">
          <nav class="choice-list" aria-label="المالية">
            <button
              v-if="group"
              type="button"
              data-key="collection"
              class="choice"
              :class="{ chosen: inGroup }"
              :aria-pressed="inGroup"
              @click="currency('collection')"
            >
              <span class="tile"><Layers3 :size="19" /></span
              ><span
                ><b>حافظة التحصيل</b
                ><small
                  >{{
                    group.count === 2
                      ? 'مستندان'
                      : group.count + (group.count <= 10 ? ' مستندات' : ' مستندًا')
                  }}
                  في ملف واحد</small
                ></span
              ><ChevronLeft v-if="inGroup" class="arrow" :size="16" />
            </button>
            <button
              class="choice"
              data-key="card"
              :class="{ chosen: isFinance && current.type === 'card' && !inGroup }"
              :aria-pressed="isFinance && current.type === 'card' && !inGroup"
              @click="currency(allCards[0].key)"
            >
              <span class="tile"><ClipboardList :size="19" /></span
              ><span
                ><b>بطاقة الدفع</b
                ><small>{{
                  selected.startsWith('card:') && selected !== allCards[0].key
                    ? 'انقر للعودة إلى آخر حركة'
                    : 'الرصيد بعد آخر حركة'
                }}</small></span
              ><ChevronLeft v-if="current.type === 'card' && !inGroup" class="arrow" :size="16" />
            </button>
          </nav>
          <div class="section-label" v-if="allSlips.length">
            <span>الوصولات والإشعارات</span><b>{{ allSlips.length }}</b>
          </div>
          <nav class="choice-list receipts" aria-label="الوصولات والإشعارات">
            <button
              v-for="x of allSlips"
              :key="x.key"
              class="choice"
              :data-key="x.key"
              :class="{ chosen: isFinance && selected === x.key, reverse: x.type === 'reversal' }"
              :aria-pressed="isFinance && selected === x.key"
              @click="currency(x.key)"
            >
              <span class="tile"
                ><RotateCcw v-if="x.type === 'reversal'" :size="18" /><ReceiptText v-else :size="19"
              /></span>
              <span
                ><b>{{ receiptName(x) }}</b
                ><small
                  ><bdi>{{ amounts(x.delta) }}</bdi> دج</small
                ></span
              ><bdi class="serial">{{ String(x.seq).padStart(2, '0') }}</bdi>
            </button>
          </nav>
          <label class="history" v-if="allCards.length > 1"
            ><History :size="16" /><span>{{
              selected.startsWith('card:') ? 'بطاقة الحركة ' + current.seq : 'بطاقة حركة سابقة'
            }}</span
            ><ChevronDown :size="15" />
            <select
              aria-label="بطاقة عند حركة محدّدة"
              :value="selected.startsWith('card:') ? keyForCard : ''"
              @change="currency($event.target.value)"
            >
              <option disabled value="">اختر الحركة</option>
              <option v-for="x of allCards" :value="x.key" :key="x.key">
                {{ x.seq }} · {{ actionName(x.event) }}
              </option>
            </select>
          </label>
        </template>
        <div v-else class="loaded-contract">
          <ScrollText :size="21" /><b>{{ headline }}</b
          ><span>{{ current.snap.view.sections.length }} بنود</span>
        </div>
        <template v-if="!imported">
          <div class="section-label dashed"><span>مسودات مستقلّة</span><b>2</b></div>
          <nav class="choice-list" aria-label="مسودات العقود">
            <button
              v-for="d in sales"
              :key="d.id"
              :data-key="d.id"
              class="choice"
              :class="{ chosen: activity === d.id }"
              :aria-pressed="activity === d.id"
              @click="change('contract', d.id)"
            >
              <span class="tile"><ScrollText :size="18" /></span
              ><span
                ><b>{{ d.title }}</b
                ><small>{{ d.note }}</small></span
              ><bdi class="serial">r{{ d.rev }}</bdi>
            </button>
          </nav>
        </template>
        <button class="return-samples link" v-if="imported" @click="change('collection', 'finance')">
          <ArrowRight :size="16" />العودة إلى العيّنات
        </button>
        <div class="small-note">
          <LockKeyhole :size="14" /><span>{{
            engine.limited
              ? 'يمنع العارض محرّك الخطوط. تظل العيّنات جاهزة.'
              : 'القراءة في ذاكرة المتصفح فقط. لا تستخدم بيانات حقيقية.'
          }}</span>
        </div>
      </aside>
      <main :inert="!!tray">
        <div class="mobile-title">
          <button class="btn ghost switch-doc" @click="drawer('sources')">
            <Files :size="17" />المستندات <ChevronDown :size="13" /></button
          ><span>{{ headline }}</span>
        </div>
        <div class="toolbar">
          <div class="tabs">
            <button :aria-pressed="mode === 'view'" @click="gotoMode('view')" data-view="view">
              <Eye :size="16" />معاينة</button
            ><button :aria-pressed="mode === 'text'" @click="gotoMode('text')" data-view="text">
              <AlignRight :size="16" />النص
            </button>
          </div>
          <div class="zoom" v-if="mode === 'view'">
            <button title="تكبير" aria-label="تكبير" class="ic" @click="zoomBy(1)" :disabled="scale >= 2.4">
              <ZoomIn :size="17" /></button
            ><button
              dir="ltr"
              class="ratio"
              title="ملاءمة العرض"
              @click="
                zoom = 'width';
                reset();
              "
            >
              {{ Math.round(scale * 100) }}%</button
            ><button title="تصغير" aria-label="تصغير" class="ic" @click="zoomBy(-1)" :disabled="scale <= 0.3">
              <ZoomOut :size="17" />
            </button>
            <i></i
            ><button
              class="ic fit"
              :title="zoom === 'page' ? 'ملاءمة العرض' : 'صفحة كاملة'"
              aria-label="تبديل ملاءمة الصفحة"
              @click="
                zoom = zoom === 'page' ? 'auto' : 'page';
                reset();
              "
            >
              <Maximize v-if="zoom !== 'page'" :size="16" /><Minimize v-else :size="16" />
            </button>
          </div>
          <span v-else class="interim">{{ docName(current.type) }}</span>
          <div class="pager" aria-label="صفحات PDF">
            <button
              class="ic previous"
              :disabled="page < 1"
              title="الصفحة السابقة"
              aria-label="الصفحة السابقة"
              @click="to(page - 1)"
            >
              <ChevronRight :size="17" /></button
            ><span dir="ltr" aria-live="polite"
              ><b>{{ page + 1 }}</b> / {{ totalPages }}</span
            ><button
              class="ic next"
              :disabled="page + 1 >= totalPages"
              title="الصفحة التالية"
              aria-label="الصفحة التالية"
              @click="to(page + 1)"
            >
              <ChevronLeft :size="17" />
            </button>
          </div>
        </div>
        <div v-if="err" class="errorbar" role="alert">
          <AlertCircle :size="18" /><span>{{ err }}</span
          ><button class="ic" aria-label="إغلاق التنبيه" @click="err = ''"><X :size="16" /></button>
        </div>
        <section
          class="stage"
          ref="stage"
          dir="ltr"
          :class="{ prose: mode === 'text', fitted: zoom === 'page' }"
          aria-label="عرض المستند"
          tabindex="0"
        >
          <div class="mat" v-if="mode === 'view'">
            <div class="leaf" :style="{ width: WIDTH * scale + 'px', height: HEIGHT * scale + 'px' }">
              <Paper
                :sheet="viewing"
                :engine="engine"
                :label="docName(current.type) + ' · الصفحة ' + (page + 1)"
              />
            </div>
          </div>
          <Reading v-else :doc="current" dir="rtl" />
        </section>
        <div class="mobile-export">
          <button class="btn save-pdf" :disabled="loading" @click="download(dataPdf.name)">
            <Download :size="17" />تنزيل PDF</button
          ><button class="btn ghost more" @click="drawer('export')">
            التصدير والفحص <MoreHorizontal :size="17" />
          </button>
        </div>
      </main>
      <aside
        ref="downloadArea"
        class="exports"
        :class="{ unfold: tray === 'export' }"
        :inert="mid ? tray !== 'export' : !!tray"
        aria-label="التصدير والفحص"
      >
        <div class="tray-title">
          <h2>التصدير والفحص</h2>
          <button class="ic close-tray" aria-label="إغلاق التصدير" @click="closeTray"><X :size="20" /></button
          ><span class="paper-size"><RectangleVertical :size="13" />A4</span>
        </div>
        <div class="export-summary">
          <span class="s-icon"><FileType2 :size="21" /></span
          ><span
            ><b>{{ headline }}</b
            ><small v-if="!inGroup" class="selected-info"
              ><bdi>{{ src.ref }}</bdi
              ><i></i>{{ isFinance ? 'حركة ' + current.seq : 'مراجعة ' + src.revision }}</small
            ><small
              ><span>{{
                totalPages === 1 ? 'صفحة واحدة' : totalPages === 2 ? 'صفحتان' : `${totalPages} صفحات`
              }}</span>
              <i></i> <bdi>{{ sizeText(dataPdf.bytes) }}</bdi></small
            ></span
          >
        </div>
        <button class="btn big save-pdf" :disabled="loading" @click="download(dataPdf.name)">
          <Download :size="19" /><b>تنزيل PDF</b><span dir="ltr">PDF/A-2u</span>
        </button>
        <button class="btn ghost big save-zip" :disabled="loading" @click="saveZip">
          <FileArchive :size="18" /><b>الحزمة الكاملة</b><span>ZIP</span>
        </button>
        <p class="tiny zip-contents">تضمّ PDF وWord والنص وبيانات المطابقة.</p>
        <section v-if="inGroup" class="within">
          <h3>داخل الحافظة</h3>
          <div class="inside" v-for="(f, i) in fileGroup" :key="f.key" :class="{ here: viewing.doc === i }">
            <button
              @click="
                to(f.first - 1);
                closeTray();
              "
              :aria-current="viewing.doc === i ? 'page' : undefined"
            >
              <bdi>{{ String(f.first).padStart(2, '0') }}</bdi
              >{{
                f.kind === 'contract'
                  ? f.doc.snap.view.title
                  : f.kind === 'card'
                    ? 'بطاقة الدفع'
                    : receiptName(src.choices.find((x) => x.key === f.key))
              }}</button
            ><span>{{ f.pages > 1 ? f.pages + ' ص' : '' }}</span
            ><button
              class="ic link-word"
              title="تنزيل ملف Word"
              :aria-label="'تنزيل Word للحركة ' + f.seq + ' ' + docName(f.kind)"
              @click="download(f.word.name)"
            >
              <FileText :size="16" />
            </button>
          </div>
        </section>
        <div class="current-files">
          <small class="tiny" v-if="inGroup">تنزيل المستند المعروض فقط</small>
          <div>
            <button class="btn ghost save-word" @click="download(current.name + '.docx')">
              <FileText :size="16" />Word</button
            ><button class="btn ghost save-text" @click="download(current.name + '.txt')">
              <AlignRight :size="16" />النص
            </button>
          </div>
        </div>
        <section class="proof-unit">
          <button class="tested" :class="{ pending: !proof }" @click="openDialog('details')">
            <ShieldCheck v-if="proof" :size="21" /><AlertCircle v-else :size="21" /><span
              ><b>{{ proof ? 'مطابقة لعيّنة مفحوصة' : 'يلزم فحص خارجي' }}</b
              ><small>{{
                proof ? 'فحص veraPDF محفوظ لهذه البصمة.' : 'استُهدف PDF/A-2u دون إثبات جديد.'
              }}</small></span
            ><ChevronLeft :size="16" />
          </button>
          <button class="link details-btn" @click="openDialog('details')">
            <Fingerprint :size="17" />عرض البصمات والتقرير<ArrowUpRight :size="14" />
          </button>
        </section>
        <section class="compare">
          <h3>مقارنة ملف</h3>
          <button
            class="drop-compare"
            @click="checkFile.click()"
            @dragover.prevent="dragCheck = true"
            @dragleave="dragCheck = false"
            @drop.prevent="compare([...$event.dataTransfer.files])"
            :class="{ over: dragCheck }"
          >
            <FileSearch :size="21" /><span
              ><b>اختر ملفًا أو أفلته هنا</b><small>PDF · DOCX · TXT · ZIP · JSON</small></span
            >
          </button>
          <input
            hidden
            type="file"
            ref="checkFile"
            class="check-file"
            accept=".pdf,.docx,.txt,.zip,.json"
            @change="onInput($event, compare)"
          />
          <div v-if="match" class="match" :class="{ bad: !match.ok }" role="status">
            <CircleCheck v-if="match.ok" :size="16" /><AlertCircle v-else :size="16" /><span
              >{{ match.ok ? 'مطابق بالبايت' : match.text }} <bdi v-if="match.ok">{{ match.name }}</bdi></span
            ><button @click="forgetMatch" class="ic" aria-label="مسح النتيجة"><X :size="14" /></button>
          </div>
          <p v-else class="tiny">نقارن بايتات المخرجات فقط، دون فتح الملف. المقصود بـ JSON تقرير المطابقة.</p>
        </section>
      </aside>
    </div>
    <dialog
      ref="panel"
      :class="{ 'shelf-open': display === 'vault' }"
      @cancel="vaultBusy && $event.preventDefault()"
      @close="onClose"
      aria-labelledby="panel-title"
      @click.self="shut"
    >
      <div class="dialog-inner">
        <header>
          <h2 id="panel-title">{{ modalHeading }}</h2>
          <button class="ic close-dialog" :disabled="vaultBusy" @click="shut" aria-label="إغلاق النافذة">
            <X :size="19" />
          </button>
        </header>
        <Vault
          v-if="display === 'vault'"
          :items="shelf"
          :source="src"
          :output="result"
          :engine="engine"
          @update="updateShelf"
          @work="vaultBusy = $event"
          @select="review"
          @copy="copyHash"
          @save="download"
        />
        <form v-else-if="display === 'source'" class="source-dialog" @submit.prevent="openLocal">
          <p>استخدم تنزيلًا أصليًا من تطبيق <bdi>ActaNext 0.4</bdi>. لا تُرسل بيانات حقيقية.</p>
          <div class="ways">
            <FileJson2 :size="21" /><span
              ><b>للتحصيل · JSON</b
              ><small
                >من داخل الملف اختر «المالية» ثم «البيانات». يلزم سجلّ بحركة ترحيل، لا كشف فترة ولا تقدير
                منفرد.</small
              ></span
            >
          </div>
          <div class="ways">
            <ScrollText :size="21" /><span
              ><b>للعقد · DOCX</b
              ><small
                >نزّل مسودة مَتْن من المحرّر ولا تُعد حفظها في برنامج آخر. ملفات Word المالية للمقارنة، وليست
                مصدرًا.</small
              ></span
            >
          </div>
          <input
            hidden
            type="file"
            accept=".docx,.json"
            ref="fileInput"
            class="input-source"
            @change="onInput($event, accept)"
          />
          <button
            class="uploadpad"
            type="button"
            :class="{ over: dragged }"
            @click="fileInput.click()"
            @dragover.prevent="dragged = true"
            @dragleave="dragged = false"
            @drop.prevent="accept([...$event.dataTransfer.files])"
          >
            <Upload :size="25" /><bdi v-if="pending">{{ safeName(pending.name) }}</bdi
            ><b v-else>انقر لاختيار الملف أو أفلته هنا</b
            ><small>حتى 24 ميغابايت للسجل أو 2 ميغابايت للعقد</small>
          </button>
          <label class="pin-label"
            ><span>بصمة مرجعية <em>اختياري</em></span
            ><input
              type="text"
              v-model="pin"
              spellcheck="false"
              autocomplete="off"
              dir="ltr"
              placeholder="SHA-256"
              maxlength="100"
              @input="invalid = ''"
            /><small>آخر حركة للسجل أو بصمة Word للعقد، من مرجع مستقل محفوظ لديك.</small></label
          >
          <div class="problem" v-if="invalid" role="alert">{{ invalid }}</div>
          <div class="dialog-actions">
            <button class="btn" type="submit" @click.prevent="openLocal" :disabled="!pending || inputBusy">
              {{ inputBusy ? 'جارٍ الفحص…' : 'فحص وفتح' }}<ArrowLeft :size="16" /></button
            ><button class="btn ghost" type="button" @click="shut">رجوع</button>
          </div>
        </form>
        <section v-else-if="display === 'details'" class="detail">
          <div class="tested" :class="{ pending: !proof }">
            <ShieldCheck v-if="proof" :size="26" /><AlertCircle v-else :size="26" /><span
              ><b>{{ proof ? 'البصمة مطابقة لعيّنة اجتازت PDF/A-2u' : 'لا يوجد فحص محفوظ لهذه البصمة' }}</b
              ><small v-if="proof"
                ><bdi>veraPDF {{ result.version }} · {{ proof.folder }} · {{ proof.passedRules }} </bdi> قاعدة
                · دون إخفاقات</small
              ><small v-else>شغّل المدقّق الخارجي على هذا الملف قبل وصفه بالمطابق.</small></span
            >
          </div>
          <p>
            يعيد المركز بناء الملف ويقارن بصمته بالنتائج المحفوظة. لا يعمل veraPDF داخل المتصفح. لا تُثبت
            المطابقة هوية المُصدر أو اعتماد التعريفة أو التوقيع.
          </p>
          <div class="summary-line">
            <span
              >المستندات <b>{{ result.docs.length }}</b></span
            ><span
              >الفقرات <b>{{ result.trace.documents.reduce((a, d) => a + d.paragraphCount, 0) }}</b></span
            ><span
              >الصفحات <b>{{ totalPages }}</b></span
            >
          </div>
          <div class="digest" v-for="(k, i) of digests" :key="i">
            <b>{{ k.role }}</b
            ><code dir="ltr">{{ k.hash }}</code
            ><button class="ic" aria-label="نسخ البصمة" title="نسخ البصمة" @click="copyHash($event, k.hash)">
              <Copy :size="16" />
            </button>
          </div>
          <div class="dialog-actions">
            <button class="btn" @click="download('trace.json')">
              <FileJson2 :size="17" />تنزيل تقرير JSON</button
            ><button class="btn ghost" @click="shut">إغلاق</button>
          </div>
        </section>
        <section v-else-if="display === 'help'" class="help-body">
          <p>
            <b>كل الأمثلة تدريبية.</b> لا تعديل على العقد أو السجل ولا اتصال بالخادم. ما يظهر هنا ليس وثيقة
            رسمية أو إيصالًا حقيقيًا.
          </p>
          <h3>قراءة حافظة التحصيل</h3>
          <p>
            تنقّل بالسهمين بين النقد، وتسوية التحويل، وعكسها، ثم البطاقة. تعرض كل صفحة الرصيد وقتها. يعرض
            «النص» فقرات Word الكاملة للمستند المختار.
          </p>
          <h3>إعادة إخراج مستند قديم</h3>
          <p>
            اختر واحدة من الحركات في قائمة البطاقة. يُعاد بناء المستند حتى الحركة المحددة فقط. لا تلغي حركة
            العكس الوصل السابق من الحافظة.
          </p>
          <h3>من المحرّر إلى الطباعة</h3>
          <p>
            من «فتح ملف» اختر سجل المالية بصيغة JSON أو مسودة عقد Word من إصدار 0.4. تظلّ الهوية والتفويض وصحة
            المصدر أمورًا مستقلة عن توافق الملف.
          </p>
          <h3>الخزانة المؤقتة</h3>
          <p>
            أضف حزمًا من مكتب واحد، وابحث في نصوصها، ثم احفظ نسخة AXV مشفّرة. تظل الحزم في هذه الصفحة حتى
            إفراغ الخزانة أو تحديث الصفحة؛ إغلاق عرض ملف بمفرده لا يُفرغ الخزانة.
          </p>
          <h3>التنزيل والتحقّق</h3>
          <p>
            احتفظ بالمصدر الأصلي منفصلًا عن الحزمة. نزّل الحزمة الكاملة للملفات والبصمات. لتجنّب تغيّر الأرقام
            المختلطة عند نسخ النص من قارئ PDF، استخدم تنزيل «النص». يمكنك مطابقة بايتات ملف محفوظ من واجهة
            التصدير. الفحص الخارجي لمعيار PDF/A-2u منفصل.
          </p>
          <p class="tip">
            إذا منع العارض التنزيل أو فتح مصدر جديد، نزّل صفحة <bdi>ActaNext-Press-AR.html</bdi> وافتحها في
            نافذة متصفح حديث. لا يلزم اتصال بالإنترنت.
          </p>
          <button class="btn ghost" @click="shut">حسنًا</button>
        </section>
        <div class="inside-toast" v-if="toast" role="status">{{ toast }}</div>
      </div>
    </dialog>
    <div class="toast" v-if="toast && !display" role="status">{{ toast }}</div>
  </div>
</template>
