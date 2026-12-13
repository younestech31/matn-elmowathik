<script setup>
import { computed, watch } from 'vue';
import { useDesk } from '../store';
import { declarations, scopes, emptyAgent, sampleAgent } from '../../domain/mandates.mjs';
const props = defineProps({ party: { type: Object, required: true }, roleId: String });
const s = useDesk(),
  buyer = computed(() => props.roleId === 'buyer'),
  company = computed(() => props.party.kind === 'organization'),
  a = computed(() => props.party.agent);
watch(
  company,
  (isCompany, was) => {
    if (isCompany && !a.value) props.party.agent = emptyAgent();
    if (was && !isCompany && a.value) a.value.registration = '';
  },
  { immediate: true, flush: 'sync' },
);
async function setMode(e) {
  if (e.target.value === 'self') {
    const before = a.value;
    if (before && (before.name || before.number || before.issued || before.issuer || before.expires)) {
      e.target.value = 'represented';
      if (
        !(await s.ask({
          title: 'العودة إلى الحضور بالأصالة؟',
          body: 'ستُحذف بيانات الوكيل لهذا الطرف من خطوة الاستقبال. عند الحفظ، تُسحب شواهد التمثيل المرتبطة بالأطراف السابقة.',
          ok: 'إزالة الوكيل',
          danger: true,
        }))
      )
        return;
    }
    delete props.party.agent;
  } else props.party.agent = emptyAgent();
}
async function sample() {
  if (
    a.value &&
    (a.value.name ||
      a.value.number ||
      a.value.issuer ||
      a.value.issued ||
      a.value.expires ||
      a.value.registration) &&
    !(await s.ask({
      title: 'استعمال سند تدريبي؟',
      body: 'سيُستبدل ما أدخلته في بيانات التمثيل لهذا الطرف.',
      ok: 'ملء المثال',
    }))
  )
    return;
  props.party.agent = sampleAgent(buyer.value, company.value);
}
</script>
<template>
  <div :class="['agent-form', { expanded: a }]" :data-agent="roleId">
    <div class="agent-bar">
      <span class="flex"><I name="CircleUserRound" :size="17" />الحضور</span>
      <select
        v-if="!company"
        :value="a ? 'represented' : 'self'"
        :aria-label="'صفة الحضور: ' + (party.name || roleId)"
        class="capacity-mode"
        @change="setMode"
      >
        <option value="self">بالأصالة</option>
        <option value="represented">بواسطة وكيل</option>
      </select>
      <b v-else class="good">بواسطة ممثّل الشخص المعنوي</b>
      <button type="button" class="textbtn push sample-agent" v-if="s.demo && a" @click="sample">
        <I name="FlaskConical" :size="16" />تعبئة سند تدريبي
      </button>
    </div>
    <template v-if="a">
      <div class="two agent-grid">
        <label class="label"
          >{{ company ? 'اسم الممثّل' : 'اسم الوكيل'
          }}<input name="agent-name" v-model="a.name" maxlength="160" placeholder="الاسم الكامل"
        /></label>
        <label class="label" v-if="company"
          >مرجع قيد الشخص المعنوي<input
            name="agent-register"
            v-model="a.registration"
            maxlength="160"
            placeholder="رقم القيد"
        /></label>
        <label class="label"
          >{{ company ? 'مرجع سند التمثيل' : 'رقم الوكالة'
          }}<input name="agent-number" v-model="a.number" maxlength="160" placeholder="مرجع السند"
        /></label>
        <label class="label"
          >جهة الإصدار<input
            name="agent-issuer"
            v-model="a.issuer"
            maxlength="240"
            placeholder="الجهة المدوّنة في السند"
        /></label>
        <label class="label"
          >النطاق<select name="agent-scope" v-model="a.scope">
            <option v-for="v of scopes" :value="v">{{ v }}</option>
          </select></label
        >
        <label class="label"
          >تاريخ السند<input
            name="agent-issued"
            type="date"
            v-model="a.issued"
            min="0001-01-01"
            max="9999-12-31"
        /></label>
        <label class="label"
          >نهاية المدّة إن وُجدت<input
            name="agent-expires"
            type="date"
            v-model="a.expires"
            min="0001-01-01"
            max="9999-12-31"
        /></label>
        <label class="label"
          >الحالة المصرح بها<select name="agent-status" v-model="a.status">
            <option v-for="v of declarations" :value="v">{{ v }}</option>
          </select></label
        >
      </div>
      <small
        >لا يحلّ اسم {{ company ? 'الممثّل' : 'الوكيل' }} محلّ اسم {{ buyer ? 'المشتري' : 'البائع' }}. يُفحص
        السند في خطوة مستقلة قبل إرسال المسودة.</small
      >
    </template>
  </div>
</template>
