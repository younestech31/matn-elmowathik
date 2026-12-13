<script setup>
import { useDesk } from '../store';
const s = useDesk();
</script>
<template>
  <div class="readybox">
    <div :class="['readiness', { fully: s.validation.ready }]">
      <span><I :name="s.validation.ready ? 'CircleCheckBig' : 'ListChecks'" :size="23" /></span>
      <div>
        <h3>{{ s.validation.ready ? 'جاهز للمراجعة' : 'متطلبات غير مكتملة' }}</h3>
        <small>{{
          s.validation.ready
            ? 'اكتملت الحقول والوثائق المطلوبة'
            : 'عدد الموانع: ' + s.validation.errors.length
        }}</small>
      </div>
    </div>
    <button class="issue" v-for="e of s.validation.errors" @click="s.gotoIssue(e)">
      <I :name="e.type === 'proof' ? 'Paperclip' : 'CircleAlert'" :size="17" /><span>{{ e.message }}</span
      ><I name="ChevronLeft" :size="14" />
    </button>
    <div class="note-item" v-for="n in s.validation.notes"><I name="Info" :size="17" />{{ n }}</div>
    <button class="btn" :disabled="s.busy > 0 || s.saving" @click="s.validate">
      <I name="RefreshCw" :size="16" />{{ s.portable ? 'إعادة الفحص المحلي' : 'التحقّق من الخادم' }}
    </button>
    <small v-if="s.readiness && s.readiness.revisionId === s.act?.revisionId"
      >{{ s.portable ? 'الفحص المحلي' : 'نتيجة الخادم' }}:
      {{ s.readiness.ready ? 'مكتمل' : s.readiness.errors.length + ' موانع' }} · الإصدار
      {{ s.act.ordinal }}</small
    >
  </div>
</template>
