<script setup>
import { computed, ref, shallowRef, watch, nextTick } from 'vue';
import {
  Archive,
  BookOpen,
  CheckCircle2,
  ChevronLeft,
  FileLock2,
  FileArchive,
  FolderKey,
  ShieldCheck,
  LockKeyhole,
  Search,
  Copy,
  ArrowRight,
  Download,
  ArchiveRestore,
  Library,
  Plus,
  AlertCircle,
  Trash2,
  ReceiptText,
  Layers3,
  ScrollText,
  X,
} from 'lucide-vue-next';
import { append, totals, packedLength, encryptVault, restoreVault, caps, reopen } from '../src/vault.mjs';
import { search } from '../src/search.mjs';
import { assert } from '../src/inputs.mjs';
const props = defineProps({ engine: Object, source: Object, output: Object, items: Array });
const emit = defineEmits(['update', 'work', 'select', 'save', 'copy']);
const area = ref('list'),
  busy = ref(''),
  error = ref(''),
  message = ref('');
const classification = ref('all'),
  query = ref(''),
  choice = ref(''),
  pass = ref(''),
  confirm = ref(''),
  pin = ref('');
const held = shallowRef(null),
  reader = ref(null),
  anchor = ref(null);
const counts = computed(() => totals(props.items));
const encrypted = Boolean(globalThis.crypto?.subtle) && !props.engine.limited;
const list = computed(() => search(props.items, query.value, classification.value));
const isMoney = computed(() => props.source.kind === 'finance');
const offices = { oran: 'وهران', tlemcen: 'تلمسان' };
const mixed = computed(
  () => isMoney.value && counts.value.office && counts.value.office !== props.source.office,
);
const workTitle = computed(() =>
  props.output.docs.length > 1 ? 'حافظة التحصيل' : props.output.docs[0].snap.view.title,
);
const identity = (x) => (x.startsWith('revision:') ? 'مراجعة ' + x.split(':')[1] : 'حركة ' + x.split(':')[1]);
const current = computed(() => props.source.ref);
const newIdentity = computed(() =>
  identity(
    props.output.trace.selection === 'collection'
      ? 'collection:' + props.source.journal.length
      : isMoney.value
        ? props.output.trace.selection
        : 'revision:' + props.source.revision,
  ),
);
const size = (b) => (b >= 1000000 ? (b / 1000000).toFixed(2) + ' MB' : Math.ceil(b / 1000) + ' kB');
const pages = (n) => (n === 1 ? 'صفحة' : n === 2 ? 'صفحتان' : n <= 10 ? n + ' صفحات' : n + ' صفحة');
const buttonTitles = {
  add: 'إضافة العرض الحالي',
  save: 'حفظ نسخة مشفّرة',
  load: 'استعادة نسخة',
  clear: 'إفراغ الخزانة',
};
const problems = {
  VAULT_COUNT: 'الحدّ 16 حزمة. احفظ خزانةً أخرى لبقية المستندات.',
  VAULT_SIZE: 'يتجاوز المصدر 4 ميغابايت، أو تتجاوز الخزانة 24 ميغابايت، أو حجم النسخة غير صالح.',
  VAULT_PAGES: 'تضم هذه الخزانة حتى 64 صفحة فقط. استخدم خزانة أخرى.',
  VAULT_OFFICE: 'يُسمح بمكتب واحد فقط لكل خزانة. افصل مكتب وهران عن تلمسان.',
  VAULT_SOURCE: 'تغيّر الملف، أعد فتح المصدر الأصلي.',
  VAULT_CONFLICT: 'حُفظ المرجع نفسه بالإصدار نفسه ومحتوى آخر. لن يتم استبداله.',
  VAULT_FORK: 'يختلف تاريخ هذا الملف عن السجل المحفوظ تحت نفس المرجع. تحقّق من بيئة التدريب ولا تخلط دفعتين.',
  VAULT_DUPLICATE: 'هذه النسخة محفوظة بالفعل. لم تُضَف مرة أخرى.',
  VAULT_FORMAT: 'اختر ملف خزانة أصليًا بامتداد AXV من هذا الإصدار.',
  VAULT_DAMAGED: 'لم تتطابق كل العناصر بعد إعادة بنائها. لم تُسترجع أي حزمة.',
  VAULT_AUTH: 'عبارة المرور غير صحيحة أو النسخة تغيّرت. لم تُسترجع أي حزمة.',
  VAULT_PASSWORD: 'اختر عبارة من 12 إلى 128 محرفًا دون أسطر أو محارف تحكّم.',
  VAULT_REPEAT: 'عبارتا المرور غير متطابقتين.',
  VAULT_PIN: 'لم تتطابق البصمة المرجعية للخزانة. تحقّق من أنها 64 رمزًا ومن اختيار آخر نسخة.',
  VAULT_CRYPTO: 'يلزم متصفح يدعم التشفير في سياق آمن. افتح ملف HTML في نافذة مستقلة.',
};
const reset = () => {
  pass.value = '';
  confirm.value = '';
  pin.value = '';
  held.value = null;
};
const delay = () => new Promise((resolve) => setTimeout(resolve, 15));
function notice() {
  error.value = '';
  message.value = '';
}
function switchTo(screen, success = '') {
  notice();
  reset();
  message.value = success;
  area.value = screen;
  choice.value = isMoney.value ? props.source.office : counts.value.office || '';
  if (screen === 'list') {
    classification.value = 'all';
    query.value = '';
  }
  nextTick(() => {
    const dialog = anchor.value?.closest('dialog');
    if (dialog) dialog.scrollTop = 0;
    anchor.value?.focus({ preventScroll: true });
  });
}
async function perform(label, fn) {
  if (busy.value) return;
  busy.value = label;
  notice();
  emit('work', true);
  try {
    await delay();
    await fn();
  } catch (e) {
    error.value =
      problems[e.press] || 'أوقف الفحص العملية دون تغيير الخزانة. تأكّد من استعمال نسخة البرنامج الأصلية.';
  } finally {
    busy.value = '';
    emit('work', false);
    pass.value = '';
    confirm.value = '';
  }
}
const progress = async (i, n) => {
  busy.value = 'إعادة بناء الحزمة ' + i + ' من ' + n + '…';
  await delay();
};
async function samples() {
  await perform('تجهيز العيّنات…', async () => {
    let result = [];
    const plan = props.engine.samplePlan;
    for (const [idx, d] of plan.records.entries()) {
      await progress(idx + 1, plan.records.length);
      const s = props.engine.demo(d.id);
      assert(s.last === d.pin, 'VAULT_SOURCE');
      result = append(result, plan.office, props.engine.bytes(s), s, props.engine.render(s, d.selection));
    }
    emit('update', result);
    switchTo('list', 'اكتمل فهرس التدريب. جرّب البحث عن «٦٠٠٠» أو «التمثيل».');
  });
}
function add() {
  perform('حفظ الحزمة في الذاكرة…', () => {
    const { source: s, engine } = props;
    const list = append(props.items, choice.value, engine.bytes(s), s, props.output);
    emit('update', list);
    switchTo('list', 'أُضيف العرض كاملًا. احفظ نسخة مشفّرة قبل إغلاق الصفحة.');
  });
}
function preview(hit) {
  perform('فحص بايتات الحزمة…', () => {
    const { s, out } = reopen(hit.entry, props.engine);
    emit('select', s, out, hit.entry.meta.no, hit.document);
  });
}
function selectFile(event) {
  const file = event.target.files[0];
  event.target.value = '';
  hold(file);
}
function hold(file) {
  if (busy.value || !file) return;
  notice();
  held.value = null;
  if (!/\.axv$/i.test(file.name)) error.value = problems.VAULT_FORMAT;
  else if (!file.size || file.size > caps.bytes) error.value = problems.VAULT_SIZE;
  else held.value = file;
}
const fileName = computed(() => held.value?.name.replace(/[\p{C}\u2028\u2029]/gu, '').slice(0, 120));
async function exportBook() {
  await perform('تشفير الحزم والمصادر…', async () => {
    assert(pass.value === confirm.value, 'VAULT_REPEAT');
    const b = await encryptVault(props.items, pass.value);
    emit('save', 'Matn-' + counts.value.office + '-' + counts.value.seal.slice(0, 12) + '.axv', b);
    switchTo('list', 'طُلب التنزيل. تحقّق من وجود ملف AXV وجرّب الاستعادة في نافذة مستقلة قبل الإفراغ.');
  });
}
async function loadBook() {
  await perform('قراءة نسخة مشفّرة…', async () => {
    assert(props.items.length === 0 && held.value, 'VAULT_FORMAT');
    const bytes = new Uint8Array(await held.value.arrayBuffer());
    const expected = pin.value.trim().toLowerCase() || null;
    const restored = await restoreVault(bytes, pass.value, props.engine, { pin: expected, progress });
    emit('update', restored);
    switchTo(
      'list',
      expected
        ? 'طابقت كل الحزم، وطابقت نهاية السجل بصمتك المرجعية.'
        : 'استُعيدت كل الحزم وتطابقت بايتاتها. لم تُقدَّم بصمة مستقلة لكشف نسخة أقدم.',
    );
  });
}
function clear() {
  emit('update', []);
  switchTo('list', 'أُفرغ فهرس الذاكرة. لم يُحذَف أي تنزيل من الجهاز.');
}
watch([query, classification], () => notice(), { flush: 'sync' });
</script>
<template>
  <section ref="anchor" tabindex="-1" class="vault" :aria-busy="!!busy">
    <header class="v-title" v-if="area !== 'list'">
      <button
        type="button"
        class="ic v-back"
        :disabled="!!busy"
        @click="switchTo('list')"
        aria-label="رجوع إلى الفهرس"
      >
        <ArrowRight :size="19" />
      </button>
      <h3>{{ buttonTitles[area] }}</h3>
    </header>
    <div class="v-state issue" role="alert" v-if="error">
      <AlertCircle :size="18" /><span>{{ error }}</span>
    </div>
    <div class="v-state" role="status" v-if="busy || message">
      <span v-if="busy" class="spinner"></span><CheckCircle2 v-else :size="17" /><span>{{
        busy || message
      }}</span>
    </div>
    <template v-if="area === 'list'">
      <template v-if="!items.length">
        <div class="v-hero">
          <div>
            <b>خزانة مؤقتة في هذا التبويب</b>
            <p>
              اجمع مخرجات مكتب واحد وابحث في النصوص. لا تُحفظ الخزانة تلقائيًا؛ تختفي عند إغلاق الصفحة أو
              تحديثها.
            </p>
          </div>
          <span><Library :size="30" /></span>
        </div>
        <button class="v-action v-add" @click="switchTo('add')" :disabled="!!busy">
          <span class="v-round"><Plus :size="21" /></span
          ><span
            ><b>إضافة العرض الحالي</b
            ><small
              >{{ workTitle }} · <bdi>{{ current }}</bdi></small
            ></span
          ><ChevronLeft :size="17" />
        </button>
        <button class="v-action v-load" @click="switchTo('load')" :disabled="!!busy || !encrypted">
          <span class="v-round"><ArchiveRestore :size="20" /></span
          ><span><b>استعادة نسخة مشفّرة</b><small>ملف AXV وعبارة المرور الخاصة به</small></span
          ><ChevronLeft :size="17" />
        </button>
        <button class="v-action v-demo" @click="samples" :disabled="!!busy">
          <span class="v-round"><BookOpen :size="20" /></span
          ><span><b>تجربة الخزانة بستّ حزم</b><small>عيّنات وهران · عقدان وبطاقات وتحصيل</small></span
          ><ChevronLeft :size="17" />
        </button>
        <p class="v-note">
          كل حزمة تشمل المصدر الأصلي وملفات التصدير. لا تضف بيانات حقيقية. هذه أداة تدريبية وليست أرشيفًا
          رسميًا.
        </p>
      </template>
      <template v-else>
        <div class="v-counts">
          <span class="v-office"><Archive :size="17" />{{ offices[counts.office] }}</span
          ><span
            >الحزم <b dir="ltr">{{ counts.count }} / 16</b></span
          ><span
            >المستندات <b>{{ counts.documents }}</b></span
          ><span
            >الصفحات <b>{{ counts.pages }}</b></span
          >
        </div>
        <div class="v-actions">
          <button class="btn v-save" :disabled="!!busy || !encrypted" @click="switchTo('save')">
            <FileLock2 :size="17" />حفظ مشفّر
          </button>
          <button class="btn ghost v-add" :disabled="!!busy" @click="switchTo('add')">
            <Plus :size="17" />إضافة الحالي
          </button>
          <button
            class="ic v-clear"
            :disabled="!!busy"
            @click="switchTo('clear')"
            title="إفراغ الخزانة"
            aria-label="إفراغ الخزانة"
          >
            <Trash2 :size="17" />
          </button>
        </div>
        <div class="v-search">
          <label
            ><Search :size="17" /><input
              v-model="query"
              name="query"
              aria-label="بحث داخل الخزانة"
              placeholder="مرجع، عبارة، مبلغ…"
              maxlength="120"
              autocomplete="off" /><button
              v-if="query"
              class="ic"
              type="button"
              aria-label="مسح"
              @click="query = ''"
            >
              <X :size="15" /></button></label
          ><select aria-label="نوع الحزمة" class="v-filter" v-model="classification">
            <option value="all">الكل</option>
            <option value="contract">العقود</option>
            <option value="finance">المالية</option>
          </select>
        </div>
        <div class="v-totals">
          <span
            >نتائج البحث <b>{{ list.length }}</b></span
          ><small>الأحدث إضافةً أولًا</small>
        </div>
        <div class="v-results" tabindex="0" aria-label="الحزم الموجودة">
          <button
            v-for="hit in list"
            :key="hit.entry.meta.hash"
            class="v-row"
            :data-no="hit.entry.meta.no"
            :disabled="!!busy"
            @click="preview(hit)"
          >
            <span class="v-round"
              ><ScrollText v-if="hit.entry.kind === 'contract'" :size="19" /><Layers3
                v-else-if="hit.entry.kind === 'collection'"
                :size="19" /><ReceiptText v-else :size="19"
            /></span>
            <span
              ><b>{{ hit.entry.title }}</b
              ><small
                ><bdi>{{ hit.entry.meta.ref }}</bdi> · {{ identity(hit.entry.meta.identity) }} ·
                {{ pages(hit.entry.meta.pages) }}</small
              ><span v-if="query.trim()" class="v-excerpt" dir="auto">{{ hit.sample }}</span></span
            >
            <ChevronLeft :size="16" />
          </button>
          <p v-if="!list.length" class="v-empty">لا توجد حزمة مطابقة في هذه الخزانة.</p>
        </div>
        <p class="v-note">
          البحث في نصوص Word، لا في صور ممسوحة. عدم ظهور عبارة لا ينفي وجودها بصياغة أخرى. نزّل النسخة قبل
          إغلاق الصفحة.
        </p>
        <div class="digest v-digest">
          <b>بصمة آخر إضافة · احتفظ بها مستقلّة</b><code dir="ltr">{{ counts.seal }}</code
          ><button
            type="button"
            class="ic"
            aria-label="نسخ بصمة الخزانة"
            @click="emit('copy', $event, counts.seal)"
          >
            <Copy :size="16" />
          </button>
        </div>
      </template>
      <p class="v-note warn" v-if="!encrypted">
        يفرض هذا العارض قيودًا على التشفير أو الخطوط. للحفظ والاستعادة افتح النسخة الأصلية من HTML في متصفح
        حديث.
      </p>
    </template>
    <form v-else-if="area === 'add'" @submit.prevent="add" class="v-form">
      <div class="v-focus">
        <FileArchive :size="22" /><span
          ><b>{{ workTitle }}</b
          ><small
            ><bdi>{{ current }}</bdi> · {{ newIdentity }} · {{ pages(output.trace.pdf.pages) }}</small
          ></span
        >
      </div>
      <p>
        تضمّ الإضافة كل صفحات الاختيار وملفات الحزمة، مع <b>المصدر الكامل</b> حتى لو اخترت وصلًا قديمًا من سجل
        أطول.
      </p>
      <label v-if="!isMoney"
        >مكتب هذه المسودة<select v-model="choice" class="choose-office" required :disabled="!!busy">
          <option value="" disabled>اختر المكتب بنفسك</option>
          <option value="oran">وهران</option>
          <option value="tlemcen">تلمسان</option></select
        ><small
          >لا يحمل Word رمز المكتب. هذا تعيين منك للفهرسة فقط، وليس إثباتًا لارتباط المسودة بسجل مالي.</small
        ></label
      >
      <div class="v-origin" v-else>
        <ShieldCheck :size="17" />المكتب الوارد في السجل: {{ offices[source.office] || source.office }}
      </div>
      <p class="v-note warn" v-if="mixed || (counts.office && choice && choice !== counts.office)">
        لا تخلط مكتبين في خزانة واحدة. الخزانة الحالية تخص {{ offices[counts.office] }}.
      </p>
      <p class="v-note">
        لا تعديل على العناصر السابقة. لا تسمح الخزانة بمصدرين مختلفين لنفس مراجعة العقد أو بتاريخين متعارضين
        لسجل مالي واحد.
      </p>
      <div class="dialog-actions">
        <button
          class="btn v-commit"
          @click.prevent="$event.currentTarget.form.reportValidity() && add()"
          :disabled="!!busy || !choice || mixed || (!!counts.office && choice !== counts.office)"
        >
          <Plus :size="17" />إضافة الحزمة</button
        ><button class="btn ghost" type="button" :disabled="!!busy" @click="switchTo('list')">رجوع</button>
      </div>
    </form>
    <form v-else-if="area === 'clear'" class="v-form" @submit.prevent="clear">
      <p>
        <b>ستُفرَغ ذاكرة الخزانة. عدد الحزم: {{ counts.count }}.</b> لا يمكن التراجع. ستحتاج إلى نسخة AXV
        وعبارة مرورها للاستعادة، أو إعادة جمع المصادر.
      </p>
      <div class="dialog-actions">
        <button class="btn v-danger v-commit" @click.prevent="clear">
          <Trash2 :size="16" />إفراغ الذاكرة</button
        ><button type="button" class="btn ghost" @click="switchTo('list')">إلغاء</button>
      </div>
    </form>
    <form
      v-else
      class="v-form"
      autocomplete="off"
      @submit.prevent="area === 'load' ? loadBook() : exportBook()"
    >
      <template v-if="area === 'save'">
        <div class="v-focus">
          <LockKeyhole :size="20" /><span
            ><b>حماية المصادر والحزم داخل ملف AXV</b
            ><small
              >المكتب: {{ offices[counts.office] }} · {{ pages(counts.pages) }} ·
              <bdi>{{ size(packedLength(items)) }}</bdi></small
            ></span
          >
        </div>
        <p>
          استخدم عبارة طويلة وفريدة. <b>لا يمكن استعادة عبارة منسية.</b> لا يشمل التشفير ملفات Word أو PDF أو
          ZIP المنزّلة منفصلة.
        </p>
        <div class="digest v-digest">
          <b>بصمة آخر إضافة · احفظها خارج النسخة</b><code dir="ltr">{{ counts.seal }}</code
          ><button
            type="button"
            class="ic"
            aria-label="نسخ بصمة الخزانة"
            @click="emit('copy', $event, counts.seal)"
          >
            <Copy :size="16" />
          </button>
        </div>
      </template>
      <template v-else>
        <input ref="reader" type="file" accept=".axv" class="v-file" hidden @change="selectFile" />
        <button
          class="uploadpad"
          type="button"
          :disabled="!!busy"
          @click="reader.click()"
          @dragover.prevent
          @drop.prevent="
            hold($event.dataTransfer.files.length === 1 ? $event.dataTransfer.files[0] : { name: '' })
          "
        >
          <FolderKey :size="22" /><bdi v-if="held">{{ fileName }}</bdi
          ><b v-else>اختر نسخة AXV أو أفلتها هنا</b><small>حتى 24 ميغابايت · من هذا الإصدار فقط</small>
        </button>
        <p>
          تُعاد قراءة كل مصدر وبناء الحزم ومقارنة البايتات. لا تُضاف أي حزمة في حال الإخفاق. لا تشغّل أداة
          الاستعادة مدقّق PDF/A.
        </p>
      </template>
      <label
        >عبارة المرور<input
          type="password"
          class="v-pass"
          autocomplete="new-password"
          required
          v-model="pass"
          :disabled="!!busy"
          dir="auto"
          maxlength="128"
          @input="notice"
        /><small>من 12 إلى 128 محرفًا، مع مراعاة المسافات.</small></label
      >
      <label v-if="area === 'save'"
        >إعادة العبارة<input
          type="password"
          class="v-repeat"
          required
          autocomplete="new-password"
          v-model="confirm"
          :disabled="!!busy"
          dir="auto"
          maxlength="128"
          @input="notice"
      /></label>
      <label v-else
        >بصمة آخر إضافة (اختيارية)<input
          type="text"
          dir="ltr"
          class="v-pin"
          placeholder="SHA-256"
          autocomplete="off"
          spellcheck="false"
          maxlength="96"
          v-model="pin"
          :disabled="!!busy"
          @input="notice"
        /><small
          >لرفض نسخة أقدم، أدخِل البصمة المحفوظة مستقلّة. لا يثبت التشفير هويّة من أنشأ الملف.</small
        ></label
      >
      <div class="dialog-actions">
        <button
          class="btn v-commit"
          @click.prevent="
            $event.currentTarget.form.reportValidity() && (area === 'load' ? loadBook() : exportBook())
          "
          :disabled="!!busy || !pass || (area === 'save' ? !confirm : !held)"
        >
          <Download v-if="area === 'save'" :size="17" /><ArchiveRestore v-else :size="17" />{{
            area === 'save' ? 'تشفير وتنزيل' : 'فحص واستعادة'
          }}</button
        ><button class="btn ghost" type="button" :disabled="!!busy" @click="switchTo('list')">إلغاء</button>
      </div>
    </form>
  </section>
</template>
