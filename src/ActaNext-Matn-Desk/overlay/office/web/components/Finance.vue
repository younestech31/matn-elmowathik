<script setup>
import { computed, ref, watch, onBeforeUnmount, nextTick } from 'vue';
import { useDesk } from '../store';
import { get, send } from '../api';
import { matches, fmtDay, people, fileTitle, ar } from '../common';
import {
  day,
  fmt,
  sums,
  pct,
  summands,
  badgeOf,
  badges,
  saveTable,
  parseAmount,
  formula,
} from '../funds.mjs';
import Register from './Register.vue';
import LedgerArt from './LedgerArt.vue';
const s = useDesk(),
  data = ref(null),
  loading = ref(false),
  failure = ref(''),
  query = ref(''),
  filter = ref('all'),
  page = ref(1),
  popup = ref(''),
  term = ref(''),
  amount = ref('8500000,00'),
  words = ref(null),
  version = ref('lab.b'),
  copied = ref('');
let ticket = 0;
const scope = s.scope,
  active = () => s.scope === scope && !s.switching && !s.reader;
async function refresh() {
  if (!active()) return;
  const id = ++ticket;
  loading.value = true;
  failure.value = '';
  try {
    const view = await get('finance');
    if (active() && id === ticket) data.value = view;
  } catch (e) {
    if (id === ticket && active()) {
      failure.value = e.message;
      data.value = null;
      s.error(e);
    }
  } finally {
    if (id === ticket) loading.value = false;
  }
}
watch(() => s.files, refresh, { immediate: true });
onBeforeUnmount(() => ticket++);
const rows = computed(() => {
  const index = new Map((data.value?.items || []).map((t) => [t.id, t]));
  return s.active
    .filter((f) => f.act)
    .map((f) => {
      const state = index.get(f.id);
      return { f, state, badge: badgeOf(state) };
    })
    .sort((a, b) => Number(!!b.state?.posted) - Number(!!a.state?.posted));
});
const posted = computed(() => rows.value.filter((x) => x.state?.posted)),
  total = computed(() => sums(rows.value)),
  share = computed(() => pct(total.value.paid, total.value.total)),
  segments = computed(() => {
    let n = 0;
    return summands.map(([key]) => {
      const w = pct(total.value[key], total.value.total);
      const obj = { key, w, offset: n };
      n += w;
      return obj;
    });
  });
const alerts = computed(() =>
  rows.value
    .flatMap(({ f, state }) => (state?.cheques || []).map((p) => ({ ...p, f })))
    .sort((a, b) => a.due.localeCompare(b.due)),
);
const today = computed(() => day(s.now));
const tone = (t) => (t < today.value ? 'late' : t === today.value ? 'today' : '');
const filtered = computed(() =>
  rows.value.filter(
    ({ f, badge, state }) =>
      (filter.value === 'all' || badge === filter.value) &&
      (matches(f, query.value) || state?.cheques.some((x) => ar(x.instrument).includes(ar(query.value)))),
  ),
);
const perPage = 6,
  numPages = computed(() => Math.max(1, Math.ceil(filtered.value.length / perPage)));
watch([filter, query, rows], () => (page.value = 1));
const pageRows = computed(() => filtered.value.slice((page.value - 1) * perPage, page.value * perPage));
const choices = computed(() =>
  rows.value.filter(
    ({ f, state }) =>
      (popup.value === 'quote' ? !state?.posted : state?.posted && state.amounts.available !== '0') &&
      matches(f, term.value),
  ),
);
function chooser(kind) {
  term.value = '';
  popup.value = kind;
}
async function openFile(f, intent = '') {
  popup.value = '';
  s.moneyIntent = intent ? { id: f.id, action: intent } : null;
  if (!(await s.go('file', f.id, 'money'))) s.moneyIntent = null;
}
const amountMinor = computed(() => parseAmount(amount.value));
watch(amount, () => {
  words.value = null;
  copied.value = '';
});
async function convert() {
  const n = amountMinor.value;
  if (!n) return;
  await s.task(async () => {
    const result = await send('finance/words', { amountMinor: n });
    if (active() && n === amountMinor.value) words.value = result.words;
  });
}
async function copyText(language) {
  const v = words.value[language];
  try {
    await navigator.clipboard.writeText(v);
    copied.value = language;
  } catch {
    const node = document.querySelector('.french-' + language);
    if (node) {
      const r = document.createRange();
      r.selectNodeContents(node);
      const sel = window.getSelection();
      sel.removeAllRanges();
      sel.addRange(r);
      s.notify('حُدّد النص، اختر نسخ من المتصفح.', 'info');
    }
  }
}
const current = computed(() => data.value?.catalog.find((x) => x.spec.id === version.value));
const tariffs = computed(() => [...data.value.catalog].sort((a, b) => a.spec.id.localeCompare(b.spec.id)));
function documentFocus() {
  document.querySelector('.account-list')?.scrollIntoView({ block: 'start' });
}
function pageMove(n) {
  page.value += n;
  nextTick(() =>
    document.querySelector('.account-list')?.scrollIntoView({ block: 'start', behavior: 'smooth' }),
  );
}
</script>
<template>
  <section class="desk-body funds-board">
    <header class="funds-top">
      <div>
        <div class="flex allow-wrap">
          <h1>المصاريف والتحصيل</h1>
          <span class="training-tag"><I name="FlaskConical" :size="14" /> تدريب فقط</span>
        </div>
        <p>ملفات البيع النشطة في {{ s.user.officeLabel }} · المبالغ بالدينار الجزائري</p>
      </div>
      <div class="actions" v-if="s.writer">
        <button class="btn start-quote" :disabled="!data || loading" @click="chooser('quote')">
          <I name="Calculator" :size="18" /> حساب المصاريف
        </button>
        <button class="btn solid start-pay" :disabled="!data || loading" @click="chooser('pay')">
          <I name="Plus" /> تسجيل دفعة
        </button>
      </div>
      <button class="btn" v-else @click="popup = 'rules'" :disabled="!data">
        <I name="BookOpen" />التعريفات
      </button>
    </header>
    <Empty v-if="failure" icon="CloudOff" :text="failure"
      ><button class="btn" @click="refresh">إعادة المحاولة</button></Empty
    >
    <div v-else-if="!data" class="notice"><I class="spin" name="LoaderCircle" />قراءة البطاقات…</div>
    <template v-else>
      <div class="funds-grid fmetrics" :class="{ mutedcalc: loading }">
        <article class="outstanding-card">
          <LedgerArt />
          <div class="f-overline"><I name="Wallet" :size="19" /> إجمالي المتبقّي</div>
          <div class="amount-hero">
            <bdi dir="ltr">{{ fmt(total.outstanding) }}</bdi
            ><small>دج</small>
          </div>
          <div class="amount-split">
            <div
              v-for="[k, label] in [
                ['office', 'للمكتب'],
                ['third', 'لحساب الغير'],
              ]"
              :key="k"
            >
              <span>{{ label }}</span
              ><bdi dir="ltr">{{ fmt(sums(rows, k).outstanding) }}</bdi>
            </div>
          </div>
        </article>
        <article class="panel collection-card">
          <div class="block-title">
            <h2>حالة التحصيل</h2>
            <span class="posted-n">مرحّلة: {{ posted.length }}</span>
          </div>
          <div class="f-chart">
            <div class="donut" role="img" :aria-label="`نسبة المسدّد ${share}%`">
              <svg viewBox="0 0 100 100" aria-hidden="true">
                <circle cx="50" cy="50" r="42" stroke="#edf2f3" />
                <circle
                  v-for="{ key, w, offset } in segments"
                  :key="key"
                  cx="50"
                  cy="50"
                  r="42"
                  pathLength="100"
                  :class="key"
                  :stroke-dasharray="`${w > 0 ? Math.max(w - 0.65, 0.05) : 0} 100`"
                  :stroke-dashoffset="-offset"
                />
              </svg>
              <div>
                <bdi dir="ltr">{{ Math.round(share) }}<small>%</small></bdi
                ><span>مُسدّد</span>
              </div>
            </div>
            <div class="f-key">
              <div v-for="[k, name, color] in summands" :key="k">
                <span><i :class="color"></i>{{ name }}</span
                ><bdi dir="ltr">{{ fmt(total[k]) }}</bdi>
              </div>
            </div>
          </div>
        </article>
      </div>
      <div class="funds-grid funds-lower">
        <article class="account-list panel">
          <div class="block-title">
            <div class="flex">
              <h2>بطاقات الملفات</h2>
              <span class="num">{{ rows.length }}</span>
            </div>
            <div class="text-search">
              <I name="Search" :size="17" /><input
                v-model="query"
                aria-label="بحث البطاقات"
                type="search"
                placeholder="رقم الملف أو اسم الطرف"
              />
            </div>
          </div>
          <div class="f-filters">
            <button
              v-for="(label, k) in {
                all: 'الكل',
                open: 'مفتوح',
                pending: 'معلّق',
                settled: 'مسدّد',
                ready: 'دون ترحيل',
              }"
              :key="k"
              :data-bucket="k"
              :aria-pressed="filter === k"
              :class="{ on: filter === k }"
              @click="filter = k"
            >
              {{ label }}
            </button>
            <button
              class="export-money"
              @click="saveTable(filtered, s.user.office)"
              :disabled="!filtered.length"
              title="تصدير نتائج البحث CSV"
            >
              <I name="Download" :size="16" /><span>تصدير</span>
            </button>
          </div>
          <div class="f-row f-labels">
            <span>الملف والأطراف</span><span>الحالة</span><span>المسدّد</span><span>المتبقّي</span><span />
          </div>
          <button
            class="f-row receipt-row"
            v-for="{ f, badge, state } in pageRows"
            :data-ref="f.ref"
            :key="f.id"
            @click="openFile(f)"
          >
            <div class="flex">
              <FileMark :type="f.form.type" /><span
                ><bdi dir="ltr">{{ f.ref }}</bdi
                ><small :title="people(f)">{{ people(f) }}</small></span
              >
            </div>
            <span :class="['money-status', badge]">{{ badges[badge] }}</span>
            <bdi dir="ltr" class="row-paid" :class="{ absent: !state?.posted }">{{
              fmt(state?.posted ? state.amounts.paid : null)
            }}</bdi>
            <bdi dir="ltr" class="row-due" :class="{ absent: !state?.posted }">{{
              fmt(state?.posted ? state.amounts.outstanding : null)
            }}</bdi>
            <I name="ChevronLeft" :size="17" />
          </button>
          <Empty
            v-if="!pageRows.length"
            icon="FileSearch"
            text="لا توجد بطاقات مطابقة"
            sub="تظهر هنا الملفات النشطة التي لها عقد محفوظ."
          />
          <footer v-if="pageRows.length" class="f-pages">
            <small
              >عرض {{ (page - 1) * perPage + 1 }} – {{ Math.min(filtered.length, page * perPage) }} من
              {{ filtered.length }}</small
            ><button class="iconbtn" :disabled="page === 1" @click="pageMove(-1)" aria-label="الصفحة السابقة">
              <I name="ChevronRight" :size="17" /></button
            ><span dir="ltr">{{ page }} / {{ numPages }}</span
            ><button
              class="iconbtn"
              :disabled="page === numPages"
              @click="pageMove(1)"
              aria-label="الصفحة التالية"
            >
              <I name="ChevronLeft" :size="17" />
            </button>
          </footer>
        </article>
        <aside class="f-aside">
          <article class="panel due-box">
            <div class="block-title">
              <div class="flex">
                <I name="CalendarClock" />
                <h2>استحقاق الصكوك</h2>
              </div>
              <span class="num">{{ alerts.length }}</span>
            </div>
            <button
              v-for="p in alerts"
              :key="p.instrument"
              :class="['due-item', tone(p.due)]"
              @click="openFile(p.f, 'payments')"
            >
              <div class="cal-block">
                <b>{{ Number(p.due.slice(-2)) }}</b
                ><span>{{ fmtDay(p.due, 'short').replace(/[\d\s]+/g, '') }}</span>
              </div>
              <div class="due-detail">
                <bdi dir="ltr">{{ p.f.ref }}</bdi
                ><small
                  ><bdi dir="ltr">{{ p.instrument }}</bdi></small
                >
              </div>
              <div class="due-sum">
                <bdi dir="ltr">{{ fmt(p.amountMinor) }}</bdi
                ><small>{{ tone(p.due) === 'late' ? 'متأخر' : tone(p.due) ? 'اليوم' : p.due }}</small>
              </div>
            </button>
            <div v-if="!alerts.length" class="money-note">لا صكوك معلّقة ضمن الملفات النشطة.</div>
            <button
              v-else
              class="f-more"
              @click="
                filter = 'pending';
                query = '';
                documentFocus();
              "
            >
              عرض البطاقات المعلّقة <I name="ArrowLeft" :size="15" />
            </button>
          </article>
          <article class="panel quick-finance">
            <h2>أدوات مالية</h2>
            <button class="shortcut to-register" @click="chooser('register')">
              <i><I name="BookOpen" /></i
              ><span><b>دفتر التحصيل</b><small>صافي التسويات حسب الفترة والوسيلة</small></span
              ><I name="ChevronLeft" :size="17" />
            </button>
            <button class="shortcut to-words" @click="chooser('words')">
              <i><I name="Languages" /></i><span><b>المبلغ بالحروف</b><small>العربية والفرنسية</small></span
              ><I name="ChevronLeft" :size="17" />
            </button>
            <button class="shortcut to-rules" @click="chooser('rules')">
              <i><I name="Scale" /></i
              ><span><b>التعريفات والتواريخ</b><small>إصدارات المحاكاة وحدودها</small></span
              ><I name="ChevronLeft" :size="17" />
            </button>
          </article>
          <p class="f-caution">
            <I name="ShieldCheck" :size="17" />الحسابات للتدريب فقط. لا تُعتمد تعريفةً ولا إثباتًا للدفع.
          </p>
        </aside>
      </div>
      <Register v-if="popup === 'register'" @close="popup = ''" />
      <Modal
        v-if="popup === 'pay' || popup === 'quote'"
        :title="popup === 'pay' ? 'تسجيل دفعة · اختر الملف' : 'حساب المصاريف · اختر العقد'"
        :width="620"
        @close="popup = ''"
      >
        <div class="f-choose">
          <p>
            {{
              popup === 'pay'
                ? 'بطاقات مرحّلة يتوفر فيها رصيد خارج المبالغ المعلّقة.'
                : 'عقود محفوظة لم يُرحّل تقديرها بعد. يُقرأ الثمن والتاريخ من المراجعة الحالية.'
            }}
          </p>
          <div class="text-search">
            <I name="Search" /><input
              v-model="term"
              data-autofocus
              type="search"
              placeholder="ابحث عن ملف أو طرف"
            />
          </div>
          <button
            class="hit"
            v-for="row in choices"
            :key="row.f.id"
            :data-choice="row.f.ref"
            @click="openFile(row.f, popup)"
          >
            <FileMark :type="row.f.form.type" /><span
              ><b>{{ fileTitle(row.f) }}</b
              ><small>{{ people(row.f) }}</small></span
            >
            <div>
              <bdi dir="ltr">{{ row.f.ref }}</bdi
              ><small v-if="popup === 'pay'"
                ><bdi dir="ltr">{{ fmt(row.state.amounts.available) }}</bdi> دج</small
              >
            </div>
            <I name="ChevronLeft" :size="16" />
          </button>
          <Empty
            v-if="!choices.length"
            text="لا يوجد ملف مناسب"
            :sub="
              popup === 'pay'
                ? 'رحّل تقديرًا مكتملًا قبل التحصيل، أو راجع الأدوات المعلّقة.'
                : 'أنشئ عقدًا أولًا أو عدّل عبارة البحث.'
            "
          />
        </div>
      </Modal>
      <Modal v-if="popup === 'words'" title="المبلغ بالحروف" :width="600" @close="popup = ''">
        <form class="words-form" @submit.prevent="convert">
          <label class="label"
            >المبلغ بالدينار الجزائري<input
              dir="ltr"
              data-autofocus
              v-model="amount"
              inputmode="decimal"
              placeholder="0,00"
              maxlength="30"
          /></label>
          <small class="bad" v-if="!amountMinor">اكتب مبلغًا صحيحًا، بمنزلتين عشريتين على الأكثر.</small>
          <button class="btn solid" @click.prevent="convert" :disabled="!amountMinor || s.busy">
            <I name="Languages" />تحويل إلى حروف
          </button>
        </form>
        <div v-if="words" class="words-out">
          <div v-for="lang of ['ar', 'fr']" :key="lang">
            <div class="between">
              <strong>{{ lang === 'ar' ? 'بالعربية' : 'En français' }}</strong
              ><button class="textbtn" @click="copyText(lang)">
                <I :name="copied === lang ? 'Check' : 'Copy'" :size="15" />{{
                  copied === lang ? 'نُسخ' : 'نسخ'
                }}
              </button>
            </div>
            <p :class="'french-' + lang" :dir="lang === 'ar' ? 'rtl' : 'ltr'" :lang="lang">
              {{ words[lang] }}
            </p>
          </div>
        </div>
        <p class="f-caution">العملة: دينار وسنتيم. كتابة تدريبية تُراجع لغويًا قبل أي استعمال مهني.</p>
      </Modal>
      <Modal v-if="popup === 'rules'" title="التعريفات والتواريخ" :width="665" @close="popup = ''">
        <div class="version-choices">
          <button
            v-for="{ spec: r } of tariffs"
            :key="r.id"
            :class="{ on: r.id === version }"
            @click="version = r.id"
          >
            <bdi dir="ltr">{{ r.reference }}</bdi>
          </button>
        </div>
        <div class="tariff-info" v-if="current">
          <p>
            {{
              current.spec.scheme === 'lab'
                ? 'إعدادات مصطنعة للبيع، وليست أحكامًا قانونية.'
                : 'مثال الدراسة §3.5 فقط. سعر الوحدة مجهول، والترحيل ممنوع.'
            }}
          </p>
          <p>
            من <bdi>{{ current.spec.validFrom }}</bdi> إلى ما قبل <bdi>{{ current.spec.validTo }}</bdi> ·
            تاريخ التحرير
          </p>
          <div v-for="l of current.spec.lines" :key="l.code" class="tariff-line">
            <b>{{ l.label.ar }}</b
            ><span
              >{{ l.op === 'flat' ? fmt(l.amount) + ' دج' : formula({ ...l, units: 1 })
              }}<small v-if="l.tiers">أول {{ fmt(l.tiers[0].to) }} دج ثم الجزء الزائد</small
              ><small v-if="l.floor || l.cap"
                >{{ l.floor ? 'أدنى' : 'سقف' }} {{ fmt(l.floor || l.cap) }} دج</small
              ></span
            >
          </div>
          <div class="money-note">
            التقريب عند نصف السنتيم إلى الأعلى في نهاية كل سطر، قبل تطبيق الحدّ. الرسم التابع على الأتعاب بعد
            ضبطها.
          </div>
          <code>{{ current.sha }}</code>
        </div>
      </Modal>
    </template>
  </section>
</template>
