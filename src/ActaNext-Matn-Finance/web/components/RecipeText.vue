<script setup>
import { computed } from 'vue';
import { tokens } from '../../domain/studio.mjs';
const props = defineProps({ text: String, fields: Array });
const parts = computed(() => {
  const data = { ...tokens, ...Object.fromEntries((props.fields || []).map((f) => [f.key, f.label])) };
  let bold = false,
    parts = [];
  for (const str of (props.text || '').split(/(\*\*|\{\{[a-zA-Z][\w.-]*\}\})/g)) {
    if (!str) continue;
    if (str === '**') {
      bold = !bold;
      continue;
    }
    const id = str.startsWith('{{') ? str.slice(2, -2) : null;
    parts.push({ id, label: id && Object.hasOwn(data, id) ? data[id] : '', str, bold });
  }
  return parts;
});
</script>
<template>
  <span class="recipe-text"
    ><span
      v-for="p of parts"
      :class="{ bold: p.bold, token: !!p.id, invalid: p.id && !p.label }"
      :title="p.id ? p.str : undefined"
      >{{ p.label || p.str }}</span
    ></span
  >
</template>
