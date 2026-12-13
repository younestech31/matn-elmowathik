<script setup>
import { onMounted, onBeforeUnmount, ref, nextTick } from 'vue';
const props = defineProps({ title: String, width: { type: [String, Number], default: 520 }, fixed: Boolean });
const emit = defineEmits(['close']);
const el = ref(null);
let before;
function close() {
  if (!props.fixed) emit('close');
}
function key(e) {
  if (!el.value || [...document.querySelectorAll('.veil')].at(-1) !== el.value) return;
  if (e.key === 'Escape') {
    e.preventDefault();
    e.stopImmediatePropagation();
    close();
  }
  if (e.key !== 'Tab') return;
  const focus = [
    ...el.value.querySelectorAll(
      'button:not(:disabled), input:not(:disabled), textarea, select,[tabindex="0"]',
    ),
  ].filter((x) => x.offsetWidth);
  if (!focus.length) return;
  const last = focus.at(-1),
    first = focus[0];
  if (e.shiftKey && document.activeElement === first) {
    e.preventDefault();
    last.focus();
  } else if (!e.shiftKey && document.activeElement === last) {
    e.preventDefault();
    first.focus();
  }
}
onMounted(async () => {
  before = document.activeElement;
  document.body.classList.add('has-modal');
  document.addEventListener('keydown', key, true);
  await nextTick();
  (
    el.value?.querySelector('[autofocus], [data-autofocus]') || el.value?.querySelector('[role=dialog]')
  )?.focus();
});
onBeforeUnmount(() => {
  document.removeEventListener('keydown', key, true);
  if (document.querySelectorAll('.veil').length < 2) document.body.classList.remove('has-modal');
  before?.focus?.({ preventScroll: true });
});
</script>
<template>
  <Teleport to="body"
    ><div class="veil" ref="el" @mousedown.self="close">
      <section
        tabindex="-1"
        role="dialog"
        aria-modal="true"
        :aria-label="title"
        class="dialog"
        :style="{ maxWidth: width + 'px' }"
      >
        <header>
          <h2>{{ title }}</h2>
          <button class="iconbtn" v-if="!fixed" aria-label="إغلاق" @click="close"><I name="X" /></button>
        </header>
        <div class="dialog-content"><slot /></div>
        <footer v-if="$slots.footer"><slot name="footer" /></footer>
      </section></div
  ></Teleport>
</template>
