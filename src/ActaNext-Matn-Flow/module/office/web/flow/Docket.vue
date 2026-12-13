<script setup>
import { computed, ref, onBeforeUnmount, nextTick } from 'vue';
import { useDesk } from '../store';
import { get, send } from '../api';
import { key, people, states as editorial } from '../common';
import { fmt } from '../funds.mjs';
import { actions, inspect, limit } from '../../domain/flow.mjs';
import {
  asset,
  stageTitles,
  blocks,
  title,
  states,
  past,
  icon,
  pathOf,
  cleanError,
  checkThat,
  digest,
  timeTo,
} from './model';
import ActionForm from './ActionForm.vue';
import Amounts from './Amounts.vue';
import Exports from './Exports.vue';
import Log from './Log.vue';
const p = defineProps({ record: Object, file: Object, valid: Function });
const emit = defineEmits(['updated', 'lost']);
const s = useDesk(),
  a = p.record,
  b = a.source,
  bal = b.ledger,
  c = a.current,
  root = `acts/${b.act}/`;
const manual = ref(''),
  stale = ref(false),
  pending = ref(false),
  error = ref('');
let disposed = false,
  lastKey = null;
onBeforeUnmount(() => {
  disposed = true;
});
const live = () => !disposed && p.valid();
const active = computed(() => !a.archived && !a.drift && a.seq < limit && a.stage !== 'blocked');
const channels = c ? ['registration', ...c.channels, 'fiscal'] : [];
const chosen = () =>
  a.jobs.find((k) => actions(c.slots[k], s.user.duty).length) ||
  a.jobs[0] ||
  (a.stage === 'done' ? 'fiscal' : 'registration');
const track = computed(() => manual.value || chosen());
const task = computed(() => c?.slots[track.value] || null);
const withdrawing = computed(() => track.value === 'withdraw');
const choices = computed(() => {
  if (withdrawing.value && s.reviewer && c && !a.archived && a.seq < limit) return ['withdraw'];
  if (!active.value) return [];
  if (a.stage === 'ready' && s.writer) return ['open'];
  return actions(task.value, s.user.duty);
});
const roleTip = computed(() => {
  if (a.archived) return 'ملف في الأرشيف. تعرض هذه الصفحة بيانات للقراءة فقط.';
  if (a.drift)
    return s.reviewer
      ? 'افحص الأصل السابق والحالي. يمكنك إيقاف الدورة مع ذكر السبب.'
      : 'يلزم فحص التغيّر بحساب المراجع قبل فتح دورة جديدة.';
  if (a.stage === 'ready') return 'تُفتح الدورة بحساب كاتب العقود.';
  if (task.value?.state === 'verified')
    return a.stage === 'done'
      ? 'اكتملت المراجعة الداخلية. يمكن للكاتب أرشفة الملف من شاشة العقد.'
      : 'تم تأكيد هذه الخطوة. اختر مهمة أخرى من المسار.';
  if (choices.value.length) return '';
  return task.value?.state === 'review' ? 'الخطوة التالية للمراجع المستقل.' : 'الخطوة التالية لكاتب العقود.';
});
const verified = channels.filter((k) => c.slots[k]?.state === 'verified').length;
const canSwitch = computed(
  () => s.demo && !a.archived && !choices.value.length && a.stage !== 'blocked' && a.stage !== 'done',
);
const baseChecks = computed(() => [
  [b.state === 'approved', 'الاعتماد الداخلي', editorial[b.state] || b.state],
  [b.ready, 'الوثائق والتحقق', b.ready ? 'مكتمل' : 'غير مكتمل'],
  [bal.posted, 'بطاقة التحصيل', bal.posted ? `${bal.quote.rules} · r${bal.quote.ordinal}` : 'لم تُرحّل'],
  [bal.posted && bal.outstanding === '0', 'متبقٍّ', bal.posted ? fmt(bal.outstanding) + ' دج' : '—'],
  [bal.pending === '0', 'معلّق', fmt(bal.pending) + ' دج'],
  ...(a.holds.includes('future') ? [[false, 'تاريخ التحرير', bal.quote.day]] : []),
]);
const different = computed(() =>
  c
    ? [
        ['مراجعة العقد', c.source.ordinal, b.ordinal],
        ['حالة الاعتماد', editorial[c.source.state], editorial[b.state]],
        ['نسخة الحالة', c.source.version, b.version],
        ['اكتمال التحقق', c.source.ready ? 'نعم' : 'لا', b.ready ? 'نعم' : 'لا'],
        ['قيد التحصيل', c.source.ledger.seq, bal.seq],
        ['الرصيد بالدينار', fmt(c.source.ledger.outstanding), fmt(bal.outstanding)],
      ].filter((x) => x[1] !== x[2])
    : [],
);
async function select(k = '') {
  if (!live() || s.busy || pending.value || k === manual.value || k === track.value) return;
  if (s.trackingDraft && !(await s.safeToLeave())) return;
  if (!live()) return;
  s.trackingDraft = false;
  manual.value = k;
  error.value = '';
  lastKey = null;
  await nextTick();
  if (matchMedia('(max-width: 940px)').matches)
    document.querySelector('.fl-play')?.scrollIntoView({ block: 'start' });
}
function moved() {
  stale.value = true;
  error.value = 'تغيّرت بيانات الملف أو آخر قيد. لم نتابع الطلب. حدّث البيانات وراجع السجل قبل المتابعة.';
}
async function commit(body) {
  if (s.dialog || s.busy || pending.value || stale.value || !live() || !choices.value.includes(body.action))
    return;
  const stop = body.action === 'withdraw';
  if (stop || body.action === 'verify') {
    const answer = await s.ask({
      title: stop ? 'إيقاف الدورة بكاملها؟' : 'تأكيد المراجعة الداخلية؟',
      body: stop
        ? 'تُستبعد المراجع والورقة من السجل الحالي، وتبقى كل القيود السابقة محفوظة.'
        : `الملف ${b.ref} · ${title(body.track)} · ${task.value.result.ref}. لا يُعتبر هذا الإجراء اعتمادًا مهنيًا أو تسجيلًا رسميًا.`,
      ok: stop ? 'إيقاف الدورة' : 'تأكيد القيد',
      danger: stop,
    });
    if (!answer || s.busy || !live() || stale.value) return;
  }
  error.value = '';
  pending.value = true;
  const cmd = { ...body, track: stop ? 'registration' : body.track };
  const identity = digest([cmd, a.etag]);
  if (lastKey?.identity !== identity) lastKey = { identity, key: key() };
  await s.task(async () => {
    s.commandPending = true;
    let committed = false;
    try {
      const r = await send(root + pathOf(cmd.track), cmd, { tag: a.etag, requestKey: lastKey.key });
      if (!live()) return;
      committed = true;
      s.trackingDraft = false;
      checkThat(r.schema === 'AXL-RECEIPT/1' && r.seq === a.seq + 1);
      await s.reload();
      if (!live()) return;
      const after = await get(root + 'flow');
      if (!live()) return;
      inspect(after, digest);
      checkThat(
        after.source.act === b.act &&
          after.source.office === b.office &&
          after.log[r.seq - 1]?.sha === r.eventSha &&
          after.source.caseId === b.caseId,
      );
      const same = after.etag === r.tag;
      s.notify(
        past[cmd.action] + ' · القيد ' + r.seq + (same ? '' : ' · ورد تحديث أحدث، راجع السجل.'),
        same ? 'ok' : 'info',
      );
      emit('updated', after);
      await nextTick();
      if (p.valid()) document.querySelector('.fl-docket')?.scrollIntoView({ block: 'start' });
    } catch (e) {
      if (!live()) return;
      if (e.status === 401) s.error(e);
      else if ([403, 404].includes(e.status)) emit('lost');
      else if (committed) {
        stale.value = true;
        error.value =
          'وصل إشعار بالحفظ لكن تعذّرت قراءة النتيجة. حدّث المتابعة وتحقق من السجل قبل أي طلب آخر.';
      } else if (
        e.status === 412 ||
        ['FLOW_CHECK', 'FLOW_STATE', 'FLOW_PROOF', 'ARCHIVED', 'KEY_REUSE'].includes(e.code)
      )
        moved();
      else
        error.value =
          !e.status || e.status >= 500
            ? 'تعذّر التأكد من الحفظ. أعد الطلب دون تغيير لإعادة استعمال نفس المفتاح، أو حدّث السجل أولًا.'
            : cleanError(e);
    } finally {
      s.commandPending = false;
      pending.value = false;
    }
  });
}
</script>
<template>
  <article class="fl-docket" :data-state="a.stage" :data-seq="a.seq" :data-case="b.ref">
    <header class="fl-top">
      <div>
        <div class="fl-inline">
          <h1>
            {{ asset[b.asset] }} <bdi dir="ltr">{{ b.ref }}</bdi>
          </h1>
          <span :class="'fl-tag fl-' + a.stage"><i></i>{{ stageTitles[a.stage] }}</span
          ><span v-if="a.archived" class="fl-tag">مؤرشف</span>
        </div>
        <p>
          {{ people(file) }} · الإصدار {{ b.ordinal }}<template v-if="c"> · الدورة {{ c.cycle }}</template>
        </p>
      </div>
      <div class="fl-inline">
        <button class="btn fl-open-file" @click="s.go('file', b.caseId, 'info')">
          <I name="FolderOpen" :size="17" />الملف</button
        ><button class="btn fl-cash" @click="s.go('file', b.caseId, 'money')">
          <I name="Wallet" :size="17" />التحصيل</button
        ><button class="btn fl-period-link" @click="s.go('flow', 'period')">
          <I name="FileSpreadsheet" :size="17" />سجلات الفترة
        </button>
      </div>
    </header>
    <div v-if="stale" role="alert" class="fl-stale-msg">
      <I name="TriangleAlert" :size="18" /><span>{{ error }}</span
      ><button class="btn fl-sync" @click="s.refresh()">تحديث البيانات</button>
    </div>
    <div class="fl-canvas">
      <aside class="fl-stack fl-rail">
        <section v-if="c" class="panel fl-way">
          <div class="fl-title">
            <h2>مسار المعاملة</h2>
            <b class="fl-qty" dir="ltr">{{ verified }} / {{ channels.length }}</b>
          </div>
          <div class="fl-waybar">
            <span :style="{ width: (100 * verified) / channels.length + '%' }"></span>
          </div>
          <button
            v-for="k in channels"
            :key="k"
            :disabled="!c.slots[k] || pending || stale"
            :data-track="k"
            class="fl-wayitem"
            :aria-pressed="k === track"
            @click="select(k)"
          >
            <I :name="icon[k]" :size="18" /><span
              >{{ title(k) }}<small>{{ c.slots[k] ? states[c.slots[k].state] : 'بعد النشر' }}</small></span
            ><I
              :name="c.slots[k]?.state === 'verified' ? 'CircleCheck' : c.slots[k] ? 'ChevronLeft' : 'Lock'"
              :class="{ good: c.slots[k]?.state === 'verified' }"
              :size="16"
            />
          </button>
        </section>
        <section class="panel fl-basis">
          <div class="fl-title">
            <h2>جاهزية الملف</h2>
            <I name="ListChecks" :size="19" />
          </div>
          <div v-for="[ok, name, value] in baseChecks" class="fl-meter" :class="{ 'fl-unmet': !ok }">
            <I :name="ok ? 'CircleCheck' : 'CircleDashed'" :size="16" /><span>{{ name }}</span
            ><bdi>{{ value }}</bdi>
          </div>
          <div v-if="bal.posted" class="fl-paid">
            <span>المسدّد</span
            ><b
              ><bdi dir="ltr">{{ fmt(bal.paid) }}</bdi> دج</b
            >
          </div>
          <small v-if="bal.posted && bal.quote.ordinal !== b.ordinal"
            >رُحّلت البطاقة على إصدار سابق. راجع التطابق قبل المتابعة.</small
          >
          <button class="textbtn fl-cash" @click="s.go('file', b.caseId, 'money')">
            فتح بطاقة التحصيل<I name="ArrowLeft" :size="15" />
          </button>
        </section>
        <details class="panel fl-pins">
          <summary>
            <I name="Fingerprint" :size="19" />بصمات المطابقة<I name="ChevronDown" :size="15" />
          </summary>
          <div
            v-for="[name, v, k] of [
              ['آخر قيد متابعة', a.last, 'log'],
              ['آخر حركة تحصيل', bal.tip, 'axf'],
              ['أساس القراءة', a.sourceSha, 'source'],
              ['أساس الدورة', c?.sourceSha, 'origin'],
              ['ورقة العمل الحالية', a.paperReady?.sha, 'work'],
              ['محتوى العقد', b.content, 'cdm'],
            ].filter((x) => x[1])"
          >
            <span>{{ name }}</span
            ><code :data-pin="k">{{ v }}</code>
          </div>
          <small>بصمات SHA-256 للاتساق، وليست توقيعًا. احتفظ بمرجع منفصل عند المقارنة.</small>
        </details>
        <button
          v-if="s.reviewer && c && !a.archived && !withdrawing && !stale"
          class="fl-withdraw textbtn"
          @click="select('withdraw')"
        >
          <I name="CircleMinus" :size="16" />إيقاف الدورة بسبب
        </button>
      </aside>
      <div class="fl-stack fl-page">
        <section class="panel fl-play" :data-track-current="track">
          <header>
            <span class="fl-square"
              ><I :name="withdrawing ? 'CircleMinus' : c ? icon[track] : 'Landmark'" :size="22"
            /></span>
            <div>
              <h2>{{ withdrawing ? 'مراجعة استثنائية' : !c ? 'متابعة جديدة' : title(track) }}</h2>
              <p>
                {{
                  withdrawing
                    ? 'الدورة ' + c.cycle
                    : !c
                      ? 'من التسجيل إلى ورقة العمل الجبائية'
                      : states[task?.state]
                }}
              </p>
            </div>
            <div v-if="task?.due && !a.drift" class="fl-deadline">
              <I name="CalendarClock" :size="17" /><span
                ><small>تذكير · {{ timeTo(task.due, a.today) }}</small
                ><bdi dir="ltr">{{ task.due }}</bdi></span
              >
            </div>
            <span class="training-tag" v-else>تدريب فقط</span>
          </header>
          <div class="fl-playbody">
            <div v-if="a.seq >= limit" class="fl-error">وصلت الدورة إلى حدّ المختبر. لا يمكن إضافة قيود.</div>
            <div v-if="a.drift" class="fl-drift">
              <h3><I name="TriangleAlert" :size="18" />لم يعد الأساس مطابقًا</h3>
              <p>
                القيود أدناه تاريخية. أُوقف احتسابها وإخراج نسخها الحالية. لا تزيل إعادة الاعتماد أو السداد
                هذا التغيّر.
              </p>
              <div v-for="[k, x, y] in different">
                <span>{{ k }}</span
                ><bdi>{{ x }}</bdi
                ><I name="ArrowLeft" :size="14" /><bdi>{{ y }}</bdi>
              </div>
            </div>
            <div v-if="a.stage === 'blocked'" class="fl-blocked">
              <h3>ما ينقص قبل البدء</h3>
              <div class="fl-inline">
                <span v-for="k in a.holds" class="fl-tag"
                  ><I name="CircleDashed" :size="15" />{{ blocks[k] }}</span
                >
              </div>
              <p>أكمل متطلبات الملف أولًا. لا يمكن فتح الدورة بتقدير غير مرحّل أو تحصيل معلّق.</p>
              <div class="fl-inline">
                <button class="btn" @click="s.go('file', b.caseId, 'info')">
                  مراجعة الملف<I name="ArrowLeft" :size="16" /></button
                ><button class="btn" @click="s.go('file', b.caseId, 'money')">مراجعة المالية</button>
              </div>
            </div>
            <template v-if="task && !withdrawing">
              <div class="fl-items" v-if="task.deposit || task.result">
                <div v-if="task.deposit">
                  <small>الإيداع · محاولة {{ task.attempts }}</small
                  ><bdi dir="ltr">{{ task.deposit.ref }}</bdi
                  ><span>{{ task.deposit.desk }}</span
                  ><time dir="ltr">{{ task.deposit.day }}</time>
                </div>
                <div v-if="task.result">
                  <small>{{ track === 'fiscal' ? 'مرجع ورقة العمل' : 'الردّ' }}</small
                  ><bdi dir="ltr">{{ task.result.ref }}</bdi
                  ><span
                    >{{ track === 'fiscal' ? 'محاولة' : 'الفهرس' }}
                    <bdi dir="ltr">{{ task.result.index }}</bdi></span
                  ><time dir="ltr">{{ task.result.day }}</time>
                </div>
              </div>
              <p v-if="task.notice" class="fl-letter">
                <b>{{ states[task.state] }} · {{ s.person(task.by) }}:</b> {{ task.notice }}
              </p>
              <p v-if="task.state === 'review'" class="fl-madeby">
                <I name="PenLine" :size="15" />أعدّ القيد {{ s.person(task.by) }} · يلزم قرار مستقل.
              </p>
              <p v-if="task.verified" class="fl-madeby">
                <I name="CheckCheck" :size="16" />أكّد القيد {{ s.person(task.verified.by) }} ·
                <bdi dir="ltr">{{ task.verified.day }}</bdi>
              </p>
              <div v-if="track === 'fiscal' && a.paperReady" class="fl-sheet">
                <div class="fl-title">
                  <h3>ورقة إعداد جبائية <span lang="fr" dir="ltr">Préparation H</span></h3>
                  <bdi dir="ltr">{{ a.paperReady.period }}</bdi>
                </div>
                <p>
                  للتحضير فقط، وليست نموذجًا رسميًا أو حسابًا لضريبة. المبالغ بالدينار من بطاقة
                  <bdi>{{ bal.quote.rules }}</bdi> · وحدات العمل: {{ bal.quote.units }}.
                </p>
                <div class="fl-tablemini">
                  <div v-for="r in [a.paperReady.registration, ...a.paperReady.publications]">
                    <span>{{ title(r.channel) }}</span
                    ><bdi dir="ltr">{{ r.reference }}</bdi
                    ><bdi dir="ltr">{{ r.index }}</bdi
                    ><bdi dir="ltr">{{ r.day }}</bdi>
                  </div>
                </div>
                <Amounts :values="bal.quote.amounts" />
              </div>
            </template>
            <ActionForm
              v-if="choices.length && !stale"
              :key="track"
              :record="a"
              :task="task"
              :track="track"
              :choices="choices"
              :problem="error"
              :disabled="pending"
              @commit="commit"
              @clear="error = ''"
              @cancel="select()"
            />
            <div v-else-if="roleTip && a.stage !== 'blocked' && !stale" class="fl-role">
              <I :name="a.stage === 'done' ? 'BadgeCheck' : 'Info'" :size="20" /><span>{{ roleTip }}</span
              ><button v-if="canSwitch" class="btn fl-switch" @click="s.openSwitch()">
                <I name="ArrowLeftRight" :size="16" />تبديل الحساب</button
              ><button
                v-if="a.drift && s.reviewer && !a.archived"
                class="btn fl-withdraw-now"
                @click="select('withdraw')"
              >
                إيقاف الدورة
              </button>
            </div>
          </div>
        </section>
        <Exports :record="a" :valid="live" :disabled="pending || stale" @lost="$emit('lost')" @old="moved" />
        <Log :record="a" />
      </div>
    </div>
  </article>
</template>
