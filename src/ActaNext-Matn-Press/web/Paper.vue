<script setup>
import { computed } from 'vue';
import { WIDTH, HEIGHT } from '../src/pages.mjs';
const props = defineProps({ sheet: Object, engine: Object, label: String });
// Paths originate exclusively from the four local fonts. Neither the user
// filename nor the document's contents is interpreted as HTML or SVG.
const material = computed(() => {
  const shapes = new Map();
  const items = props.sheet.ops.map((o) => {
    const color = '#' + o.color;
    if (o.kind === 'rect') return { kind: 'rect', color, x: o.x, y: o.y, width: o.w, height: o.h };
    if (o.kind === 'poly') return { kind: 'poly', color, points: o.p.map((x) => x.join(',')).join(' ') };
    const glyphs = [];
    for (const g of o.line.glyphs) {
      const key = 'g-' + g.f + g.id;
      if (!shapes.has(key)) shapes.set(key, props.engine.path(g.f, g.id));
      if (shapes.get(key)) glyphs.push({ id: '#' + key, x: g.x, y: g.y });
    }
    return {
      kind: 'text',
      color,
      transform: `translate(${o.x} ${o.y}) scale(${o.size / 1000} ${-o.size / 1000})`,
      glyphs,
    };
  });
  return { items, defs: [...shapes] };
});
</script>
<template>
  <svg
    :viewBox="`0 0 ${WIDTH} ${HEIGHT}`"
    class="paper"
    role="img"
    :aria-label="label"
    xmlns="http://www.w3.org/2000/svg"
  >
    <title>{{ label }}</title>
    <defs><path v-for="[id, d] of material.defs" :key="id" :id="id" :d="d" /></defs>
    <rect width="100%" height="100%" fill="white" />
    <template v-for="(o, index) in material.items" :key="index">
      <rect v-if="o.kind === 'rect'" :x="o.x" :y="o.y" :width="o.width" :height="o.height" :fill="o.color" />
      <polygon v-else-if="o.kind === 'poly'" :points="o.points" :fill="o.color" />
      <g v-else :transform="o.transform" :fill="o.color">
        <use v-for="(g, n) of o.glyphs" :key="n" :href="g.id" :x="g.x" :y="g.y" />
      </g>
    </template>
  </svg>
</template>
