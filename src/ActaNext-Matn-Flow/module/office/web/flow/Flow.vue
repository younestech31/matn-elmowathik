<script setup>
import { onMounted, onBeforeUnmount, shallowRef, ref, computed, watch } from 'vue';
import { useDesk } from '../store';
import { get } from '../api';
import { alerts, checkThat, cleanError, digest } from './model';
import { inspect } from '../../domain/flow.mjs';
import Board from './Board.vue';
import Docket from './Docket.vue';
import Period from './Period.vue';
import './tracking.css';
const s = useDesk(),
  scope = s.scope,
  login = s.user.login,
  office = s.user.office,
  target = s.trackingTarget;
const record = shallowRef(null),
  board = shallowRef(null),
  problem = ref(''),
  help = ref(false),
  period = target === 'period';
let disposed = false,
  ticket = 0;
const selected = computed(() => (target && !period ? s.files.find((f) => f.id === target && f.act) : null));
const valid = () =>
  !disposed &&
  !s.reader &&
  !s.switching &&
  !s.reauth &&
  !s.loading &&
  s.page === 'flow' &&
  s.scope === scope &&
  s.user?.login === login &&
  s.trackingTarget === target;
function inaccessible() {
  record.value = board.value = null;
  s.trackingDraft = false;
  problem.value = 'لا تتوفر صلاحية حالية لهذا الملف. حدّث القائمة أو ارجع إلى مكتبك.';
}
async function load() {
  const n = ++ticket;
  const act = selected.value?.act;
  problem.value = '';
  if (period || !valid()) return;
  if (target && !act) return inaccessible();
  try {
    if (act) {
      const a = await get(`acts/${act}/flow`);
      if (!valid() || n !== ticket || act !== selected.value?.act) return;
      checkThat(
        a.source.office === office &&
          a.source.caseId === target &&
          a.source.act === act &&
          a.source.ref === selected.value.ref,
      );
      inspect(a, digest);
      record.value = a;
    } else {
      const a = await get('flow');
      if (!valid() || n !== ticket) return;
      checkThat(
        a.office === office &&
          Array.isArray(a.items) &&
          a.items.every(
            (x) =>
              x.schema === 'AXL-CARD/1' && x.source.office === office && digest(x.source) === x.sourceSha,
          ),
      );
      board.value = a;
      s.trackingDue = alerts(a.items, s.user).length;
    }
  } catch (e) {
    if (!valid() || n !== ticket) return;
    record.value = board.value = null;
    if (e.status === 401) s.error(e);
    else if ([403, 404].includes(e.status)) inaccessible();
    else problem.value = cleanError(e);
  }
}
watch(
  () => selected.value?.act,
  (a, b) => {
    if (b && !a && valid()) inaccessible();
  },
);
onMounted(load);
onBeforeUnmount(() => {
  disposed = true;
  if (s.scope === scope || s.trackingDraft) s.trackingDraft = false;
});
</script>
<template>
  <div class="desk-body fl-space" :class="{ 'fl-view-period': period }">
    <header class="fl-top fl-no-paper" v-if="!target">
      <div>
        <div class="fl-inline">
          <h1>التسجيل والشهر والنشر</h1>
          <span class="training-tag"><I name="FlaskConical" :size="14" />تدريب فقط</span>
        </div>
        <p>متابعة معاملات البيع في {{ s.user.officeLabel }} · لا إيداع خارجي ولا آجال قانونية</p>
      </div>
      <div class="fl-inline">
        <button class="btn fl-intro" @click="help = true">
          <I name="BookOpen" :size="17" />طريقة التجربة</button
        ><button class="btn solid fl-period-link" @click="s.go('flow', 'period')">
          <I name="FileSpreadsheet" :size="17" />سجلات الفترة
        </button>
      </div>
    </header>
    <template v-else>
      <div class="fl-backrow fl-no-paper">
        <button class="textbtn fl-back" @click="s.go('flow')">
          <I name="ArrowRight" :size="17" />لوحة المتابعة
        </button>
        <button class="textbtn fl-intro" @click="help = true">
          <I name="CircleHelp" :size="16" />طريقة التجربة
        </button>
      </div>
    </template>
    <div v-if="problem" role="alert" class="panel fl-retry">
      <Empty icon="TriangleAlert" text="تعذّرت قراءة المتابعة" :sub="problem"
        ><button class="btn fl-sync" @click="s.refresh()">
          <I name="RefreshCw" :size="16" />تحديث البيانات
        </button></Empty
      >
    </div>
    <Period v-else-if="period" :valid="valid" />
    <Docket
      v-else-if="record && selected"
      :key="record.etag"
      :record="record"
      :file="selected"
      :valid="valid"
      @updated="(v) => (record = v)"
      @lost="inaccessible()"
    />
    <Board v-else-if="board" :board="board" />
    <div v-else class="panel fl-loading" role="status">
      <I name="LoaderCircle" class="spin" />قراءة العقود وسجلّ التحصيل…
    </div>
    <footer class="fl-notice fl-no-paper">
      <I name="ShieldCheck" :size="16" /><span
        >بيانات مصطنعة فقط.
        {{
          s.portable
            ? s.persistent
              ? 'تُحفظ التجربة في هذا المتصفح فقط. لا مزامنة.'
              : 'جلسة مؤقتة. تُفقد التغييرات عند إغلاق المعاينة أو تحديثها.'
            : 'مختبر مشترك؛ قد يغيّر المشاركون سجلات التدريب.'
        }}
        لا توقيع أو تصريح جبائي.</span
      >
    </footer>
  </div>
  <Modal v-if="help" title="مسار تدريبي في تسعة قيود" @close="help = false" :width="620">
    <div class="fl-help">
      <p>
        في مكتب وهران، ابدأ بالعقد المنتهي بـ <bdi>0002</bdi> إن كان لا يزال جاهزًا. استخدم «تبديل الحساب» بين
        ليلى (كاتبة) ونادية (مراجعة). عند التجربة من ملف جديد، أتمّ الوثائق والاعتماد والترحيل التدريبي
        والسداد أولًا.
      </p>
      <ol>
        <li>
          <b>الكاتب · فتح الدورة.</b> اترك «الشهر العقاري» وحده في أول تجربة. الموعد الذي تختاره للتذكير
          الداخلي فقط.
        </li>
        <li>
          <b>الكاتب · الإيداع ثم الردّ.</b> استخدم «اقتراح بيانات» مرتين لإدخال مرجعين تدريبيّين مختلفين. راجع
          الحقول قبل كل حفظ.
        </li>
        <li>
          <b>المراجع · التأكيد.</b> افحص الجهة والتاريخ والفهرس ثم أكّد القيد أو اطلب تصحيحه. لن يظهر في السجل
          قبل التأكيد.
        </li>
        <li><b>الشهر والنشر.</b> كرّر الإيداع والردّ والمراجعة لكل قناة اخترتها. لا يُرسل شيء إلى أي جهة.</li>
        <li>
          <b>ورقة العمل.</b> يتحقّق الكاتب من المبالغ ويحيلها. يراجعها حساب آخر قبل إتاحة النسخة. افتح «سجلات
          الفترة» لرؤية الإجمالي حسب يوم التسجيل.
        </li>
      </ol>
      <p>
        إذا تغيّر أصل العقد أو السداد، تتوقف الدورة عن الظهور في كشوف الفترة. وحده المراجع يستطيع إيقافها
        بسبب، ولا تُمحى القيود السابقة. لا تُدخل بيانات أشخاص حقيقيين.
      </p>
    </div>
    <template #footer><button class="btn solid" @click="help = false">فهمت</button></template>
  </Modal>
</template>
