<script setup>
import { computed } from 'vue';
import { reviewView } from '../../domain/document.mjs';
const props = defineProps({ doc: Object, ordinal: [String, Number] });
const view = computed(() => reviewView(props.doc));
</script>
<template>
  <article class="paper preview-paper" dir="rtl" lang="ar">
    <div class="paper-meta">
      <span>{{ view.notice }}</span> • <bdi>{{ view.ref }}</bdi> • مراجعة {{ ordinal }}
    </div>
    <h1>{{ view.title }}</h1>
    <section v-for="cl in view.sections" :key="cl.id" class="print-clause">
      <h2>{{ cl.head }}</h2>
      <p :style="{ textAlign: cl.align }">
        <span v-for="r in cl.runs" :class="{ bold: r.bold }">{{ r.text }}</span>
      </p>
    </section>
  </article>
</template>
