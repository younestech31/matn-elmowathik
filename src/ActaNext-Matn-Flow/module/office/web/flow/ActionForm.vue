<script setup>
import { computed, ref, reactive, watch, nextTick, onBeforeUnmount } from 'vue';
import { useDesk } from '../store';
import {
  channels,
  adjust,
  safeRef,
  validIndex,
  validReason,
  validDest,
  validDate,
} from '../../domain/flow.mjs';
import { digits } from '../../domain/document.mjs';
import { actTitles, icon, title } from './model';
const props = defineProps({
  record: Object,
  task: Object,
  track: String,
  choices: Array,
  disabled: Boolean,
  problem: String,
});
const emit = defineEmits(['commit', 'clear', 'cancel']);
const s = useDesk(),
  initial = props.choices[0],
  today = props.record.today;
const form = ref(null),
  action = ref(initial),
  bad = ref('');
const values = () => ({
  chahr: true,
  nrg: false,
  press: false,
  ref: '',
  desk: '',
  index: '',
  day: today,
  reason: '',
  checked: false,
  due: today,
});
const data = reactive(values()),
  base = JSON.stringify(data);
const needDue = computed(() => {
  if (action.value === 'withdraw') return false;
  if (action.value !== 'verify') return true;
  if (props.track === 'registration') return true;
  return (
    props.track !== 'fiscal' &&
    props.record.current.channels.every(
      (k) => k === props.track || props.record.current.slots[k].state === 'verified',
    )
  );
});
const needsDay = computed(() => ['file', 'record', 'returned'].includes(action.value));
const needsRef = computed(() => ['file', 'record', 'draft'].includes(action.value));
const needsReason = computed(() => ['returned', 'correct', 'withdraw'].includes(action.value));
const confirmation = computed(
  () =>
    ({
      open: 'اطّلعت على العقد والسداد. هذه دورة تدريبية داخلية وليست إيداعًا رسميًا.',
      verify:
        props.track === 'fiscal'
          ? 'طابقتُ المراجع والمبالغ مع سجلات التمرين. هذه ليست مصادقة جبائية.'
          : 'راجعتُ مرجعي الإيداع والردّ والتاريخ والفهرس. أؤكّد القيد داخليًا.',
      draft: 'طابقتُ بيانات ورقة العمل مع البطاقة التدريبية والمراجع. لم أُعدّ تصريحًا رسميًا.',
    })[action.value],
);
const clue = computed(
  () =>
    ({
      open: 'اختر القنوات المطلوبة في التمرين. بعد الحفظ، لا يتغيّر الاختيار إلا بإيقاف الدورة وفتح أخرى.',
      file: 'دوّن مرجع الإيداع الافتراضي. لا يُرسل الطلب إلى أي جهة.',
      record: 'أدخل مرجعًا جديدًا للردّ، مختلفًا عن مرجع الإيداع. سيُحال القيد للمراجعة.',
      returned: 'يبقى الإيداع السابق في السجل، وتلزم محاولة جديدة بمرجع مختلف.',
      correct: 'يبقى القيد السابق محفوظًا. يُطلب من الكاتب تصحيح البيانات بمرجع جديد.',
      verify: needDue.value
        ? props.track === 'registration'
          ? 'بعد التأكيد تُفتح قنوات النشر المختارة.'
          : 'هذا آخر مسار نشر متبقٍّ. سيُتاح إعداد ورقة العمل.'
        : 'لا يصبح القيد نهائيًا خارج المكتب بهذا التأكيد.',
      draft: 'امنح ورقة العمل مرجع تمرين خاصًا بها لإحالتها إلى المراجع.',
      withdraw:
        'تتوقف الدورة بأكملها وتُستبعد نتائجها من الكشوف الجارية. تبقى المراجع محجوزة وكل القيود محفوظة.',
    })[action.value],
);
const labels = {
  registration: 'التسجيل',
  chahr: 'المحافظة العقارية',
  nrg: 'النشرة الرسمية للإعلانات القانونية',
  press: 'الجريدة',
  fiscal: 'ورقة العمل',
};
const reasonText = {
  returned: 'مثال: طلب استكمال بيان الفهرس',
  correct: 'مثال: رقم الفهرس يحتاج إلى تصحيح',
  withdraw: 'مثال: إعادة التخطيط بعد تغيير الأساس',
};
const refExample = computed(() => {
  const office = { registration: 'RG', chahr: 'PF', press: 'PR', nrg: 'BO', fiscal: 'HW' }[props.track];
  const kind = { file: 'D', record: 'R', draft: 'H' }[action.value];
  return `SIM-${office}-${props.record.source.ref.split('-').at(-1)}-${kind}${props.record.seq + 1}`;
});
const dirty = computed(() => JSON.stringify(data) !== base);
watch(
  data,
  () => {
    bad.value = '';
    emit('clear');
    s.trackingDraft = dirty.value;
  },
  { flush: 'sync' },
);
onBeforeUnmount(() => {
  s.trackingDraft = false;
});
async function choose(code) {
  if (code === action.value || props.disabled || (s.trackingDraft && !(await s.safeToLeave()))) return;
  Object.assign(data, values());
  bad.value = '';
  emit('clear');
  action.value = code;
}
function suggest() {
  data.ref = refExample.value;
  if (action.value === 'file') data.desk = labels[props.track] + ' للتدريب';
  if (action.value === 'record') data.index = '1' + String(props.record.seq + 1).padStart(2, '0');
}
function notify(text, name) {
  bad.value = text;
  nextTick(() => form.value?.querySelector('[name="' + name + '"]')?.focus());
}
const clean = (v) => v.trim().normalize('NFC');
function submit() {
  if (props.disabled || s.busy || s.dialog) return;
  const a = action.value,
    d = {};
  bad.value = '';
  if (a === 'open') d.channels = channels.filter((k) => data[k]);
  if (needsDay.value) {
    d.day = data.day;
    if (!validDate(d.day) || d.day < props.task.since || d.day > today)
      return notify('يجب أن يكون تاريخ الإجراء بين ' + props.task.since + ' و' + today + '.', 'day');
  }
  if (a === 'file') {
    d.desk = clean(data.desk);
    if (!validDest(d.desk))
      return notify('أدخل جهة تدريبية تبدأ بحرف، من 3 إلى 58 حرفًا، دون رموز خاصة.', 'desk');
  }
  if (needsRef.value) {
    d.ref = digits(clean(data.ref)).toUpperCase();
    if (!safeRef(d.ref)) return notify('استخدم صيغة مثل SIM-RG-01 بأحرف لاتينية وأرقام، حتى 30 خانة.', 'sim');
    if (props.record.log.some((x) => x.data.ref === d.ref))
      return notify('هذا المرجع محجوز في سجل الملف. اختر مرجعًا جديدًا.', 'sim');
  }
  if (a === 'record') {
    d.index = digits(clean(data.index));
    if (!validIndex(d.index)) return notify('الفهرس رقم موجب من 1 إلى 8 خانات، مثل 105 أو 12/6.', 'index');
  }
  if (a === 'draft') d.paperSha = props.record.paperReady.sha;
  if (needsReason.value) {
    d.reason = clean(data.reason);
    if (!validReason(d.reason))
      return notify('أدخل سببًا واضحًا من 6 إلى 180 حرفًا في سطر واحد دون معلومات حقيقية.', 'reason');
  }
  if (needDue.value) {
    d.due = data.due;
    if (!validDate(d.due) || d.due < today || d.due > adjust(today, 366))
      return notify('اختر موعدًا من اليوم إلى 366 يومًا قادمة.', 'due');
  }
  if (confirmation.value) {
    if (!data.checked) return notify('اقرأ بيان التأكيد ثم ضع علامة المتابعة.', 'checked');
    d.checked = true;
  }
  emit('commit', { action: a, track: props.track, data: d });
}
</script>
<template>
  <div class="fl-act" :data-do="action" :class="{ 'fl-alarm': action === 'withdraw' }">
    <div v-if="choices.length > 1" class="fl-choose">
      <button
        v-for="code in choices"
        :data-do-choice="code"
        :aria-pressed="code === action"
        @click="choose(code)"
      >
        {{ actTitles[code] }}
      </button>
    </div>
    <div v-else class="fl-title">
      <h3>{{ actTitles[action] }}</h3>
      <I v-if="action === 'withdraw'" name="TriangleAlert" :size="19" />
    </div>
    <p>{{ clue }}</p>
    <form ref="form" @submit.prevent="submit" novalidate autocomplete="off">
      <fieldset :disabled="disabled || s.busy > 0" class="fl-fields">
        <div v-if="action === 'open'" class="fl-channels fl-span">
          <label v-for="c of channels" :class="{ picked: data[c] }"
            ><input type="checkbox" :name="c" v-model="data[c]" :disabled="c === 'chahr'" /><I
              :name="icon[c]"
              :size="18"
            /><span
              >{{ title(c)
              }}<small>{{
                c === 'chahr' ? 'أساسي' : c === 'nrg' ? 'ن.ر.إ.ق · اختياري' : 'اختياري'
              }}</small></span
            ></label
          >
        </div>
        <div v-if="needsRef" class="fl-auto fl-span">
          <span><I name="Info" :size="15" />مراجع تبدأ بـ <bdi>SIM-</bdi> فريدة في المكتب.</span
          ><button type="button" class="textbtn fl-suggest" @click="suggest">
            <I name="Lightbulb" :size="16" />اقتراح بيانات
          </button>
        </div>
        <label class="fl-field" v-if="action === 'file'"
          >الجهة التدريبية<input name="desk" maxlength="58" v-model="data.desk" :placeholder="labels[track]"
        /></label>
        <label v-if="needsRef" class="fl-field"
          >{{ action === 'file' ? 'مرجع الإيداع' : action === 'record' ? 'مرجع الردّ' : 'مرجع ورقة العمل'
          }}<input
            dir="ltr"
            name="sim"
            v-model="data.ref"
            :placeholder="refExample"
            spellcheck="false"
            maxlength="30"
        /></label>
        <label v-if="action === 'record'" class="fl-field"
          >الفهرس أو العدد<input
            dir="ltr"
            v-model="data.index"
            name="index"
            placeholder="12/6"
            maxlength="15"
        /></label>
        <label v-if="needsReason" class="fl-field fl-span"
          >سبب {{ action === 'withdraw' ? 'الإيقاف' : action === 'returned' ? 'الإرجاع' : 'التصحيح'
          }}<input v-model="data.reason" name="reason" :placeholder="reasonText[action]" maxlength="180"
        /></label>
        <label v-if="needsDay" class="fl-field"
          >تاريخ {{ action === 'file' ? 'الإيداع' : action === 'returned' ? 'الإرجاع' : 'الردّ'
          }}<input type="date" dir="ltr" v-model="data.day" name="day" :min="task.since" :max="today"
        /></label>
        <label v-if="needDue" :class="['fl-field', { 'fl-span': !needsDay && !needsRef }]"
          >موعد المتابعة الداخلي<input
            type="date"
            dir="ltr"
            v-model="data.due"
            name="due"
            :min="today"
            :max="adjust(today, 366)"
        /></label>
        <div class="fl-span fl-note-date" v-if="needDue">
          <I name="CalendarClock" :size="15" />اختر موعدًا للتذكير فقط، من اليوم وحتى 366 يومًا. لا يُحسب أجل
          قانوني.
        </div>
        <label class="fl-confirm fl-span" v-if="confirmation"
          ><input type="checkbox" name="checked" v-model="data.checked" /><span>{{
            confirmation
          }}</span></label
        >
      </fieldset>
      <div v-if="bad || problem" class="fl-error" role="alert">
        <I name="CircleAlert" :size="17" /><span>{{ bad || problem }}</span>
      </div>
      <div class="fl-inline fl-actions">
        <button
          type="button"
          class="btn fl-commit"
          :class="action === 'withdraw' ? 'danger' : 'solid'"
          :disabled="disabled || s.busy > 0"
          @click.prevent="submit"
        >
          <I
            :name="action === 'verify' ? 'CheckCheck' : action === 'withdraw' ? 'CircleMinus' : 'Save'"
            :size="17"
          />{{ actTitles[action] }}
        </button>
        <button v-if="action === 'withdraw'" class="btn" type="button" @click="$emit('cancel')">إلغاء</button>
        <span v-else class="fl-local">حفظ داخل المكتب فقط</span>
      </div>
    </form>
  </div>
</template>
