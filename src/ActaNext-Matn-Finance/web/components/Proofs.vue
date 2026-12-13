<script setup>
import { computed, ref } from 'vue';
import { useDesk } from '../store';
import { releaseById } from '../../domain/studio.mjs';
import { evidenceFor } from '../../domain/document.mjs';
import { download, prettySize, stampTime } from '../common';
import { getBlob, send } from '../api';
const s = useDesk(),
  file = computed(() => s.file),
  picker = ref(null),
  active = ref('');
const evidence = computed(() => {
  const source = s.page === 'intake' ? s.newFile : s.doc || file.value.form;
  const edition = releaseById(s.studio, source?.chosen);
  return evidenceFor(source, edition?.recipe.plan);
});
const count = computed(() => evidence.value.filter((e) => e.required).length);
const proof = (k) => file.value.proofs.find((x) => x.key === k);
const needed = computed(() => evidence.value.filter((x) => x.required && !proof(x.key)));
const base = () => `dossiers/${file.value.id}/evidence`;
async function add(k) {
  await s.command(base(), { generation: file.value.generation, key: k, sample: true }, 'أُرفقت عينة تدريبية');
}
async function complete() {
  await s.task(async () => {
    if (!(await s.flush())) return;
    s.commandPending = true;
    let gen = file.value.generation;
    const id = file.value.id,
      scope = s.scope;
    try {
      for (const e of needed.value) {
        if (s.scope !== scope) return;
        let r = await send(`dossiers/${id}/evidence`, { generation: gen, key: e.key, sample: true });
        gen = r.generation;
      }
      if (s.scope === scope) s.notify('أُرفقت عينات الوثائق المطلوبة');
    } finally {
      try {
        if (s.scope === scope) {
          await s.refreshFile();
          await s.reload();
        }
      } finally {
        s.commandPending = false;
      }
    }
  });
}
async function detach(e) {
  const p = proof(e.key),
    gen = file.value.generation,
    scope = s.scope,
    target = base();
  if (
    (await s.ask({
      title: 'سحب الوثيقة من الملف؟',
      body:
        e.label +
        ' · ستبقى عملية السحب في السجل.' +
        (e.required ? ' لن يسمح بإرسال العقد للمراجعة حتى تعويضها.' : ''),
      ok: 'سحب الوثيقة',
      danger: true,
    })) &&
    s.scope === scope
  )
    await s.command(
      target + '/withdraw',
      { key: e.key, generation: gen, id: p.id },
      'سُحبت الوثيقة من القائمة النشطة',
    );
}
async function fetchOne(e) {
  const p = proof(e.key);
  await s.task(async () => {
    const scope = s.scope,
      ref = file.value.ref;
    const data = await getBlob(base() + '/' + p.id);
    if (s.scope === scope && !s.loading) download(data, p.sample ? ref + '-' + p.key + '.txt' : p.name);
  });
}
function select(k) {
  active.value = k;
  picker.value.value = '';
  picker.value.click();
}
async function upload() {
  const f = picker.value.files[0];
  if (!f) return;
  if (f.size > 2097152 || !['application/pdf', 'image/jpeg', 'image/png'].includes(f.type))
    return s.notify('المسموح PDF أو PNG أو JPEG حتى 2 ميغابايت.', 'error');
  const generation = file.value.generation,
    scope = s.scope,
    target = base(),
    selected = active.value;
  const r = new FileReader();
  r.onload = async () => {
    if (s.scope !== scope || !s.canAttach) return;
    await s.command(
      target,
      { key: selected, generation, name: f.name, content: r.result.split(',')[1] },
      'حُفظت الوثيقة التجريبية',
    );
  };
  r.onerror = () => {
    if (s.scope === scope) s.notify('تعذّرت قراءة الوثيقة.', 'error');
  };
  r.readAsDataURL(f);
}
</script>
<template>
  <div class="panel proofs" id="proofs">
    <div class="box-head">
      <h2>الوثائق المطلوبة</h2>
      <span class="num" dir="ltr">{{ count - needed.length }} / {{ count }}</span>
    </div>
    <div v-if="s.allowFiles && s.canAttach" class="uploadhint">
      <input
        type="file"
        hidden
        ref="picker"
        @change="upload"
        accept="image/jpeg,image/png,application/pdf"
      />ملفات تدريبية فقط: PDF أو JPEG أو PNG، حتى 2 ميغابايت.
    </div>
    <div v-for="e of evidence" class="proof-row" :data-proof="e.key">
      <I
        :name="proof(e.key) ? 'CircleCheck' : 'CircleDashed'"
        :class="proof(e.key) ? 'good' : 'muted'"
        :size="19"
      />
      <span class="fill"
        ><b>{{ e.label }}</b
        ><small v-if="proof(e.key)" :title="stampTime(proof(e.key).at) + ' · ' + proof(e.key).sha"
          >{{ proof(e.key).name }} · <bdi>{{ prettySize(proof(e.key).size) }}</bdi></small
        ><small v-else :class="{ 'warn-text': e.required }">{{
          e.required ? 'غير مرفق' : 'اختياري'
        }}</small></span
      >
      <template v-if="proof(e.key)"
        ><button class="iconbtn" :title="'تنزيل ' + e.label" @click="fetchOne(e)">
          <I name="Download" :size="17" /></button
        ><button
          v-if="s.canAttach"
          class="iconbtn remove"
          :title="'سحب ' + e.label"
          @click="detach(e)"
          :disabled="s.busy"
        >
          <I name="Trash2" :size="17" /></button
      ></template>
      <template v-else-if="s.canAttach"
        ><button class="textbtn" :disabled="s.busy" @click="add(e.key)">
          <I name="Plus" :size="15" />إرفاق عينة</button
        ><button class="iconbtn" v-if="s.allowFiles" :title="'رفع ' + e.label" @click="select(e.key)">
          <I name="Upload" :size="16" /></button
      ></template>
    </div>
    <div v-if="s.canAttach && needed.length" class="proof-end">
      <button class="btn softgreen" :disabled="s.busy" @click="complete">
        <I name="Paperclip" :size="16" />إرفاق كل العينات المطلوبة
      </button>
    </div>
  </div>
</template>
