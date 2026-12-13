<script setup>
import { computed } from 'vue';
import { useDesk } from '../store';
import { formAgents, validChecks, principalLabel } from '../../domain/mandates.mjs';
import { pin, stampTime } from '../common';
const s = useDesk(),
  file = computed(() => s.file),
  agents = computed(() => formAgents(file.value.form));
const active = computed(() => (s.dirty ? new Map() : validChecks(file.value)));
const textOrProof = computed(() => s.validation.errors.filter((e) => e.type !== 'verification'));
const canCheck = computed(() => s.reviewer && s.act?.state === 'draft' && !file.value.archived);
const historyFor = (id) => (file.value.checks || []).filter((c) => c.role === id);
const errorsFor = (id) => textOrProof.value.filter((e) => e.key?.endsWith('.' + id) && e.type !== 'proof');
const proof = (k) => file.value.proofs.find((p) => p.key === k);
async function decide(id, verdict) {
  if (!canCheck.value || s.busy) return;
  const verify = verdict === 'verify',
    scope = s.scope;
  const data = {
    ...pin(s.act),
    generation: file.value.generation,
    roleId: id,
    priorId: active.value.get(id)?.id || null,
    verdict,
  };
  const a = agents.value.find((x) => x.id === id);
  const result = await s.ask({
    title: verify ? 'تسجيل فحص السند؟' : 'ما المطلوب مراجعته؟',
    body:
      principalLabel(file.value.form, id) +
      ' · ' +
      a.p.name +
      ' · ' +
      a.p.agent.number +
      ' · الإصدار ' +
      s.act.ordinal +
      '. ' +
      (verify
        ? 'بتسجيل النتيجة تؤكد أنك راجعت شاهد التمثيل والصفة والنطاق والتواريخ في هذا المثال. هذا فحص تدريبي وليس توثيقًا.'
        : 'يظل إرسال المسودة متوقفًا حتى ينجح الفحص.'),
    ok: verify ? 'تسجيل الفحص' : 'إعادة للتدقيق',
    reason: !verify,
    label: 'سبب الإعادة',
    danger: !verify,
  });
  if (!result || s.scope !== scope) return;
  if (!verify) data.reason = result;
  await s.command('mandates', data, verify ? 'سُجّل فحص السند للإصدار الحالي' : 'سُجّلت ملاحظة على السند');
}
</script>
<template>
  <article class="panel power-panel" id="powers" v-if="agents.length">
    <div class="box-head">
      <h2 class="flex"><I class="good" name="ShieldCheck" />الصفات وسندات التمثيل</h2>
      <span class="num" dir="ltr"
        >{{ [...active.values()].filter((c) => c.verdict === 'verify').length }} / {{ agents.length }}</span
      >
    </div>
    <div class="agent-data" v-for="{ p, id } in agents" :id="'power-' + id" :data-power="id">
      <div class="between allow-wrap">
        <b>{{ principalLabel(file.form, id) }} · {{ p.name || 'لم يُسمَّ' }}</b>
        <span class="power-state" :class="active.get(id)?.verdict || 'pending'">
          <I
            :name="
              active.get(id)?.verdict === 'verify'
                ? 'CircleCheck'
                : active.get(id)
                  ? 'TriangleAlert'
                  : 'Clock3'
            "
            :size="15"
          />
          {{
            active.get(id)?.verdict === 'verify'
              ? 'تم الفحص'
              : active.get(id)
                ? 'مُعاد للتدقيق'
                : !s.act
                  ? 'قبل الإنشاء'
                  : 'بانتظار الفحص'
          }}</span
        >
      </div>
      <div class="agent-link">
        <I name="CornerDownLeft" :size="17" />{{ p.kind === 'organization' ? 'يمثّله' : 'ينوب عنه' }}
        <b>{{ p.agent.name || 'غير محدّد' }}</b>
      </div>
      <dl class="details">
        <div v-if="p.kind === 'organization'">
          <dt>قيد الشخص المعنوي</dt>
          <dd>
            <bdi>{{ p.agent.registration || '—' }}</bdi>
          </dd>
        </div>
        <div>
          <dt>مرجع السند</dt>
          <dd>
            <bdi>{{ p.agent.number || '—' }}</bdi>
          </dd>
        </div>
        <div>
          <dt>جهة الإصدار</dt>
          <dd>{{ p.agent.issuer || '—' }}</dd>
        </div>
        <div>
          <dt>النطاق</dt>
          <dd>{{ p.agent.scope }}</dd>
        </div>
        <div>
          <dt>الحالة</dt>
          <dd>{{ p.agent.status }}</dd>
        </div>
        <div>
          <dt>تاريخ السند</dt>
          <dd>
            <bdi>{{ p.agent.issued || '—' }}</bdi>
          </dd>
        </div>
        <div>
          <dt>نهاية المدة</dt>
          <dd>
            <bdi>{{ p.agent.expires || 'لم تُحدّد' }}</bdi>
          </dd>
        </div>
      </dl>
      <div class="evidence-tags">
        <span
          v-for="k in p.kind === 'organization' ? ['mandate', 'register'] : ['mandate']"
          :class="proof(k + '.' + id) ? 'good' : 'warn-text'"
          :title="proof(k + '.' + id)?.sha"
          ><I :name="proof(k + '.' + id) ? 'CircleCheck' : 'CircleDashed'" :size="15" />{{
            k === 'register' ? 'إثبات القيد' : p.kind === 'organization' ? 'سند التمثيل' : 'الوكالة'
          }}
          <bdi>{{ proof(k + '.' + id)?.sha.slice(0, 9) }}</bdi></span
        >
      </div>
      <div class="notice error" v-if="active.get(id)?.verdict === 'reject'">
        <I name="Info" />{{ active.get(id).reason }}
      </div>
      <p v-for="problem in errorsFor(id)" class="bad">{{ problem.message }}</p>
      <p class="note" v-if="s.act && textOrProof.length && !errorsFor(id).length">
        أكمل بيانات العقد والوثائق ليتمكن المراجع من فحص السند.
      </p>
      <div class="actions allow-wrap" v-if="canCheck">
        <button
          class="btn solid verify-power"
          v-if="active.get(id)?.verdict !== 'verify'"
          :disabled="s.busy || textOrProof.length > 0"
          @click="decide(id, 'verify')"
        >
          <I name="ShieldCheck" />تأكيد الفحص
        </button>
        <button class="btn reject-power" :disabled="s.busy" @click="decide(id, 'reject')">
          إعادة للتدقيق
        </button>
      </div>
      <div class="actions allow-wrap" v-if="s.editable">
        <button class="textbtn" @click="s.gotoIssue({ key: 'agent.' + id })">
          <I name="PenLine" :size="15" />تعديل بيانات السند
        </button>
        <button class="textbtn" v-if="s.demo && active.get(id)?.verdict !== 'verify'" @click="s.openSwitch">
          <I name="ArrowLeftRight" :size="15" />تجربة دور المراجع
        </button>
      </div>
      <details v-if="historyFor(id).length" class="proof-history">
        <summary>نتائج الفحص ({{ historyFor(id).length }})</summary>
        <div v-for="c in historyFor(id)" :class="{ expired: c.id !== active.get(id)?.id }">
          <b>{{ c.verdict === 'verify' ? 'تأكيد الفحص' : 'إعادة للتدقيق' }}</b> · {{ s.person(c.reviewer) }} ·
          {{ stampTime(c.at) }}
          <div>
            <small
              >إصدار {{ file.versions.find((v) => v.id === c.revision)?.ordinal }} · حالة الملف
              {{ c.generation }} ·
              {{ c.id === active.get(id)?.id ? 'النتيجة الحالية' : 'نتيجة سابقة' }}</small
            >
          </div>
          <p v-if="c.reason">{{ c.reason }}</p>
        </div>
      </details>
    </div>
    <p class="power-foot">
      يفحص المراجع المستقل كل سند قبل الإحالة. أي إصدار جديد أو تغيير في الوثائق يستدعي فحصًا جديدًا. لا يثبت
      هذا الفحص صحة الوكالة قانونًا.
    </p>
  </article>
</template>
