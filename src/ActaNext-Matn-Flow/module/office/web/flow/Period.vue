<script setup>
import { ref, shallowRef, reactive, computed, onMounted, onBeforeUnmount, watch } from 'vue';
import { send } from '../api';
import { useDesk } from '../store';
import { day, fmt, exportJson } from '../funds.mjs';
import { download } from '../common';
import { title, checkReport, cleanError, digest } from './model';
import { validDate, adjust } from '../../domain/flow.mjs';
import { csv } from '../../domain/flow-paper.mjs';
import { workbook, xlsxType } from '../../../press/src/flow-sheet.mjs';
import Amounts from './Amounts.vue';
const p = defineProps({ valid: Function }),
  s = useDesk();
const today = day(),
  form = reactive({ kind: 'fiscal', from: today.slice(0, 7) + '-01', to: today });
const result = shallowRef(null),
  error = ref(''),
  pending = ref(false);
const fiscal = computed(() => form.kind === 'fiscal');
const choices = ['fiscal', 'registration', 'publication', 'chahr', 'nrg', 'press'];
let disposed = false,
  ticket = 0;
const same = () => p.valid() && !disposed;
onBeforeUnmount(() => {
  disposed = true;
  ticket++;
});
const query = () => ({ ...form });
watch(
  form,
  () => {
    error.value = '';
    result.value = null;
    ticket++;
    pending.value = false;
  },
  { flush: 'sync' },
);
const covers = (report) => report.rows.every((x) => s.files.some((f) => f.act === x.act && f.ref === x.ref));
function closeOut() {
  ticket++;
  result.value = null;
  pending.value = false;
  error.value = 'تغيّر نطاق التكليف. حدّث بيانات المكتب وأعد استخراج الفترة.';
}
watch(
  () => s.files,
  () => {
    if (same() && result.value && !covers(result.value)) closeOut();
  },
);
async function run(kind = 'show') {
  if (!same() || pending.value) return;
  if (kind !== 'show' && !result.value) return;
  const input = query(),
    n = ++ticket,
    prior = result.value;
  pending.value = true;
  error.value = '';
  try {
    if (
      !validDate(input.from) ||
      !validDate(input.to) ||
      input.to < input.from ||
      input.to > adjust(input.from, 365)
    ) {
      result.value = null;
      error.value = 'اختر فترة صحيحة لا تتجاوز 366 يومًا، من الأقدم إلى الأحدث.';
      return;
    }
    const report = await send('flow/period', input);
    if (!same() || n !== ticket) return;
    checkReport(report, s.user, input);
    if (!covers(report)) return closeOut();
    result.value = report;
    if (kind === 'show') return;
    if (prior.sha !== report.sha) {
      error.value = 'تغيّرت النتائج. حدّثنا العرض دون إصدار نسخة. راجع الأرقام ثم كرّر طلبك.';
      return;
    }
    const stem = `AXL-${report.office}-${report.kind}-${report.from}_${report.to}`;
    if (kind === 'json') exportJson(report, stem);
    else if (kind === 'csv')
      download(new Blob([csv(report)], { type: 'text/csv;charset=utf-8' }), stem + '.csv');
    else if (kind === 'xlsx')
      download(new Blob([workbook(report, digest)], { type: xlsxType }), stem + '.xlsx');
    else if (kind === 'print') window.print();
  } catch (e) {
    if (!same() || n !== ticket) return;
    if (e.status === 401) s.error(e);
    else {
      result.value = null;
      error.value = cleanError(e);
    }
  } finally {
    if (n === ticket) pending.value = false;
  }
}
function set(k) {
  form.kind = k;
  run();
}
onMounted(() => run());
</script>
<template>
  <section class="fl-period fl-stack">
    <header class="fl-top">
      <div>
        <div class="fl-inline">
          <h1>سجلات الفترة</h1>
          <span class="training-tag"><I name="FlaskConical" :size="14" />تمرين داخلي</span>
        </div>
        <p>{{ s.user.officeLabel }} · العقود المسندة، بما فيها المؤرشفة · توقيت الجزائر</p>
      </div>
    </header>
    <section class="panel fl-period-input fl-no-paper">
      <div class="fl-types">
        <button v-for="k in choices" :data-kind="k" :aria-pressed="form.kind === k" @click="set(k)">
          {{ k === 'fiscal' ? 'الإعداد الجبائي' : title(k) }}
        </button>
      </div>
      <form class="fl-range" novalidate @submit.prevent="run()">
        <label class="fl-field">من تاريخ<input type="date" v-model="form.from" dir="ltr" name="from" /></label
        ><label class="fl-field">إلى تاريخ<input type="date" v-model="form.to" dir="ltr" name="to" /></label
        ><button type="button" class="btn solid fl-run-report" @click.prevent="run()" :disabled="pending">
          <I :name="pending ? 'LoaderCircle' : 'ListFilter'" :size="16" />عرض السجل
        </button>
      </form>
      <p>
        <I name="Info" :size="16" />{{
          fiscal
            ? 'تُحتسب كل ورقة مكتملة مرّة واحدة حسب يوم التسجيل المؤكّد، لا تاريخ مراجعة الورقة.'
            : 'يُعتمد يوم الردّ في القناة؛ تظهر المراجع المؤكّدة وحدها حتى قبل اكتمال ورقة العمل.'
        }}
        لا تظهر الدورات الموقوفة أو المتغيّر أساسها. الحد 366 يومًا.
      </p>
    </section>
    <div v-if="error" class="fl-error" role="alert"><I name="TriangleAlert" :size="18" />{{ error }}</div>
    <div v-if="result" class="fl-stack fl-result" :data-count="result.count">
      <div class="fl-top fl-sheethead">
        <div>
          <h2>
            {{ fiscal ? 'ملخّص ورقات العمل' : title(result.kind) }}
            <span class="num">{{ result.count }}</span>
          </h2>
          <p>
            من <bdi dir="ltr">{{ result.from }}</bdi> إلى <bdi dir="ltr">{{ result.to }}</bdi> ·
            {{ fiscal ? 'بيوم التسجيل' : 'بيوم الردّ' }} · لا صفة رسمية
          </p>
        </div>
        <div class="fl-inline fl-no-paper">
          <button
            class="btn"
            v-for="[k, label] in [
              ['xlsx', 'Excel'],
              ['csv', 'CSV'],
              ['json', 'JSON'],
              ['print', 'طباعة'],
            ]"
            :data-report="k"
            @click="run(k)"
            :disabled="pending"
          >
            <I :name="k === 'print' ? 'Printer' : 'Download'" :size="15" />{{ label }}
          </button>
        </div>
      </div>
      <section class="panel fl-totals" v-if="fiscal">
        <div class="fl-title">
          <h3>مبالغ البطاقات التدريبية · دج</h3>
          <small>ليست ضريبة مستحقّة</small>
        </div>
        <Amounts :values="result.totals" />
      </section>
      <section class="panel fl-entries">
        <div class="fl-report-item fl-report-label">
          <span>العقد</span><span>{{ fiscal ? 'مرجع العمل' : 'القناة' }}</span
          ><span>المرجع والفهرس</span><span>{{ fiscal ? 'التسجيل' : 'الردّ' }}</span
          ><span>{{ fiscal ? 'البطاقة · دج' : 'المراجعة' }}</span
          ><span></span>
        </div>
        <button
          v-for="r in result.rows"
          class="fl-report-item fl-report-open"
          :key="r.act + r.channel"
          @click="s.go('flow', r.act && s.files.find((f) => f.act === r.act)?.id)"
        >
          <span
            ><bdi dir="ltr">{{ r.ref }}</bdi
            ><small>{{ r.archived ? 'مؤرشف' : 'نشط' }} · إصدار {{ r.ordinal }}</small></span
          ><span
            ><bdi>{{ fiscal ? r.workRef : title(r.channel) }}</bdi
            ><small
              >{{ fiscal ? 'تأكيد' : 'إيداع' }}
              <bdi dir="ltr">{{ fiscal ? r.confirmation : r.filed }}</bdi></small
            ></span
          ><span
            ><bdi dir="ltr">{{ r.reference }}</bdi
            ><small
              >فهرس <bdi dir="ltr">{{ r.index }}</bdi></small
            ></span
          ><bdi dir="ltr">{{ r.day }}</bdi
          ><bdi dir="ltr">{{ fiscal ? fmt(r.amounts.total) : r.reviewed }}</bdi
          ><I class="fl-no-paper" name="ChevronLeft" :size="16" />
        </button>
        <Empty
          v-if="!result.count"
          icon="FileSearch"
          text="لا قيود مطابقة لهذه الفترة"
          sub="تحقّق من تواريخ الردود والمراجعات والقنوات المختارة."
        />
      </section>
      <div class="fl-digest">
        <span
          >بصمة تقرير <bdi dir="ltr">AXL-PERIOD/1</bdi> · <bdi dir="ltr">{{ result.asOf }}</bdi></span
        ><code>{{ result.sha }}</code
        ><span class="fl-no-paper"
          >تنزيلات غير مشفّرة. يحتفظ Excel بالمبالغ كنصوص؛ قيم CSV المالية بالسنتيم. طباعة المتصفح ليست فحص
          PDF/A.</span
        >
      </div>
    </div>
    <div v-else-if="pending" class="fl-loading">
      <I class="spin" name="LoaderCircle" />إعادة حساب النتائج…
    </div>
    <div class="fl-empty" v-else-if="!error">اضغط «عرض السجل» لاستخراج الفترة الجديدة.</div>
  </section>
</template>
