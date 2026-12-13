<script setup>
import { computed, ref } from 'vue';
import { useDesk } from '../store';
import { events, age, stampTime } from '../common';
import { evidence } from '../../domain/document.mjs';
const s = useDesk(),
  props = defineProps({ file: { type: Boolean, default: false } });
const member = ref(''),
  kind = ref(''),
  open = ref(''),
  limit = ref(24);
const items = computed(() =>
  (props.file ? s.file.events : s.events).filter(
    (e) => (!member.value || e.actor === member.value) && (!kind.value || kind.value === e.action),
  ),
);
const fileRef = (id) => s.files.find((f) => f.id === id)?.ref || 'الملف';
</script>
<template>
  <section class="panel timeline-box">
    <div class="filters">
      <h2 v-if="file">سجل الملف</h2>
      <label class="selectwrap"
        ><I name="Users" :size="16" /><select v-model="member" aria-label="المستخدم">
          <option value="">كل الأعضاء</option>
          <option v-for="p in s.team" :value="p.id">{{ p.name }}</option></select
        ><I name="ChevronDown" :size="15" /></label
      ><label class="selectwrap"
        ><I name="ListFilter" :size="17" /><select v-model="kind" aria-label="نوع الحدث">
          <option value="">كل العمليات</option>
          <option v-for="(ev, k) in events" :value="k">{{ ev[0] }}</option></select
        ><I name="ChevronDown" :size="15"
      /></label>
    </div>
    <div v-for="e in items.slice(0, limit)" :key="e.id" class="auditrow">
      <button @click="open = open === e.id ? '' : e.id" class="audit-info">
        <span :class="['minisv', events[e.action][2]]"><I :name="events[e.action][1]" :size="18" /></span
        ><span class="fill"
          ><b
            >{{ events[e.action][0]
            }}<template v-if="e.details.revision"> · إصدار {{ e.details.revision }}</template></b
          ><small
            >{{ s.person(e.actor) }}
            <template v-if="e.details.kind">
              ·
              {{
                evidence.find((x) => x.key === e.details.kind)?.label ||
                (e.details.kind?.startsWith('register.')
                  ? 'إثبات القيد'
                  : e.details.kind?.startsWith('mandate.')
                    ? 'سند التمثيل'
                    : e.details.kind)
              }}</template
            ><template v-if="e.details.member"> · {{ s.person(e.details.member) }}</template></small
          ></span
        ><time>{{ stampTime(e.at) }}</time
        ><I :name="open === e.id ? 'ChevronUp' : 'ChevronDown'" :size="16" /></button
      ><button v-if="!file" class="textbtn" @click="s.go('file', e.dossier, 'events')">
        <bdi>{{ fileRef(e.dossier) }}</bdi
        ><I name="ArrowLeft" :size="16" />
      </button>
      <div class="hash-detail" v-if="open === e.id">
        <label
          v-for="(value, key) of {
            معرف: e.id,
            الأمر: e.details.command || '—',
            'بصمة الحدث': e.sha,
            السابق: e.previous || '—',
            'بصمة المحتوى': e.details.sha || '—',
          }"
          >{{ key }}<code>{{ value }}</code></label
        >
      </div>
    </div>
    <Empty v-if="!items.length" icon="History" text="لا أحداث مطابقة" />
    <div v-if="items.length > limit" class="pad">
      <button class="textbtn" @click="limit += 24">عرض المزيد<I name="ChevronDown" /></button>
    </div>
  </section>
</template>
