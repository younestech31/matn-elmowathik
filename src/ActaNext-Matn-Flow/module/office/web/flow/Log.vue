<script setup>
import { ref, computed } from 'vue';
import { useDesk } from '../store';
import { ar, stampTime } from '../common';
import { past, icon, title } from './model';
const s = useDesk(),
  p = defineProps({ record: Object });
const q = ref(''),
  full = ref(false);
const filtered = computed(() =>
  [...p.record.log]
    .reverse()
    .filter((x) =>
      ar(
        [
          x.seq,
          x.data.desk,
          x.data.ref,
          x.data.index,
          x.data.reason,
          past[x.action],
          title(x.track),
          s.person(x.by),
          x.sha,
        ].join(' '),
      ).includes(ar(q.value)),
    ),
);
const shown = computed(() => (full.value ? filtered.value : filtered.value.slice(0, 5)));
</script>
<template>
  <section class="fl-history panel" v-if="record.seq">
    <div class="fl-title">
      <h2>
        <I name="History" :size="19" />سجل الدورة والقيود السابقة <span class="num">{{ record.seq }}</span>
      </h2>
      <label v-if="record.seq > 2" class="text-search fl-search"
        ><I name="Search" :size="16" /><input
          type="search"
          aria-label="بحث في القيود"
          v-model="q"
          placeholder="مرجع أو إجراء أو سبب"
      /></label>
    </div>
    <div v-if="!shown.length" class="fl-empty">لا قيد بهذا الاختيار.</div>
    <details class="fl-logline" v-for="x in shown" :key="x.sha" :data-event="x.seq">
      <summary>
        <bdi class="fl-number" dir="ltr">{{ x.seq }}</bdi
        ><span
          ><b>{{ past[x.action] }}</b
          ><small>{{ title(x.track) }} · {{ s.person(x.by) }}</small></span
        ><bdi dir="ltr">{{ x.data.ref }}</bdi
        ><time>{{ stampTime(x.at) }}</time
        ><I name="ChevronDown" :size="15" />
      </summary>
      <div class="fl-logtext">
        <span v-if="x.data.day"
          >تاريخ الإجراء: <bdi dir="ltr">{{ x.data.day }}</bdi></span
        >
        <span v-if="x.data.desk">الجهة: {{ x.data.desk }}</span>
        <span v-if="x.data.index"
          >الفهرس: <bdi>{{ x.data.index }}</bdi></span
        >
        <span v-if="x.data.reason">السبب: {{ x.data.reason }}</span>
        <span v-if="x.data.channels">القنوات: {{ x.data.channels.map(title).join('، ') }}</span>
        <span v-if="x.data.due"
          >الموعد: <bdi dir="ltr">{{ x.data.due }}</bdi></span
        >
        <label
          >بصمة القيد <code>{{ x.sha }}</code></label
        >
        <label v-if="x.previous"
          >السابق <code>{{ x.previous }}</code></label
        >
      </div>
    </details>
    <button class="textbtn fl-more" v-if="filtered.length > 5" @click="full = !full">
      {{ full ? 'أحدث خمسة قيود' : 'عرض كل القيود (' + filtered.length + ')'
      }}<I :name="full ? 'ChevronUp' : 'ChevronDown'" :size="15" />
    </button>
  </section>
</template>
