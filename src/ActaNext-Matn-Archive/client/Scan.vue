<script setup>
import { ref, watch, computed, nextTick } from 'vue';
import { s, view, modal } from './state.mjs';
import { fold, compact } from '../core/search.mjs';
import { rawLine } from './labels.mjs';
const props = defineProps({ focusLine: Number, large: Boolean });
const emit = defineEmits(['line']);
const zoom = ref(100),
  show = ref(true),
  plate = ref(null),
  sheet = ref(null);
const p = computed(() => view.value?.result.pages[s.page]);
const low = computed(() => p.value.lines.flat().filter((w) => w[5] < 75).length);
const words = computed(() => {
  if (!show.value) return [];
  const a = p.value,
    arr = [],
    tokens = fold(s.searched).split(' ').filter(Boolean);
  a.lines.forEach((line, j) => {
    const full = compact(fold(rawLine(line)));
    for (const [i, w] of line.entries()) {
      const norm = fold(w[0]);
      const hit =
        norm &&
        tokens.some((t) => norm.includes(t) || (/^\d+$/.test(norm) && t.includes(norm) && full.includes(t)));
      if (hit || w[5] < 75) {
        arr.push({
          id: j + '.' + i,
          line: j,
          tip: w[0] + ' · ' + w[5] + '٪',
          class: hit ? 'match' : 'low',
          style: rect(w[1], w[2], w[3], w[4]),
        });
      }
    }
  });
  return arr;
});
function rect(x, y, w, h) {
  const a = p.value;
  return {
    left: (100 * Math.max(0, x - 5)) / a.w + '%',
    top: (100 * Math.max(0, y - 4)) / a.h + '%',
    width: (100 * Math.min(w + 10, a.w - x)) / a.w + '%',
    height: (100 * Math.min(h + 9, a.h - y)) / a.h + '%',
  };
}
const current = computed(() => {
  const l = p.value.lines[props.focusLine];
  if (!l) return null;
  const x = Math.min(...l.map((w) => w[1])),
    y = Math.min(...l.map((w) => w[2]));
  return rect(x, y, Math.max(...l.map((w) => w[1] + w[3])) - x, Math.max(...l.map((w) => w[2] + w[4])) - y);
});
let dragging = null;
function pan(e) {
  if (zoom.value <= 100 || e.pointerType !== 'mouse' || e.button !== 0) return;
  let k = plate.value;
  dragging = [e.clientX + k.scrollLeft, e.clientY + k.scrollTop];
  k.setPointerCapture(e.pointerId);
}
function move(e) {
  let k = plate.value;
  if (!dragging || !k?.hasPointerCapture(e.pointerId)) return;
  k.scrollLeft = dragging[0] - e.clientX;
  k.scrollTop = dragging[1] - e.clientY;
}
function reset() {
  dragging = null;
  zoom.value = 100;
  plate.value?.scrollTo(0, 0);
}
async function adjust(value) {
  const el = plate.value;
  const x = (el.scrollLeft + el.clientWidth / 2) / el.scrollWidth,
    y = (el.scrollTop + el.clientHeight / 2) / el.scrollHeight;
  zoom.value = Math.max(75, Math.min(325, value));
  await nextTick();
  el.scrollTo(x * el.scrollWidth - el.clientWidth / 2, y * el.scrollHeight - el.clientHeight / 2);
}
watch(() => s.page, reset);
</script>
<template>
  <section class="preview" :class="{ large: props.large }" v-if="p">
    <div class="panel-toolbar">
      <strong><I n="spark" :z="17" />صورة المسح</strong>
      <div class="zoom" dir="ltr">
        <button class="ico" title="تصغير" aria-label="تصغير" :disabled="zoom <= 75" @click="adjust(zoom - 25)">
          <I n="small" :z="16" />
        </button>
        <button class="scale" title="إعادة الضبط" aria-label="إعادة ضبط التكبير" @click="reset">
          {{ zoom }}%
        </button>
        <button class="ico" title="تكبير" aria-label="تكبير" :disabled="zoom >= 325" @click="adjust(zoom + 25)">
          <I n="add" :z="16" />
        </button>
      </div>
      <button
        class="ico"
        :class="{ on: show }"
        :aria-pressed="show"
        title="تظليل الكلمات منخفضة الثقة ونتائج البحث"
        aria-label="تظليل الكلمات"
        @click="show = !show"
      >
        <I n="low" :z="17" />
      </button>
      <button
        v-if="!props.large"
        class="ico"
        title="معاينة كبيرة"
        aria-label="معاينة كبيرة"
        data-id="expand"
        @click="modal('image')"
      >
        <I n="expand" :z="17" />
      </button>
    </div>
    <div
      class="stage"
      ref="plate"
      dir="ltr"
      @pointerdown="pan"
      @pointermove="move"
      @lostpointercapture="dragging = null"
      :class="{ magnified: zoom > 100 }"
    >
      <div class="mat">
        <figure ref="sheet" class="sheet" :style="{ '--scale': zoom / 100, '--ratio': p.w / p.h }">
          <img
            :src="'data:image/jpeg;base64,' + s.now.photos[s.page]"
            :alt="'معاينة رمادية للصفحة ' + (s.page + 1) + ' بعد تصحيح الاتجاه'"
            :width="p.w"
            :height="p.h"
            draggable="false"
          />
          <i
            v-for="a of words"
            :key="a.id"
            class="box"
            :class="a.class"
            :title="a.tip"
            :style="a.style"
            @click="emit('line', a.line)"
          ></i>
          <i v-if="current" class="box focused" :style="current"></i>
        </figure>
      </div>
    </div>
    <div class="scan-foot">
      <span v-if="show && low" class="low-count"
        ><b></b>ثقة أقل من 75٪ <bdi>({{ low }})</bdi></span
      ><span v-else>معاينة رمادية · ليست الأصل</span>
      <span v-if="p.angle || view.cfg.turn" title="الزاوية المصححة باتجاه عقارب الساعة"
        ><I n="rot" :z="14" /> <bdi>{{ (p.angle / 100 + view.cfg.turn).toFixed(2) }}°</bdi></span
      ><span v-else dir="ltr">{{ p.w }} × {{ p.h }}</span>
    </div>
  </section>
</template>
