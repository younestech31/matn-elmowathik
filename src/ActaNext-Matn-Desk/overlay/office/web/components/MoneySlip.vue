<script setup>
import { getBlob } from '../api';
import { download } from '../common';
import { useDesk } from '../store';
import { onBeforeUnmount } from 'vue';
const s = useDesk(),
  props = defineProps({ value: Object, openCenter: Function }),
  emit = defineEmits(['close']);
const scope = s.scope,
  office = s.user.login,
  origin = s.page,
  originTab = s.tab;
let disposed = false;
onBeforeUnmount(() => (disposed = true));
async function save() {
  await s.task(async () => {
    const file = await getBlob(props.value.path + 'docx');
    if (
      !disposed &&
      s.scope === scope &&
      s.user?.login === office &&
      origin === s.page &&
      s.tab === originTab &&
      !s.switching
    )
      download(file, props.value.label);
  });
}
const print = () => window.print();
</script>
<template>
  <Modal title="معاينة المستند المالي" :width="730" @close="emit('close')">
    <article class="money-paper">
      <div class="slip-banner">
        <b>ActaNext</b><span>{{ value.view.notice }}</span>
      </div>
      <h2>{{ value.view.title }}</h2>
      <p class="slip-key">
        <bdi>{{ value.view.ref }}</bdi> · المراجعة {{ value.revision }}
      </p>
      <section v-for="part of value.view.sections" :key="part.head">
        <h3>
          <bdi>{{ part.head }}</bdi>
        </h3>
        <div v-for="row of part.rows" :class="['slip-line', row.style]">
          <span v-if="row.ar || row.fr"
            ><bdi v-if="row.ar">{{ row.ar }}</bdi
            ><i v-if="row.ar && row.fr"> / </i><bdi v-if="row.fr" dir="ltr" lang="fr">{{ row.fr }}</bdi></span
          >
          <bdi dir="auto">{{ row.value }}</bdi>
        </div>
      </section>
    </article>
    <template #footer>
      <button class="btn solid slip-word" :disabled="s.busy > 0" @click="save">
        <I name="FileDown" :size="17" />تنزيل Word
      </button>
      <button
        v-if="openCenter"
        class="btn desk-slip"
        @click="openCenter(true)"
        :disabled="s.busy > 0"
        :title="value.row ? 'مطابقة الوصل مع كشف الفترة ثم الطباعة' : 'فتح المستند المالي في مركز الطباعة'"
      >
        <I name="FileCheck2" :size="17" />{{ value.row ? 'مطابقة' : 'PDF' }}</button
      ><button class="btn" @click="print"><I name="Printer" :size="17" />طباعة</button>
      <button class="textbtn push" @click="emit('close')">إغلاق</button>
    </template>
  </Modal>
</template>
