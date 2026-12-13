<script setup>
import { ref, reactive, computed, watch, nextTick, onBeforeUnmount } from 'vue';
import { useDesk } from '../store';
import { tools, detach } from './transfer.js';
import { frames } from './pages.js';
import './room.css';
const s = useDesk();
const dialog = ref(null),
  tab = ref('press'),
  more = ref(false),
  discard = ref(false);
const job = computed(() => tools.current),
  source = computed(() => job.value?.pkg);
const tabs = { press: ['الطباعة والخزانة', 'Printer'], check: ['مطابقة السجل', 'FileCheck2'] };
const canPrint = computed(
  () =>
    !source.value ||
    (!!source.value.doc &&
      (!source.value.statement || (pair.check.success && pair.check.job === job.value?.id))),
);
const canCheck = computed(() => !source.value || source.value.type === 'finance');
// Do not tie a source or heading to a different job. This strip identifies
// the original handoff, not a new PDF, a signature or an external validation.
const heading = computed(() => {
  const a = source.value;
  if (!a) return tools.stored ? 'الخزانة في ذاكرة هذه الجلسة' : 'أدوات محلية';
  if (a.type === 'contract') return 'مسودة العقد · إصدار ' + a.revision;
  if (!a.doc) return 'تقدير دون ترحيل';
  return (a.key.startsWith('card:') ? 'بطاقة' : 'مستند') + ' · حركة ' + a.key.split(':')[1];
});
const initial = () => ({
  exists: false,
  ready: false,
  busy: false,
  success: false,
  blocked: false,
  failed: '',
  same: true,
  job: 0,
  request: 0,
});
const pair = reactive({ press: initial(), check: initial() });
const slots = { press: {}, check: {} };
const now = computed(() => pair[tab.value]);
const waiting = computed(() => now.value.blocked || now.value.busy);
const other = computed(() => source.value && now.value.success && !now.value.same);
let sequence = 0,
  previous;
function cleanup(t) {
  clearTimeout(slots[t].timer);
  slots[t].port?.close();
  slots[t] = {};
  Object.assign(pair[t], initial());
}
function stop() {
  cleanup('press');
  cleanup('check');
  more.value = discard.value = false;
  if (dialog.value?.open) dialog.value.close();
}
function fail(t, text) {
  const st = pair[t];
  st.success = st.blocked = st.busy = false;
  st.failed = text;
  clearTimeout(slots[t].timer);
}
function timed(t) {
  const st = pair[t];
  clearTimeout(slots[t].timer);
  slots[t].timer = setTimeout(() => {
    if (st.busy) fail(t, 'لم تكتمل التهيئة في الوقت المتاح. جرّب مجدّدًا أو افتح الأداتين المستقلّتين.');
  }, 35000);
}
function send(t) {
  const task = job.value,
    st = pair[t],
    port = slots[t].port;
  if (
    !port ||
    !st.ready ||
    !task ||
    tab.value !== t ||
    !dialog.value?.open ||
    task.scope !== s.scope ||
    task.account !== s.user?.login ||
    task.office !== s.user?.office ||
    s.reader ||
    s.switching ||
    s.reauth
  )
    return;
  const request = ++sequence;
  st.busy = true;
  st.success = false;
  st.failed = '';
  st.request = request;
  st.job = task.id;
  timed(t);
  try {
    // A multi-file register belongs only to the checker. Press receives the
    // single journal and the selected Word bytes, never other rows in a period.
    let content = task.pkg;
    if (t === 'press' && content) {
      const { statement, statementTip, seal, ...single } = content;
      content = single;
    }
    port.postMessage({ kind: 'show', request, content });
  } catch {
    fail(t, 'منع المتصفّح تسليم الملف. استعمل تنزيلات المكتب في الأداة المستقلة.');
  }
}
function attach(t, event) {
  const frame = event.target,
    st = pair[t],
    slot = slots[t];
  if (!st.exists || !frame?.contentWindow || !frame.isConnected) return;
  // A re-navigation must not receive a transfer. Only the first load is eligible.
  if (slot.port) {
    slot.port.close();
    st.ready = false;
    if (t === 'press') tools.stored = 0;
    fail(t, 'أُعيد تحميل نافذة الأداة. ارجع إلى المكتب وافتحها من جديد.');
    return;
  }
  try {
    const channel = new MessageChannel();
    const port = channel.port1;
    slot.port = port;
    port.onmessage = ({ data }) => {
      if (slots[t] !== slot || !data || typeof data.stage !== 'string') return;
      if (data.stage === 'ready') {
        if (st.ready) return;
        st.ready = true;
        if (st.busy) send(t);
        return;
      }
      if (data.stage === 'state') {
        st.blocked = data.blocked === true;
        st.same = data.same === true;
        if (t === 'press' && Number.isInteger(data.count) && data.count >= 0 && data.count <= 16)
          tools.stored = data.count;
        return;
      }
      if (!st.busy || data.request !== st.request || st.job !== job.value?.id) return;
      clearTimeout(slot.timer);
      if (data.stage === 'shown') {
        st.success = true;
        st.busy = false;
      } else if (data.stage === 'blocked')
        fail(
          t,
          data.reason === 'wasm'
            ? 'المعاينة تحجب محرّك الخطوط. نزّل صفحة المكتب وافتحها منفردة في متصفح حديث.'
            : 'لم تتطابق الوثيقة مع النسخة المطلوبة أو تعذّر إعدادها. لا يُعرض ملف بديل. راجع أصل Word والسجل ثم أعد الطلب.',
        );
    };
    // The sandboxed target has an opaque origin. Only a capability with no
    // attached data is sent via window.postMessage. All data uses its port.
    frame.contentWindow.postMessage('MatnDesk/1', '*', [channel.port2]);
  } catch {
    fail(t, 'يتطلّب المركز متصفّحًا يدعم الربط المحلي. استخدم الأدوات المستقلّة.');
  }
}
async function choose(t, force = false) {
  const task = job.value;
  if (
    !task ||
    !Object.hasOwn(tabs, t) ||
    (t === 'check' && !canCheck.value) ||
    (t === 'press' && !canPrint.value)
  )
    return;
  const st = pair[t];
  tab.value = t;
  more.value = false;
  if (!force && st.success && st.job === task.id) return;
  st.exists = true;
  st.busy = true;
  st.failed = '';
  st.success = false;
  st.same = true;
  timed(t);
  await nextTick();
  if (task !== job.value || tab.value !== t) return;
  if (st.ready) send(t);
}
function leave(forget = false) {
  if (!job.value) return;
  if (now.value.blocked && now.value.success) return;
  const { restore, account, office, scope } = job.value;
  if (forget === true || !tools.stored || !pair.press.ready) {
    detach();
  } else {
    cleanup('check');
    tools.current = null;
    more.value = discard.value = false;
    if (dialog.value?.open) dialog.value.close();
    s.notify('تبقى حزم الخزانة في هذا التبويب مؤقتًا. احفظ نسخة مشفّرة قبل المغادرة.', 'info');
  }
  // Waiting for an authorized export can temporarily disable (and blur) the
  // original button. Fall back to the explicit file action after Vue updates.
  const before = previous;
  previous = null;
  nextTick(() => {
    if (job.value || s.scope !== scope || s.user?.login !== account || s.user.office !== office) return;
    const origin =
      before?.isConnected && before.matches?.('button:not(:disabled)') && !before.closest('.toolroom')
        ? before
        : (document.querySelector(restore) ?? document.querySelector('.desk-finance'));
    origin?.focus({ preventScroll: true });
  });
}
function cancel() {
  if (discard.value) discard.value = false;
  else if (more.value) more.value = false;
  else leave();
}
watch(() => tools.reset, stop, { flush: 'sync' });
watch(
  [
    () => s.user?.login,
    () => s.user?.office,
    () => s.reauth,
    () => s.switching,
    () => s.reader,
    () => s.scope,
  ],
  ([who, office, auth, changing, reader]) => {
    const task = job.value;
    if (
      (task || tools.stored) &&
      (changing ||
        auth ||
        reader ||
        !who ||
        !office ||
        (task && (task.account !== who || task.office !== office || task.scope !== s.scope)))
    )
      detach();
  },
);
watch(job, async (task) => {
  if (!task) return;
  previous = document.activeElement;
  more.value = discard.value = false;
  if (!dialog.value?.open) dialog.value?.showModal();
  await choose(canPrint.value ? 'press' : 'check');
});
onBeforeUnmount(stop);
</script>
<template>
  <Teleport to="body">
    <dialog ref="dialog" class="toolroom" aria-label="الطباعة والمطابقة في المكتب" @cancel.prevent="cancel">
      <header class="room-bar">
        <button
          class="room-back"
          aria-label="الرجوع إلى المكتب"
          @click="leave"
          :disabled="now.blocked && now.success"
          title="الرجوع إلى المكتب"
        >
          <I name="ArrowRight" :size="17" /><span>المكتب</span>
        </button>
        <div class="room-heading">
          <template v-if="now.blocked && now.success"
            ><I name="Info" :size="15" />أكمل العملية في الأداة للرجوع</template
          ><template v-else-if="other">اختيار آخر داخل الأداة</template
          ><template v-else
            ><bdi v-if="source">{{ source.ref }}</bdi
            ><span>{{ heading }}</span></template
          >
        </div>
        <nav class="room-tabs" aria-label="أدوات الملف">
          <button
            v-for="(info, k) in tabs"
            :key="k"
            v-show="k === 'press' ? canPrint : canCheck"
            :class="{ present: k === tab }"
            :data-tool="k"
            :aria-pressed="k === tab"
            @click="choose(k)"
            :disabled="waiting || discard"
          >
            <I :name="info[1]" :size="16" />{{ info[0] }}
          </button>
        </nav>
        <div class="room-edge">
          <span v-if="tools.stored" class="held" title="حزم الخزانة في ذاكرة هذه الجلسة"
            ><I name="Archive" :size="15" />{{ tools.stored }}</span
          >
          <button
            class="room-info"
            aria-label="تفاصيل النقل المحلي"
            title="تفاصيل النقل المحلي"
            :aria-expanded="more"
            @click="
              more = !more;
              discard = false;
            "
          >
            <I :name="more ? 'X' : 'Info'" :size="18" />
          </button>
        </div>
      </header>
      <div v-if="other && !now.blocked" role="status" class="other-selection">
        <I name="Info" :size="15" /><span>غيّرت الاختيار داخل الأداة.</span
        ><button @click="choose(tab, true)">عرض نسخة المكتب</button>
      </div>
      <section v-if="more" class="room-help" aria-label="تفاصيل النقل">
        <div class="room-icon"><I name="FileStack" :size="22" /></div>
        <div>
          <h2>{{ source ? 'النسخة المنقولة من المكتب' : 'الطباعة والمطابقة' }}</h2>
          <p v-if="source">
            <bdi>{{ source.ref }}</bdi> &nbsp;·&nbsp; {{ heading }}
          </p>
          <p v-if="source?.type === 'finance'">
            نُقل السجل حتى الحركة {{ source.count }}{{ source.doc ? ' وملف Word للمخرج المطلوب' : '' }} في
            ذاكرة التبويب. تعيد الأداة فحص المحتوى. لقراءة حركة أحدث ارجع إلى المكتب وحدّث الملف. ليست هذه
            بصمة خارجية أو توقيعًا.
          </p>
          <p v-else-if="source">
            مرّت مسودة Word بعملية إخراج الإصدار المحدد في المكتب، ثم أُعيد بناؤها في مركز الطباعة. لا تُعدّ
            نسخة موقّعة.
          </p>
          <p v-else>
            من الملف اختر «المالية» ثم «طباعة ومطابقة» لنقل السجل والبطاقة. لفتح العقد اضغط PDF بجوار «مسودة
            Word». لا تتغير بيانات الملف عند فحصها محليًا.
          </p>
          <p v-if="source?.statement">
            يقارن الفاحص كشف الفترة مع حركات هذا الملف فقط. راجع عدد الصفوف في النتيجة. لا ينتقل كشف بقية
            الملفات إلى أداة الطباعة.
          </p>
          <p v-if="source && canPrint">أيّ PDF جديد يحتاج إلى فحص مستقل. لا يشغّل المتصفّح veraPDF.</p>
          <p>
            للتمرين فقط. الحزم في ذاكرة التبويب، وتزول عند تحديثه أو تغيير الحساب. احفظ نسخة AXV مشفّرة من
            الخزانة قبل ذلك.
          </p>
          <button v-if="source && now.success && !waiting" class="btn" @click="choose(tab, true)">
            <I name="RotateCcw" :size="16" />إعادة عرض ما نُقل
          </button>
          <button
            v-if="tools.stored && !waiting && !discard"
            class="textbtn finish-room"
            @click="discard = true"
          >
            إنهاء الجلسة وإفراغ الخزانة
          </button>
          <div v-if="discard" class="room-warning">
            <strong>ستُفرغ الحزم المؤقتة. لا يمكن التراجع.</strong
            ><button class="btn danger" @click="leave(true)">إفراغ ورجوع</button
            ><button class="btn" @click="discard = false">إلغاء</button>
          </div>
        </div>
      </section>
      <div class="room-body" :inert="more || !now.success">
        <template v-for="(val, k) in tabs" :key="k"
          ><iframe
            v-if="pair[k].exists"
            v-show="tab === k"
            :title="val[0]"
            :data-app="k"
            :sandbox="
              k === 'check' ? 'allow-scripts allow-downloads allow-modals' : 'allow-scripts allow-downloads'
            "
            referrerpolicy="no-referrer"
            v-bind="frames[k]"
            @load="attach(k, $event)"
          ></iframe
        ></template>
      </div>
      <div v-if="job && !now.success" class="room-wait" role="status">
        <div>
          <I
            :name="now.failed ? 'TriangleAlert' : 'LoaderCircle'"
            :class="{ spin: !now.failed }"
            :size="31"
          />
          <h2>{{ now.failed ? 'توقّف النقل' : 'تجهيز المستندات' }}</h2>
          <p>{{ now.failed || 'نفتح الأداة ونراجع النسخة داخل تبويبك…' }}</p>
          <div v-if="now.failed">
            <button v-if="now.ready" class="btn solid" @click="choose(tab, true)">إعادة المحاولة</button>
            <button class="btn" @click="leave">الرجوع إلى المكتب</button>
          </div>
        </div>
      </div>
      <button
        v-if="more"
        class="room-shade"
        aria-label="إغلاق تفاصيل النقل"
        @click="
          more = false;
          discard = false;
        "
      ></button>
    </dialog>
  </Teleport>
</template>
