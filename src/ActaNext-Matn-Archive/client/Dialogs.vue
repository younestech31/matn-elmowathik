<script setup>
import { ref, reactive, computed, watch, onMounted, onBeforeUnmount, nextTick } from 'vue';
import {
  s,
  card,
  dir,
  view,
  folderOf,
  actorName,
  choicesNow,
  choicesInk,
  modal,
  dismiss,
  login,
  go,
  showFolder,
  discard,
  perform,
  localFolder,
  addDialog,
  askAction,
  output,
  original,
  backup,
  filter,
  refresh,
  pair,
} from './state.mjs';
import {
  officeName,
  roles,
  operations,
  choices,
  dictionary,
  types,
  languages,
  origins,
  prettyState,
  byteLabel,
  compactTime,
  slotName,
  short,
  describe,
  how,
  errors,
} from './labels.mjs';
import { clean, config, engine, limit } from '../core/base.mjs';
import { reasons } from '../core/ledger.mjs';
import Add from './Add.vue';
import Scan from './Scan.vue';
import Settings from './Settings.vue';
const el = ref(null),
  f = reactive({
    kind: s.kind,
    lang: s.lang,
    status: s.status,
    folder: s.folder,
    sorting: s.sorting,
    phrase: s.phrase,
  });
const mode = s.dialog,
  step = s.step,
  accountOffice = ref(s.actor?.office || 'oran');
const pairLog = ref(null),
  pairScan = ref(null);
function selectPair(e, log) {
  (log ? pairLog : pairScan).value = e.target.files?.[0] || null;
  s.proof = null;
  s.dialogError = '';
}
const notices = mode === 'help' ? document.getElementById('third-parties')?.content.textContent || '' : '';
const label = {
  pair: 'مطابقة سجل بأصله',
  accounts: 'الحساب والمكتب',
  limit: 'مصادر التدريب',
  filter: 'تصفية الوثائق',
  folder: 'ملف العقد',
  local: 'إدراج مرجع محلي',
  add: 'إضافة وثيقة',
  download: 'تنزيل من الأرشيف',
  entry: 'تفاصيل القيد',
  timeline: 'سجل الوثيقة',
  reset: 'إرجاع نص الصفحة',
  diff: 'مقارنة النص بالقراءة الأولى',
  action: operations[step],
  more: 'إجراءات الوثيقة',
  score: 'قراءة مؤشر الثقة',
  help: 'دليل الأرشيف',
  raw: 'القراءة الآلية للصفحة',
  image: 'معاينة المسح',
  discard: 'تغييرات لم تُحفظ',
  integrity: 'البصمة والسلامة',
  protect: 'إنشاء نسخة مشفّرة',
  recover: 'فحص نسخة واسترجاعها',
}[mode];
const folder = computed(() => folderOf(step));
const sheet = computed(() => s.cards.filter((c) => c.folder === step));
const input = ref(''),
  confirm = ref(''),
  checked = ref(false),
  cfg = reactive({ ...(view.value?.cfg || config()) }),
  file = ref(null);
const nextRef = ref(
  'ACT-2026-' +
    String(
      Math.max(
        0,
        ...s.folders.filter((t) => t.ref.startsWith('ACT-2026-')).map((t) => Number(t.ref.split('-').at(-1))),
      ) + 1,
    ).padStart(4, '0'),
);
const changes = computed(() => (view.value ? describe(view.value) : []));
const modifications = computed(() =>
  s.draft.reduce((n, t, i) => n + Number(clean(t) !== view.value.texts[i]), 0),
);
const positive = computed(
  () => s.proof?.summary?.added + s.proof?.summary?.updated + s.proof?.summary?.folders,
);
const outline = computed(() => [
  ['نوع المصدر', origins[card.value.source.type]],
  ['حجم الأصل', card.value.bytes + ' بايت'],
  ['آخر تغيير', compactTime(view.value.at)],
  ['لغة القراءة', languages[view.value.cfg.lang]],
  ['التقسيم', view.value.cfg.layout === 'auto' ? 'تلقائي' : 'كتلة واحدة'],
  ['محاولات القراءة', view.value.tries + ' / 4'],
]);
function submit() {
  const data =
    step === 'retry'
      ? { reason: clean(input.value), settings: { ...cfg } }
      : reasons.includes(step)
        ? { reason: clean(input.value) }
        : { checked: checked.value };
  perform(step, data);
}
function compare(e) {
  s.dialogError = '';
  s.proof = null;
  const f = e.target.files?.[0];
  if (f) original(f);
  e.target.value = '';
}
function restorePage() {
  s.draft[s.page] = view.value.texts[s.page];
  dismiss();
}
async function protect() {
  let here = mode;
  await backup(here === 'protect' ? 'save' : 'open', input.value, confirm.value, file.value);
  input.value = '';
  confirm.value = '';
}
function openFile(e) {
  file.value = e.target.files?.[0] || null;
  s.proof = null;
  s.dialogError = '';
}
function resetScope() {
  Object.assign(f, { kind: '', lang: '', status: '', folder: '', sorting: 'time', phrase: false });
  filter({ ...f });
}
watch(
  () => s.dialogError,
  (x) => {
    if (x) nextTick(() => el.value?.querySelector('.alert-box')?.scrollIntoView({ block: 'nearest' }));
  },
);
onMounted(() => {
  el.value.showModal();
  document.documentElement.classList.add('locked');
});
onBeforeUnmount(() => {
  document.documentElement.classList.remove('locked');
  el.value?.close();
  input.value = '';
  confirm.value = '';
  file.value = null;
});
</script>
<template>
  <dialog
    :class="['dialog', 'd-' + mode]"
    ref="el"
    aria-labelledby="d-title"
    @cancel.prevent="dismiss()"
    @click.self="!['action', 'add', 'protect', 'recover', 'local'].includes(mode) && dismiss()"
  >
    <div class="dialog-inner">
      <div class="dialog-top">
        <h2 id="d-title">{{ label }}</h2>
        <button class="ico" data-id="close" aria-label="إغلاق" :disabled="s.saving" @click="dismiss">
          <I n="x" :z="21" />
        </button>
      </div>
      <div v-if="s.dialogError" role="alert" class="alert-box"><I n="alert" :z="17" />{{ s.dialogError }}</div>
      <div class="dialog-body" :inert="s.saving" :aria-busy="s.saving">
        <template v-if="mode === 'accounts'">
          <div class="stack">
            <div class="reading-switch">
              <button
                v-for="office of ['oran', 'tlemcen']"
                :key="office"
                :data-office="office"
                :class="{ active: accountOffice === office }"
                @click="accountOffice = office"
              >
                {{ officeName(office) }}
              </button>
            </div>
            <button
              class="option choose-account"
              v-for="u of s.users
                .filter((t) => t.office === accountOffice)
                .sort((a, b) =>
                  a.duty === 'reviewer' ? 1 : b.duty === 'reviewer' ? -1 : a.login.localeCompare(b.login),
                )"
              :data-login="u.login"
              :key="u.login"
              @click="u.login === s.actor?.login ? dismiss() : login(u.login)"
              :disabled="!!s.job"
            >
              <span class="avatar">{{ u.name[0] }}</span
              ><span
                ><b>{{ u.name }}</b
                ><small
                  >{{ roles[u.duty] }} · <bdi>{{ u.login }}</bdi></small
                ></span
              ><I :n="u.login === s.actor?.login ? 'circle' : 'left'" />
            </button>
            <div class="note">
              <I n="info" /><span>{{
                s.job
                  ? 'انتظر اكتمال القراءة قبل تبديل الحساب.'
                  : s.device
                    ? 'الأدوار محاكاة للتدريب على هذا الجهاز، وليست مصادقة. لكل مكتب سجل محلي مستقل.'
                    : 'حسابات مختبر مصطنعة دون كلمات مرور. التبديل ينهي الجلسة السابقة في التبويب.'
              }}</span>
            </div>
          </div>
        </template>
        <template v-else-if="mode === 'filter'">
          <div class="stack">
            <label
              >ملف العقد<select data-id="by-folder" v-model="f.folder">
                <option value="">جميع الملفات</option>
                <option v-for="d of s.folders" :key="d.id" :value="d.id">{{ d.ref }} · {{ d.address }}</option>
              </select></label
            >
            <div class="two">
              <label
                >حالة النص<select data-id="by-state" v-model="f.status">
                  <option value="">الكل</option>
                  <option value="mine">بانتظاري</option>
                  <option v-for="(l, k) of dictionary" :value="k">{{ l[0] }}</option>
                </select></label
              ><label
                >لغة القراءة<select v-model="f.lang" data-id="by-language">
                  <option value="">كل اللغات</option>
                  <option v-for="(l, k) of languages" :value="k">{{ l }}</option>
                </select></label
              >
            </div>
            <div class="two">
              <label
                >التصنيف<select data-id="by-kind" v-model="f.kind">
                  <option value="">كل التصنيفات</option>
                  <option v-for="(v, k) of types" :value="k">{{ v }}</option>
                </select></label
              >
              <label
                >الترتيب<select data-id="by-sort" v-model="f.sorting">
                  <option value="time">الصلة ثم الأحدث</option>
                  <option value="ref">مرجع الملف</option>
                  <option value="quality">الثقة الأقل أولًا</option>
                  <option value="title">العنوان</option>
                </select></label
              >
            </div>
            <label class="check"
              ><input type="checkbox" v-model="f.phrase" data-id="phrase" />البحث عن عبارة متتابعة</label
            >
            <p class="micro-note">
              تُطابق الكلمات ولو توزّعت على صفحات مختلفة. العبارة المتتابعة تُطابق في صفحة واحدة أو في عنوان أو
              مرجع. يتجاهل البحث التشكيل والنبرات.
            </p>
            <div class="actions">
              <button class="link" @click="resetScope">رفع التصفية</button
              ><button class="btn primary" data-id="apply" @click="filter({ ...f })">عرض النتائج</button>
            </div>
          </div>
        </template>
        <template v-else-if="mode === 'add'"><Add /></template>
        <template v-else-if="mode === 'limit'"
          ><div class="stack">
            <p>
              حُفظت العينات المتاحة لهذا الحساب. لا يستقبل العرض المشترك مسوحًا من الجهاز. تستطيع مراجعة وثيقة
              أو إعادة قراءة مسودة.
            </p>
            <p>
              يمكن ربط ملفات PDF المطبوعة من متابعة سارية، أو تجربة مسح مصطنع من جهازك في الصفحة المحلية
              المستقلة.
            </p>
            <button class="btn" @click="dismiss">فهمت</button>
          </div></template
        >
        <template v-else-if="mode === 'folder' && folder">
          <div class="stack">
            <div class="folder-head">
              <span class="symbol"><I n="folder" :z="23" /></span>
              <div>
                <bdi class="ref-code">{{ folder.ref }}</bdi>
                <h3>{{ folder.address }}</h3>
              </div>
            </div>
            <div v-if="folder.archived" class="note">
              <I n="archive" />ملف العقد مؤرشف. لا يمكن إضافة أو تغيير وثائقه.
            </div>
            <div v-if="folder.required.length">
              <div class="line-between">
                <h3>قائمة الإيداع</h3>
                <span class="chip"
                  >{{ folder.required.length - folder.missing.length }} / {{ folder.required.length }}</span
                >
              </div>
              <div class="proof-list">
                <span
                  v-for="k of folder.required"
                  :key="k"
                  :class="folder.missing.includes(k) ? 'lacks' : 'good'"
                  ><I :n="folder.missing.includes(k) ? 'alertIcon' : 'circle'" :z="15" />{{ slotName(k) }}</span
                >
              </div>
              <small
                >{{ s.device ? 'لقطة تدريبية ثابتة.' : 'تأتي من مرفقات ملف العقد.' }} إضافة مسح لا تستكمل
                الإيداع.</small
              >
              <button
                v-if="folder.missing.length && !folder.archived"
                class="link download-request"
                data-id="notice"
                @click="output('reminder')"
              >
                <I n="download" :z="16" />تنزيل تذكير داخلي
              </button>
            </div>
            <div v-else class="note"><I n="info" />مرجع محلي مستقل لا يمثل إيداعًا أو عقدًا في المكتب.</div>
            <div>
              <h3>وثائق الفهرس ({{ sheet.length }})</h3>
              <button class="option small-opt" v-for="c of sheet" @click="go('documents', c.id)">
                <I n="doc" /><span
                  ><b>{{ c.title }}</b
                  ><small>{{ dictionary[prettyState(c)][0] }}</small></span
                ><I n="left" />
              </button>
              <p v-if="!sheet.length" class="muted">لا وثائق مرتبطة حتى الآن.</p>
            </div>
            <div class="actions">
              <button v-if="!s.device" class="btn" @click="go('office', folder.id)" data-id="office-file">
                <I n="homeLink" />فتح ملف العقد</button
              ><button
                v-if="sheet.length"
                data-id="only-folder"
                class="btn"
                @click="go('documents', folder.id)"
              >
                تصفية</button
              ><button
                class="btn primary"
                data-id="attach"
                :disabled="!!s.job"
                v-if="s.actor.duty === 'writer' && !folder.archived"
                @click="addDialog(folder.id)"
              >
                <I n="add" />إضافة وثيقة
              </button>
            </div>
          </div>
        </template>
        <template v-else-if="mode === 'local'"
          ><div role="form" class="stack">
            <div class="note">
              <I n="info" />مرجع فهرسة مستقل، وليس إنشاء عقد. لا استيراد أو مزامنة تلقائية مع المكتب.
            </div>
            <label
              >مرجع من الشكل ACT-2026-0015<input
                dir="ltr"
                data-id="local-ref"
                v-model="nextRef"
                required
                maxlength="13" /></label
            ><label
              >وصف عقار مصطنع<input
                autocomplete="off"
                required
                minlength="3"
                maxlength="90"
                v-model="input"
                data-id="local-label"
            /></label>
            <p>تأكد من المرجع؛ لا يمكن تغيير بيانات الربط لاحقًا.</p>
            <div class="actions">
              <button type="button" class="btn" @click="dismiss">إلغاء</button
              ><button
                class="btn primary"
                data-id="insert"
                @click="localFolder(nextRef, input)"
                :disabled="s.saving"
              >
                إدراج المرجع
              </button>
            </div>
          </div></template
        >
        <template v-else-if="mode === 'pair'">
          <div class="stack">
            <p>افحص محليًا ملفين سبق تنزيلهما معًا. لا يُرفع أي منهما إلى المكتب ولا يُضاف شيء إلى الفهرس.</p>
            <label
              >سجل الوثيقة · JSON<input
                type="file"
                accept=".json"
                data-id="pair-log"
                @change="selectPair($event, true)"
            /></label>
            <label
              >الأصل · PDF أو PNG أو JPEG<input
                type="file"
                accept=".jpg,.jpeg,.pdf,.png"
                data-id="pair-source"
                @change="selectPair($event, false)"
            /></label>
            <button
              class="btn primary"
              data-id="match"
              @click="pair(pairLog, pairScan)"
              :disabled="!pairLog || !pairScan || s.saving"
            >
              <I n="hash" />فحص الملفين
            </button>
            <template v-if="s.proof">
              <div class="note green" role="status" data-id="paired">
                <I n="check" />يطابق الأصل السجلّ، وترتبط القيود بالترتيب.
              </div>
              <div class="folder-head">
                <span class="symbol"><I n="doc" /></span>
                <div>
                  <bdi>{{ s.proof.ref }}</bdi>
                  <p>
                    {{ officeName(s.proof.office) }} · {{ s.proof.n }} قيود ·
                    {{ dictionary[s.proof.state][0] }} وقت التصدير
                  </p>
                </div>
              </div>
              <div class="box-detail">
                <b>الأصل · SHA-256</b><code>{{ s.proof.sha }}</code
                ><b>آخر قيد</b><code>{{ s.proof.tip }}</code
                ><b>بايتات السجل</b><code>{{ s.proof.recordSha }}</code>
              </div>
            </template>
            <p class="muted">
              يعيد الفحص بناء تسلسل السجل فقط، ولا يعيد القراءة الآلية أو يثبت هوية صاحب الوثيقة أو حداثة
              النسخة. قارن البصمات بمرجع موثوق مستقل.
            </p>
          </div>
        </template>
        <template v-else-if="mode === 'integrity' && card">
          <div class="stack">
            <div class="note green">
              <I n="shield" :z="21" /><span
                >تطابق تسلسل القيود وبصمات المعاينات الحالية. لفحص بايتات الأصل اختر ملفًا أو نزّل الأصل.</span
              >
            </div>
            <div class="box-detail">
              <b>الأصل · SHA-256</b><code data-id="sha">{{ card.sha }}</code>
            </div>
            <div class="meta-grid">
              <div class="line-between" v-for="[k, v] of outline">
                <small>{{ k }}</small
                ><span>{{ v }}</span>
              </div>
            </div>
            <details>
              <summary>بصمة آخر قيد ومحرّك القراءة</summary>
              <code>{{ view.tip }}</code
              ><code>{{ engine }}</code>
            </details>
            <label
              >مقارنة بأصل على الجهاز<input
                data-id="compare"
                type="file"
                accept=".png,.jpg,.jpeg,.pdf"
                @change="compare"
                :disabled="s.saving"
            /></label>
            <div class="note green" data-id="same" v-if="s.proof?.ok">
              <I n="circle" />تطابق المحتوى والحجم والنوع والبصمة.
            </div>
            <p class="muted">تُنفّذ المقارنة محليًا. التطابق لا يثبت هوية المودع أو صحة الوثيقة.</p>
          </div>
        </template>
        <template v-else-if="mode === 'download' && card">
          <div class="stack">
            <p>
              <b>{{ card.title }}</b> · <bdi>{{ card.ref }}</bdi>
            </p>
            <button class="option" data-id="original" :disabled="s.saving" @click="original()">
              <I n="image" /><span
                ><b>الأصل · {{ card.type.toUpperCase() }}</b
                ><small>{{ byteLabel(card.bytes) }} · فحص SHA-256 قبل الحفظ</small></span
              ><I n="download" />
            </button>
            <button
              class="option"
              data-id="txt"
              v-if="view.result && view.state !== 'held'"
              @click="output('text')"
              :disabled="s.saving"
            >
              <I n="text" /><span
                ><b>ورقة الفهرسة · TXT</b><small>قراءة المحرّك والنص الحالي لكل صفحة</small></span
              ><I n="download" />
            </button>
            <button class="option" data-id="record" :disabled="s.saving" @click="output('record')">
              <I n="history" /><span
                ><b>سجل الوثيقة · JSON</b><small>AXR-DOC/1 · القيود والنصوص دون الصور</small></span
              ><I n="download" />
            </button>
            <div class="note">
              <I n="info" />هذه الملفات غير مشفّرة. لا تفتح ملفات غير موثوقة. تتطلب التنزيلات فتح الصفحة خارج
              المعاينة المقيّدة.
            </div>
          </div>
        </template>
        <template v-else-if="mode === 'image' && view?.result">
          <Scan :focus-line="-1" large />
          <div class="page-bar" v-if="view.texts.length > 1">
            <b>الصفحة</b
            ><button
              v-for="(_, i) of view.texts"
              class="page-no"
              :class="{ on: s.page === i }"
              @click="s.page = i"
            >
              {{ i + 1 }}
            </button>
          </div>
        </template>
        <template v-else-if="mode === 'diff'"
          ><div class="stack">
            <p>مقارنة بحسب رقم السطر، وقد تختلف الأسطر التالية عند إدخال سطر جديد.</p>
            <div class="change-line" v-for="t of changes">
              <small>صفحة {{ t.page + 1 }} · سطر {{ t.i + 1 }}</small>
              <div dir="auto">
                {{ t.front }}<del>{{ t.prev || '∅' }}</del> <ins>{{ t.next || '∅' }}</ins
                >{{ t.end }}
              </div>
            </div>
            <p>المشطوب هو تخمين المحرّك. الأخضر هو النص المُحال. طابق دائمًا مع الصورة.</p>
          </div></template
        >
        <template v-else-if="mode === 'raw'"
          ><p class="transcript" dir="auto">{{ view?.raw[s.page] || 'لم يُستخرج نص.' }}</p></template
        >
        <template v-else-if="mode === 'reset' || mode === 'discard'"
          ><div class="stack">
            <p>
              {{
                mode === 'reset'
                  ? 'هل تريد إعادة الصفحة إلى آخر نص محفوظ؟ يبقى تعديل بقية الصفحات.'
                  : 'سيُترك ما عدّلته منذ فتح المحرّر. لا تتغير القيود المحفوظة.'
              }}
            </p>
            <div class="actions">
              <button class="btn" @click="dismiss">العودة للتصحيح</button
              ><button
                class="btn danger"
                data-id="discard"
                @click="mode === 'reset' ? restorePage() : discard()"
              >
                {{ mode === 'reset' ? 'إرجاع الصفحة' : 'ترك التغييرات' }}
              </button>
            </div>
          </div></template
        >
        <template v-else-if="mode === 'timeline'"
          ><div class="stack">
            <button v-for="t of step" class="option" @click="modal('entry', t)">
              <I n="history" /><span
                ><b>{{ t.n }}. {{ operations[t.op] }}</b
                ><small>{{ compactTime(t.at) }}</small></span
              ><I n="left" />
            </button></div
        ></template>
        <template v-else-if="mode === 'entry'">
          <div class="stack">
            <h3>{{ step.n }}. {{ operations[step.op] }}</h3>
            <span>{{ actorName(step.by) }} · {{ compactTime(step.at) }}</span>
            <p v-if="step.note">{{ step.note }}</p>
            <div v-for="(t, i) in step.texts">
              <small>الصفحة {{ i + 1 }}</small>
              <p class="transcript" dir="auto">{{ t || '—' }}</p>
            </div>
            <div class="box-detail">
              <b>بصمة القيد</b><code>{{ step.sha }}</code
              ><small>معرّف العملية</small><code>{{ step.command }}</code>
            </div>
          </div>
        </template>
        <template v-else-if="mode === 'score'">
          <div class="stack">
            <h3>ثقة المحرّك: {{ view.stats.quality === null ? '—' : view.stats.quality + '٪' }}</h3>
            <p>
              هذا متوسط درجات الكلمات التي استخرجها المحرّك على كل الصفحات. لا يُقاس به عدد الأخطاء، وقد يُسقط
              المحرّك سطرًا كاملًا.
            </p>
            <div class="note">
              <I n="low" /><span
                >حدّدنا {{ view.stats.low }} من {{ view.stats.words }} كلمة بثقة أقل من 75٪. اللون الأصفر لفت
                انتباه لا حكم بالصحة.</span
              >
            </div>
            <p v-if="view.stats.empty">عدد الصفحات بلا قراءة: {{ view.stats.empty }}</p>
            <p>
              طابق الأسماء والمراجع والمبالغ والمساحات حتى لو بدت الثقة مرتفعة. لا تتغيّر الدرجة بالتصحيح
              البشري.
            </p>
          </div>
        </template>
        <template v-else-if="mode === 'more'"
          ><div class="stack">
            <button class="option" v-for="op of step" :data-action="op" @click="askAction(op)">
              <I :n="op === 'hold' ? 'pause' : 'reload'" /><span
                ><b>{{ choices[op] }}</b
                ><small>{{ how[op] }}</small></span
              ><I n="left" />
            </button></div
        ></template>
        <template v-else-if="mode === 'action' && view">
          <div role="form" class="stack">
            <div class="folder-head">
              <span class="symbol"><I n="doc" :z="22" /></span>
              <div>
                <bdi>{{ card.ref }}</bdi>
                <h3>{{ card.title }}</h3>
              </div>
            </div>
            <p v-if="step === 'submit'">
              تُحفظ {{ s.draft.length }} من الصفحات دفعةً واحدة، بينها {{ modifications }} معدّلة. يعتمد البحث
              على النص المُحال، وتبقى القراءة الأولى في السجل.
            </p>
            <p v-else>{{ how[step] }}</p>
            <div v-if="['approve', 'submit'].includes(step)" class="stack">
              <label class="check affirmation"
                ><input type="checkbox" data-id="checked" required v-model="checked" />{{
                  step === 'approve'
                    ? 'راجعت كل الصفحات مستقلاً وقارنت النص بالأصل، بما فيه المبالغ والمراجع.'
                    : 'قابلت كل صفحة بصورتها وراجعت الأرقام والأسماء.'
                }}</label
              >
            </div>
            <template v-if="step === 'retry'"
              ><Settings :cfg="cfg" /><small
                >بعد التأكيد: المحاولة {{ view.tries + 1 }} من {{ limit.tries }}.</small
              ></template
            >
            <label v-if="reasons.includes(step)"
              >سبب الإجراء <small>من 6 إلى 180 حرفًا</small
              ><textarea
                data-id="reason"
                required
                minlength="6"
                maxlength="180"
                v-model="input"
                rows="3"
                placeholder="اكتب سببًا واضحًا دون بيانات شخصية…"
              ></textarea>
            </label>
            <div class="actions">
              <button class="btn" type="button" :disabled="s.saving" @click="dismiss">إلغاء</button
              ><button
                data-id="confirm"
                @click="submit"
                :disabled="s.saving || (['approve', 'submit'].includes(step) && !checked)"
                class="btn"
                :class="['hold', 'cancel'].includes(step) ? 'danger' : 'primary'"
              >
                <I n="check" :z="17" />{{ step === 'submit' ? 'تأكيد الإحالة' : choices[step] }}
              </button>
            </div>
          </div>
        </template>
        <template v-else-if="mode === 'protect' || mode === 'recover'">
          <div role="form" v-if="!s.proof" class="stack" autocomplete="off">
            <p>
              {{
                mode === 'protect'
                  ? 'أنشئ نسخة مستقلة لكل وثائق مكتبك الحالي. إذا فُقدت العبارة لا يمكن فتح النسخة.'
                  : 'استخدم نسخة AXR محلية أنشأتها بنفسك للمكتب نفسه. لا يغيّر الفحص وحده أي سجل.'
              }}
            </p>
            <label v-if="mode === 'recover'"
              >ملف النسخة المشفّرة<input
                data-id="copy-file"
                type="file"
                required
                accept=".axr"
                @change="openFile"
            /></label>
            <label
              >عبارة المرور<input
                type="password"
                required
                autocomplete="new-password"
                data-id="password"
                dir="auto"
                v-model="input"
                minlength="12"
                maxlength="128"
              /><small>من 12 إلى 128 حرفًا. لا تُرسَل ولا تُحفظ.</small></label
            >
            <label v-if="mode === 'protect'"
              >تأكيد العبارة<input
                type="password"
                required
                autocomplete="new-password"
                data-id="again"
                dir="auto"
                v-model="confirm"
                minlength="12"
                maxlength="128"
            /></label>
            <div class="note">
              <I n="lock" /><span
                >AES-256-GCM · PBKDF2-SHA256<br />600,000 دورة. لا يثبت التشفير هوية مُنشئ النسخة.</span
              >
            </div>
            <div class="actions">
              <button type="button" class="btn" @click="dismiss" :disabled="s.saving">إلغاء</button
              ><button class="btn primary" :disabled="s.saving" data-id="crypt" @click="protect">
                <I :n="s.saving ? 'spinner' : 'lock'" :class="{ turn: s.saving }" />{{
                  mode === 'protect' ? 'تشفير وتنزيل' : 'فك وفحص'
                }}
              </button>
            </div>
          </div>
          <div v-else class="stack" data-id="proof">
            <div class="note green">
              <I n="shield" /><b>{{
                mode === 'protect'
                  ? 'جهزت النسخة للتنزيل. تحقّق من وجود الملف قبل المغادرة.'
                  : 'تطابقت بصمات الأصول والصفحات وتسلسل السجلات.'
              }}</b>
            </div>
            <div class="box-detail">
              <b>SHA-256 · ملف النسخة</b><code>{{ s.proof.source }}</code>
            </div>
            <template v-if="mode === 'recover'">
              <div>{{ officeName(s.actor.office) }} · {{ compactTime(s.proof.at) }}</div>
              <p>
                {{ s.proof.stats.documents }} وثائق · {{ s.proof.stats.pages }} صفحات محفوظة ·
                {{ s.proof.stats.events }} قيدًا
              </p>
              <div class="box-detail">
                <b>بصمة السجل بعد الفحص</b><code>{{ s.proof.stats.root }}</code>
              </div>
              <p v-if="positive">
                جديد: {{ s.proof.summary.added }} وثائق و{{ s.proof.summary.folders }} مراجع. استكمال:
                {{ s.proof.summary.updated }} سجلات. لن يُحذف أيّ قيد محلي.
              </p>
              <p v-else>النسخة لا تضيف شيئًا إلى السجل الحالي. لم يتم تغيير بياناتك.</p>
              <label v-if="positive && s.actor.duty === 'writer'" class="check"
                ><input data-id="own" type="checkbox" v-model="checked" />أثق بمصدر النسخة وأريد استكمال السجلات
                المتوافقة.</label
              >
              <button
                v-if="positive && s.actor.duty === 'writer'"
                data-id="merge"
                class="btn primary"
                @click="backup('merge')"
                :disabled="!checked || s.saving"
              >
                تأكيد الاسترجاع
              </button>
              <p v-if="s.actor.duty !== 'writer'">التثبيت للكاتب فقط.</p>
            </template>
          </div>
        </template>
        <template v-else-if="mode === 'help'"
          ><div class="stack help-copy">
            <h3>جرّب «وصف الشقة بحي الياسمين» في مكتب وهران</h3>
            <p>
              اضغط «قراءة المحرّك». اقرأ رقم العمارة في الصورة، ثم قارن <bdi>27</bdi> بتصحيح <bdi>17</bdi>.
              علامة الثقة ليست ضمانًا.
            </p>
            <h3>اقرأ وأحِل</h3>
            <p>
              بصفة كاتب، أضف «إشعار استلام مائل» أو اختر مسودة. كبّر الصورة، ثم اضغط «مقابلة وإحالة». راجع
              الصفحات وأكّد الإحالة. انتقل من الاسم أعلى الشاشة إلى حساب المراجع للمقارنة والاعتماد أو الإعادة.
            </p>
            <h3>ابحث داخل النص</h3>
            <p>
              جرّب «التسوية»، <bdi>reglement</bdi> أو <bdi>٩٣٥٠٠٠٠</bdi>. اضغط مفتاح <kbd>/</kbd> للبحث. المعيار
              هو النص الحالي لكل صفحة، لا جميع قراءاتها السابقة. لا تُنسخ القيم إلى المحاسبة.
            </p>
            <h3>أصول ونسخ</h3>
            <p>
              موضع التظليل من قراءة المحرّك. إذا تغيّر عدد الأسطر بالتصحيح فقد لا يقابل السطر في الصورة. التظليل
              الكهرماني يلفت النظر. المعاينة رمادية مصغّرة وقد تختلف عن الأصل. بصمة SHA-256 لمقارنة البايتات،
              وليست توقيعًا. الصور المطبوعة الواضحة أنسب من الخط اليدوي.
            </p>
            <p v-if="s.device">
              ملف الجهاز مستقل تمامًا عن مكتب الخادم. التخزين محلي بقدر ما يسمح المتصفح. أنشئ نسخة مشفرة من
              «الحفظ والتصدير» قبل إفراغ بيانات الموقع.
            </p>
            <p v-else>
              «المكتب» يفتح ملفات العقود ومتابعة التسجيل. يمكن إضافة المرجع أو ورقة الإعداد من متابعتها السارية.
              العرض المشترك لا يقبل رفع ملفات من جهازك.
            </p>
            <div class="note">
              <I n="alert" />مختبر مصطنع فقط، لا وثائق شخصية أو غير موثوقة. فحص البنية لا يحل محل مضاد
              الفيروسات.
            </div>
            <details v-if="notices">
              <summary>المكوّنات والرخص</summary>
              <p dir="ltr">
                Tesseract.js Core 6.1.2 · PDF.js 5.4.624 · IBM Plex Sans Arabic · Vue · Lucide · fflate ·
                jpeg-js · noble hashes.
              </p>
              <pre dir="ltr" class="licenses" lang="en">{{ notices }}</pre>
            </details>
          </div></template
        >
      </div>
    </div>
  </dialog>
</template>
