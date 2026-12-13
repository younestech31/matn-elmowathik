<script setup>
import { computed, ref, reactive, watch, onBeforeUnmount } from 'vue';
import { s, choicesInk, folderOf, dismiss, add, localFolder, fileData } from './state.mjs';
import { origins, languages, types, byteLabel, short } from './labels.mjs';
import { sniff, config, sha, errorMessage, clean, pack64, need } from '../core/base.mjs';
import Settings from './Settings.vue';
const selected = ref(s.step?.folder || '');
const live = computed(() => s.folders.filter((f) => !f.archived));
const eligible = computed(() =>
  choicesInk.value.filter((c) => !selected.value || c.folder.id === selected.value),
);
const available = computed(() => {
  let a = eligible.value.map((c) => ({
    id: c.key,
    from: 'sample',
    name: c.title,
    lang: c.lang,
    sub: c.file.split('.').at(-1).toUpperCase() + ' · ' + languages[c.lang],
    folder: c.folder.id,
    kind: c.kind,
    sha: c.sha,
  }));
  if (s.uploads)
    a.push({
      id: 'scan',
      from: 'scan',
      name: 'ملف من الجهاز',
      sub: 'PDF · PNG · JPEG',
      kind: 'other',
      lang: 'ara+fra',
    });
  for (let f of live.value) {
    if (selected.value && selected.value !== f.id) continue;
    for (let e of f.evidence || [])
      if (!s.cards.some((c) => c.folder === f.id && c.sha === e.sha))
        a.push({
          from: 'evidence',
          id: 'proof-' + e.id,
          source: e.id,
          folder: f.id,
          name: e.name || 'مرفق',
          sub: 'مرفق الملف · ' + f.ref,
          sha: e.sha,
          lang: 'ara+fra',
          kind: 'other',
        });
    for (let k of f.flow?.kinds || [])
      if (!s.cards.some((c) => c.folder === f.id && c.source.pin === f.flow.last && c.source.type === k))
        a.push({
          from: k,
          source: f.flow.last,
          id: f.id + '-' + k,
          folder: f.id,
          name: origins[k],
          sub: f.ref + ' · PDF · #' + f.flow.seq,
          kind: k === 'work' ? 'money' : 'notice',
          lang: 'ara+fra',
        });
  }
  return a;
});
const choice = ref(s.step?.source || available.value[0]?.id || ''),
  kind = ref(''),
  title = ref(''),
  cfg = reactive(config());
const chosen = computed(() => available.value.find((t) => t.id === choice.value));
const folder = computed(() => folderOf(chosen.value?.folder || selected.value));
const file = ref(null),
  loading = ref(false),
  checked = ref(false),
  newFile = ref(null);
let version = 0,
  raw = null;
function reset(n) {
  version++;
  raw = null;
  file.value = null;
  checked.value = false;
  title.value = n?.from === 'scan' ? '' : n?.name || '';
  kind.value = n?.kind || 'other';
  Object.assign(cfg, config(n?.lang));
  s.dialogError = '';
  if (newFile.value) newFile.value.value = '';
  loading.value = false;
}
watch(selected, () => {
  choice.value = available.value.find((e) => e.id === choice.value)?.id || available.value[0]?.id || '';
  reset(chosen.value);
});
watch(choice, () => reset(chosen.value), { immediate: true });
async function upload(e) {
  const f = e.target.files?.[0],
    t = ++version;
  raw = null;
  file.value = null;
  checked.value = false;
  s.dialogError = '';
  loading.value = false;
  if (!f) return;
  loading.value = true;
  try {
    let b = await fileData(f);
    if (t !== version) return;
    const info = sniff(b);
    const digest = sha(b);
    let prev = s.cards.find((v) => v.folder === folder.value?.id && v.sha === digest);
    need(!prev, 'هذا المحتوى محفوظ في الملف بعنوان «' + prev?.title + '».', 'ARC_DUPLICATE');
    file.value = { ...info, length: b.length, sha: digest };
    raw = pack64(b);
    if (!title.value) title.value = clean(f.name.replace(/\.[^.]+$/, '')).slice(0, 90);
  } catch (x) {
    if (version === t) s.dialogError = errorMessage(x);
  } finally {
    if (version === t) loading.value = false;
  }
}
function commit() {
  const c = chosen.value;
  if (!c || s.saving) return;
  if (clean(title.value).length < 3) {
    s.dialogError = 'أدخل عنوانًا من 3 إلى 90 حرفًا.';
    return;
  }
  if (!folder.value) {
    s.dialogError = 'حدّد ملف العقد أولًا.';
    return;
  }
  if (c.from === 'scan' && (!raw || !checked)) {
    s.dialogError = 'اختر ملفًا مصطنعًا وأكّد فحصه.';
    return;
  }
  add(folder.value.id, {
    from: c.from,
    source: c.from === 'scan' ? raw : c.source || c.id,
    kind: kind.value,
    title: clean(title.value),
    settings: { ...cfg },
  });
}
onBeforeUnmount(() => {
  version++;
  raw = null;
});
</script>
<template>
  <div role="form" id="add-form" class="stack" autocomplete="off">
    <label
      >ملف العقد<select data-id="add-folder" v-model="selected">
        <option value="">كل الملفات المتاحة</option>
        <option v-for="f of live" :value="f.id">{{ f.ref }} · {{ f.address }}</option>
      </select></label
    >
    <label v-if="available.length"
      >مصدر الوثيقة<select data-id="source" v-model="choice">
        <option v-for="c of available" :value="c.id">{{ c.name }} · {{ c.sub }}</option>
      </select></label
    >
    <div v-else class="note">
      <I n="info" />لا مصدر جديد لهذا الملف. اختر ملفًا آخر أو راجع النسخة المحفوظة.
    </div>
    <template v-if="chosen">
      <div v-if="chosen.from === 'scan'" class="upload-area">
        <label class="dropzone"
          ><I n="uploadCloud" :z="26" />اختر صورة أو ملف PDF<input
            ref="newFile"
            type="file"
            data-id="scan-file"
            accept=".jpg,.jpeg,.png,.pdf"
            @change="upload"
        /></label>
        <small
          >حتى 4 ملايين بايت، 5 صفحات، صورة ثابتة حتى 12 مليون بكسل.
          {{ s.scanner ? 'يتطلب الخادم موافقة فاحص محلي.' : 'لا يوجد فحص آلي للفيروسات في هذا الوضع.' }}</small
        >
        <div class="subrow" v-if="file">
          <span dir="ltr">{{ file.type.toUpperCase() }} · {{ byteLabel(file.length) }}</span
          ><bdi class="mono">{{ short(file.sha) }}</bdi>
        </div>
        <label class="check"
          ><input type="checkbox" v-model="checked" data-id="synthetic" />أؤكد أن الملف تدريبي مصطنع، موثوق
          وفُحص قبل الاستيراد.</label
        >
      </div>
      <div class="note source-card" :class="{ green: folder }">
        <I n="link" :z="17" /><span v-if="folder"
          ><b
            >يرتبط بـ <bdi>{{ folder.ref }}</bdi></b
          >
          · {{ folder.address
          }}<small v-if="chosen.from === 'sample'">عينة مصطنعة. تُقرأ من بايتات الأصل.</small
          ><small v-else-if="['work', 'refs'].includes(chosen.from)"
            >PDF من قيد المتابعة الحالي. يتوقّف عند تغيّر المرجع.</small
          ></span
        ><span v-else>حدّد ملف العقد من الحقل الأول.</span>
      </div>
      <div class="two title-fields">
        <label
          >عنوان الفهرسة<input
            data-id="new-title"
            maxlength="90"
            required
            minlength="3"
            placeholder="أدخل عنوانًا موجزًا"
            v-model="title"
        /></label>
        <label
          >التصنيف<select data-id="kind" v-model="kind">
            <option v-for="(v, k) of types" :value="k">{{ v }}</option>
          </select></label
        >
      </div>
      <Settings :cfg="cfg" />
      <p class="micro-note">
        <I n="info" :z="16" />يُحفظ الأصل دون تعديل أو حذف في هذا المختبر. لن تُستكمل قائمة الإيداع بمجرد
        الأرشفة.
      </p>
      <p v-if="s.device && !s.canRead" class="note">القراءة غير متاحة هنا. نزّل الصفحة وافتحها بمتصفح حديث.</p>
    </template>
    <div class="actions">
      <button type="button" class="btn" :disabled="s.saving" @click="dismiss">إلغاء</button
      ><button
        type="button"
        @click="commit"
        class="btn primary"
        data-id="enqueue"
        :disabled="
          !chosen ||
          loading ||
          s.saving ||
          !s.canRead ||
          !folder ||
          !!s.job ||
          (chosen.from === 'scan' && (!file || !checked))
        "
      >
        <I :n="s.saving ? 'spinner' : 'scan'" :class="{ turn: s.saving }" />حفظ وبدء القراءة
      </button>
    </div>
  </div>
</template>
