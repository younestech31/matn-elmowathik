<script setup>
import { computed, ref, nextTick, watch, onBeforeUnmount, onMounted } from 'vue';
import { useDesk } from '../store';
import { C, fieldRun, fieldValue, ord, keygen, textRun, immutable } from '../../domain/document.mjs';
import { clone } from '../common';
import ClauseEditor from './ClauseEditor.vue';
import Readiness from './Readiness.vue';
import Preview from './Preview.vue';
import { choiceValues } from '../../domain/mandates.mjs';
import { releaseById } from '../../domain/studio.mjs';
import ClauseShelf from './ClauseShelf.vue';
import Proposals from './Proposals.vue';
import ExtractClause from './ExtractClause.vue';
const s = useDesk(),
  view = computed(() => s.tab === 'preview' || !s.editable),
  isBold = ref(false),
  drop = ref(''),
  edits = new Map(),
  paper = ref(),
  fit = ref(false);
const d = computed(() => s.doc),
  groups = computed(() => [...new Set(d.value.fields.map((f) => f.group))]);
const sections = computed(() => d.value.clauses);
const active = computed(() => sections.value.find((c) => c.uid === s.focusClause)),
  index = computed(() => sections.value.indexOf(active.value));
const editableCount = computed(() => sections.value.filter((c) => c.lock === 'open').length);
const canChange = computed(() => !view.value && active.value?.lock === 'open' && !s.conflict);
const align = [
  ['right', 'AlignRight', 'محاذاة لليمين'],
  ['center', 'AlignCenter', 'توسيط'],
  ['left', 'AlignLeft', 'محاذاة لليسار'],
  ['justify', 'AlignJustify', 'ضبط النص'],
];
const panel = computed(() => (view.value ? 'check' : s.side));
const savedView = computed(() => !s.dirty && !s.saving);
watch(
  () => s.tab,
  () => {
    drop.value = '';
    nextTick(() => {
      if (paper.value) paper.value.scrollTop = 0;
    });
  },
);
function toggle(x) {
  drop.value = drop.value === x ? '' : x;
}
function dismiss(e) {
  if (!e.target.closest('.toolbar-menu')) drop.value = '';
}
function keyboard(e) {
  if (e.key === 'Escape') {
    drop.value = '';
    fit.value = false;
  }
}
onMounted(() => {
  document.addEventListener('mousedown', dismiss);
  document.addEventListener('keydown', keyboard);
});
onBeforeUnmount(() => {
  document.removeEventListener('mousedown', dismiss);
  document.removeEventListener('keydown', keyboard);
});
function activate(uid) {
  if (s.focusClause !== uid) isBold.value = false;
  s.focusClause = uid;
  s.focusField = '';
  drop.value = '';
}
function setValue(id, value) {
  s.mutate('field.' + id, (d) => (d.fields.find((f) => f.id === id).value = value));
}
function markTitle(c, v) {
  s.mutate('title.' + c.uid, (d) => (d.clauses.find((t) => t.uid === c.uid).variants.ar.title = v));
}
function add(copy = false) {
  if (sections.value.length >= 150) return s.notify('وصلت للحد الأقصى للبنود.', 'info');
  const cur = active.value;
  const c = copy
    ? clone(cur)
    : { align: 'justify', lock: 'open', variants: { ar: { title: 'بند جديد', runs: [] } } };
  c.uid = keygen('c');
  c.originVersionId = null;
  if (copy) {
    c.variants.ar.title = ('نسخة من ' + c.variants.ar.title).slice(0, 150);
    for (let r of c.variants.ar.runs) if (r.type === 'fieldRef') r.uid = keygen('o');
  }
  const pos = Math.max(0, Math.min(index.value + 1, editableCount.value));
  s.mutate('add', (d) => d.clauses.splice(pos, 0, c), false);
  activate(c.uid);
  s.jump(c.uid);
  nextTick(() => {
    const t = document.querySelector('#' + CSS.escape('clause-' + c.uid) + ' input');
    t?.focus();
    t?.select();
  });
}
function move(i, offset) {
  if (i < 0 || i + offset < 0 || i >= editableCount.value || i + offset >= editableCount.value) return;
  const id = sections.value[i].uid;
  s.mutate('move', (d) => d.clauses.splice(i + offset, 0, d.clauses.splice(i, 1)[0]), false);
  activate(id);
  s.jump(id);
}
async function remove() {
  let c = active.value;
  if (!canChange.value) return;
  drop.value = '';
  if (
    !(await s.ask({
      title: 'حذف البند؟',
      body: 'سيُحذف «' + c.variants.ar.title + '» ومواضع الحقول الواردة فيه فقط.',
      danger: true,
      ok: 'حذف البند',
    }))
  )
    return;
  let i = index.value;
  s.mutate('delete', (d) => d.clauses.splice(i, 1), false);
  activate(sections.value[Math.max(i - 1, 0)].uid);
}
function insert(k) {
  drop.value = '';
  edits.get(s.focusClause)?.insert(k);
  s.focusField = k;
}
function show(k) {
  let el = paper.value?.querySelector(`[data-field="${k}"]`);
  if (el) {
    s.focusField = k;
    s.sideOpen = false;
    el.scrollIntoView({ block: 'center', behavior: 'smooth' });
  } else s.notify('هذا الحقل غير مستخدم حاليًا. استخدم إدراج حقل.', 'info');
}
async function shelf() {
  const scope = s.scope;
  drop.value = '';
  if (s.busy || !(await s.flush()) || s.scope !== scope || !s.editable) return;
  await s.task(async () => {
    await s.reload();
    if (s.scope === scope && s.editable && !s.dirty) {
      s.sideOpen = false;
      s.modal = 'library';
    }
  });
}
async function extract() {
  const scope = s.scope,
    id = s.focusClause;
  drop.value = '';
  if (!canChange.value || s.busy || !(await s.flush())) return;
  if (s.scope === scope && s.focusClause === id && canChange.value && !s.dirty && !s.saving && !s.modal) {
    s.sideOpen = false;
    s.modal = 'extract-clause';
  }
}
async function proposals() {
  if (await s.flush()) s.modal = 'proposals';
}
function rightTab(k) {
  s.side = k;
  s.sideOpen = true;
}
function toggleBold() {
  edits.get(s.focusClause)?.bold();
}
function updateBold(uid, b) {
  if (uid === s.focusClause) isBold.value = b;
}
function bind(uid, el) {
  if (el) edits.set(uid, el);
  else edits.delete(uid);
}
function printView() {
  window.print();
}
</script>
<template>
  <div :class="['editor-main', { fit, readonly: view, expanded: s.sideOpen }]">
    <div v-if="!view" class="toolbar">
      <button class="iconbtn side-tool" @click="rightTab('fields')" title="أدوات الحقول">
        <I name="PanelRightOpen" />
      </button>
      <button
        class="iconbtn"
        :disabled="!s.log.length || s.conflict"
        @mousedown.prevent
        @click="s.undo()"
        title="تراجع (Ctrl + Z)"
      >
        <I name="Undo2" /></button
      ><button
        class="iconbtn"
        :disabled="!s.redo.length || s.conflict"
        @mousedown.prevent
        @click="s.undo(true)"
        title="إعادة (Ctrl + Y)"
      >
        <I name="Redo2" />
      </button>
      <span class="vert"></span
      ><button
        class="iconbtn"
        :class="{ active: isBold }"
        :disabled="!canChange"
        @mousedown.prevent
        @click="toggleBold"
        title="عريض (Ctrl + B)"
      >
        <I name="Bold" :stroke="2.6" />
      </button>
      <button
        v-for="[a, i, t] in align"
        class="iconbtn align-tool"
        :class="{ active: active?.align === a }"
        :title="t"
        :disabled="!canChange"
        @mousedown.prevent
        @click="s.mutate('align', () => (active.align = a), false)"
      >
        <I :name="i" />
      </button>
      <span class="vert"></span>
      <div class="toolbar-menu">
        <button
          class="tooltext"
          :disabled="!canChange"
          @mousedown.prevent
          @click="toggle('insert')"
          title="إدراج حقل"
        >
          <I name="Braces" :size="18" />إدراج حقل<I name="ChevronDown" :size="14" />
        </button>
        <div v-if="drop === 'insert'" class="popover insert-menu">
          <button v-for="f of d.fields" @mousedown.prevent @click="insert(f.id)" :data-insert="f.id">
            {{ f.labels.ar }} <small>{{ s.validation.counts[f.id] || 0 }}×</small>
          </button>
        </div>
      </div>
      <button
        class="tooltext library-button"
        @click="shelf"
        :disabled="!!s.conflict || s.busy > 0"
        title="مكتبة البنود"
      >
        <I name="BookOpen" :size="17" /><span>مكتبة البنود</span>
      </button>
      <button class="tooltext add-clause" @click="add()" :disabled="!!s.conflict" title="بند جديد">
        <I name="Plus" :size="17" />بند جديد
      </button>
      <div class="toolbar-menu">
        <button class="iconbtn" title="خيارات البند" @click="toggle('options')"><I name="Ellipsis" /></button>
        <div v-if="drop === 'options'" class="popover clause-menu">
          <small>{{ ord(index) }}</small
          ><button @click="shelf" :disabled="!!s.conflict"><I name="BookOpen" />مكتبة البنود</button
          ><button @click="add()" :disabled="!!s.conflict"><I name="Plus" />بند جديد</button
          ><button class="propose-clause" :disabled="!canChange || !!s.busy" @click="extract">
            <I name="NotebookPen" />اقتراح بند للمكتبة
          </button>
          <button :disabled="!canChange" @click="add(true)"><I name="CopyPlus" />نسخ البند</button
          ><button :disabled="!canChange || index <= 0" @click="move(index, -1)">
            <I name="ArrowUp" />نقل للأعلى</button
          ><button :disabled="!canChange || index >= editableCount - 1" @click="move(index, 1)">
            <I name="ArrowDown" />نقل للأسفل</button
          ><button :disabled="!canChange" @click="remove" class="bad"><I name="Trash2" />حذف البند</button>
        </div>
      </div>
      <span class="fill"></span
      ><button class="counter-check" @click="rightTab('check')" :class="{ warn: s.validation.errors.length }">
        <I :name="s.validation.ready ? 'CircleCheck' : 'CircleAlert'" :size="16" />{{
          s.validation.errors.length || 'مكتمل'
        }}
      </button>
      <button
        class="iconbtn zoom-btn"
        :title="fit ? 'إظهار الحقول' : 'توسيع مساحة الكتابة'"
        @click="
          fit = !fit;
          s.sideOpen = false;
        "
      >
        <I :name="fit ? 'Minimize2' : 'Maximize2'" :size="17" />
      </button>
    </div>
    <div class="ed-columns">
      <div v-if="s.sideOpen" class="field-back" @click="s.sideOpen = false"></div>
      <aside class="editor-side">
        <div v-if="!view" class="editor-tabs">
          <button
            v-for="(title, k) in { fields: 'الحقول', sections: 'البنود', check: 'الفحص' }"
            :class="{ active: panel === k }"
            @click="rightTab(k)"
          >
            {{ title }}
            <span v-if="k !== 'check'">{{ k === 'fields' ? d.fields.length : sections.length }}</span
            ><i v-else-if="s.validation.errors.length"></i></button
          ><button class="iconbtn side-tool" title="إغلاق الأدوات" @click="s.sideOpen = false">
            <I name="X" :size="17" />
          </button>
        </div>
        <div class="editor-scroll" v-if="panel === 'fields'">
          <button class="batch-trigger" @click="proposals">
            <I name="ScanText" :size="17" />تعبئة حسب المواضع<I name="ChevronLeft" :size="14" />
          </button>
          <section class="field-group" v-for="(g, i) of groups" :key="g">
            <h4>
              <I
                :name="
                  ['UsersRound', 'Building2', 'Banknote', 'FileText'][i] ||
                  (g === 'حقول النموذج' ? 'Braces' : 'ShieldCheck')
                "
                :size="16"
              />{{ g }}
            </h4>
            <div
              v-for="f in d.fields.filter((x) => x.group === g)"
              :key="f.id"
              :class="[
                'fieldrow',
                {
                  invalid: s.validation.errors.some(
                    (e) => ['field', 'mandate'].includes(e.type) && e.key === f.id,
                  ),
                  hot: s.focusField === f.id,
                },
              ]"
            >
              <div>
                <label :for="'f-' + f.id"
                  >{{ f.labels.ar }}{{ f.kind === 'area' ? ' (م²)' : f.kind === 'money' ? ' (دج)' : ''
                  }}<span v-if="f.required"> *</span></label
                ><button :title="'عرض مواضع ' + f.labels.ar" @click="show(f.id)">
                  <I name="Link2" :size="14" />{{ s.validation.counts[f.id] || 0 }}
                </button>
              </div>
              <select
                v-if="choiceValues(f.id)"
                :id="'f-' + f.id"
                :value="f.value"
                :disabled="!!s.conflict"
                @focus="s.focusField = f.id"
                @change="setValue(f.id, $event.target.value)"
              >
                <option v-for="v of choiceValues(f.id)" :value="v">{{ v }}</option>
              </select>
              <input
                v-else
                :id="'f-' + f.id"
                :value="f.value"
                :readonly="immutable(f) || s.lockedByMoney(f.id)"
                :disabled="!!s.conflict"
                :maxlength="400"
                :type="f.kind === 'date' ? 'date' : 'text'"
                :dir="['money', 'area', 'date'].includes(f.kind) ? 'ltr' : 'auto'"
                :inputmode="['money', 'area'].includes(f.kind) ? 'decimal' : undefined"
                :placeholder="f.labels.ar"
                @focus="s.focusField = f.id"
                @input="setValue(f.id, $event.target.value)"
              />
              <small v-if="s.lockedByMoney(f.id)"
                ><I name="LockKeyhole" :size="12" /> قيمة مثبّتة بقيد مالي</small
              >
              <small v-else-if="immutable(f)"
                ><I name="LockKeyhole" :size="12" /> حصة ثابتة عند الإنشاء</small
              >
              <small v-else-if="f.value && ['money', 'area'].includes(f.kind) && !C.valueCheck(f).error">{{
                fieldValue(f)
              }}</small>
            </div>
          </section>
        </div>
        <div v-else-if="panel === 'sections'" class="editor-scroll outline">
          <div v-for="(c, i) in sections" class="outline-row" :class="{ chosen: c.uid === s.focusClause }">
            <button @click="s.jump(c.uid)">
              <span>{{ i + 1 }}</span
              >{{ c.variants.ar.title || 'بلا عنوان' }}</button
            ><I name="Lock" v-if="c.lock === 'protected'" :size="15" /><template v-else
              ><button class="iconbtn" :disabled="!i || !!s.conflict" @click="move(i, -1)" title="نقل للأعلى">
                <I name="ArrowUp" :size="15" /></button
              ><button
                class="iconbtn"
                :disabled="i >= editableCount - 1 || !!s.conflict"
                @click="move(i, 1)"
                title="نقل للأسفل"
              >
                <I name="ArrowDown" :size="15" /></button
            ></template>
          </div>
          <button class="btn softgreen" @click="shelf"><I name="BookOpen" />مكتبة البنود</button
          ><button class="btn" @click="add()"><I name="Plus" />إضافة بند</button>
        </div>
        <div v-else class="editor-scroll panel-check">
          <template v-if="view"
            ><div class="flex between">
              <h3>فحص المسودة</h3>
              <button class="iconbtn side-tool" @click="s.sideOpen = false"><I name="X" /></button>
            </div>
            <p class="note">
              {{ d.clauses.length }} بنود · {{ d.fields.length }} حقول · إصدار {{ s.act.ordinal }}
            </p></template
          >
          <Readiness />
          <template v-if="view"
            ><button class="btn print-btn" :disabled="!savedView || s.textErrors.length" @click="printView">
              <I name="Printer" />طباعة المسودة</button
            ><button v-if="s.editable" class="btn plain" @click="s.selectTab('edit')">
              <I name="PenLine" />العودة إلى مَتْن</button
            ><button v-else class="btn plain" @click="s.selectTab('review')">
              <I name="ClipboardCheck" />فتح المراجعة
            </button></template
          >
          <button v-if="s.saveError" class="btn" @click="s.keepCopy">تنزيل نسختي المحلية</button>
        </div>
      </aside>
      <div class="paper-desk" ref="paper">
        <div class="alert-inline" v-if="s.conflict || s.saveError">
          <I name="CircleAlert" :size="18" /><span>{{ s.saveError }}</span
          ><button class="textbtn" @click="s.conflict ? (s.modal = 'conflict') : s.flush(true)">
            {{ s.conflict ? 'مقارنة التعديلات' : 'إعادة المحاولة' }}
          </button>
        </div>
        <div class="preview-top" v-if="view">
          <button class="btn" @click="rightTab('check')"><I name="ListChecks" />الفحص والطباعة</button>
        </div>
        <Preview v-if="view" :doc="d" :ordinal="s.act.ordinal" />
        <article class="paper edit-paper" v-else dir="rtl">
          <div class="paper-meta">
            <bdi>{{ d.ref }}</bdi
            ><span>مسودة تجريبية غير مخصّصة للتوقيع</span>
          </div>
          <input
            class="doc-title"
            aria-label="عنوان العقد"
            :value="d.title.ar"
            maxlength="130"
            placeholder="عنوان العقد"
            :disabled="!!s.conflict"
            @input="s.mutate('title', (d) => (d.title.ar = $event.target.value))"
          />
          <section
            v-for="(c, i) in sections"
            :id="'clause-' + c.uid"
            :key="c.uid"
            :data-clause="c.uid"
            :class="['paper-clause', { current: s.focusClause === c.uid, locked: c.lock === 'protected' }]"
            @mousedown="activate(c.uid)"
          >
            <div class="clause-head">
              <b>{{ ord(i) }} · </b
              ><template v-if="c.lock === 'protected'"
                ><b>{{ c.variants.ar.title }}</b
                ><I name="LockKeyhole" :size="15" /></template
              ><input
                v-else
                :aria-label="'عنوان ' + ord(i)"
                :value="c.variants.ar.title"
                maxlength="150"
                :disabled="!!s.conflict"
                @focus="activate(c.uid)"
                @input="markTitle(c, $event.target.value)"
                placeholder="عنوان البند"
              />
            </div>
            <div v-if="releaseById(s.studio, c.originVersionId)" class="origin-tag">
              <I name="BookOpen" :size="13" />من المكتبة ·
              {{ releaseById(s.studio, c.originVersionId).recipe.name }}
              <bdi>v{{ releaseById(s.studio, c.originVersionId).version }}</bdi>
            </div>
            <p v-if="c.lock === 'protected'">
              <template v-for="r in c.variants.ar.runs"
                ><button
                  v-if="r.type === 'fieldRef'"
                  class="bound-protected"
                  :data-field="r.key"
                  @click="s.pickField(r.key)"
                  :title="'تعديل قيمة ' + d.fields.find((f) => f.id === r.key).labels.ar"
                >
                  {{ fieldValue(d.fields.find((f) => f.id === r.key)) }}</button
                ><span v-else :class="{ bold: r.bold }">{{ r.text }}</span></template
              >
            </p>
            <ClauseEditor
              v-else
              :ref="(el) => bind(c.uid, el)"
              :clause="c"
              :key="c.uid + '.' + s.epoch"
              @active="activate"
              @bold="updateBold"
            />
          </section>
        </article>
      </div>
    </div>
    <ExtractClause v-if="s.modal === 'extract-clause' && s.editable && !view" />
    <ClauseShelf v-if="s.modal === 'library'" />
    <Proposals v-if="s.modal === 'proposals'" />
  </div>
</template>
