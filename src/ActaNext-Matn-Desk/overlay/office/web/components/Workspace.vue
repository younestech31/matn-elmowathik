<script setup>
import { computed, watch, ref } from 'vue';
import { useDesk } from '../store';
import { typeIcon, stampTime, pin, role, money, fileTitle, states } from '../common';
import { getTemplate, fieldValue, reportDiff } from '../../domain/document.mjs';
import { get } from '../api';
import Timeline from './Timeline.vue';
import EditorPane from './EditorPane.vue';
import Readiness from './Readiness.vue';
import Proofs from './Proofs.vue';
import Mandates from './Mandates.vue';
import FinanceBook from './FinanceBook.vue';
import Preview from './Preview.vue';
const s = useDesk(),
  f = computed(() => s.file),
  a = computed(() => s.act),
  form = computed(() => s.file.form);
const tabs = computed(() => [
  ['info', 'بيانات الملف', 'FolderOpen'],
  ...(s.act
    ? [
        ...(s.editable ? [['edit', 'محرّر مَتْن', 'PenTool']] : []),
        ['preview', 'المعاينة', 'Eye'],
        ...(!s.reader ? [['money', 'المالية', 'Wallet']] : []),
        ['review', 'المراجعة', 'ClipboardCheck'],
        ['versions', 'الإصدارات', 'History'],
      ]
    : []),
  ['events', 'النشاط', 'Activity'],
]);
const savingText = computed(() =>
  s.saving
    ? 'جارٍ الحفظ…'
    : s.conflict
      ? 'مقارنة مطلوبة'
      : s.saveError
        ? 'تعذّر الحفظ'
        : s.dirty
          ? 'تغييرات محلية'
          : 'محفوظ',
);
const comment = ref(''),
  clause = ref(''),
  viewDoc = ref(null),
  selected = ref(''),
  showVersion = ref(false),
  waiting = ref(false),
  rev = computed(() => f.value.versions?.find((r) => r.id === selected.value)),
  diff = computed(() => reportDiff(viewDoc.value, f.value.document));
let counter = 0;
async function showRevision(id) {
  if (!a.value || !id) return;
  let ticket = ++counter;
  waiting.value = true;
  showVersion.value = false;
  selected.value = id;
  viewDoc.value = null;
  try {
    let doc =
      id === a.value.revisionId ? s.file.document : (await get(`acts/${a.value.id}/revisions/${id}`)).cdm;
    if (ticket === counter) viewDoc.value = doc;
  } catch (e) {
    s.error(e);
  } finally {
    if (ticket === counter) waiting.value = false;
  }
}
watch(
  () => [s.tab, s.act?.revisionId],
  () => {
    if (s.tab === 'versions' && s.file?.versions) showRevision(s.file.versions[1]?.id || s.act.revisionId);
  },
  { immediate: true },
);
async function restore() {
  const src = rev.value,
    h = s.act;
  const reason = await s.ask({
    title: 'استعادة الإصدار ' + src.ordinal + '؟',
    body: 'تُنشئ الاستعادة إصدارًا جديدًا، وتبقى المراجعات السابقة محفوظة.',
    ok: 'استعادة كإصدار جديد',
    reason: true,
    label: 'سبب الاستعادة',
  });
  if (
    reason &&
    (await s.command(
      'restorations',
      { ...pin(h), fromRevisionId: src.id, reason },
      'استُعيد النص بإصدار جديد',
    ))
  ) {
    s.log = [];
    s.redo = [];
    await s.selectTab('edit');
  }
}
async function archive() {
  const state = !s.file.archived;
  const ok = await s.ask({
    title: state ? 'أرشفة الملف؟' : 'استرجاع الملف من الأرشيف؟',
    body: state
      ? 'يبقى السجل والمستندات محفوظين، ويتوقف التحرير. هذه ليست أرشفة قانونية نهائية.'
      : 'سيعود إلى قائمة الملفات النشطة.',
    ok: state ? 'أرشفة' : 'استرجاع',
  });
  if (
    ok &&
    (await s.command(
      `dossiers/${s.file.id}/archive`,
      () => ({ generation: s.file.generation, archived: state }),
      state ? 'نُقل الملف إلى الأرشيف' : 'أعيد الملف إلى مساحة العمل',
    ))
  )
    s.go(state ? 'archive' : 'files');
}
async function grant(p) {
  const allow = !s.file.assigned.includes(p.id);
  if (
    !(await s.ask({
      title: (allow ? 'تكليف ' : 'سحب تكليف ') + p.name + '؟',
      body: allow
        ? 'يُمنح الوصول لهذا الملف حسب الدور المحدد.'
        : 'لن يتمكّن من قراءة الملف أو تنزيل مخرجاته بناءً على الطلبات اللاحقة.',
      ok: allow ? 'تكليف' : 'سحب التكليف',
      danger: !allow,
    }))
  )
    return;
  await s.command(`dossiers/${s.file.id}/assignments`, { member: p.id, allow }, 'حُدّث تكليف الملف');
}
async function submitComment() {
  if (!comment.value.trim()) return;
  const text = comment.value.trim();
  if (
    await s.command(
      'comments',
      () => ({ ...pin(s.act), body: text, clauseId: clause.value || null }),
      'أُضيفت الملاحظة',
    )
  ) {
    comment.value = '';
    clause.value = '';
  }
}
</script>
<template>
  <section v-if="f" :class="['file-shell', { immersed: s.inEditor }]">
    <div class="documentbar">
      <div class="document-identity">
        <button class="iconbtn" title="العودة إلى الملفات" @click="s.go(f.archived ? 'archive' : 'files')">
          <I name="ArrowRight" :size="21" />
        </button>
        <div>
          <h1>{{ fileTitle(f) }}</h1>
          <bdi class="ref-code">{{ f.ref }}</bdi>
        </div>
        <Status :state="f.archived ? 'archived' : a?.state || 'intake'" /><span class="version" v-if="a"
          >إصدار {{ a.ordinal }}</span
        >
      </div>
      <div class="actions" v-if="a">
        <button
          v-if="s.editable"
          :class="['savebtn', { warn: !!s.saveError, pending: s.dirty }]"
          :disabled="s.saving"
          @click="s.flush(true)"
          title="حفظ التعديلات (Ctrl + S)"
        >
          <I
            :name="s.saving ? 'LoaderCircle' : s.saveError ? 'CloudOff' : s.dirty ? 'Save' : 'CloudCheck'"
            :class="{ spin: s.saving }"
            :size="18"
          /><span>{{ savingText }}</span>
        </button>
        <button v-if="!s.reader" class="btn word" @click="s.word()" :disabled="!!s.wordBusy || s.busy > 0">
          <I
            :name="s.wordBusy ? 'LoaderCircle' : 'FileDown'"
            :class="{ spin: s.wordBusy }"
            :size="17"
          /><span>{{ s.wordBusy ? 'جارٍ التجهيز' : 'مسودة Word' }}</span>
        </button>
        <button
          v-if="!s.reader"
          class="btn desk-draft"
          @click="s.word(null, true)"
          :disabled="!!s.wordBusy || s.busy > 0"
          title="مسودة العقد في مركز الطباعة"
          aria-label="فتح مسودة العقد في مركز الطباعة"
        >
          <I name="Printer" :size="16" /><bdi>PDF</bdi>
        </button>
        <button v-if="s.editable" class="btn solid" @click="s.workflow('submit')" :disabled="s.busy > 0">
          <I name="Send" :size="16" />إرسال للمراجعة
        </button>
        <button
          v-else-if="!f.archived && s.reviewer && a.state === 'review' && s.tab !== 'review'"
          class="btn solid"
          @click="s.selectTab('review')"
        >
          <I name="ClipboardCheck" />قرار المراجعة
        </button>
      </div>
      <button v-if="!a && s.canAttach" class="btn solid" @click="s.go('intake', f.id)">
        <I name="PenLine" :size="17" />استكمال الملف
      </button>
    </div>
    <nav class="file-tabs">
      <button
        v-for="[t, label, icon] of tabs"
        :class="{ on: s.tab === t }"
        :data-tab="t"
        @click="s.selectTab(t)"
      >
        <I :name="icon" :size="17" />{{ label }}
        <small v-if="t === 'review' && f.comments?.length">{{ f.comments.length }}</small>
      </button>
    </nav>
    <EditorPane v-if="s.inEditor && s.doc" />
    <div v-else class="file-inner">
      <div v-if="f.archived" class="notice warning">
        <I name="Archive" />هذا الملف مؤرشف. استرجعه لمتابعة العمل.
      </div>
      <div v-if="a?.reviewNote && a.state === 'draft'" class="notice warning">
        <I name="MessageSquareText" /><span>ملاحظة المراجع: {{ a.reviewNote }}</span>
      </div>
      <FinanceBook
        v-if="s.tab === 'money' && a && !s.reader && !s.switching && !s.reauth"
        :key="a.id + s.user.login + ':' + s.scope"
      />
      <template v-if="s.tab === 'info'">
        <div class="file-grid">
          <div class="stack">
            <article class="panel record">
              <div class="box-head">
                <h2>البيانات الأساسية</h2>
                <button v-if="s.editable" class="textbtn push" @click="s.selectTab('edit')">
                  <I name="PenLine" :size="16" />تعديل في مَتْن
                </button>
              </div>
              <dl class="details">
                <div>
                  <dt>المسؤول</dt>
                  <dd>{{ s.person(f.owner) }}</dd>
                </div>
                <div>
                  <dt>فُتح في</dt>
                  <dd>{{ stampTime(f.created) }}</dd>
                </div>
                <div>
                  <dt>المدينة</dt>
                  <dd>{{ form.city || '—' }}</dd>
                </div>
                <div>
                  <dt>تاريخ التحرير</dt>
                  <dd>
                    <bdi>{{ form.date || '—' }}</bdi>
                  </dd>
                </div>
              </dl>
              <hr />
              <div v-if="s.doc?.edition" class="source-note">
                <I name="Pin" :size="18" />
                <div>
                  <b>{{ s.doc.edition.name }}</b> · <bdi>v{{ s.doc.edition.version }}</bdi
                  ><small
                    >نسخة مثبتة عند الإنشاء ·
                    <bdi :title="s.doc.edition.sourceSha">{{
                      s.doc.edition.sourceSha.slice(0, 12)
                    }}</bdi></small
                  >
                </div>
              </div>
              <h3>الأطراف</h3>
              <div v-for="(p, i) in [...form.sellers, form.buyer]" class="party-list">
                <Avatar :person="p.name || '؟'" :tone="p.share ? '' : 'lavender'" />
                <div class="fill">
                  <b>{{ p.name || 'غير محدد' }}</b
                  ><small
                    >{{ p.kind === 'person' ? 'شخص طبيعي' : 'شخص معنوي' }} ·
                    {{ p.share ? 'البائع' + (form.sellers.length > 1 ? ' ' + (i + 1) : '') : 'المشتري' }} ·
                    {{ p.agent ? 'بالتمثيل' : 'بالأصالة' }}</small
                  >
                </div>
                <bdi v-if="p.share" class="version">{{ p.share }}</bdi>
              </div>
              <hr />
              <h3>العقار والبيع</h3>
              <dl class="details">
                <div>
                  <dt>النوع</dt>
                  <dd>{{ getTemplate(form.type).label }}</dd>
                </div>
                <div>
                  <dt>العنوان</dt>
                  <dd>{{ form.address || '—' }}</dd>
                </div>
                <div>
                  <dt>مرجع السند</dt>
                  <dd>
                    <bdi>{{ form.titleNo || '—' }}</bdi>
                  </dd>
                </div>
                <div>
                  <dt>المساحة</dt>
                  <dd>{{ money(form.area, 'area') }}</dd>
                </div>
                <div>
                  <dt>ثمن البيع</dt>
                  <dd class="good">{{ money(form.price) }}</dd>
                </div>
                <div>
                  <dt>موعد التسليم</dt>
                  <dd>
                    <bdi>{{ form.delivery || '—' }}</bdi>
                  </dd>
                </div>
              </dl>
            </article>
            <Mandates />
            <article v-if="s.writer" class="panel pad flex between allow-wrap">
              <div>
                <h3>{{ f.archived ? 'استرجاع الملف' : 'نقل إلى الأرشيف' }}</h3>
                <small>{{
                  a?.state === 'review' ? 'بانتظار حسم حالة المراجعة.' : 'يظل السجل محفوظًا بالكامل.'
                }}</small>
              </div>
              <button class="btn" @click="archive" :disabled="a?.state === 'review' || s.busy > 0">
                <I :name="f.archived ? 'ArchiveRestore' : 'Archive'" />{{
                  f.archived ? 'استرجاع الملف' : 'أرشفة الملف'
                }}
              </button>
            </article>
          </div>
          <div class="stack">
            <Proofs />
            <article class="panel assignment">
              <div class="box-head"><h2>فريق الملف</h2></div>
              <div class="userrow" v-for="p of s.team.filter((m) => s.reviewer || f.assigned.includes(m.id))">
                <Avatar :person="p.name" :tone="p.duty" /><span
                  ><b>{{ p.name }}</b
                  ><small>{{ role[p.duty] }}</small></span
                ><button
                  v-if="s.reviewer && p.id !== f.owner && p.duty !== 'reviewer'"
                  class="textbtn"
                  :class="{ bad: f.assigned.includes(p.id) }"
                  @click="grant(p)"
                  :disabled="s.busy > 0"
                >
                  {{ f.assigned.includes(p.id) ? 'سحب التكليف' : 'تكليف' }}</button
                ><small v-else-if="p.id === f.owner">المسؤول</small>
              </div>
            </article>
          </div>
        </div>
      </template>
      <template v-if="s.tab === 'review' && a">
        <div class="file-grid">
          <div class="stack">
            <article class="panel pad decision">
              <div class="flex">
                <span class="svbox" :class="{ ochre: a.state === 'review' }"
                  ><I
                    :name="
                      a.state === 'draft'
                        ? 'FilePenLine'
                        : a.state === 'review'
                          ? 'ClipboardCheck'
                          : 'BadgeCheck'
                    "
                    :size="23"
                /></span>
                <div>
                  <h2>
                    {{
                      a.state === 'draft'
                        ? 'تجهيز المسودة'
                        : a.state === 'review'
                          ? 'بانتظار قرار المراجع'
                          : 'تم الاعتماد الداخلي'
                    }}
                  </h2>
                  <small>الإصدار {{ a.ordinal }} · تحرير {{ s.person(a.author) }}</small>
                </div>
              </div>
              <p class="note" v-if="a.state === 'draft'">
                {{
                  s.writer
                    ? 'أكمل الحقول والوثائق ثم أرسل العقد. يُقفل النص في انتظار قرار مستقل.'
                    : 'لا يمكن اعتماد المسودة قبل أن يرسلها الكاتب للمراجعة.'
                }}
              </p>
              <p class="note" v-if="a.state === 'review'">
                {{
                  s.reviewer
                    ? 'قارن الإصدار بالنص السابق وراجع الوثائق. يثبت القرار على بصمة هذا الإصدار.'
                    : 'توقّف التحرير. يمكنك إضافة ملاحظة، لكن قرار الاعتماد للمراجع المستقل فقط.'
                }}
              </p>
              <p class="note" v-if="a.state === 'approved'">
                الاعتماد مرتبط بهذا الإصدار ولا يُعد توقيعًا أو تصديقًا. إعادة الفتح تنهي سريان القرار الحالي
                وتبقي أثره.
              </p>
              <div class="actions allow-wrap">
                <button class="btn" @click="s.selectTab('preview')"><I name="Eye" />عرض النص</button>
                <template v-if="!f.archived && s.reviewer && a.state === 'review'"
                  ><button class="btn solid" :disabled="s.busy > 0" @click="s.workflow('approve')">
                    <I name="BadgeCheck" />اعتماد داخلي</button
                  ><button class="btn" @click="s.workflow('return')">
                    <I name="Undo2" />إعادة للتعديل
                  </button></template
                >
                <button
                  v-if="!f.archived && s.reviewer && a.state === 'approved'"
                  class="btn"
                  @click="s.workflow('reopen')"
                >
                  <I name="LockOpen" />إعادة الفتح
                </button>
                <button
                  class="btn softgreen"
                  v-if="!f.archived && s.demo && s.writer && a.state !== 'draft'"
                  @click="s.openSwitch"
                >
                  <I name="ArrowLeftRight" />تجربة دور المراجع
                </button>
              </div>
            </article>
            <Mandates />
            <article class="panel conversation">
              <div class="box-head">
                <h2>الملاحظات</h2>
                <span class="num">{{ f.comments.length }}</span>
              </div>
              <form v-if="!s.reader && !f.archived" @submit.prevent="submitComment">
                <textarea
                  rows="3"
                  maxlength="1800"
                  v-model="comment"
                  aria-label="الملاحظة"
                  :placeholder="'اكتب ملاحظة على الإصدار ' + a.ordinal + '…'"
                ></textarea>
                <div class="between flex allow-wrap">
                  <label class="selectwrap"
                    ><I name="Link2" :size="16" /><select v-model="clause" aria-label="ربط الملاحظة ببند">
                      <option value="">ملاحظة عامة</option>
                      <option v-for="c in s.doc.clauses" :value="c.uid">
                        {{ c.variants.ar.title }}
                      </option></select
                    ><I name="ChevronDown" :size="15" /></label
                  ><button
                    class="btn solid"
                    @click.prevent="submitComment"
                    :disabled="!comment.trim() || s.busy > 0"
                  >
                    إضافة ملاحظة
                  </button>
                </div>
              </form>
              <div class="comment" v-for="c of f.comments">
                <Avatar :person="s.person(c.actor)" :tone="c.actor === 'reviewer' ? 'reviewer' : ''" />
                <div>
                  <div class="flex allow-wrap">
                    <b>{{ s.person(c.actor) }}</b
                    ><span class="version">إصدار {{ c.ordinal }}</span
                    ><small v-if="c.clause">{{
                      s.doc.clauses.find((v) => v.uid === c.clause)?.variants.ar.title || 'بند سابق'
                    }}</small>
                  </div>
                  <p>{{ c.body }}</p>
                  <small>{{ stampTime(c.at) }}</small>
                </div>
              </div>
              <p class="nocomment" v-if="!f.comments.length">لا ملاحظات بعد.</p>
            </article>
          </div>
          <div class="stack">
            <div class="panel pad"><Readiness /></div>
            <article class="panel pad">
              <h3>بصمة الإصدار الحالي</h3>
              <code class="digest">{{ a.contentSha256 }}</code
              ><small>SHA-256 · بصمة محتوى وليست توقيعًا</small>
            </article>
          </div>
        </div>
      </template>
      <div class="versions-grid" v-if="s.tab === 'versions' && a">
        <div class="stack">
          <section class="panel version-list">
            <div class="box-head">
              <h2>سجل الإصدارات</h2>
              <span class="num">{{ f.versions.length }}</span>
            </div>
            <div class="version-list-scroll">
              <button
                v-for="r in f.versions"
                :class="{ picked: r.id === selected }"
                :disabled="!!s.wordBusy"
                @click="showRevision(r.id)"
                :data-version="r.ordinal"
              >
                <div class="between flex">
                  <b>إصدار {{ r.ordinal }}</b
                  ><small v-if="a.revisionId === r.id" class="tiny-tag">الحالي</small>
                </div>
                <p>{{ r.summary }}</p>
                <small>{{ s.person(r.author) }} · {{ stampTime(r.at) }}</small>
              </button>
            </div>
          </section>
        </div>
        <div class="stack">
          <section class="panel pad comparison" v-if="rev && viewDoc">
            <div class="flex between allow-wrap">
              <h2>
                {{
                  rev.id === a.revisionId
                    ? 'الإصدار الحالي'
                    : 'مقارنة ' + rev.ordinal + ' بالحالي ' + a.ordinal
                }}
              </h2>
              <span class="version" v-if="diff.length">{{ diff.length }} تغييرات</span>
            </div>
            <div class="actions allow-wrap">
              <button class="btn" @click="showVersion = !showVersion">
                <I name="Eye" />{{ showVersion ? 'إخفاء النص' : 'عرض نص الإصدار' }}</button
              ><button class="btn" v-if="!s.reader" @click="s.word(rev)" :disabled="!!s.wordBusy">
                <I :name="s.wordBusy ? 'LoaderCircle' : 'FileDown'" :class="{ spin: s.wordBusy }" />Word ·
                إصدار {{ rev.ordinal }}</button
              ><button
                v-if="!s.reader"
                class="btn desk-version"
                @click="s.word(rev, true)"
                :disabled="!!s.wordBusy || s.busy > 0"
              >
                <I name="Printer" />PDF · إصدار {{ rev.ordinal }}</button
              ><button
                class="btn solid"
                :disabled="s.busy > 0"
                v-if="s.editable && rev.sha !== a.contentSha256"
                @click="restore"
              >
                <I name="RotateCcw" />استعادة
              </button>
            </div>
            <div v-if="showVersion" class="prev-ver"><Preview :doc="viewDoc" :ordinal="rev.ordinal" /></div>
            <div class="compare-entry" v-for="c of diff">
              <b>{{ c.label }}</b>
              <div class="two">
                <div>{{ c.before }}</div>
                <div>{{ c.after }}</div>
              </div>
            </div>
            <p v-if="!diff.length" class="note">لا فرق في المحتوى عن الإصدار الحالي.</p>
            <code class="digest">{{ rev.sha }}</code>
          </section>
          <div v-if="waiting" class="panel pad"><I name="LoaderCircle" class="spin" /></div>
          <section class="panel">
            <div class="box-head">
              <h2>مخرجات Word</h2>
              <button class="iconbtn push" title="تحديث المخرجات" @click="s.refresh">
                <I name="RefreshCw" :size="16" />
              </button>
            </div>
            <div class="output" v-for="o in f.outputs">
              <I name="FileText" /><span class="fill"
                ><b>مسودة الإصدار {{ o.ordinal }}</b
                ><small>{{ stampTime(o.at) }} · {{ s.person(o.actor) }}</small></span
              ><button class="textbtn" v-if="o.state === 'done'" @click="s.task(() => s.fetchOutput(o))">
                <I name="Download" :size="17" />تنزيل</button
              ><small v-else>{{ o.state === 'failed' ? 'توقفت المهمة' : 'قيد التجهيز' }}</small>
            </div>
            <p v-if="!f.outputs.length" class="nocomment">لا مخرجات بعد. اختر إصدارًا لتجهيز مسودته.</p>
          </section>
        </div>
      </div>
      <Timeline v-if="s.tab === 'events'" file />
    </div>
  </section>
</template>
