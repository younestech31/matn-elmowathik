<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch, nextTick } from 'vue';
import { get, send, getBlob } from '../api';
import { finance, tools } from '../link/transfer.js';
import { useDesk } from '../store';
import { people, stampTime } from '../common';
import { fmt, pct, parseAmount, paymentStates, movements, payMethods, exportJson } from '../funds.mjs';
import QuotePane from './QuotePane.vue';
import MoneyDialog from './MoneyDialog.vue';
import MoneySlip from './MoneySlip.vue';
const s = useDesk();
const book = ref(null),
  loading = ref(false),
  failure = ref(''),
  mode = ref(''),
  option = ref(''),
  payment = ref(null),
  popup = ref(''),
  notice = ref(''),
  slip = ref(null);
const aid = s.act.id,
  root = `acts/${aid}/`,
  scope = s.scope,
  login = s.user.login;
const current = () => s.scope === scope && login === s.user?.login && s.tab === 'money' && s.act?.id === aid;
let request = 0,
  sending = false,
  disposed = false,
  hadPost = !!s.file.moneyLocked;
const posted = computed(() => book.value?.posted),
  balance = computed(() => book.value?.balance.total);
const outdated = computed(
  () =>
    book.value?.head.revisionId !== s.act?.revisionId ||
    book.value?.head.contentSha256 !== s.act?.contentSha256 ||
    s.dirty ||
    s.saving,
);
const writable = computed(() => s.writer && !s.file.archived && !outdated.value && !loading.value);
const pendingCount = computed(() => book.value?.summary.pending || 0);
const activeQuote = computed(() => book.value?.quotes.find((x) => x.quoteId === option.value));
const sorted = computed(() =>
  [...(book.value?.payments || [])].sort(
    (a, b) => Number(b.state === 'pending') - Number(a.state === 'pending') || b.seq - a.seq,
  ),
);
const lines = computed(() => {
  const list = [];
  if (!book.value) return list;
  for (const q of book.value.quotes)
    list.push({
      ...q,
      title: 'تقدير · ' + q.calculation.reference,
      icon: 'Calculator',
      amount: q.calculation.totalMinor,
      suffix: 'تقدير',
      link: q.quoteId,
    });
  if (posted.value) {
    const q = posted.value;
    list.push({
      seq: q.postedSeq,
      at: q.postedAt,
      by: q.postedBy,
      title: 'ترحيل التقدير',
      icon: 'Lock',
      amount: q.calculation.totalMinor,
      suffix: 'استحقاق',
      link: q.quoteId,
    });
  }
  for (const p of book.value.payments)
    for (const h of p.history)
      list.push({
        ...h,
        title: movements[h.kind] + ' · ' + payMethods[h.method][0],
        icon: payMethods[h.method][1],
        amount: h.amountMinor,
        suffix: h.delta === '0' ? 'دون أثر' : h.kind === 'reverse' ? 'عكس' : 'تسديد',
      });
  return list.sort((a, b) => b.seq - a.seq);
});
const selected = computed(() => activeQuote.value || posted.value);
const field = (k) => s.file.document.fields.find((f) => f.id === k)?.value;
const basis = computed(() => parseAmount(field('price')));
const date = computed(() => field('date'));
const locked = computed(() => !!posted.value && s.act?.revisionId !== posted.value.calculation.revisionId);
const settled = computed(() => balance.value?.outstanding === '0');
const cut = computed(() => pct(balance.value.paid, balance.value.total));
function open(kind, item = null) {
  payment.value = item;
  popup.value = kind;
  notice.value = '';
}
function select(id) {
  option.value = id;
  mode.value = 'quote';
}
async function download() {
  if (!current() || s.switching || s.busy || loading.value) return;
  await s.task(async () => {
    const file = await get(root + 'finance/export');
    if (disposed || !current() || s.switching) return;
    if (file.ledger.last !== book.value?.last || file.actId !== aid) {
      await load();
      if (current() && !disposed) s.notify('تغيّر السجل. راجع أحدث حركة قبل التصدير.', 'info');
      return;
    }
    exportJson(file, `SIM-${file.office}-${file.ref}-ledger-${file.ledger.seq}`);
  });
}
async function openCenter(fromSlip = false) {
  if (
    !current() ||
    disposed ||
    s.busy ||
    s.loading ||
    s.switching ||
    !book.value?.seq ||
    loading.value ||
    s.wordBusy ||
    tools.current
  )
    return;
  const shown = fromSlip === true ? slip.value : null;
  if (fromSlip === true && !shown) return;
  const path = shown?.path.slice((root + 'finance/prints/').length).split('/');
  const seq = shown ? Number(path[0]) : book.value.seq;
  const kind = shown ? path[1] : 'card';
  const last = book.value.last,
    postedHere = !!posted.value;
  const valid = () =>
    !disposed &&
    current() &&
    !s.switching &&
    !s.loading &&
    (!shown || shown === slip.value) &&
    !tools.current;
  const unchanged = (file) =>
    file.ledger.last === last &&
    file.actId === aid &&
    book.value?.last === last &&
    !!file.ledger.posted === postedHere;
  if (!['receipt', 'card'].includes(kind) || !Number.isSafeInteger(seq) || seq < 1 || seq > book.value.seq)
    return;
  const stale = async () => {
    if (valid()) {
      slip.value = null;
      await load();
      if (!disposed && current()) s.notify('تغيّر السجل أثناء النقل. راجع أحدث حركة ثم أعِد الطلب.', 'info');
    }
  };
  await s.task(async () => {
    try {
      const file = await get(root + 'finance/export');
      if (!valid()) return;
      if (
        !unchanged(file) ||
        (shown && (shown.entrySha !== file.entries?.[seq - 1]?.sha || shown.view.ref !== file.ref))
      )
        return stale();
      let word = null;
      if (postedHere) {
        word = await getBlob(root + `finance/prints/${seq}/${kind}/docx`);
        if (!valid()) return;
        const after = await get(root + 'finance/export');
        if (!valid()) return;
        if (!unchanged(after) || after.sha !== file.sha) return stale();
      }
      if (valid() && finance(s, file, word, seq, kind) && shown) slip.value = null;
    } catch (e) {
      if (!valid()) return;
      slip.value = null;
      if ([401, 403, 404].includes(e.status)) {
        failure.value = 'لا يوجد إذن سارٍ لقراءة هذه البطاقة. راجع الحساب قبل إعادة المحاولة.';
        book.value = null;
      }
      throw e;
    }
  });
}
async function load(initial = false, preferred = null) {
  const ticket = ++request;
  loading.value = true;
  failure.value = '';
  try {
    const value = await get(root + 'finance');
    if (disposed || ticket !== request || !current()) return;
    book.value = value;
    if (!mode.value) mode.value = value.posted ? 'pay' : 'quote';
    if (preferred) option.value = preferred;
    if (!value.quotes.some((q) => q.quoteId === option.value))
      option.value = value.posted?.quoteId || value.quotes[0]?.quoteId || '';
    if (!!value.posted !== hadPost) {
      s.log = [];
      s.redo = [];
      hadPost = !!value.posted;
    }
    if (s.file) s.file.moneyLocked = hadPost;
    if (initial && s.moneyIntent?.id === s.file.id) {
      const intent = s.moneyIntent.action;
      s.moneyIntent = null;
      if (intent === 'payments') mode.value = 'pay';
      else if (
        s.writer &&
        !s.file.archived &&
        !outdated.value &&
        ((intent === 'pay' && value.posted && value.balance.total.available !== '0') ||
          (intent === 'quote' && !value.posted))
      )
        open(intent);
    }
  } catch (e) {
    if (!disposed && ticket === request && current()) {
      failure.value = e.message;
      book.value = null;
      s.error(e);
    }
  } finally {
    if (ticket === request) loading.value = false;
  }
}
onMounted(() => {
  load(true);
  nextTick(() => {
    const h = document.querySelector('.file-tabs .on');
    if (h && h.getBoundingClientRect().left < 0) h.scrollIntoView({ block: 'nearest', inline: 'center' });
  });
});
watch(
  () => s.file,
  (f) => {
    if (f && current() && !sending) load();
  },
);
onBeforeUnmount(() => {
  disposed = true;
  request++;
});
async function preview(seq, kind = 'receipt') {
  if (!current() || s.switching || s.busy) return;
  await s.task(async () => {
    const path = root + `finance/prints/${seq}/${kind}/`;
    const data = await get(path + 'view');
    if (!disposed && current() && !s.switching) slip.value = { ...data, path };
  });
}
async function commit(action) {
  if (!current() || s.switching || s.busy || loading.value || sending || s.dirty || s.conflict) return;
  sending = true;
  notice.value = '';
  await s.task(async () => {
    s.commandPending = true;
    try {
      const response = await send(root + action.path, action.body, { requestKey: action.requestKey });
      if (disposed || !current()) return;
      const row = response.entry;
      popup.value = '';
      payment.value = null;
      mode.value = row.kind === 'quote' ? 'quote' : 'pay';
      if (row.kind === 'post') {
        s.log = [];
        s.redo = [];
      }
      const updated = await s.refreshFile();
      if (!updated || !current() || disposed) return;
      await load(false, ['post', 'quote'].includes(row.kind) ? row.data.quoteId : null);
      if (!current() || disposed || !book.value) return;
      await s.reload();
      s.notify(
        {
          quote: 'حُفظ التقدير مع مرجعه وإصداره',
          post: 'رُحّل الاستحقاق التدريبي',
          pay: row.data.receiptNo
            ? 'سُجّلت الدفعة وصدر الوصل'
            : 'حُجز المبلغ. لا يتغيّر المسدّد قبل التسوية.',
          settle: 'سُوّيت الدفعة وصدر الوصل',
          reject: 'سُجّل الرفض وتحرّر المبلغ المحجوز',
          reverse: 'أُضيف قيد عكسي وبقي الوصل الأصلي محفوظًا',
        }[row.kind],
      );
    } catch (e) {
      if (!current() || disposed) return;
      if (!e.status || e.status === 503)
        notice.value =
          'لم يتأكد الردّ. أعد المحاولة بنفس البيانات والمفتاح، أو حدّث البطاقة للتحقّق قبل أي إدخال جديد.';
      else notice.value = e.message;
      if ([401, 403, 404, 409].includes(e.status) && e.code !== 'DUPLICATE_INSTRUMENT') {
        popup.value = '';
        s.error(e);
        if (e.status !== 401) {
          await load();
          if (current() && book.value) await s.refreshFile().catch(() => {});
        }
      } else if (!popup.value) {
        s.error(e);
        await load();
      }
    } finally {
      s.commandPending = false;
    }
  });
  sending = false;
}
</script>
<template>
  <section class="finance-book">
    <div class="book-title">
      <button class="textbtn back-funds" @click="s.go('finance')">
        <I name="ArrowRight" :size="17" />لوحة المالية</button
      ><span class="training-tag"><I name="FlaskConical" :size="14" /> تدريب بلا أثر مالي</span>
      <div class="actions push" v-if="book">
        <button
          class="btn desk-finance"
          :disabled="!book.seq || loading || !!s.wordBusy || s.busy > 0"
          @click="openCenter()"
          :title="posted ? 'طباعة البطاقة ومطابقة Word مع السجل' : 'مطابقة بيانات التقدير دون طباعة'"
        >
          <I :name="posted ? 'Printer' : 'FileSearch'" :size="16" /><span>{{
            posted ? 'طباعة ومطابقة' : 'مطابقة السجل'
          }}</span>
        </button>
        <button
          class="btn book-export"
          @click="download"
          :disabled="!book.seq || loading || s.busy > 0"
          title="تصدير البطاقة والحركات بصيغة JSON للتحقق المستقل"
        >
          <I name="Download" :size="16" />البيانات
        </button>
        <button class="btn show-card" v-if="posted" @click="preview(book.seq, 'card')">
          <I name="ReceiptText" :size="16" />بطاقة الدفع
        </button>
      </div>
    </div>
    <Empty v-if="failure" icon="CloudOff" :text="failure"
      ><button class="btn" @click="load()">إعادة المحاولة</button></Empty
    >
    <div v-else-if="!book" class="notice"><I name="LoaderCircle" class="spin" />قراءة السجل المالي…</div>
    <template v-else>
      <div class="notice warning" v-if="outdated">
        <I name="TriangleAlert" />تغيّرت مراجعة العقد. حدّث الملف قبل متابعة الحساب.<button
          class="textbtn"
          @click="s.refresh()"
        >
          تحديث
        </button>
      </div>
      <div class="book-body" :class="{ mutedcalc: loading }">
        <div class="book-stack book-main">
          <article class="panel book-panel">
            <nav class="f-nav" aria-label="دفتر العقد">
              <button v-if="posted" :class="{ on: mode === 'pay' }" data-book="pay" @click="mode = 'pay'">
                <I name="Wallet" :size="17" />الدفعات<span v-if="pendingCount">{{ pendingCount }}</span>
              </button>
              <button :class="{ on: mode === 'quote' }" data-book="quote" @click="mode = 'quote'">
                <I name="Calculator" :size="17" />المصاريف
              </button>
              <button :class="{ on: mode === 'log' }" data-book="log" @click="mode = 'log'">
                <I name="History" :size="17" />السجل
              </button>
            </nav>
            <div class="payments" v-if="mode === 'pay' && posted">
              <div class="between allow-wrap">
                <h2>
                  دفعات الملف <span class="num">{{ book.payments.length }}</span>
                </h2>
                <button
                  class="btn solid add-payment"
                  v-if="writable && balance.available !== '0'"
                  @click="open('pay')"
                >
                  <I name="Plus" />تسجيل دفعة
                </button>
              </div>
              <div class="money-note" v-if="settled"><I name="CircleCheck" />اكتمل السداد التدريبي.</div>
              <div v-else-if="pendingCount" class="money-note waiting">
                المبلغ المعلّق محجوز، ولا يُخصم من المتبقّي حتى التسوية.
              </div>
              <p v-if="s.reviewer && !s.file.archived" class="f-caution">
                يمكنك عكس دفعة مسوّاة بسبب ومرجع إثبات. إدخال الدفعات وتسويتها للكاتب.
              </p>
              <div
                class="payment-row"
                v-for="p in sorted"
                :key="p.paymentId"
                :data-method="p.method"
                :data-state="p.state"
              >
                <div class="payment-head">
                  <i class="pay-mark" :class="p.method"><I :name="payMethods[p.method][1]" /></i>
                  <div>
                    <b>{{ payMethods[p.method][0] }}</b>
                    <bdi class="instrument" v-if="p.instrument">{{ p.instrument }}</bdi>
                    <small>{{ s.person(p.origin) }} · {{ stampTime(p.history[0].at) }}</small>
                  </div>
                  <div class="pt-value">
                    <bdi dir="ltr">{{ fmt(p.amountMinor) }}</bdi> دج<span
                      :class="['money-status', p.state]"
                      >{{ paymentStates[p.state] }}</span
                    >
                  </div>
                </div>
                <div class="pt-notes" v-if="p.due || p.reason || p.evidence">
                  <span v-if="p.due"
                    >استحقاق الصك: <bdi>{{ p.due }}</bdi></span
                  ><span v-if="p.evidence"
                    >مرجع الإثبات: <bdi>{{ p.evidence }}</bdi></span
                  ><span v-if="p.reason">السبب: {{ p.reason }}</span>
                </div>
                <div class="payment-actions">
                  <button
                    v-if="p.state === 'pending' && writable"
                    class="btn softgreen settle"
                    @click="open('settle', p)"
                  >
                    <I name="Check" :size="16" />تسوية
                  </button>
                  <button
                    v-if="p.state === 'pending' && writable"
                    class="btn red-f reject"
                    @click="open('reject', p)"
                  >
                    رفض
                  </button>
                  <template v-for="h of p.history" :key="h.seq"
                    ><button
                      v-if="h.receiptNo"
                      :class="['btn view-slip', h.state]"
                      :data-origin-movement="h.seq"
                      @click="preview(h.seq)"
                    >
                      <I name="ReceiptText" :size="16" />{{
                        h.against ? 'إشعار العكس' : p.state === 'reversed' ? 'الوصل الأصلي' : 'عرض الوصل'
                      }}
                    </button></template
                  >
                  <button
                    v-if="p.state === 'cleared' && s.reviewer && !s.file.archived && !outdated"
                    class="btn red-f reverse"
                    @click="open('reverse', p)"
                  >
                    <I name="RotateCcw" :size="15" />عكس التسوية
                  </button>
                  <button class="textbtn push detail-pay" @click="open('detail', p)">
                    التفاصيل<I name="ChevronLeft" :size="14" />
                  </button>
                </div>
              </div>
              <Empty
                v-if="!sorted.length"
                icon="Wallet"
                text="لم تُسجّل دفعات بعد"
                sub="يصدر الوصل بعد تحصيل النقد أو تسوية أداة معلّقة."
              />
              <p v-if="book.payments.length && s.writer" class="f-caution">
                <I name="ShieldCheck" :size="16" />عكس التسوية متاح للمراجع المستقل. لا تُحذف الحركات السابقة.
              </p>
            </div>
            <QuotePane
              v-if="mode === 'quote'"
              :book="book"
              :selected="selected"
              :writable="writable"
              @choose="select"
              @open="open"
            />
            <div class="book-log" v-if="mode === 'log'">
              <div class="block-title">
                <h2>سجل الحركات</h2>
                <span class="num">{{ lines.length }}</span>
              </div>
              <div class="log-line" v-for="line in lines" :key="line.seq">
                <span>{{ line.seq }}</span>
                <div>
                  <strong>{{ line.title }}</strong
                  ><small>{{ s.person(line.by) }} · {{ stampTime(line.at) }}</small
                  ><small v-if="line.reason">{{ line.reason }}</small>
                </div>
                <div :class="{ redText: line.kind === 'reverse' }">
                  <bdi dir="ltr">{{ line.kind === 'reverse' ? '− ' : '' }}{{ fmt(line.amount) }}</bdi
                  ><small>{{ line.suffix }}</small>
                </div>
                <button
                  v-if="line.receiptNo"
                  class="iconbtn"
                  :data-origin-movement="line.seq"
                  @click="preview(line.seq)"
                  title="معاينة المستند"
                >
                  <I name="ReceiptText" :size="17" />
                </button>
                <button
                  v-else-if="line.link"
                  class="iconbtn"
                  title="معاينة التقدير"
                  @click="select(line.link)"
                >
                  <I name="Eye" :size="17" />
                </button>
              </div>
              <Empty v-if="!lines.length" icon="History" text="لا توجد حركات مالية بعد" />
              <details class="trace-box" v-else>
                <summary>بصمة آخر حركة</summary>
                <code>{{ book.last }}</code>
                <p>
                  احتفظ بالبصمة منفصلةً وقارنها بملف «البيانات» عبر أداة التحقق المرفقة. البصمة لفحص الاتساق
                  وليست توقيعًا أو إثبات وقت.
                </p>
              </details>
            </div>
          </article>
        </div>
        <aside class="book-stack book-aside">
          <article class="panel balance-card" v-if="posted">
            <div class="balance-head">
              <div class="between"><span>المتبقّي على البطاقة</span><I name="Wallet" /></div>
              <div class="amount-hero">
                <bdi dir="ltr" data-balance="outstanding">{{ fmt(balance.outstanding) }}</bdi
                ><small>دج</small>
              </div>
              <div class="settle-bar"><i :style="{ width: cut + '%' }" /></div>
              <div class="between">
                <span>نسبة التسديد</span><bdi dir="ltr">{{ cut }}%</bdi>
              </div>
            </div>
            <div class="bnums">
              <div
                v-for="[k, label] in [
                  ['total', 'الاستحقاق'],
                  ['paid', 'صافي المسدّد'],
                  ['pending', 'معلّق ضمن المتبقّي'],
                  ['available', 'متاح للتحصيل'],
                ]"
                :key="k"
              >
                <span>{{ label }}</span
                ><bdi dir="ltr" :data-balance="k">{{ fmt(balance[k]) }}</bdi>
              </div>
            </div>
            <div class="bnums balances">
              <div
                v-for="[k, label] in [
                  ['office', 'باقي المكتب'],
                  ['third', 'باقي الغير'],
                ]"
                :key="k"
              >
                <span>{{ label }}</span
                ><bdi dir="ltr">{{ fmt(book.balance[k].outstanding) }}</bdi>
              </div>
            </div>
            <div v-if="locked" class="pin-warning">
              الترحيل مثبت على الإصدار {{ posted.calculation.ordinal }}، ولم يتغيّر الثمن أو التاريخ.
            </div>
          </article>
          <article class="panel basis-card">
            <div class="block-title">
              <h2>أساس الحساب</h2>
              <span class="ref-code">إصدار {{ s.act.ordinal }}</span>
            </div>
            <div class="who-money">
              <FileMark :type="s.file.form.type" />
              <div>
                <bdi dir="ltr">{{ s.file.ref }}</bdi
                ><small>{{ people(s.file) }}</small>
              </div>
            </div>
            <dl>
              <dt>ثمن البيع</dt>
              <dd class="basis-amount">
                <bdi dir="ltr">{{ fmt(basis) }}</bdi> دج
              </dd>
              <dt>تاريخ التحرير</dt>
              <dd>
                <bdi>{{ date || '—' }}</bdi>
              </dd>
            </dl>
            <p v-if="posted" class="f-caution">
              <I name="LockKeyhole" :size="15" />الثمن والتاريخ مقفلان بعد الترحيل.
            </p>
            <p v-else class="f-caution">تُقرأ القيم من آخر مراجعة محفوظة، لا من شاشة المصاريف.</p>
            <button
              class="textbtn jump-sale"
              @click="s.selectTab(s.editable && !posted ? 'edit' : 'preview')"
            >
              {{ s.editable && !posted ? 'تحرير العقد' : 'معاينة العقد' }}<I name="ArrowLeft" :size="15" />
            </button>
          </article>
          <p class="f-caution">
            <I name="FlaskConical" :size="17" />تعريفة تدريبية غير معتمدة. لا تسجيل مصرفي ولا تحريك لأموال
            حقيقية.
          </p>
        </aside>
      </div>
    </template>
    <MoneyDialog
      v-if="popup && book"
      :kind="popup"
      :entry="payment"
      :book="book"
      :q="selected"
      :notice="notice"
      :date="date"
      :basis="basis"
      @close="popup = ''"
      @commit="commit"
    />
    <MoneySlip v-if="slip" :value="slip" :openCenter="openCenter" @close="slip = null" />
  </section>
</template>
