<script setup>
import { computed, ref } from 'vue';
import { useDesk } from '../store';
import Library from './Library.vue';
import { pin, clone } from '../common';
const s = useDesk();
const openParts = computed(() => s.doc.clauses.filter((c) => c.lock === 'open'));
const position = ref(openParts.value.some((c) => c.uid === s.focusClause) ? s.focusClause : '');
const fixed = pin(s.act),
  activeFile = s.file.id,
  rev = s.act.ordinal;
const current = computed(() => s.act?.revisionId === fixed.revisionId && s.file?.id === activeFile);
async function choose(item) {
  if (s.busy || !current.value) return;
  const result = await s.command(
    'library-clauses',
    { ...fixed, afterUid: position.value || null, libraryId: item.releaseId },
    'أُدرج البند في إصدار جديد',
  );
  if (result) {
    s.modal = '';
    if (s.doc.clauses.some((c) => c.uid === result.inserted)) s.jump(result.inserted);
  }
}
</script>
<template>
  <Modal title="مكتبة البنود" :width="920" @close="!s.busy && (s.modal = '')">
    <div class="shelf-params">
      <label class="label fill"
        >مكان الإدراج<select v-model="position" aria-label="مكان إدراج البند">
          <option value="">في النهاية قبل البنود المحمية</option>
          <option v-for="c in openParts" :value="c.uid">بعد: {{ c.variants.ar.title }}</option>
        </select></label
      >
      <div class="note fill">
        {{ s.file.ref }} · إصدار {{ rev }}<br />الإدراج يحفظ إصدارًا جديدًا، ويربط الحقول بقيم العقد دون تعديل
        أصل البند.
      </div>
    </div>
    <Library v-if="current" mode="insert" @select="choose" />
    <p class="notice warning" v-else>تغيّر إصدار العقد، أعد فتح المكتبة.</p>
  </Modal>
</template>
