<script setup>
import { ref, computed, watch } from 'vue';
import { Search, X, FileText } from 'lucide-vue-next';
const props = defineProps({ doc: Object });
const query = ref('');
watch(
  () => props.doc,
  () => {
    query.value = '';
  },
);
import { fold as simpl } from '../src/search.mjs';
const result = computed(() => {
  const k = simpl(query.value.trim());
  return props.doc.lines.map((text, i) => ({ text, i })).filter((p) => !k || simpl(p.text).includes(k));
});
</script>
<template>
  <div class="reading">
    <div class="searchrow">
      <label
        ><Search :size="16" /><input
          type="text"
          aria-label="بحث في نص المستند"
          v-model="query"
          placeholder="ابحث في فقرات المستند…"
          maxlength="110" /><button
          type="button"
          v-if="query"
          aria-label="مسح البحث"
          class="ic"
          @click="query = ''"
        >
          <X :size="16" /></button></label
      ><small><FileText :size="15" /> {{ result.length }} / {{ doc.lines.length }}</small>
    </div>
    <div class="reading-meta">
      النص الكامل للمستند الحالي، وفق ترتيب فقرات Word. قد يمتد إلى أكثر من صفحة.
    </div>
    <div class="paras" v-if="result.length">
      <div
        class="para"
        v-for="r of result"
        :key="r.i"
        :class="{ heading: r.i > 1 && !(r.i % 2), intro: r.i === 0, headline: r.i === 1 }"
      >
        <span aria-hidden="true">{{ String(r.i + 1).padStart(2, '0') }}</span>
        <p :dir="'auto'" v-text="r.text"></p>
      </div>
    </div>
    <div v-else class="no-matches">لم أجد فقرة مطابقة في هذا المستند.</div>
  </div>
</template>
