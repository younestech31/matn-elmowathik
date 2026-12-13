<script setup>
import { ref, shallowRef, computed, nextTick, watch, onMounted } from 'vue';
import { acceptSelection, state } from './inbox.js';
import {
  FileCheck2,
  FolderOpen,
  CloudOff,
  Fingerprint,
  ArrowLeft,
  Printer,
  Download,
  RotateCcw,
  X,
  FileText,
  Braces,
  Check,
  TriangleAlert,
  ScanLine,
  ChevronDown,
  ShieldCheck,
  Files,
  ReceiptText,
  FileSearch,
  LoaderCircle,
} from 'lucide-vue-next';
import { displayMinor } from '../../domain/amount.mjs';
import { validate, inspect, demoFiles, cleanName, wordFile } from './read.mjs';
import brand from '../brand.svg';
const list = shallowRef([]),
  pin = ref(''),
  sample = ref(false),
  result = shallowRef(null),
  bad = ref(''),
  culprit = ref(''),
  busy = ref(false),
  drop = ref(false),
  input = ref(),
  focus = ref();
const data = computed(() => result.value?.report),
  size = (n) => (n >= 1e6 ? (n / 1e6).toFixed(2) + ' MB' : Math.max(1, Math.ceil(n / 1000)) + ' KB');
const method = { cash: 'نقد', cheque: 'صك', transfer: 'تحويل', all: 'كل الوسائل' };
const move = {
  quote: 'تقدير',
  post: 'ترحيل',
  pay: 'تسجيل دفعة',
  settle: 'تسوية',
  reverse: 'عكس',
  reject: 'رفض',
};
const amount = (x) =>
  x == null
    ? '—'
    : (x.startsWith('-') ? '− ' : '') + displayMinor(x.replace(/^-/, '')).replace(/\u202f/g, ' ');
const desc = (type) =>
  type.startsWith('card:')
    ? 'بطاقة الدفع'
    : result.value.events[Number(type.split(':')[1]) - 1].kind === 'reverse'
      ? 'إشعار عكس'
      : 'وصل تحصيل';
function invalidate() {
  result.value = null;
  bad.value = '';
  culprit.value = '';
}
function clear() {
  if (busy.value) return;
  invalidate();
  sample.value = false;
  list.value = [];
  pin.value = '';
  drop.value = false;
  if (input.value) input.value.value = '';
}
function fail(e) {
  bad.value = e.local ? e.message : 'تعذّرت المطابقة. اختر ملفات التدريب الأصلية من هذا الإصدار.';
  culprit.value = e.local ? cleanName(e.filename) : '';
}
function add(files) {
  drop.value = false;
  if (busy.value || files.length === 0) return;
  const incoming = [...files];
  if (sample.value) clear();
  else invalidate();
  const next = [...list.value, ...incoming];
  try {
    validate(next);
    list.value = next;
  } catch (e) {
    fail(e);
  }
  if (input.value) input.value.value = '';
}
function remove(i) {
  if (busy.value) return;
  invalidate();
  list.value = list.value.filter((_, index) => index !== i);
  if (!list.value.length) clear();
}
async function run() {
  if (busy.value || !list.value.length) return;
  invalidate();
  busy.value = true;
  try {
    await new Promise((ok) => setTimeout(ok, 20));
    result.value = await inspect(list.value, pin.value.trim().toLowerCase(), sample.value);
  } catch (e) {
    fail(e);
  } finally {
    busy.value = false;
  }
  await nextTick();
  focus.value?.focus({ preventScroll: true });
  if (focus.value) {
    const r = focus.value.getBoundingClientRect();
    if (r.top < 0 || r.top + r.height > innerHeight) focus.value.scrollIntoView({ block: 'start' });
  }
}
async function demo() {
  if (busy.value) return;
  clear();
  list.value = demoFiles();
  sample.value = true;
  await run();
}
function exportReport() {
  if (!data.value) return;
  const url = URL.createObjectURL(
    new Blob([JSON.stringify(data.value, null, 2) + '\n'], { type: 'application/json' }),
  );
  const a = document.createElement('a');
  a.href = url;
  a.download = data.value.reference + '-comparison.json';
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 4000);
}
const print = () => window.print();
let handoff = null;
function inform() {
  state(0, busy.value, !handoff || data.value === handoff);
}
watch([result, busy], inform);
onMounted(() =>
  acceptSelection(async (item) => {
    if (!item) {
      inform();
      return;
    }
    if (busy.value || item.type !== 'finance' || !(item.book instanceof File)) throw Error('expected book');
    const files = [item.book];
    if (item.doc) files.push(item.doc);
    if (item.statement) files.push(item.statement);
    const test = await inspect(files, '', false);
    const a = test.report;
    if (
      !a.consistency ||
      a.reference !== item.ref ||
      a.bundle !== item.seal ||
      a.last !== item.tip ||
      a.registers.length !== (item.statement ? 1 : 0) ||
      (item.statement && (a.registers[0].sha256 !== item.statementTip || !a.registers[0].matched)) ||
      a.count !== item.count ||
      a.posted !== !!item.key ||
      a.pinMatched ||
      a.signatureVerified ||
      a.outputs.length !== (item.doc ? 1 : 0) ||
      (item.doc && a.outputs[0].type !== item.key)
    )
      throw Error('different historical selection');
    clear();
    list.value = files;
    result.value = test;
    handoff = a;
    await nextTick();
    window.scrollTo(0, 0);
    inform();
  }),
);
</script>
<template>
  <header class="head">
    <div class="wrap">
      <div class="logo"><img :src="brand" width="33" height="33" alt="" />ActaNext</div>
      <span class="division">أدوات المراجعة</span><span class="stamp"><CloudOff :size="16" /> دون اتصال</span>
    </div>
  </header>
  <main class="wrap">
    <div class="intro">
      <div>
        <h1>مطابقة السجل المالي</h1>
        <p>افحص حسابات ملف واحد وقارنها بتنزيلاته الأصلية من مَتْن.</p>
      </div>
      <span class="badge">بيانات تدريب فقط</span>
    </div>
    <div class="desk" :class="{ completed: !!data }">
      <section class="entry panel" aria-labelledby="entryTitle">
        <div class="bar">
          <h2 id="entryTitle">ملفات الفحص</h2>
          <button
            v-if="list.length || bad || pin"
            type="button"
            class="quiet clear"
            :disabled="busy"
            @click="clear"
          >
            <RotateCcw :size="15" />مسح الكل
          </button>
          <button v-else type="button" class="quiet demo" @click="demo">
            جرّب العيّنة <ArrowLeft :size="16" />
          </button>
        </div>
        <input
          type="file"
          id="files"
          ref="input"
          accept=".json,.docx"
          multiple
          hidden
          :disabled="busy"
          @change="add($event.target.files)"
        />
        <button
          type="button"
          id="choose"
          :disabled="busy"
          class="dropzone"
          :class="{ over: drop, slim: list.length }"
          @dragover.prevent="drop = true"
          @dragleave="drop = false"
          @drop.prevent="add($event.dataTransfer.files)"
          @click="input.click()"
        >
          <FolderOpen v-if="list.length" :size="21" /><span v-else class="icon"><Files :size="29" /></span>
          <strong>{{
            list.length
              ? sample
                ? 'اختر ملفاتك بدل العيّنة'
                : 'إضافة ملفات أخرى'
              : 'اختر الملفات أو اسحبها هنا'
          }}</strong
          ><small v-if="!list.length">سجلّ JSON واحد، مع كشف أو مستندات Word عند الحاجة</small>
        </button>
        <div v-if="list.length" class="chosen">
          <div v-for="(f, i) in list" :key="i" class="file">
            <component :is="wordFile(f) ? FileText : Braces" :size="17" /><bdi
              dir="auto"
              :title="cleanName(f.name)"
              >{{ cleanName(f.name) }}</bdi
            ><small dir="ltr">{{ size(f.size) }}</small
            ><button
              type="button"
              :aria-label="'إزالة ' + cleanName(f.name)"
              :disabled="busy"
              class="delete"
              @click="remove(i)"
            >
              <X :size="16" />
            </button>
          </div>
        </div>
        <div class="pin">
          <label for="pin"><Fingerprint :size="18" />بصمة آخر حركة <small>اختيارية</small></label
          ><input
            id="pin"
            dir="ltr"
            autocomplete="off"
            autocapitalize="off"
            spellcheck="false"
            :disabled="busy"
            v-model="pin"
            @input="invalidate"
            placeholder="SHA-256"
          /><small>أدخلها من مرجع حفظته بشكل منفصل لمطابقة نهاية السجل.</small>
        </div>
        <button type="button" class="primary" :disabled="busy || !list.length" @click="run">
          <LoaderCircle v-if="busy" class="spin" :size="19" /><ScanLine v-else :size="20" />{{
            busy ? 'جارٍ الفحص…' : data ? 'إعادة الفحص' : 'ابدأ الفحص'
          }}
        </button>
        <small class="privacy"
          ><ShieldCheck :size="15" />تُقرأ الملفات في ذاكرة الصفحة فقط. لا تُرفع إلى خادم.</small
        >
      </section>
      <div class="feedback" aria-live="polite">
        <template v-if="data">
          <section class="panel proof" ref="focus" tabindex="-1" aria-labelledby="successTitle">
            <div class="bar">
              <span class="pass"><Check :size="21" /></span>
              <div class="fill">
                <h2 id="successTitle">تطابقت البيانات</h2>
                <span dir="ltr" class="ref">{{ data.reference }}</span>
              </div>
              <span class="demo-label" v-if="data.example">عيّنة مرفقة</span>
            </div>
            <div v-if="data.posted" class="balance">
              <div
                v-for="[k, l] in [
                  ['total', 'المستحق'],
                  ['paid', 'المسدّد'],
                  ['outstanding', 'المتبقّي'],
                ]"
                :key="k"
              >
                <small>{{ l }} · دج</small
                ><bdi dir="ltr" :data-field="k">{{ amount(data.totalsMinor[k]) }}</bdi>
              </div>
            </div>
            <p v-else class="unposted">تقديرات فقط. لا يوجد مبلغ مُرحّل للتحصيل.</p>
            <div class="tick">
              <Check :size="17" />
              <div>
                <strong>إعادة حساب السجل</strong
                ><small>عدد الحركات: {{ data.count }}. طابقت الأرصدة والبصمات بيانات التصدير.</small>
              </div>
            </div>
            <div v-for="r in data.registers" :key="r.sha256" class="tick register">
              <Check :size="17" />
              <div>
                <strong>دفتر التحصيل · {{ method[r.method] }}</strong
                ><small
                  >طابق الملف {{ r.matched }} من أصل {{ r.statementRows }} في الكشف. صافي الملف:
                  <bdi dir="ltr">{{ amount(r.matchedNet) }}</bdi> دج</small
                ><small dir="ltr" class="period">{{ r.from }} → {{ r.to }}</small
                ><code class="print-only">{{ r.sha256 }}</code>
              </div>
            </div>
            <div v-for="p in data.outputs" :key="p.sha256" class="tick output">
              <Check :size="17" />
              <div>
                <strong
                  >{{ desc(p.type) }} <span>· الحركة {{ p.type.split(':')[1] }}</span></strong
                ><small>تطابق كامل لملف Word بالبايت</small><code class="print-only">{{ p.sha256 }}</code>
              </div>
            </div>
            <div v-if="!data.outputs.length && !data.registers.length" class="alone">
              فُحص السجل وحده. لم تُطابق مستندات أو كشوف خارجية.
            </div>
            <div class="anchor" :class="{ pinned: data.pinMatched }">
              <h3>
                <Fingerprint :size="17" />{{
                  data.pinMatched ? 'طابقت آخر حركة البصمة المُدخلة' : 'لم تُدخل بصمة مرجعية لآخر حركة'
                }}
              </h3>
              <code class="last">{{ data.last }}</code>
            </div>
            <div class="actions">
              <button type="button" class="save" @click="exportReport">
                <Download :size="16" />تقرير JSON</button
              ><button type="button" class="print" @click="print"><Printer :size="16" />طباعة</button>
            </div>
          </section>
          <details class="panel events">
            <summary>الحركات بالترتيب <ChevronDown :size="19" /></summary>
            <div class="event" v-for="e in result.events" :key="e.seq">
              <b dir="ltr">{{ e.seq }}</b
              ><span
                >{{ move[e.kind] }} {{ method[e.method] || ''
                }}<small dir="ltr">{{ e.reference }}</small></span
              ><span class="impact" :class="{ negative: e.kind === 'reverse' }"
                >{{ e.partial ? 'غير مكتمل' : e.delta && e.delta !== '0' ? '' : 'لا تحصيل'
                }}<bdi v-if="e.delta && e.delta !== '0'" dir="ltr">{{ amount(e.delta) }} DZD</bdi></span
              >
            </div>
          </details>
        </template>
        <template v-else>
          <section v-if="bad" class="panel error" ref="focus" tabindex="-1" role="alert">
            <div class="bar">
              <TriangleAlert :size="22" />
              <h2>تعذّرت المطابقة</h2>
            </div>
            <bdi v-if="culprit">{{ culprit }}</bdi>
            <p>{{ bad }}</p>
          </section>
          <section class="panel steps">
            <div class="art">
              <h2>ماذا تحتاج؟</h2>
              <svg aria-hidden="true" viewBox="0 0 168 98" fill="none">
                <g stroke="#e1bb7d" stroke-width="1.65">
                  <rect x="26" y="22" width="53" height="66" rx="4" transform="rotate(-10 26 22)" />
                  <rect x="49" y="12" width="58" height="74" rx="4" fill="#055c53" />
                  <path d="M60 27h27m-27 9h37M60 45h20m-20 9h19m-19 9h22m-22 9h21" />
                </g>
                <circle cx="111" cy="49" r="26" stroke="#ecf8f5" fill="#075e54" stroke-width="2.6" />
                <path d="m130 69 17 17" stroke="#ecf8f5" stroke-width="6" stroke-linecap="round" />
                <path
                  d="m100 48 8 8 15-16"
                  stroke="#edc983"
                  stroke-linecap="round"
                  stroke-linejoin="round"
                  stroke-width="3"
                />
              </svg>
            </div>
            <div class="how">
              <div>
                <Braces />
                <div>
                  <h3>سجلّ الحركات <em>مطلوب</em></h3>
                  <p>افتح تبويب «المالية» في ملف العقد، ثم نزّل «البيانات» بصيغة JSON.</p>
                </div>
              </div>
              <div>
                <ReceiptText />
                <div>
                  <h3>كشف التحصيل</h3>
                  <p>من «دفتر التحصيل» نزّل كشف JSON لفترة تضم وصلًا من الملف.</p>
                </div>
              </div>
              <div>
                <FileCheck2 />
                <div>
                  <h3>الوصل أو البطاقة أو إشعار العكس</h3>
                  <p>أضف ملفات DOCX الأصلية دون فتحها وإعادة حفظها. لا تُرسل PDF أو CSV.</p>
                </div>
              </div>
            </div>
          </section>
        </template>
      </div>
    </div>
    <footer>
      <FileSearch :size="18" />
      <p>
        <b>حدود الفحص:</b> هذه مطابقة حسابية ضمن الملف المختار. لا تثبت هوية المنفّذ أو اكتمال دفاتر المكتب،
        وليست توقيعًا رقميًا أو إثباتًا للدفع.<span class="limits">
          الحدّ: 12 ملفًا، 24 ميغابايت لملف JSON و6 لملف Word، و42 ميغابايت إجمالًا.</span
        >
      </p>
      <bdi dir="ltr">AXF / 0.4</bdi>
    </footer>
  </main>
</template>
