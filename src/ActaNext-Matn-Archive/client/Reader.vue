<script setup>
import { computed, ref, watch, nextTick } from 'vue';
import {
  s,
  card,
  view,
  dir,
  actorName,
  modal,
  allowLeave,
  go,
  askAction,
  finishEditing,
  choicesNow,
  correct,
  submitDialog,
  showFolder,
  unsaved,
  waiting,
} from './state.mjs';
import {
  labels,
  byteLabel,
  prettyState,
  languages,
  rawLine,
  types,
  origins,
  operations,
  choices,
  describe,
  errors,
  compactTime,
  short,
  splitDelta,
} from './labels.mjs';
import { extract } from '../core/search.mjs';
import { textOf, limit } from '../core/base.mjs';
import Scan from './Scan.vue';
const onLine = ref(-1),
  pinned = ref(-1),
  article = ref(null),
  editor = ref(null);
const activeLine = computed(() => (onLine.value !== -1 ? onLine.value : pinned.value));
const m = computed(() => view.value.meta);
const page = computed(() => view.value.result?.pages[s.page]);
const machine = computed(() => !view.value.submittedBy || s.showRaw);
const lines = computed(() => {
  const raw = view.value.raw[s.page]?.split('\n') || [];
  return (machine.value ? raw : view.value.texts[s.page]?.split('\n') || []).map((t, i) => ({
    text: t,
    words: page.value?.lines[i] || [],
    diff: machine.value ? null : splitDelta(raw[i] || '', t),
  }));
});
const figures = computed(() => extract(view.value.texts));
const diffs = computed(() => describe(view.value));
const pager = computed(() => view.value.texts.length > 1);
const status = computed(() => prettyState(card.value));
const ideal = computed(() =>
  ['submit', 'approve', 'restore', 'retry', 'cancel', 'reopen'].find((k) => choicesNow.value.includes(k)),
);
const secondary = computed(() => choicesNow.value.filter((k) => k !== ideal.value && k !== 'return'));
const machineLabel = computed(() =>
  view.value.state === 'approved' ? 'النص المعتمد' : view.value.submittedBy ? 'النص المُحال' : 'القراءة الآلية',
);
const hint = computed(() => {
  if (dir.value?.archived) return 'ملف مؤرشف · للقراءة فقط';
  if (card.value.stale) return 'سجلّ سابق · المصدر تغيّر';
  if (view.value.n >= limit.events) return 'بلغت الوثيقة حدّ القيود';
  if (status.value === 'approved') return 'اعتمد النص ' + actorName(view.value.approvedBy);
  if (status.value === 'review') return 'أحاله ' + actorName(view.value.submittedBy);
  if (status.value === 'held') return 'مستبعد من نتائج البحث';
  if (status.value === 'returned') return 'يتطلّب تصحيح الكاتب';
  if (status.value === 'failed' && view.value.tries >= limit.tries) return 'اكتملت المحاولات الأربع';
  return status.value === 'queued' ? 'المهمة في طابور القراءة' : 'لم يُراجع النص بعد';
});
const progress = computed(() => {
  let job = s.job?.id === card.value.id ? s.job : null;
  if (!job) return s.device ? 'في الانتظار' : 'تعمل خدمة القراءة في المكتب';
  return (
    { load: 'تهيئة اللغات', raster: 'تحويل الصفحة إلى صورة', recognize: 'استخراج النص' }[job.k] +
    (job.n ? ' · ' + job.n + ' / ' + job.total : '')
  );
});
const chunks = computed(() => {
  let log = view.value.meta && s.now.record.events;
  return [...log]
    .reverse()
    .map((e) => ({
      op: e.op,
      at: e.at,
      by: e.by,
      n: e.seq,
      sha: e.sha,
      note: e.data.reason || errors[e.data.code] || '',
      texts: e.op === 'read' ? e.data.pages.map(textOf) : e.op === 'submit' ? e.data.pages : [],
      command: e.command,
    }));
});
function pageGo(n) {
  if (n < 0 || n >= view.value.texts.length) return;
  s.page = n;
  s.panel = 'read';
}
function gotoLine(i) {
  pinned.value = pinned.value === i ? -1 : i;
  const el = article.value?.querySelector('[data-line="' + i + '"]');
  if (el && pinned.value === i) {
    const r = article.value;
    const y = el.getBoundingClientRect().top - r.getBoundingClientRect().top;
    if (y < 0 || y > r.clientHeight - 44) r.scrollTop += y - 45;
  }
}
async function jump(p, t) {
  pageGo(p);
  s.showRaw = false;
  s.mobileMode = 'text';
  await nextTick();
  let k = lines.value.findIndex((l) => l.text.includes(t));
  if (k >= 0) {
    pinned.value = -1;
    gotoLine(k);
  }
}
function stopEdit() {
  allowLeave(() => finishEditing());
}
watch(
  () => [s.page, s.panel, s.showRaw],
  () => {
    onLine.value = -1;
    pinned.value = -1;
    nextTick(() => article.value?.scrollTo(0, 0));
  },
);
watch(
  () => s.edit,
  (v) => {
    if (v) nextTick(() => editor.value?.focus({ preventScroll: true }));
  },
);
</script>
<template>
  <article class="reader panel" :class="{ editing: s.edit }" :data-state="status">
    <div class="reader-top">
      <div class="doc-title">
        <div class="title-bar">
          <h2 dir="auto">{{ card.title }}</h2>
          <Badge :state="status" />
        </div>
        <div class="details">
          <button class="dossier-link" @click="showFolder(card.folder)" title="بيانات الملف" data-id="dossier">
            <I n="folder" :z="15" /><bdi>{{ card.ref }}</bdi></button
          ><i></i><span>{{ types[card.kind] }}</span
          ><i></i><span>{{ languages[card.settings.lang] }}</span
          ><i></i><bdi>{{ card.type.toUpperCase() }} · {{ byteLabel(card.bytes) }}</bdi>
        </div>
      </div>
      <div class="doc-tools">
        <button
          data-id="integrity"
          class="ico"
          title="البصمة وفحص سلامة الأصل"
          aria-label="فحص البصمة"
          @click="modal('integrity')"
        >
          <I n="hash" :z="21" />
        </button>
        <button
          class="btn"
          title="تنزيل الأصل والنص والسجل"
          aria-label="تنزيل"
          data-id="download"
          @click="modal('download')"
          :disabled="s.saving || card.stale"
        >
          <I n="download" :z="17" /><span>تنزيل</span><I n="down" :z="14" />
        </button>
      </div>
    </div>
    <div
      v-if="dir?.archived || card.stale || (view.reason && ['returned', 'held'].includes(status))"
      class="reader-flag"
      :class="{ faded: dir?.archived }"
    >
      <I :n="dir?.archived ? 'archive' : 'info'" :z="16" /><span>{{
        card.stale
          ? 'تغيّر أساس المتابعة. هذه قراءة تاريخية؛ توقّف التصدير والتعديل.'
          : dir?.archived
            ? 'ملف العقد مؤرشف. الوثائق متاحة للقراءة فقط.'
            : view.reason
      }}</span>
    </div>
    <template v-if="page">
      <div class="page-bar" v-if="pager">
        <b>الصفحة</b>
        <div class="page-buttons">
          <button
            v-for="(_, j) of view.texts"
            :data-page="j + 1"
            class="page-no"
            :key="j"
            :aria-pressed="s.page === j"
            :class="{ on: s.page === j }"
            @click="pageGo(j)"
          >
            {{ j + 1 }}
          </button>
        </div>
        <small v-if="s.edit">راجع كل الصفحات قبل الإحالة.</small>
      </div>
      <div class="mobile-mode">
        <button
          :aria-pressed="s.mobileMode === n"
          v-for="[n, ic, caption] of [
            ['scan', 'scan', 'الصورة'],
            ['text', 'text', s.edit ? 'التحرير' : 'النص والسجل'],
          ]"
          :class="{ active: s.mobileMode === n }"
          :data-mode="n"
          @click="s.mobileMode = n"
        >
          <I :n="ic" :z="16" />{{ caption }}
        </button>
      </div>
      <div class="panes" :data-mode="s.mobileMode">
        <Scan :focus-line="activeLine" @line="gotoLine" />
        <section class="reading">
          <div v-if="s.edit" class="panel-toolbar editor-head">
            <strong><I n="pen" :z="16" />تصحيح نص الفهرس</strong
            ><button @click="modal('raw')" class="link">قراءة المحرّك <I n="eye" :z="15" /></button>
          </div>
          <div v-else class="read-tabs" role="group" aria-label="بيانات الوثيقة">
            <button
              v-for="[k, ic, title] of [
                ['read', 'text', 'النص'],
                ['figures', 'numbers', 'الأرقام'],
                ['log', 'history', 'السجل'],
              ]"
              :aria-pressed="s.panel === k"
              :data-tab="k"
              :class="{ active: s.panel === k }"
              @click="s.panel = k"
            >
              <I :n="ic" :z="16" />{{ title }}
            </button>
          </div>
          <template v-if="s.edit">
            <div class="draft-editor">
              <label for="editarea">اكتب النص كما يظهر في الصورة، بما فيه الأرقام.</label
              ><textarea
                ref="editor"
                id="editarea"
                data-id="transcript"
                dir="auto"
                autocomplete="off"
                spellcheck="false"
                :maxlength="limit.text"
                v-model="s.draft[s.page]"
                :disabled="s.saving"
              ></textarea>
              <div class="line-between">
                <small>{{ s.draft[s.page].length }} / {{ limit.text }}</small
                ><button class="link" data-id="reset-page" @click="modal('reset')">
                  <I n="reload" :z="15" />إرجاع نص الصفحة
                </button>
              </div>
            </div>
          </template>
          <template v-else-if="s.panel === 'read'">
            <div class="reading-switch" v-if="view.submittedBy">
              <button
                data-id="corrected"
                :aria-pressed="!machine"
                :class="{ active: !machine }"
                @click="s.showRaw = false"
              >
                {{ machineLabel }}</button
              ><button
                data-id="raw"
                :aria-pressed="machine"
                :class="{ active: machine }"
                @click="s.showRaw = true"
              >
                قراءة المحرّك
              </button>
            </div>
            <div class="raw-note" v-else><I n="scan" :z="16" />قراءة آلية لم تُقابل بالصورة</div>
            <div
              v-if="page.lines.length || view.texts[s.page]"
              class="paragraphs scroll"
              ref="article"
              data-id="reading"
            >
              <button
                v-for="(l, j) of lines"
                :aria-label="l.text ? null : 'سطر فارغ'"
                class="read-line"
                :class="{ pointed: j === activeLine, first: j === 0 }"
                :data-line="j"
                :key="j"
                @click="gotoLine(j)"
                @pointerenter="onLine = j"
                @pointerleave="onLine = -1"
                @focus="onLine = j"
                @blur="onLine = -1"
              >
                <span v-if="machine" class="verse" dir="auto"
                  ><template v-for="(w, n) of l.words" :key="n"
                    ><span :class="{ weak: w[5] < 75 }" :title="'ثقة المحرّك التقريبية: ' + w[5] + '٪'"
                      ><Paint :text="w[0]" :q="s.searched" /></span
                    >{{ n === l.words.length - 1 ? '' : ' ' }}</template
                  ></span
                >
                <span v-else-if="l.diff && !s.searched" class="verse" dir="auto"
                  >{{ l.diff.front
                  }}<ins :title="'القراءة الأولى: ' + l.diff.prev">{{ l.diff.next || '∅' }}</ins
                  >{{ l.diff.end }}</span
                >
                <span v-else class="verse" dir="auto"><Paint :text="l.text" :q="s.searched" /></span>
              </button>
            </div>
            <div v-else class="empty mini">
              <I n="alert" />لم يستخرج المحرّك نصًا في هذه الصفحة. أدخل نصًا يدويًا أو جرّب اتجاهًا آخر.
            </div>
            <div class="read-foot">
              <button class="link compare" v-if="diffs.length" @click="modal('diff')" data-id="changes">
                <I n="diff" :z="16" />التصحيحات <b>{{ diffs.length }}</b>
              </button>
              <span v-else>{{ view.stats.words }} كلمة آلية</span>
              <button class="confidence" data-id="confidence" @click="modal('score')" title="كيف تُحسب الثقة؟">
                <I n="info" :z="14" />ثقة المحرّك
                <bdi>{{ view.stats.quality === null ? '—' : view.stats.quality + '%' }}</bdi>
              </button>
            </div>
          </template>
          <div v-else-if="s.panel === 'figures'" class="read-details scroll">
            <p class="micro-note">
              <I n="info" :z="16" />سطور بها أرقام للتدقيق فقط. لا تُنقل إلى العقد أو الحسابات.
            </p>
            <button v-for="(f, j) of figures" class="figure-line" :key="j" @click="jump(f.page, f.text)">
              <span
                ><small>{{ labels[f.kind] }} · ص {{ f.page + 1 }}</small
                ><bdi dir="auto">{{ f.text }}</bdi></span
              ><I n="left" :z="16" />
            </button>
            <div class="empty mini" v-if="!figures.length">لم تظهر أسطر رقمية.</div>
          </div>
          <div v-else class="read-details scroll">
            <p class="micro-note green">
              <I n="shield" :z="17" />تحقّقنا من ترابط {{ view.n }} قيود. ليست توقيعًا رقميًا.
            </p>
            <ol class="timeline">
              <li v-for="t of chunks" :key="t.n">
                <i>{{ t.n }}</i>
                <div>
                  <strong>{{ operations[t.op] }}</strong
                  ><small>{{ actorName(t.by) }} · {{ compactTime(t.at) }}</small>
                  <p v-if="t.note">{{ t.note }}</p>
                  <button class="link" @click="modal('entry', t)">
                    <bdi class="mono">{{ short(t.sha, 8) }}</bdi> <I n="left" :z="13" />
                  </button>
                </div>
              </li>
            </ol>
          </div>
        </section>
      </div>
    </template>
    <div v-else class="no-pages empty">
      <span class="round-illus"><I :n="status === 'queued' ? 'scan' : 'alert'" :z="32" /></span>
      <h2>{{ status === 'queued' ? progress : 'لا توجد قراءة حالية' }}</h2>
      <div class="progress" v-if="status === 'queued'"></div>
      <p>
        {{
          status === 'queued'
            ? 'حُفظ الأصل دون تغيير. ستظهر الصفحات تلقائيًا عند الانتهاء.'
            : errors[view.problem] || 'راجع الأصل أو أعد القراءة.'
        }}
      </p>
      <small>محاولة {{ view.tries }} / {{ limit.tries }}</small
      ><button class="link" @click="modal('timeline', chunks)"><I n="history" />سجل الوثيقة</button>
    </div>
    <footer class="reader-bottom">
      <template v-if="s.edit"
        ><span class="review-bits"
          ><I n="pen" :z="16" />{{ unsaved ? 'تغييرات غير محفوظة' : 'النص قبل الإحالة'
          }}<span v-if="pager">· ص {{ s.page + 1 }}</span></span
        >
        <div class="row">
          <button @click="stopEdit" class="btn" data-id="stop-edit">إلغاء</button
          ><button @click="submitDialog" class="btn primary" data-id="submit">
            <I n="send" :z="16" />إحالة للمراجعة
          </button>
        </div></template
      >
      <template v-else>
        <span class="review-bits" :class="status"
          ><I :n="status === 'approved' ? 'seal' : status === 'failed' ? 'alert' : 'clock'" :z="17" />{{
            hint
          }}</span
        >
        <div class="row">
          <button
            v-if="secondary.length"
            class="btn square small-btn"
            aria-label="إجراءات أخرى"
            title="إجراءات أخرى"
            data-id="more"
            @click="modal('more', secondary)"
          >
            <I n="more" />
          </button>
          <button
            v-if="choicesNow.includes('return')"
            class="btn"
            data-action="return"
            @click="askAction('return')"
          >
            إعادة للكاتب
          </button>
          <button
            v-if="ideal"
            class="btn"
            :class="{ primary: ['approve', 'submit', 'retry', 'restore'].includes(ideal) }"
            :data-action="ideal"
            @click="askAction(ideal)"
          >
            <I
              :n="
                ideal === 'approve' ? 'check' : ideal === 'cancel' ? 'x' : ideal === 'retry' ? 'reload' : 'pen'
              "
              :z="16"
            />{{ choices[ideal] }}
          </button>
          <button
            v-else-if="!card.stale"
            class="link"
            @click="s.device ? showFolder(card.folder) : go('office', card.folder)"
            data-id="open-case"
          >
            {{ s.device ? 'عرض الملف' : 'فتح ملف العقد' }}<I :n="s.device ? 'left' : 'arrow'" :z="16" />
          </button>
        </div>
      </template>
    </footer>
  </article>
</template>
