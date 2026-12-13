<script setup>
import { computed, onMounted, ref, watch, onBeforeUnmount } from 'vue';
import { useDesk } from '../store';
import { send, get, getBlob } from '../api';
import { tools, finance } from '../link/transfer.js';
import MoneySlip from './MoneySlip.vue';
import { download } from '../common';
import { day, fmt, payMethods, exportJson } from '../funds.mjs';
import { decimal } from '../../domain/amount.mjs';
const s = useDesk(),
  emit = defineEmits(['close']);
const today = day(),
  from = ref(day(Date.now() - 29 * 86400000)),
  to = ref(today),
  method = ref('all'),
  pending = ref(false),
  err = ref(''),
  result = ref(null),
  slip = ref(null);
const scope = s.scope,
  who = s.user.login;
let ticket = 0;
const valid = computed(
  () =>
    from.value &&
    to.value &&
    from.value <= to.value &&
    Date.parse(to.value) - Date.parse(from.value) <= 365 * 86400000,
);
const filter = () => ({ from: from.value, to: to.value, method: method.value });
const signed = (v) => (v.startsWith('-') ? '− ' + fmt(v.slice(1)) : fmt(v));
const signedDecimal = (v) => (v.startsWith('-') ? '-' + decimal(v.slice(1)) : decimal(v));
const filename = computed(() => `ActaNext-SIM-${s.user.office}-${from.value}-${to.value}-${method.value}`);
const totals = [
  ['gross', 'التحصيل'],
  ['reversed', 'المعكوس'],
  ['net', 'الصافي'],
  ['office', 'صافي المكتب'],
  ['third', 'صافي الغير'],
];
watch([from, to, method], () => {
  err.value = '';
  ticket++;
  result.value = null;
  pending.value = false;
});
async function load() {
  if (!valid.value || pending.value) return;
  const mine = ++ticket;
  pending.value = true;
  err.value = '';
  result.value = null;
  try {
    const value = await send('finance/register', filter());
    if (mine === ticket && s.user?.login === who && s.scope === scope) result.value = value;
  } catch (e) {
    if (mine === ticket) {
      err.value = e.message;
      if (e.status === 401) s.error(e);
    }
  } finally {
    if (mine === ticket) pending.value = false;
  }
}
async function preview(r) {
  if (s.busy || s.switching || pending.value) return;
  const mine = ticket;
  err.value = '';
  await s.task(async () => {
    try {
      const path = `acts/${r.actId}/finance/prints/${r.seq}/receipt/`;
      const data = await get(path + 'view');
      if (mine !== ticket || s.user?.login !== who || s.scope !== scope || s.switching) return;
      if (data.view.ref !== r.ref || data.view.sections[0].head !== r.receiptNo || data.entrySha !== r.sha) {
        err.value = 'تغيّر مرجع الحركة أو بصمتها. راجع الدفتر قبل المتابعة.';
        return;
      }
      slip.value = { ...data, path, row: r };
    } catch (e) {
      if (mine === ticket) {
        err.value = e.message;
        if ([401, 403, 404].includes(e.status)) {
          result.value = null;
          if (e.status === 401) s.error(e);
        }
      }
    }
  });
}
// A receipt from a period may be older than the head. Re-read the authorized
// journal on either side of the Word read, and the same period before handoff.
// A changed row or changed office total must not silently replace the shown query.
async function openCenter() {
  const mine = ticket,
    shown = slip.value,
    report = result.value,
    row = shown?.row;
  const current = () =>
    mine === ticket &&
    who === s.user?.login &&
    scope === s.scope &&
    !s.switching &&
    !s.loading &&
    !s.reauth &&
    !s.reader &&
    !tools.current &&
    s.page === 'finance' &&
    row &&
    shown === slip.value &&
    report &&
    report === result.value &&
    !pending.value;
  if (!current() || s.busy || s.wordBusy) return;
  const path = `acts/${row.actId}/finance/export`;
  await s.task(async () => {
    try {
      const f = await get(path);
      if (!current()) return;
      const word = await getBlob(shown.path + 'docx');
      if (!current()) return;
      const after = await get(path);
      if (!current()) return;
      const latest = await send('finance/register', filter());
      if (!current()) return;
      if (
        f.sha !== after.sha ||
        f.ledger.last !== after.ledger.last ||
        latest.sha !== report.sha ||
        shown.entrySha !== row.sha
      ) {
        slip.value = null;
        result.value = null;
        err.value = 'تغيّر الكشف أو سجل الملف أثناء النقل. أعد عرض الدفتر واختر الحركة من جديد.';
        return;
      }
      if (finance(s, f, word, row.seq, 'receipt', { row, report })) slip.value = null;
    } catch (e) {
      if (!current()) return;
      slip.value = null;
      result.value = null;
      err.value = e.message || 'توقّف نقل الحركة. أعد عرض الدفتر.';
      if (e.status === 401) {
        emit('close');
        s.error(e);
      }
    }
  });
}
function csv() {
  const header = [
    'scope',
    'office',
    'local_day',
    'timestamp',
    'file',
    'seq',
    'receipt',
    'against',
    'method',
    'net_DZD',
    'office_DZD',
    'third_DZD',
    'sha256',
  ];
  const data = result.value.rows.map((r) => [
    'SIMULATION',
    s.user.office,
    r.day,
    r.at,
    r.ref,
    String(r.seq),
    r.receiptNo,
    r.against || '',
    r.method,
    ...[r.amount, r.officeMinor, r.thirdMinor].map(signedDecimal),
    r.sha,
  ]);
  const file = [header, ...data]
    .map((row) => row.map((v) => '"' + v.replaceAll('"', '""') + '"').join(';'))
    .join('\r\n');
  download(new Blob(['\uFEFF' + file + '\r\n'], { type: 'text/csv;charset=utf-8' }), filename.value + '.csv');
}
onMounted(load);
onBeforeUnmount(() => ticket++);
</script>
<template>
  <MoneySlip v-if="slip && !tools.current" :openCenter="openCenter" :value="slip" @close="slip = null" />
  <Modal v-else-if="!tools.current" title="دفتر التحصيل · تدريب" :width="900" @close="emit('close')">
    <section class="register">
      <form class="register-filters" @submit.prevent="load">
        <label class="label"
          >من تاريخ<input type="date" dir="ltr" name="from" min="2000-01-01" max="2099-12-31" v-model="from"
        /></label>
        <label class="label"
          >إلى تاريخ<input type="date" dir="ltr" name="to" min="2000-01-01" max="2099-12-31" v-model="to"
        /></label>
        <label class="label"
          >الوسيلة<select name="method" v-model="method">
            <option value="all">كل الوسائل</option>
            <option v-for="(v, k) in payMethods" :key="k" :value="k">{{ v[0] }}</option>
          </select></label
        >
        <button
          class="btn solid register-query"
          @click.prevent="$event.currentTarget.form.reportValidity() && load()"
          :disabled="!valid || pending"
        >
          عرض الدفتر
        </button>
      </form>
      <p class="f-caution" v-if="!valid || err">{{ err || 'أدخل فترة متّصلة من يوم إلى 366 يومًا.' }}</p>
      <p class="f-caution" v-else>
        توقيت الجزائر، واليومان مشمولان. تسويات الملفات المكلّف بها بما فيها المؤرشفة، دون الأدوات غير
        المسوّاة. المبالغ بالدينار. اختر رقم الوصل لفتحه.
      </p>
      <template v-if="result">
        <div class="register-summary">
          <div v-for="[k, label] of totals" :key="k" :class="k">
            <small>{{ label }}</small
            ><bdi dir="ltr">{{ signed(result.sums[k]) }}</bdi>
          </div>
        </div>
        <div v-if="result.rows.length" class="receipt-scroll">
          <div class="reg-items reg-label">
            <span>التاريخ والملف</span><span>الوصل أو العكس</span><span>الوسيلة</span><span>للمكتب</span
            ><span>للغير</span><span>الصافي</span>
          </div>
          <div
            class="reg-items reg-row"
            v-for="r in result.rows"
            :key="r.receiptNo"
            :class="{ voided: r.against }"
          >
            <div>
              <bdi>{{ r.day }}</bdi
              ><small
                ><bdi>{{ r.ref }}</bdi></small
              >
            </div>
            <div>
              <button
                class="reg-slip"
                :disabled="s.busy > 0"
                @click="preview(r)"
                title="معاينة الوصل أو إشعار العكس"
              >
                <bdi dir="ltr">{{ r.receiptNo }}</bdi></button
              ><small v-if="r.against"
                >عكس <bdi>{{ r.against }}</bdi></small
              >
            </div>
            <span>{{ payMethods[r.method][0] }}</span
            ><bdi dir="ltr">{{ signed(r.officeMinor) }}</bdi
            ><bdi dir="ltr">{{ signed(r.thirdMinor) }}</bdi
            ><bdi dir="ltr" class="reg-net">{{ signed(r.amount) }}</bdi>
          </div>
        </div>
        <Empty v-else icon="BookOpen" text="لا توجد تسويات لهذه الفترة والوسيلة" />
        <details class="trace-box">
          <summary>بصمة الكشف · {{ result.rows.length }} حركة</summary>
          <code>{{ result.sha }}</code>
        </details>
      </template>
      <Empty v-else-if="pending" text="جارٍ حساب الكشف…" icon="LoaderCircle" />
    </section>
    <template #footer
      ><button class="btn reg-csv" @click="csv" :disabled="!result?.rows.length">
        <I name="FileSpreadsheet" :size="17" />CSV</button
      ><button class="btn reg-json" @click="exportJson(result, filename)" :disabled="!result">
        <I name="Download" :size="17" />JSON</button
      ><button class="textbtn push" @click="emit('close')">إغلاق</button></template
    >
  </Modal>
</template>
