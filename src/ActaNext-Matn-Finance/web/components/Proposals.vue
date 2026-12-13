<script setup>
import { choiceValues } from '../../domain/mandates.mjs';
import { computed, ref } from 'vue';
import { useDesk } from '../store';
import { C, fieldValue, ord, immutable } from '../../domain/document.mjs';
import { clone, download } from '../common';
const s = useDesk(),
  etag = s.act.etag,
  version = s.act.ordinal,
  source = clone(s.doc);
const groups = ref(
  source.fields
    .filter((f) => !immutable(f) && !s.lockedByMoney(f.id))
    .map((f) => ({
      f,
      clear: false,
      entries: source.clauses.flatMap((c, i) =>
        c.variants.ar.runs
          .filter((r) => r.type === 'fieldRef' && r.key === f.id)
          .map((r) => ({
            occurrenceId: r.uid,
            key: f.id,
            title: ord(i) + ' · ' + c.variants.ar.title,
            value: '',
          })),
      ),
    }))
    .map((g) => {
      if (!g.entries.length) g.entries.push({ key: g.f.id, title: 'حقل دون مواضع', value: '' });
      return g;
    }),
);
const payload = computed(() => ({
  entries: groups.value.flatMap((g) => g.entries.filter((r) => C.norm(r.value)).map(({ title, ...r }) => r)),
  clear: groups.value.filter((g) => g.clear).map((g) => g.f.id),
}));
const check = computed(() =>
  C.reconcile(
    { ...source, fields: source.fields.map((f) => ({ ...f, label: f.labels.ar })) },
    payload.value.entries,
    payload.value.clear,
  ),
);
const conflicts = computed(() => new Map(check.value.conflicts.map((v) => [v.key, v.values])));
const count = computed(
  () => new Set([...payload.value.entries.map((r) => r.key), ...payload.value.clear]).size,
);
const changed = computed(() =>
  check.value.ok ? check.value.doc.fields.filter((f, i) => source.fields[i].value !== f.value) : [],
);
function choose(g, v) {
  g.clear = v === null;
  g.entries.forEach((r, i) => (r.value = i ? '' : v || ''));
}
function saveCopy() {
  download(
    new Blob([JSON.stringify(payload.value)], { type: 'application/json' }),
    s.file.ref + '-entries.json',
  );
}
async function apply() {
  if (!check.value.ok || s.busy || !changed.value.length) return;
  if (
    await s.command('document', payload.value, 'حُفظت الدفعة بإصدار واحد.', { method: 'PATCH', tag: etag })
  ) {
    s.modal = '';
    s.sideOpen = false;
  }
}
async function close() {
  if (
    count.value &&
    !(await s.ask({
      title: 'تجاهل المقترحات؟',
      body: 'لم تُطبّق أي قيمة في هذه الدفعة.',
      ok: 'تجاهل',
      danger: true,
    }))
  )
    return;
  s.modal = '';
}
</script>
<template>
  <Modal title="تعبئة الحقول حسب المواضع" :width="750" @close="close">
    <p class="note">
      إصدار {{ version }} · تكفي قيمة واحدة لكل حقل. الفراغ لا يمسح القيمة. إذا اختلف مقترحان يتوقف حفظ الدفعة
      كلها حتى تختار بينهما.
    </p>
    <div v-if="!check.ok" class="notice error" role="alert">
      <I name="TriangleAlert" /><span>{{
        conflicts.size ? 'قيم متعارضة. اختر قيمة واحدة لكل حقل ملوّن. لم تتغير المسودة.' : check.errors[0]
      }}</span>
    </div>
    <div
      v-for="g in groups"
      class="proposal-group"
      :class="{ collision: conflicts.has(g.f.id) }"
      :data-group="g.f.id"
    >
      <div class="flex allow-wrap">
        <b>{{ g.f.labels.ar }}</b
        ><span>{{ fieldValue(g.f) }}</span
        ><label v-if="!choiceValues(g.f.id)" class="clear-option"
          ><input type="checkbox" v-model="g.clear" />مسح صريح</label
        >
      </div>
      <label v-for="r in g.entries" class="proposal-row"
        ><small>{{ r.title }}</small
        ><select v-if="choiceValues(g.f.id)" :data-entry="r.occurrenceId" v-model="r.value">
          <option value="">دون تغيير</option>
          <option v-for="v in choiceValues(g.f.id)">{{ v }}</option></select
        ><input
          v-else
          v-model="r.value"
          dir="auto"
          :data-entry="r.occurrenceId"
          :maxlength="400"
          :type="g.f.kind === 'date' ? 'date' : 'text'"
          placeholder="اتركه فارغًا لتجاهله"
      /></label>
      <div v-if="conflicts.has(g.f.id)" class="proposal-choices">
        <b>اختيار:</b><button v-for="v in conflicts.get(g.f.id)" @click="choose(g, v)">{{ v }}</button
        ><button v-if="g.clear" @click="choose(g, null)">مسح القيمة</button>
      </div>
    </div>
    <template #footer
      ><button class="btn solid" :disabled="s.busy || !check.ok || !changed.length" @click="apply">
        تطبيق الدفعة ({{ changed.length }})</button
      ><button class="btn plain" @click="close">إلغاء</button
      ><button v-if="count" class="textbtn push" @click="saveCopy">تنزيل المقترحات</button></template
    >
  </Modal>
</template>
