<script setup>
import { ref, shallowRef, computed, nextTick, reactive } from 'vue';
import { match, example, pack, ext, limit, failure, announce, names, resultFor } from './match';
import { trackNames, amountNames } from '../../domain/flow-paper.mjs';
import { sumKeys, hex64 } from '../../domain/flow.mjs';
import {
  CloudOff,
  FlaskConical,
  FileCheck2,
  FileSpreadsheet,
  Upload,
  ArrowLeft,
  ArrowRight,
  ChevronLeft,
  History,
  ShieldCheck,
  Fingerprint,
  FolderInput,
  CircleCheck,
  Check,
  TriangleAlert,
  X,
  RotateCcw,
  Download,
  Search,
  BookOpen,
  CircleHelp,
  Layers3,
  FolderOpen,
  CalendarDays,
  Landmark,
} from '../flow-icons';
import brand from '../brand.svg';
import Balance from './Balance.vue';
const demos = [
  {
    id: 'done',
    icon: FileCheck2,
    title: 'معاملة مكتملة',
    tag: 'مثال ١',
    note: 'طابق 21 قيدًا وورقة العمل مع نسخ Word والنص وExcel.',
  },
  {
    id: 'stale',
    icon: History,
    title: 'بعد عكس السداد',
    tag: 'مثال ٢',
    note: 'لماذا يتّسق السجلان بينما تتوقف صلاحية النسخ السابقة؟',
  },
  {
    id: 'two',
    icon: FileSpreadsheet,
    title: 'كشف يجمع عقدين',
    tag: 'مثال ٣',
    note: 'راجع مجموع البطاقتين بما فيهما عقد مؤرشف، دون تكرار.',
  },
];
const picked = shallowRef([]),
  display = shallowRef(null),
  pending = ref(''),
  error = ref(''),
  mode = ref(''),
  page = ref('read'),
  filesInput = ref(),
  guide = ref(false),
  hover = ref(false),
  slot = ref(0),
  q = ref('');
const manual = reactive({ last: '', cash: '', snapshot: '', period: '' });
const view = computed(() => display.value?.items[slot.value]),
  many = computed(() => display.value?.items.length > 1);
const sample = computed(() => demos.find((x) => x.id === mode.value));
const fields = computed(() => [
  ...(!many.value ? ['last', 'cash', 'snapshot'] : []),
  ...(display.value?.summary ? ['period'] : []),
]);
const tabs = computed(() => [
  ['read', 'خلاصة المطابقة', BookOpen],
  ['log', 'سجل القيود', History],
  ...(display.value?.summary ? [['period', 'كشف الفترة', CalendarDays]] : []),
  ['files', 'النسخ والملفات', Layers3],
  ['pins', 'البصمات', Fingerprint],
]);
const titles = {
  last: 'آخر قيد للمتابعة',
  cash: 'آخر حركة مالية',
  snapshot: 'ملف المتابعة الأصلي',
  period: 'كشف الفترة',
};
const state = {
  registration: 'قيد التسجيل',
  publication: 'الشهر والنشر',
  worksheet: 'ورقة قيد الإعداد',
  done: 'اكتملت المراجعة',
  blocked: 'غير جاهز',
  ready: 'جاهز لدورة جديدة',
  stale: 'تغيّر الأساس',
};
const actions = {
  open: 'فتح الدورة',
  file: 'إيداع',
  record: 'ردّ وارد',
  verify: 'تأكيد المراجعة',
  draft: 'إحالة ورقة العمل',
  correct: 'طلب تصحيح',
  withdraw: 'إيقاف الدورة',
  returned: 'إرجاع',
};
const by = { writer: 'الكاتب الأول', writer2: 'الكاتب الثاني', reviewer: 'المراجع' };
const place = { oran: 'وهران', tlemcen: 'تلمسان' };
const hint = { last: 'AXL/1', cash: 'AXF/1', snapshot: 'SHA-256', period: 'AXL-PERIOD/1' };
function human(x) {
  let s = String(x).padStart(3, '0');
  return s.slice(0, -2).replace(/\B(?=(\d{3})+(?!\d))/g, ' ') + ',' + s.slice(-2);
}
const tabName = (k) => trackNames[k][0];
const roll = computed(() => display.value?.summary);
const doc = computed(() => view.value?.file);
const proof = computed(() => view.value?.proof);
const ledger = computed(() => doc.value?.source.ledger);
const drift = computed(() => display.value?.items.some((x) => x.proof.drift));
const rows = computed(() =>
  doc.value.log.filter((e) =>
    [
      e.data.reason,
      e.data.index,
      e.data.desk,
      e.data.ref,
      e.seq,
      by[e.by],
      actions[e.action],
      tabName(e.track),
    ]
      .join(' ')
      .toLowerCase()
      .includes(q.value.trim().toLowerCase()),
  ),
);
const total = computed(() => picked.value.reduce((a, f) => a + f.size, 0));
const weight = (n) => (n < 1000000 ? Math.ceil(n / 1000) + ' ك.ب' : (n / 1000000).toFixed(2) + ' م.ب');
const wanted = (k) => (k === 'period' ? roll.value.sha : proof.value.pins[k]);
const checks = computed(() => {
  const chosen = fields.value.filter((k) => manual[k].trim());
  if (!chosen.length) return { state: 'absent', keys: [] };
  const keys = chosen.filter(
    (k) => hex64(manual[k].trim().toLowerCase()) && manual[k].trim().toLowerCase() === wanted(k),
  );
  if (keys.length !== chosen.length) return { state: 'different', keys };
  return { state: keys.length === fields.value.length ? 'all' : 'partial', keys };
});
const conflict = computed(() => checks.value.state === 'different');
const compareText = {
  absent: 'لم تُقارن ببصمات خارجية.',
  different: 'توجد بصمة غير مكتملة أو مختلفة. أوقفنا تنزيل التقرير.',
  partial: 'تطابقت البصمات المدخلة فقط. بقيت حقول دون مقارنة.',
  all: 'تطابقت كل البصمات المدخلة. لا يثبت ذلك هوية مصدرها.',
};
const mismatch = (n) => Boolean(manual[n].trim()) && !checks.value.keys.includes(n);
let revision = 0;
function clear() {
  revision++;
  display.value = null;
  error.value = mode.value = pending.value = q.value = '';
  slot.value = 0;
  page.value = 'read';
  for (const k of Object.keys(manual)) manual[k] = '';
}
function again() {
  clear();
  guide.value = false;
  picked.value = [];
  up();
}
async function up(id = '.heading') {
  await nextTick();
  const el = document.querySelector(id);
  el?.focus({ preventScroll: true });
  if (id === '.heading') window.scrollTo(0, 0);
  else el?.scrollIntoView({ block: 'nearest' });
}
function collect(items) {
  hover.value = false;
  if (!items.length) return;
  clear();
  const files = [...picked.value, ...items];
  try {
    limit(files);
    picked.value = files;
  } catch (e) {
    error.value = failure(e);
  }
  up('.batch');
}
function choose(e) {
  collect(Array.from(e.target.files));
  e.target.value = '';
}
function remove(i) {
  clear();
  picked.value = picked.value.filter((_, j) => j !== i);
}
function drop(e) {
  if (!display.value && !pending.value) collect([...e.dataTransfer.files]);
  hover.value = false;
}
async function run(key = '') {
  clear();
  guide.value = false;
  mode.value = key;
  const n = ++revision;
  pending.value = 'قراءة الملفات محليًا…';
  const log = (t) => {
    if (n === revision) pending.value = t;
  };
  if (key) picked.value = [];
  try {
    await new Promise((r) => setTimeout(r, 16));
    if (n !== revision) return;
    const value = await match(key ? example(key) : picked.value, log);
    if (n !== revision) return;
    display.value = value;
    up();
  } catch (e) {
    if (n !== revision) return;
    mode.value = '';
    error.value = failure(e);
    up('.batch');
  } finally {
    if (n === revision) pending.value = '';
  }
}
function save(name, data) {
  const b = URL.createObjectURL(data);
  const a = document.createElement('a');
  a.href = b;
  a.download = 'ActaNext-Flow-' + name;
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(b), 30000);
}
function exportReport() {
  if (display.value && !conflict.value)
    save(
      'match.json',
      new Blob([JSON.stringify(resultFor(display.value, mode.value, checks.value), null, 2) + '\n'], {
        type: 'application/json',
      }),
    );
}
async function getExample() {
  const id = mode.value;
  if (!id) return;
  const blob = await pack(id);
  if (id === mode.value) save(id + '-input.zip', blob);
}
const date = (x) => new Intl.DateTimeFormat('fr-CA', { timeZone: 'Africa/Algiers' }).format(new Date(x));
</script>
<template>
  <div class="app" @dragover.prevent @drop.prevent="drop">
    <header>
      <div class="shell mainbar">
        <button class="logo" @click="again" aria-label="العودة إلى البداية">
          <img :src="brand" alt="" /><strong dir="ltr">Acta<span>Next</span></strong>
        </button>
        <b class="sublogo">مطابقة الملف</b>
        <div class="grow"></div>
        <span class="local"><CloudOff />بلا اتصال</span>
        <button class="button light help" :aria-expanded="guide" @click="guide = !guide">
          <CircleHelp /><span>طريقة الاستخدام</span>
        </button>
      </div>
    </header>
    <main class="shell">
      <section v-if="guide" class="guide" aria-label="طريقة الاستخدام">
        <div class="split">
          <h2>ما الذي تحتاجه للمطابقة؟</h2>
          <button class="icon" @click="guide = false" aria-label="إغلاق الدليل"><X /></button>
        </div>
        <div class="thirds">
          <section>
            <b>١ · أصلان لكل عقد</b>
            <p>
              من «التسجيل والنشر» افتح العقد، ثم «نسخ للمراجعة». نزّل سجل المتابعة
              <bdi dir="ltr">log.json</bdi> ودفتر التحصيل <bdi dir="ltr">axf.json</bdi> من الحالة نفسها. أضف
              ورقة العمل المُراجَعة إن كانت متاحة.
            </p>
          </section>
          <section>
            <b>٢ · نسخ اختيارية</b>
            <p>
              لعقد واحد أضف نسخ الطباعة الأصلية: <bdi dir="ltr">PDF, Word, TXT, ZIP</bdi>. نعيد توليد البايتات
              ونقارنها دون فتح ملفاتك الثنائية. لا تضف حزمة المثال نفسها؛ فكّها أولًا وحدّد الملفات داخلها.
            </p>
          </section>
          <section>
            <b>٣ · كشف واحد</b>
            <p>
              أضف كشف الفترة بصيغة <bdi>JSON</bdi> مع أزواج السجلّات في يوم استخراجه. يمكن إرفاق
              <bdi>CSV</bdi> أو <bdi>Excel</bdi>. لا تُعد حفظ الأصل. قارِن البصمات من قناة مستقلة إذا كانت
              لديك.
            </p>
          </section>
        </div>
        <small
          >حتى 12 عقدًا و32 ملفًا، بإجمالي 32 ميغابايت. المخزن مؤقت. تنزيل الملفات يتطلب متصفحًا يسمح به. افتح
          الصفحة منفردة إن منعت المعاينة اختيار الملفات أو التنضيد.</small
        >
      </section>
      <div v-if="pending" class="loader frame" role="status">
        <div class="ring"></div>
        <h1>{{ pending }}</h1>
        <button class="button" @click="again">إلغاء الفحص</button>
      </div>
      <template v-else-if="!display">
        <section class="welcome frame">
          <section>
            <span class="tag"><ShieldCheck />فحص محلي · للتدريب فقط</span>
            <h1 class="heading" tabindex="-1">مطابقة المتابعة والتحصيل</h1>
            <p>
              هل تعكس ورقة العمل آخر سداد؟ طابِق سجلّ المتابعة مع دفتر التحصيل، ثم افحص النسخ التي نزّلتها من
              المكتب.
            </p>
          </section>
          <Balance />
        </section>
        <section class="entrance">
          <section class="frame tray">
            <div class="split">
              <h2><FolderInput />ملفاتي التدريبية</h2>
              <button v-if="picked.length" @click="again" class="ghost clear"><RotateCcw />إفراغ</button>
            </div>
            <p>
              ابدأ بملفَّي المتابعة والتحصيل الأصليين بصيغة <bdi>JSON</bdi> لكل عقد. أضف ورقة العمل أو كشف
              الفترة والنسخ عند الحاجة.
            </p>
            <input ref="filesInput" type="file" hidden multiple :accept="announce" @change="choose" />
            <button
              class="drop"
              :class="{ hover, small: picked.length }"
              @click="filesInput.click()"
              @dragenter.prevent="hover = true"
              @dragleave="hover = false"
              @dragover.prevent="hover = true"
            >
              <Upload /><strong>{{ picked.length ? 'إضافة ملفات' : 'اختر ملفاتك أو اسحبها هنا' }}</strong>
              <small dir="ltr">JSON · PDF · DOCX · TXT · ZIP · CSV · XLSX</small>
            </button>
            <div class="batch" tabindex="-1">
              <div class="error" role="alert" v-if="error">
                <TriangleAlert />
                <div>
                  <b>لم تتم المطابقة</b>
                  <p>{{ error }}</p>
                </div>
              </div>
              <template v-if="picked.length">
                <div class="filelist">
                  <div v-for="(f, i) in picked" :key="i" class="pick">
                    <em>{{ names[ext(f)] }}</em
                    ><bdi dir="auto">{{ f.name }}</bdi
                    ><button @click="remove(i)" :aria-label="'حذف الملف ' + (i + 1)" class="icon remove">
                      <X />
                    </button>
                  </div>
                </div>
                <div class="split bar">
                  <span>{{ picked.length }} ملف · {{ weight(total) }}</span
                  ><button class="button solid run" @click="run()"><Search />ابدأ المطابقة</button>
                </div>
              </template>
              <p v-else class="privacy"><CloudOff />تبقى الملفات في هذه الصفحة؛ لا رفع ولا حفظ تلقائي.</p>
            </div>
          </section>
          <section class="frame lessons">
            <h2><FlaskConical />جرّب مثالًا جاهزًا</h2>
            <p>ثلاث حالات مصطنعة. اضغط حالة لقراءة نتيجتها الآن.</p>
            <button v-for="d in demos" :key="d.id" class="lesson" :data-demo="d.id" @click="run(d.id)">
              <span class="featured"><component :is="d.icon" /></span
              ><span
                ><strong>{{ d.title }}</strong
                ><small>{{ d.note }}</small></span
              ><ChevronLeft />
            </button>
          </section>
        </section>
      </template>
      <template v-else>
        <div class="split navrow">
          <button class="ghost again" @click="again"><ArrowRight />فحص جديد</button>
          <span v-if="sample" class="tag toy"><FlaskConical />{{ sample.tag }} · {{ sample.title }}</span
          ><span v-else class="tag">من اختيارك</span>
        </div>
        <section class="frame resultHead" :data-state="conflict ? 'conflict' : drift ? 'stale' : 'match'">
          <span class="badge"><TriangleAlert v-if="conflict || drift" /><CircleCheck v-else /></span>
          <div>
            <h1 tabindex="-1" class="heading">
              {{
                conflict
                  ? 'اختلفت البصمة المدخلة'
                  : drift
                    ? 'اتّسق السجلّان، لكن أساس المتابعة تغيّر'
                    : many
                      ? 'تطابق الكشف مع السجلات المقدّمة'
                      : 'تطابقت بيانات المتابعة والتحصيل'
              }}
            </h1>
            <p v-if="!conflict">
              مكتب {{ place[display.office] }} · عدد العقود {{ display.items.length }}، عدد الملفات
              {{ display.entries.length }}.
              {{ drift ? 'المراجعة القديمة لا تتيح نسخة سارية.' : 'النتيجة تخصّ هذه النسخ وحدها.' }}
            </p>
            <p v-else>راجع قيمة البصمة ومصدرها قبل الاعتماد على أي مطابقة داخلية.</p>
          </div>
          <button class="button result-btn" @click="exportReport" :disabled="conflict">
            <Download />تقرير <bdi>JSON</bdi>
          </button>
        </section>
        <nav aria-label="تفاصيل المطابقة">
          <button
            v-for="[id, label, ic] in tabs"
            :aria-pressed="page === id"
            :data-page="id"
            @click="page = id"
          >
            <component :is="ic" />{{ label }}
          </button>
        </nav>
        <div class="results">
          <section class="frame pane" :data-panel="page">
            <div class="dealList" v-if="many && ['log', 'read', 'pins'].includes(page)">
              <button
                v-for="(v, i) in display.items"
                :aria-pressed="i === slot"
                @click="
                  slot = i;
                  q = '';
                "
                :data-deal="i"
              >
                <bdi dir="ltr">{{ v.proof.ref }}</bdi>
              </button>
            </div>
            <template v-if="page === 'read'">
              <div class="split">
                <h2>
                  <Landmark /><bdi dir="ltr">{{ proof.ref }}</bdi>
                </h2>
                <span class="tag" :class="{ toy: proof.drift }">{{ state[proof.stage] }}</span>
              </div>
              <p class="reference">
                إصدار {{ doc.source.ordinal }} · {{ proof.archived ? 'مؤرشف' : 'غير مؤرشف' }} · يوم الاستخراج
                <bdi dir="ltr">{{ doc.today }}</bdi>
              </p>
              <div class="metrics">
                <div>
                  <span>قيود المتابعة</span><strong>{{ proof.seq }}</strong>
                </div>
                <div>
                  <span>الحركات المالية</span><strong>{{ proof.ledgerSeq }}</strong>
                </div>
                <div>
                  <span>دورات المتابعة</span><strong>{{ proof.cycles }}</strong>
                </div>
              </div>
              <div class="explain" v-if="proof.drift">
                <TriangleAlert />
                <p>
                  <b>احفظ التاريخ، لا تصدر نسخة.</b> تغيّر العقد أو جاهزيته أو دفتر التحصيل بعد فتح الدورة. لا
                  يعني ذلك تلف السجل. راجع التغيّر مع المراجع قبل إجراء جديد.
                </p>
              </div>
              <h3>البطاقة والتسديد · دج</h3>
              <div
                class="sumline"
                v-for="[k, t] of [
                  ['total', 'مجموع البطاقة'],
                  ['paid', 'المبلغ المسدّد'],
                  ['outstanding', 'المتبقّي'],
                  ['pending', 'منه معلّق'],
                ]"
                :data-fund="k"
              >
                <span>{{ t }}</span
                ><bdi dir="ltr">{{ human(k === 'total' ? ledger.quote.amounts.total : ledger[k]) }}</bdi>
              </div>
              <h3>المراجع السارية</h3>
              <div v-if="doc.current && !proof.drift" class="list">
                <div class="referenceRow" v-for="s in doc.current.slots">
                  <span>{{ tabName(s.track) }}</span
                  ><template v-if="s.verified"
                    ><bdi dir="ltr">{{ s.result.ref }}</bdi
                    ><small><Check />مراجَع</small></template
                  ><small v-else>لم يؤكّد</small>
                </div>
              </div>
              <p v-else class="reference">
                لا مراجع سارية في هذه اللقطة. يمكن قراءة الحركات في «سجل القيود».
              </p>
              <button v-if="roll" class="ghost next" @click="page = 'period'">
                قراءة كشف الفترة <ArrowLeft />
              </button>
            </template>
            <template v-else-if="page === 'log'">
              <div class="split">
                <h2>سجل المتابعة</h2>
                <small>{{ rows.length }} من {{ proof.seq }}</small>
              </div>
              <label class="filter"
                ><Search /><input
                  aria-label="بحث في القيود"
                  placeholder="ابحث بالمرجع أو القناة أو السبب"
                  v-model="q" /><button v-if="q" aria-label="مسح البحث" @click="q = ''"><X /></button
              ></label>
              <details v-for="r in rows" class="event" :key="r.id">
                <summary>
                  <i>{{ r.seq }}</i
                  ><span
                    ><b>{{ actions[r.action] }} · {{ tabName(r.track) }}</b
                    ><small
                      >{{ by[r.by] }} · <bdi dir="ltr">{{ date(r.at) }}</bdi></small
                    ></span
                  ><bdi dir="ltr">{{ r.data.ref }}</bdi
                  ><ChevronLeft />
                </summary>
                <div class="detail">
                  <p v-if="r.data.index">
                    الفهرس: <bdi dir="ltr">{{ r.data.index }}</bdi>
                  </p>
                  <p v-if="r.data.day">
                    يوم الإجراء: <bdi dir="ltr">{{ r.data.day }}</bdi>
                  </p>
                  <p v-if="r.data.desk">الجهة: {{ r.data.desk }}</p>
                  <p v-if="r.data.reason">السبب: {{ r.data.reason }}</p>
                  <p v-if="r.data.channels">القنوات: {{ r.data.channels.map(tabName).join('، ') }}</p>
                  <p v-if="r.data.due">
                    التذكير: <bdi dir="ltr">{{ r.data.due }}</bdi>
                  </p>
                  <small>بصمة القيد</small><code>{{ r.sha }}</code>
                </div>
              </details>
              <p v-if="!rows.length" class="reference">لا قيد يوافق البحث.</p>
            </template>
            <template v-else-if="page === 'period'">
              <div class="split">
                <h2><CalendarDays />{{ tabName(roll.kind) }}</h2>
                <span class="tag">عدد القيود {{ roll.rows }}</span>
              </div>
              <p class="reference">
                <bdi dir="ltr">{{ display.period.from }} — {{ display.period.to }}</bdi> · حسب
                {{ roll.kind === 'fiscal' ? 'يوم التسجيل المؤكّد' : 'يوم الردّ المؤكّد' }}
              </p>
              <p>
                طابقنا الكشف مع الملفات المقدّمة فقط. لا تثبت النتيجة أن المكتب كلّفك بكل ملف أو أنّ الكشف
                كامل.
              </p>
              <div v-if="display.period.totals">
                <h3>الأرقام بالدينار الجزائري</h3>
                <div v-for="k in sumKeys" class="sumline" :data-amount="k">
                  <span>{{ amountNames[k][0] }}</span
                  ><bdi dir="ltr">{{ human(display.period.totals[k]) }}</bdi>
                </div>
                <small>الثمن ليس من المصاريف. لا تجمع المجاميع الفرعية مع عناصرها.</small>
              </div>
              <h3>العقود الممثّلة</h3>
              <div class="list">
                <div class="periodRow" v-for="w in display.period.rows">
                  <span
                    ><bdi dir="ltr">{{ w.ref }}</bdi
                    ><small>{{ w.archived ? 'مؤرشف · ' : '' }}{{ tabName(w.channel) }}</small></span
                  ><span
                    ><bdi dir="ltr">{{ w.workRef || w.reference }}</bdi
                    ><small
                      ><bdi dir="ltr">{{ w.day }}</bdi></small
                    ></span
                  ><strong v-if="w.amounts"
                    ><bdi dir="ltr">{{ human(w.amounts.total) }}</bdi></strong
                  >
                </div>
              </div>
              <p v-if="!roll.rows">لا قيود ضمن هذه الفترة.</p>
            </template>
            <template v-else-if="page === 'files'">
              <div class="split">
                <h2>المدخلات المفحوصة</h2>
                <span class="tag">{{ display.entries.length }}</span>
              </div>
              <p>
                أعدنا بناء القيود والتقارير، وقارنّا كل نسخة مرفقة غير <bdi>JSON</bdi> بايتًا ببايت. لم نفتح
                ملفّاتك الثنائية.
              </p>
              <details v-for="v in display.entries" class="event input-proof" :data-copy="v.format">
                <summary>
                  <em>{{ names[v.format] }}</em
                  ><span
                    ><b>{{ v.label }}</b
                    ><small
                      ><bdi dir="auto">{{ v.name }}</bdi></small
                    ></span
                  ><ChevronLeft />
                </summary>
                <div class="detail">
                  <small>بصمة بايتات الملف · {{ v.bytes }} بايت</small><code>{{ v.sha256 }}</code>
                </div>
              </details>
            </template>
            <template v-else>
              <h2><Fingerprint />بصمات المقارنة</h2>
              <p>
                ألصق البصمة التي احتفظت بها خارج هذه الملفات. لا تنسخ القيمة المعروضة للمقارنة بنفسها. مصدر
                البصمة مسؤوليتك.
              </p>
              <div class="pin-note" role="status" :data-checked="checks.state">
                {{ compareText[checks.state] }}
              </div>
              <div v-if="many" class="pin">
                <small>بصمات العقد المحدّد · للمطالعة</small
                ><template v-for="k in ['last', 'cash', 'snapshot']"
                  ><b>{{ titles[k] }}</b
                  ><code>{{ wanted(k) }}</code></template
                >
                <p>لمقارنة بصمات عقد بعينه، افحص ملفّيه على حدة.</p>
              </div>
              <div v-for="k in fields" class="pin">
                <div class="split">
                  <label :for="'pin-' + k"
                    >{{ titles[k] }} · <bdi dir="ltr">{{ hint[k] }}</bdi></label
                  ><small v-if="manual[k].trim()" :class="{ red: mismatch(k) }">{{
                    mismatch(k) ? 'مختلفة' : 'متطابقة'
                  }}</small>
                </div>
                <code :data-digest="k">{{ wanted(k) }}</code
                ><input
                  v-model="manual[k]"
                  maxlength="130"
                  dir="ltr"
                  placeholder="SHA-256"
                  autocomplete="off"
                  autocapitalize="off"
                  spellcheck="false"
                  :id="'pin-' + k"
                  :aria-invalid="mismatch(k)"
                />
              </div>
              <small
                >بصمة مصدر المتابعة تخصّ البايتات الأصلية لملف <bdi>JSON</bdi>. بصمة كشف الفترة هي قيمة الحقل
                <bdi>sha</bdi> داخله.</small
              >
            </template>
          </section>
          <aside>
            <section class="frame limits">
              <h2><ShieldCheck />حدود النتيجة</h2>
              <p v-if="sample">أنت تفحص مثالًا مضمّنًا، لا بيانات مكتبك. الأرقام تخصّ هذا التمرين.</p>
              <p>الصحة هنا اتّساق داخلي للملفات المختارة، لا إثبات للهوية أو التوقيع أو التسجيل الفعلي.</p>
              <p>مطابقة البايتات ليست فحصًا لـ<bdi>PDF/A</bdi>. هذا الأخير يحتاج أداة مستقلة.</p>
              <button
                class="pin-note link"
                :data-checked="checks.state"
                @click="
                  page = 'pins';
                  up('.resultHead');
                "
              >
                <Fingerprint /><span>{{ compareText[checks.state] }}</span
                ><ChevronLeft />
              </button>
            </section>
            <section class="frame more" v-if="mode">
              <h3><FolderOpen />أعد التجربة بنفسك</h3>
              <p>نزّل المدخلات، فكّ الضغط واختر الملفات الموجودة بالداخل في فحص جديد.</p>
              <button class="button get" @click="getExample"><Download />مدخلات المثال</button>
            </section>
          </aside>
        </div>
      </template>
      <footer>
        <span>مَتْن × <bdi>ActaNext</bdi> · بيانات مصطنعة فقط</span
        ><span>لا توقيع ولا إثبات إيداع · <bdi dir="ltr">AXL / AXF</bdi></span>
      </footer>
    </main>
  </div>
</template>
