<script setup>
import { ref, onBeforeUnmount, computed } from 'vue';
import { get, getBlob } from '../api';
import { useDesk } from '../store';
import { download } from '../common';
import { exportJson } from '../funds.mjs';
import { checkThat, cleanError, digest } from './model';
import { inspect } from '../../domain/flow.mjs';
import { mime } from '../../domain/flow-paper.mjs';
const s = useDesk(),
  p = defineProps({ record: Object, valid: Function, disabled: Boolean }),
  emit = defineEmits(['lost', 'old']);
const issue = ref(''),
  loading = ref('');
const file = p.record,
  stock = file.source,
  head = `acts/${stock.act}/`,
  anchor = digest(file);
const code = `AXL-${stock.office.toUpperCase()}-${stock.ref}-${file.seq}`;
const limit = s.portable && typeof WebAssembly === 'undefined';
const sets = computed(() =>
  file.stage === 'done' ? ['work', 'refs'] : file.stage === 'worksheet' ? ['refs'] : [],
);
const buttons = computed(() => (limit ? ['docx', 'txt'] : ['pdf', 'docx', 'txt', 'zip']));
const kinds = { pdf: 'PDF', docx: 'Word', txt: 'نص', zip: 'الحزمة' };
let disposed = false;
onBeforeUnmount(() => {
  disposed = true;
});
const valid = () => !disposed && p.valid() && !p.disabled && !s.trackingDraft;
async function save(kind, ext = 'json') {
  if (s.busy || !valid() || loading.value) return;
  issue.value = '';
  loading.value = kind + ext;
  await s.task(async () => {
    try {
      let result = null;
      if (kind === 'sheet') {
        result = await get(head + 'fiscal/situation-h');
        checkThat(
          result.etag === file.etag &&
            result.last === file.last &&
            result.workRef === file.current.slots.fiscal.result.ref &&
            result.paper.sha === file.paperReady.sha &&
            digest(result.paper) === digest(file.paperReady),
        );
      } else if (kind === 'axf') {
        result = await get(head + 'finance/export');
        const { sha, ...rest } = result;
        checkThat(
          result.ledger.last === stock.ledger.tip &&
            result.actId === stock.act &&
            result.office === stock.office &&
            digest(rest) === sha,
        );
      } else if (kind !== 'log') {
        result = await getBlob(head + `flow/prints/${file.seq}/${kind}/${ext}`);
        checkThat(
          result instanceof Blob && result.size > 0 && result.type.split(';')[0] === mime[ext].split(';')[0],
        );
      }
      if (!valid()) return;
      // New read after generation: transaction/scope change, archive, payment,
      // assignment, publication, or day rollover must not silently swap outputs.
      const last = await get(head + 'flow');
      if (!valid()) return;
      inspect(last, digest);
      checkThat(anchor === digest(last));
      if (ext === 'json') exportJson(result || last, code + '-' + kind);
      else {
        const stem = code.replace('AXL-', kind === 'work' ? 'AXL-H-' : 'AXL-R-');
        const suffix = { pdf: '-2u.pdf', zip: '-AXP.zip', docx: '.docx', txt: '.txt' };
        download(result, stem + suffix[ext]);
      }
    } catch (e) {
      if (!valid()) return;
      if ([403, 404].includes(e.status)) emit('lost');
      else if (e.status === 401) s.error(e);
      else if ([409, 412].includes(e.status)) {
        issue.value = 'تغيّر الملف أو لم تتطابق النسخة. حدّث المتابعة قبل التصدير.';
        emit('old');
      } else {
        issue.value = cleanError(e);
        if (!e.status) s.notify(issue.value, 'error');
      }
    } finally {
      loading.value = '';
    }
  });
}
</script>
<template>
  <section class="fl-outputs panel" v-if="record.seq">
    <div class="fl-title">
      <h2><I name="FileDown" :size="19" />نسخ للمراجعة</h2>
      <span class="fl-qty">قيد {{ file.seq }}</span>
    </div>
    <div v-for="k in sets" class="fl-packs" :data-pack="k">
      <div>
        <h3>{{ k === 'work' ? 'ورقة الإعداد الجبائية' : 'مراجع المعاملة' }}</h3>
        <small lang="fr">{{ k === 'work' ? 'Préparation H' : 'Suivi des références' }}</small>
      </div>
      <div class="fl-inline">
        <button
          class="btn"
          v-for="t in buttons"
          :data-export="k + '-' + t"
          :disabled="disabled || s.busy > 0 || s.trackingDraft"
          @click="save(k, t)"
        >
          <I :name="loading === k + t ? 'LoaderCircle' : t === 'zip' ? 'Archive' : 'Download'" :size="15" />{{
            kinds[t]
          }}
        </button>
      </div>
    </div>
    <p v-if="!sets.length">
      {{
        record.drift
          ? 'توقّف إصدار النسخ لتغيّر الأساس. السجل أدناه يحفظ تاريخ الدورة، بما فيه أي ورقة سابقة.'
          : 'تتاح نسخة المراجع بعد تأكيد آخر قناة، وورقة الإعداد بعد مراجعتها.'
      }}
    </p>
    <p v-else-if="limit">هذا العارض لا يدعم تنضيد PDF. افتح ملف التجربة في متصفح مستقل.</p>
    <p v-else>
      الحزمة تضمّ PDF وWord والنص وبيان المطابقة والبصمات. لا يُعدّ PDF الجديد مفحوصًا قبل اختباره مستقلًا.
    </p>
    <div class="fl-downloads">
      <span>بيانات <bdi>JSON</bdi></span
      ><button
        class="textbtn"
        v-for="[k, label] in [
          ['log', 'سجل المتابعة'],
          ['axf', 'دفتر التحصيل'],
          ...(file.stage === 'done' ? [['sheet', 'الورقة المُراجَعة']] : []),
        ]"
        :data-export="k"
        :disabled="disabled || s.busy > 0 || s.trackingDraft"
        @click="save(k)"
      >
        <I name="Download" :size="15" />{{ label }}
      </button>
    </div>
    <div v-if="issue" role="alert" class="fl-error">{{ issue }}</div>
    <small
      >النسخ غير مشفّرة. لا تشارك إلا بيانات التمرين.{{
        s.trackingDraft ? ' أكمل الإجراء أو اترك الحقول أولًا.' : ''
      }}</small
    >
  </section>
</template>
