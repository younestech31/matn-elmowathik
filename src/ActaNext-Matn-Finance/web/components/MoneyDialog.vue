<script setup>
import { ref, computed } from 'vue';
import { useDesk } from '../store';
import { stampTime, key, pin } from '../common';
import { payMethods, parseAmount, fmt, paymentStates, movements, day } from '../funds.mjs';
import { decimal, minor } from '../../domain/amount.mjs';
const props = defineProps({
    kind: String,
    book: Object,
    q: Object,
    entry: Object,
    date: String,
    basis: String,
    notice: String,
  }),
  emit = defineEmits(['close', 'commit']);
const s = useDesk(),
  type = props.kind;
const title = {
  quote: 'حساب المصاريف',
  post: 'ترحيل التقدير',
  pay: 'تسجيل دفعة',
  settle: 'تسوية الدفعة',
  reject: 'رفض الأداة',
  reverse: 'عكس التسوية',
  detail: 'تفاصيل الدفعة',
}[type];
const scheme = ref('lab'),
  units = ref(1),
  consent = ref(false),
  method = ref('cash'),
  amount = ref(''),
  instrument = ref(''),
  due = ref(day()),
  reason = ref(''),
  evidence = ref(''),
  review = ref(false);
const button = {
  quote: 'حساب وحفظ التقدير',
  post: 'تأكيد الترحيل',
  pay: 'تأكيد الدفعة',
  settle: 'تأكيد التسوية',
  reject: 'تأكيد الرفض',
  reverse: 'تأكيد العكس',
}[type];
const requestSeq = props.book.seq,
  head = pin(props.book.head),
  posted = props.book.posted,
  c = props.q?.calculation;
const b = props.book.balance.total,
  entry = props.entry;
const tariff = computed(() =>
  props.book.catalog.find((t) => t.scheme === scheme.value && props.date >= t.from && props.date < t.to),
);
const n = computed(() => parseAmount(amount.value));
const bankRef = (value) => /^[A-Za-z0-9][A-Za-z0-9.\/-]{1,38}[A-Za-z0-9]$/.test(value.trim());
const badAmount = computed(() => !n.value || n.value === '0' || minor(n.value) > minor(b.available));
const outdated = computed(() => requestSeq !== props.book.seq || s.act.revisionId !== head.revisionId);
const requiresReason = ['reject', 'reverse'].includes(type);
const invalid = computed(() => {
  if (s.busy || s.commandPending || outdated.value) return true;
  switch (type) {
    case 'quote':
      return (
        !props.basis ||
        props.basis === '0' ||
        !tariff.value ||
        (scheme.value === 'lab' && !(Number.isInteger(units.value) && units.value >= 1 && units.value <= 50))
      );
    case 'post':
      return !consent.value || !c?.totalMinor || c.revisionId !== s.act.revisionId || !!posted;
    case 'pay':
      return (
        badAmount.value ||
        (method.value !== 'cash' && !bankRef(instrument.value)) ||
        (method.value === 'cheque' && (!due.value || due.value < '2000-01-01' || due.value > '2099-12-31'))
      );
    default:
      return !bankRef(evidence.value) || (requiresReason && reason.value.trim().length < 4);
  }
});
const allocated = computed(() => {
  if (badAmount.value) return null;
  const limit = minor(props.book.balance.office.available),
    amt = minor(n.value);
  const office = limit < amt ? limit : amt;
  return [String(office), String(amt - office)];
});
let retry = null;
function commit() {
  if (invalid.value) return;
  if (type === 'pay' && !review.value) {
    review.value = true;
    return;
  }
  const common = { quoteId: posted?.quoteId, quoteSha: posted?.quoteSha, expectedSeq: requestSeq };
  let body, path;
  if (type === 'quote') {
    path = 'fees/calculate';
    body = { ...head, scheme: scheme.value, units: scheme.value === 'study' ? 1 : units.value };
  } else if (type === 'post') {
    path = 'fees/post';
    body = {
      ...head,
      quoteId: props.q.quoteId,
      quoteSha: props.q.quoteSha,
      confirmTraining: true,
      expectedSeq: requestSeq,
    };
  } else if (type === 'pay') {
    path = 'payments';
    body = { ...common, amountMinor: n.value, method: method.value };
    if (method.value !== 'cash') body.instrument = instrument.value.trim().toUpperCase();
    if (method.value === 'cheque') body.due = due.value;
  } else {
    path = `payments/${entry.paymentId}/events`;
    body = { ...common, action: type, version: entry.version, evidence: evidence.value.trim().toUpperCase() };
    if (requiresReason) body.reason = reason.value.trim();
  }
  const intent = JSON.stringify([path, body]);
  if (retry?.intent !== intent) retry = { intent, requestKey: key() };
  emit('commit', { path, body, requestKey: retry.requestKey });
}
function close() {
  if (!s.commandPending) emit('close');
}
</script>
<template>
  <Modal :title="title" :width="560" :fixed="s.commandPending" @close="close">
    <div class="money-form" :data-money-dialog="type">
      <div class="f-confirm-top">
        <bdi dir="ltr">{{ s.file.ref }}</bdi
        ><span>تدريب فقط</span>
      </div>
      <template v-if="kind === 'quote'">
        <div class="q-context">
          <b>الإصدار {{ s.act.ordinal }} من العقد</b
          ><span
            ><bdi dir="ltr">{{ fmt(basis) }}</bdi> دج</span
          ><span
            ><bdi>{{ date || 'تاريخ غير محدد' }}</bdi></span
          >
        </div>
        <div class="scheme-choices">
          <button
            v-for="[k, label, hint] in [
              ['lab', 'تعريفة التدريب', 'سيناريو اصطناعي يسمح بترحيل تجريبي.'],
              ['study', 'مثال الدراسة §3.5', 'للمقارنة فقط. إجمالي غير متاح دون سعر الوحدة.'],
            ]"
            :aria-pressed="scheme === k"
            :data-scheme="k"
            @click="scheme = k"
            :class="{ on: scheme === k }"
          >
            <I :name="scheme === k ? 'CircleCheck' : 'CircleDashed'" /><span
              ><b>{{ label }}</b
              ><small>{{ hint }}</small></span
            >
          </button>
        </div>
        <label v-if="scheme === 'lab'" class="label"
          >عدد وحدات العمل (1 – 50)<input
            type="number"
            v-model.number="units"
            inputmode="numeric"
            name="units"
            min="1"
            max="50"
            step="1"
            dir="ltr"
        /></label>
        <p v-if="!basis || basis === '0' || !date" class="pin-warning">
          أكمل ثمن البيع وتاريخ التحرير في مسودة العقد أولًا.
        </p>
        <p v-else-if="!tariff" class="pin-warning">لا توجد تعريفة لهذا التاريخ. لا يُستبدل بتعريفة أخرى.</p>
        <div v-else-if="scheme === 'lab'" class="tariff-pick">
          <bdi>{{ tariff.reference }}</bdi
          ><span
            >سعر الوحدة: <bdi dir="ltr">{{ fmt(tariff.unitPrice) }}</bdi> دج</span
          >
        </div>
        <div v-else class="pin-warning">وحدة واحدة غير مسعّرة. لن تُحتسب بصفر.</div>
        <p class="money-hint">يُحدّد تاريخ التحرير إصدار التعريفة. كل سطر يُقرّب إلى أقرب سنتيم قبل جمعه.</p>
      </template>
      <template v-else-if="kind === 'post'">
        <div class="confirm-value">
          <span>الإجمالي التدريبي</span
          ><strong
            ><bdi dir="ltr">{{ fmt(c.totalMinor) }}</bdi> دج</strong
          >
          <p>{{ c.words.ar }}</p>
          <p dir="ltr" lang="fr">{{ c.words.fr }}</p>
        </div>
        <div class="q-context">
          <bdi>{{ c.reference }}</bdi
          ><span>الإصدار {{ c.ordinal }}</span
          ><bdi>{{ c.effectiveDate }}</bdi>
        </div>
        <div class="pin-warning">
          هذا القيد يُنشئ استحقاقًا واحدًا في المحاكاة. لن تتمكّن من حذف القيد أو تغيير ثمن البيع وتاريخ
          التحرير، حتى باستعادة إصدار أقدم.
        </div>
        <label class="f-consent"
          ><input type="checkbox" name="consent" v-model="consent" /><span
            >راجعت التقدير وأؤكد الترحيل للتدريب فقط.</span
          ></label
        >
      </template>
      <template v-else-if="kind === 'pay'">
        <template v-if="!review">
          <div class="between allow-wrap">
            <span>المتاح للتحصيل</span
            ><button class="textbtn fill-payment" @click="amount = decimal(b.available)">
              <bdi dir="ltr">{{ fmt(b.available) }}</bdi> دج · كامل المتاح
            </button>
          </div>
          <div class="pay-methods">
            <button
              v-for="([label, icon], m) in payMethods"
              :data-pay="m"
              :aria-pressed="method === m"
              :class="{ on: method === m }"
              @click="method = m"
            >
              <I :name="icon" :size="17" />{{ label }}
            </button>
          </div>
          <label class="label"
            >المبلغ بالدينار الجزائري<input
              name="amount"
              type="text"
              v-model="amount"
              dir="ltr"
              placeholder="0,00"
              data-autofocus
              maxlength="26"
              inputmode="decimal"
          /></label>
          <small v-if="amount && badAmount" class="bad"
            >أدخل مبلغًا موجبًا لا يتجاوز المتاح، بمنزلتين عشريتين على الأكثر.</small
          >
          <template v-if="method !== 'cash'">
            <label class="label"
              >{{ method === 'cheque' ? 'البنك ورقم الصك' : 'مرجع التحويل'
              }}<input
                name="instrument"
                dir="ltr"
                v-model="instrument"
                maxlength="40"
                :placeholder="method === 'cheque' ? 'SIM-CH-0081' : 'SIM-VIR-0092'"
            /></label>
            <small>مرجع تدريبي فريد من 3 إلى 40 حرفًا لاتينيًا أو رقمًا، مع / أو - أو نقطة.</small>
            <label class="label" v-if="method === 'cheque'"
              >تاريخ الاستحقاق<input
                type="date"
                name="due"
                min="2000-01-01"
                max="2099-12-31"
                v-model="due"
                dir="ltr"
            /></label>
          </template>
        </template>
        <template v-else>
          <div class="confirm-value">
            <span>{{ payMethods[method][0] }}</span
            ><strong
              ><bdi dir="ltr">{{ fmt(n) }}</bdi> دج</strong
            >
            <p v-if="method !== 'cash'">
              <bdi>{{ instrument.toUpperCase() }}</bdi>
            </p>
            <p v-if="method === 'cheque'">
              الاستحقاق: <bdi>{{ due }}</bdi>
            </p>
          </div>
          <div class="q-context" v-if="allocated">
            <span
              >للمكتب <bdi>{{ fmt(allocated[0]) }}</bdi></span
            ><span
              >للغير <bdi>{{ fmt(allocated[1]) }}</bdi></span
            >
          </div>
          <small
            >يُخصَّص المبلغ للمكتب أولًا في هذه المحاكاة ثم للغير. لا يتغيّر هذا التوزيع عند التسوية أو
            العكس.</small
          >
        </template>
        <div class="money-note" :class="{ waiting: method !== 'cash' }">
          {{
            method === 'cash'
              ? 'يُضاف النقد مباشرةً إلى صافي المسدّد ويصدر وصل بعد التأكيد.'
              : 'تُحجز القيمة وتبقى معلّقة حتى التسوية. لا يصدر وصل عند الإدخال.'
          }}
        </div>
      </template>
      <template v-else-if="entry">
        <div class="confirm-value">
          <span>{{ payMethods[entry.method][0] }} · {{ paymentStates[entry.state] }}</span
          ><strong
            ><bdi dir="ltr">{{ fmt(entry.amountMinor) }}</bdi> دج</strong
          ><bdi v-if="entry.instrument">{{ entry.instrument }}</bdi
          ><bdi v-if="entry.receiptNo">{{ entry.receiptNo }}</bdi>
        </div>
        <template v-if="kind === 'detail'">
          <div class="q-context">
            <span
              >للمكتب <bdi>{{ fmt(entry.officeMinor) }}</bdi></span
            ><span
              >للغير <bdi>{{ fmt(entry.thirdMinor) }}</bdi></span
            >
          </div>
          <article class="history-pay" v-for="h in entry.history" :key="h.version">
            <b>{{ h.version }} · {{ movements[h.kind] }} · {{ paymentStates[h.state] }}</b
            ><span>{{ s.person(h.by) }} · {{ stampTime(h.at) }}</span>
            <p>
              الأثر:
              <bdi dir="ltr"
                >{{ h.delta.startsWith('-') ? '− ' : '' }}{{ fmt(h.delta.replace('-', '')) }}</bdi
              >
              دج
            </p>
            <p v-if="h.evidence">
              مرجع الإثبات: <bdi>{{ h.evidence }}</bdi>
            </p>
            <p v-if="h.reason">{{ h.reason }}</p>
            <bdi v-if="h.receiptNo">{{ h.receiptNo }}</bdi
            ><code class="trace-code">{{ h.sha }}</code>
          </article>
        </template>
        <template v-else>
          <div class="money-note" :class="{ waiting: requiresReason }">
            {{
              kind === 'settle'
                ? 'تؤكّد التسوية وصول المبلغ وتصدر وصلًا تدريبيًا.'
                : kind === 'reject'
                  ? 'يتحرّر المبلغ المحجوز بلا تسديد. لا يمكن إعادة استعمال المرجع.'
                  : 'سيُضاف قيد مقابل بكامل القيمة ويعود المبلغ إلى الرصيد المتبقّي دون حذف الوصل الأصلي.'
            }}
          </div>
          <label class="label"
            >مرجع الإثبات التدريبي<input
              name="evidence"
              v-model="evidence"
              dir="ltr"
              maxlength="40"
              data-autofocus
              placeholder="SIM-2026-45"
          /></label>
          <small>مرجع اصطناعي من 3 إلى 40 حرفًا لاتينيًا أو رقمًا. ليس إثباتًا مصرفيًا.</small>
          <label v-if="requiresReason" class="label"
            >{{ kind === 'reject' ? 'سبب الرفض' : 'سبب العكس'
            }}<input
              name="reason"
              v-model="reason"
              minlength="4"
              maxlength="180"
              placeholder="اكتب السبب بوضوح"
          /></label>
        </template>
      </template>
      <p v-if="notice || outdated" role="alert" class="pin-warning">
        {{ outdated ? 'تغيّرت البطاقة أو المراجعة. أغلق النافذة وراجع آخر حركة.' : notice }}
      </p>
    </div>
    <template #footer>
      <button
        v-if="kind !== 'detail'"
        :class="['btn', requiresReason ? 'danger' : 'solid', 'commit-money']"
        :disabled="invalid"
        @click="commit"
      >
        <I v-if="s.busy" name="LoaderCircle" class="spin" :size="16" />{{
          kind === 'pay' && !review ? 'مراجعة الدفعة' : button
        }}
      </button>
      <button v-if="kind === 'pay' && review" class="btn" :disabled="s.busy > 0" @click="review = false">
        تعديل
      </button>
      <button class="textbtn push" @click="close" :disabled="s.busy > 0">
        {{ kind === 'detail' ? 'إغلاق' : 'إلغاء' }}
      </button>
    </template>
  </Modal>
</template>
