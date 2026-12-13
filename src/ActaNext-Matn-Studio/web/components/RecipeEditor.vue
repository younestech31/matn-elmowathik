<script setup>
import { computed, ref, nextTick, watch } from 'vue';
import { useDesk } from '../store';
import { catalog, getTemplate, keygen, C } from '../../domain/document.mjs';
import {
  asSection,
  categories,
  conditions,
  fieldTypes,
  isCore,
  coreSlots,
  markers,
  tokens,
} from '../../domain/studio.mjs';
import RecipeText from './RecipeText.vue';
import Library from './Library.vue';
const props = defineProps({ editable: Boolean });
const s = useDesk(),
  r = computed(() => s.designer.recipe),
  template = computed(() => r.value.kind === 'template');
const focus = ref('setup'),
  drag = ref(''),
  area = ref(),
  extra = ref(null);
const index = computed(() => r.value.clauses?.findIndex((c) => c.uid === focus.value) ?? -1);
const section = computed(() => (template.value ? r.value.clauses[index.value] : r.value));
const list = computed(() => [
  ...Object.entries(tokens),
  ...(r.value.fields || []).map((f) => [f.key, f.label || f.key]),
]);
const editable = computed(() => props.editable);
const parts = computed(() => r.value.clauses || [r.value]);
const bodyWords = computed(() => markers(section.value?.text || ''));
const required = computed(() => (isCore(section.value?.uid) ? coreSlots[section.value.uid] : []));
const fieldError = computed(() => {
  const e = extra.value;
  if (!e) return '';
  if (!e.label.trim()) return 'اكتب تسمية عربية للحقل.';
  if (!/^[A-Za-z][\w]{0,24}$/.test(e.id))
    return 'يبدأ الرمز بحرف لاتيني ويتكوّن من حروف وأرقام وشرطة سفلية، حتى 25 محرفًا.';
  if (r.value.fields.some((f) => f.key === 'extra.' + e.id)) return 'هذا الرمز مستخدم.';
  if (list.value.some((k) => C.label(k[1]) === C.label(e.label))) return 'هذه التسمية موجودة.';
  return '';
});
function go(k) {
  focus.value = k;
  nextTick(() => {
    if (window.innerWidth <= 740) document.querySelector('.recipe-main')?.scrollIntoView({ block: 'start' });
  });
}
function count(k) {
  return parts.value.flatMap((c) => markers(c.text)).filter((v) => v === k).length;
}
function addField() {
  let i = 1;
  while (r.value.fields.some((f) => f.key === 'extra.field' + i)) i++;
  extra.value = { label: '', kind: 'text', id: 'field' + i, required: true };
  s.modal = 'add-field';
}
function applyField() {
  if (!editable.value || fieldError.value || r.value.fields.length >= 8) return;
  const { id, label, kind, required } = extra.value;
  r.value.fields.push({ key: 'extra.' + id, label: label.trim(), kind, required });
  s.modal = '';
  extra.value = null;
  s.notify('أُضيف الحقل. أدرجه في بند دائم قبل الإحالة.', 'info');
}
async function dropField(f) {
  if (
    !editable.value ||
    !(await s.ask({
      title: 'حذف الحقل؟',
      body: 'سيُحذف «' + f.label + '» ومواضعه (' + count(f.key) + ') من هذه النسخة.',
      danger: true,
      ok: 'حذف الحقل',
    }))
  )
    return;
  for (const c of parts.value) c.text = c.text.replaceAll('{{' + f.key + '}}', '');
  r.value.fields.splice(r.value.fields.indexOf(f), 1);
}
function add(v) {
  if (!editable.value || r.value.clauses.length >= 35) return;
  const c = v ? asSection(v.recipe) : { uid: keygen('part'), title: 'بند إضافي', text: '', when: 'always' };
  r.value.clauses.push(c);
  s.modal = '';
  go(c.uid);
  nextTick(() => {
    if (!v) {
      let input = document.querySelector('.clause-label');
      input?.focus();
      input?.select();
    }
  });
}
async function remove() {
  if (!editable.value || isCore(section.value.uid)) return;
  if (
    !(await s.ask({
      title: 'حذف هذا البند من القالب؟',
      body: 'يبقى الأصل المنشور والعقود السابقة دون تعديل.',
      danger: true,
      ok: 'حذف البند',
    }))
  )
    return;
  const at = index.value;
  r.value.clauses.splice(at, 1);
  go(r.value.clauses[Math.max(0, at - 1)].uid);
}
function move(from, to) {
  if (!editable.value || from < 0 || to < 0 || to >= r.value.clauses.length || from === to) return;
  const [chosen] = r.value.clauses.splice(from, 1);
  r.value.clauses.splice(to, 0, chosen);
  focus.value = chosen.uid;
}
function dragBegin(e, uid) {
  if (!editable.value) return;
  drag.value = uid;
  e.dataTransfer.effectAllowed = 'move';
  e.dataTransfer.setData('text/plain', uid);
}
function drop(i) {
  if (!drag.value) return;
  move(
    r.value.clauses.findIndex((c) => c.uid === drag.value),
    i,
  );
  drag.value = '';
}
function insert(k) {
  if (!area.value || !editable.value) return;
  let el = area.value,
    start = el.selectionStart,
    end = el.selectionEnd,
    text = el.value;
  const v = k ? '{{' + k + '}}' : '**' + (text.slice(start, end) || 'نص عريض') + '**';
  if (text.length + v.length - (end - start) > 6000) return s.notify('تجاوزت طول البند المسموح.', 'error');
  section.value.text = text.slice(0, start) + v + text.slice(end);
  nextTick(() => {
    el.focus();
    el.setSelectionRange(start + (k ? v.length : 2), start + v.length - (k ? 0 : 2));
  });
}
</script>
<template>
  <div class="recipe-grid" :class="{ snippet: !template }">
    <aside v-if="template" class="panel structure">
      <div class="structure-top">
        <button :class="{ on: focus === 'setup' }" data-part="setup" @click="go('setup')">
          <I name="SlidersHorizontal" :size="17" />بيانات القالب
        </button>
        <button :class="{ on: focus === 'fields' }" data-part="fields" @click="go('fields')">
          <I name="Braces" :size="17" />الحقول الإضافية <span class="push">{{ r.fields.length }}</span>
        </button>
      </div>
      <div class="between caption">
        <b>ترتيب البنود</b><small dir="ltr">{{ r.clauses.length }} / 35</small>
      </div>
      <div class="structure-list">
        <button
          v-for="(c, i) in r.clauses"
          :key="c.uid"
          :data-part="c.uid"
          :class="{ on: focus === c.uid, drag: drag === c.uid }"
          :draggable="editable"
          @click="go(c.uid)"
          @dragstart="dragBegin($event, c.uid)"
          @dragover.prevent
          @drop.prevent="drop(i)"
          @dragend="drag = ''"
        >
          <span class="clause-no">{{ i + 1 }}</span
          ><span>{{ c.title || 'بلا عنوان' }}</span>
          <I v-if="c.when !== 'always'" name="Workflow" class="push" :size="15" :title="conditions[c.when]" />
        </button>
      </div>
      <div class="composer-buttons" v-if="editable">
        <button class="btn softgreen compact add-part" :disabled="r.clauses.length >= 35" @click="add()">
          <I name="Plus" :size="16" />إضافة بند</button
        ><button
          class="btn compact from-library"
          :disabled="r.clauses.length >= 35"
          @click="s.modal = 'pick-clause'"
        >
          <I name="BookOpen" :size="16" />من المكتبة
        </button>
      </div>
      <div class="protected-tip">
        <I name="LockKeyhole" :size="14" />الخاتمة وبند التمثيل عند الاقتضاء يُضافان تلقائيًا.
      </div>
    </aside>
    <section class="recipe-main stack">
      <article class="panel pad" v-if="!template || focus === 'setup'">
        <header class="recipe-heading">
          <div class="mini-book"><I name="SlidersHorizontal" /></div>
          <h2>{{ template ? 'بيانات القالب' : 'بيانات البند' }}</h2>
          <span v-if="template" class="mini-state draft push">{{ getTemplate(r.type).label }}</span>
        </header>
        <fieldset class="stack" :disabled="!editable">
          <label class="label"
            >{{ template ? 'اسم القالب في المكتب' : 'عنوان البند'
            }}<input v-model="r.name" maxlength="90" name="recipe-name" placeholder="اسم يسهل العثور عليه"
          /></label>
          <template v-if="template">
            <label class="label"
              >عنوان العقد في المسودة<input name="recipe-title" v-model="r.title" maxlength="130"
            /></label>
            <div class="policy">
              <b>متطلبات إضافية قبل الإحالة</b>
              <label class="check-inline"
                ><input type="checkbox" name="recipe-plan" v-model="r.plan" />اشتراط مخطط المسح ضمن
                الوثائق</label
              >
              <label class="check-inline"
                ><input type="checkbox" name="recipe-delivery" v-model="r.requiredDelivery" />جعل تاريخ
                التسليم حقلًا إلزاميًا</label
              >
            </div>
          </template>
          <div v-else class="tri">
            <label class="label"
              >التصنيف<select name="recipe-category" v-model="r.category">
                <option v-for="v of categories">{{ v }}</option>
              </select></label
            >
            <label class="label"
              >العقار<select name="recipe-type" v-model="r.type" :disabled="!!s.designer.entry">
                <option value="all">كل العقارات</option>
                <option v-for="t in catalog" :value="t.id">{{ t.label }}</option>
              </select></label
            >
            <label class="label"
              >شرط الإدراج<select name="recipe-when" v-model="r.when">
                <option v-for="(text, k) of conditions" :value="k">{{ text }}</option>
              </select></label
            >
          </div>
        </fieldset>
        <template v-if="template">
          <p class="note rule-note">
            <I name="Info" :size="17" />تظهر بيانات الشقة أو الأرض أو المنزل حسب الصنف المختار. حقول الأطراف
            والحصص والصفة مرتبطة بملف الاستقبال، ولا تُكتب كأسماء ثابتة.
          </p>
          <div class="actions allow-wrap">
            <button class="btn compact" @click="go('fields')">
              <I name="Braces" :size="16" />إدارة الحقول</button
            ><button v-if="r.clauses.length" class="textbtn" @click="go(r.clauses[0].uid)">
              فتح البند الأول<I name="ArrowLeft" :size="16" />
            </button>
          </div>
        </template>
      </article>
      <article v-if="template && focus === 'fields'" class="panel pad fields-setup">
        <header class="recipe-heading">
          <span class="mini-book"><I name="Braces" /></span>
          <h2>الحقول الإضافية</h2>
          <button
            v-if="editable"
            :disabled="r.fields.length >= 8"
            class="btn solid compact push create-field"
            @click="addField"
          >
            <I name="Plus" :size="16" />إضافة حقل
          </button>
        </header>
        <p class="note">
          لكل حقل قيمة واحدة مهما تكرر في النص. يظهر في «حقول النموذج» بمحرّر مَتْن. أدرجه في بند دائم واحد
          على الأقل.
        </p>
        <fieldset v-for="f in r.fields" :disabled="!editable" class="custom-field" :key="f.key">
          <div class="two">
            <label class="label">التسمية<input maxlength="62" v-model="f.label" /></label
            ><label class="label"
              >نوع القيمة<select v-model="f.kind">
                <option v-for="(title, k) in fieldTypes" :value="k">{{ title }}</option>
              </select></label
            >
          </div>
          <div class="flex allow-wrap">
            <label class="check-inline"><input type="checkbox" v-model="f.required" />إلزامي</label
            ><code>{{ f.key }}</code
            ><small :class="!count(f.key) ? 'warn-text' : 'good'">{{ count(f.key) }} مواضع</small
            ><button v-if="editable" class="iconbtn remove push" title="حذف الحقل" @click="dropField(f)">
              <I name="Trash2" :size="16" />
            </button>
          </div>
        </fieldset>
        <Empty
          v-if="!r.fields.length"
          icon="Braces"
          text="لا حقول مخصّصة بعد"
          sub="مثال: عدد المفاتيح أو مرجع محضر التسليم."
        />
        <h3>حقول البيع المدمجة</h3>
        <div class="token-bank">
          <span v-for="(title, k) in tokens"
            >{{ title }} <small>{{ count(k) }}×</small></span
          >
        </div>
      </article>
      <article v-if="section" class="panel pad part-editor" :key="section.uid || 'snippet'">
        <header class="recipe-heading">
          <span class="mini-book"><I name="NotebookPen" /></span>
          <h2>{{ template ? 'البند ' + (index + 1) : 'متن البند' }}</h2>
          <span class="mini-state draft" v-if="isCore(section.uid)">أساسي</span>
          <div v-if="template && editable" class="actions push">
            <button
              title="نقل للأعلى"
              class="iconbtn part-up"
              :disabled="index <= 0"
              @click="move(index, index - 1)"
            >
              <I name="ArrowUp" :size="17" />
            </button>
            <button
              title="نقل للأسفل"
              class="iconbtn part-down"
              :disabled="index >= r.clauses.length - 1"
              @click="move(index, index + 1)"
            >
              <I name="ArrowDown" :size="17" />
            </button>
            <button v-if="!isCore(section.uid)" title="حذف البند" class="iconbtn remove" @click="remove">
              <I name="Trash2" :size="17" />
            </button>
          </div>
        </header>
        <fieldset class="stack" :disabled="!editable">
          <div class="two" v-if="template">
            <label class="label"
              >عنوان البند<input class="clause-label" v-model="section.title" maxlength="130"
            /></label>
            <label class="label"
              >شرط الظهور<select class="part-when" v-model="section.when" :disabled="isCore(section.uid)">
                <option v-for="(title, k) in conditions" :value="k">{{ title }}</option>
              </select></label
            >
          </div>
          <div class="token-bank" v-if="editable">
            <button
              v-for="[k, title] in list"
              @mousedown.prevent
              @click="insert(k)"
              :data-bind="k"
              :class="{ used: bodyWords.includes(k), needed: required.includes(k) && !bodyWords.includes(k) }"
              :title="'إدراج ' + title + ' · ' + k"
            >
              <I name="Plus" :size="13" />{{ title }}
            </button>
          </div>
          <div class="source-area">
            <div class="between">
              <span>{{ editable ? 'اكتب النص وأدرج الحقول من الأعلى' : 'المتن المحفوظ' }}</span
              ><button
                v-if="editable"
                title="تغليظ التحديد"
                class="iconbtn"
                @mousedown.prevent
                @click="insert()"
              >
                <I name="Bold" :size="17" />
              </button>
            </div>
            <textarea
              ref="area"
              class="part-text"
              aria-label="متن البند"
              v-model="section.text"
              rows="5"
              maxlength="6000"
              spellcheck="false"
              placeholder="اكتب الصيغة هنا…"
            ></textarea>
          </div>
        </fieldset>
        <div class="between allow-wrap foot-count">
          <small
            >مواضع الربط: {{ bodyWords.length }} ·
            <bdi dir="ltr">{{ section.text.length }} / 6000</bdi></small
          ><small v-if="required.length"
            >الروابط الإلزامية: {{ required.map((k) => tokens[k]).join('، ') }}</small
          >
        </div>
        <div class="linked-preview">
          <small><I name="Eye" :size="15" />معاينة الروابط</small>
          <p><RecipeText :text="section.text || 'سيظهر متن البند هنا.'" :fields="r.fields" /></p>
        </div>
      </article>
    </section>
  </div>
  <Modal v-if="s.modal === 'add-field' && extra" title="إضافة حقل إلى القالب" @close="s.modal = ''">
    <div class="stack">
      <label class="label"
        >تسمية الحقل<input
          autofocus
          name="field-label"
          v-model="extra.label"
          maxlength="62"
          placeholder="مثال: عدد المفاتيح"
      /></label>
      <div class="two">
        <label class="label"
          >رمز الحقل بعد البادئة <bdi dir="ltr">extra.</bdi
          ><input name="field-key" v-model="extra.id" dir="ltr" maxlength="25" /></label
        ><label class="label"
          >نوع القيمة<select name="field-kind" v-model="extra.kind">
            <option v-for="(title, k) in fieldTypes" :value="k">{{ title }}</option>
          </select></label
        >
      </div>
      <label class="check-inline"><input type="checkbox" v-model="extra.required" />حقل إلزامي</label>
      <small v-if="extra.label && fieldError" class="bad">{{ fieldError }}</small>
      <p class="note" v-else>الرمز ثابت بعد الإضافة. تظهر التسمية بالعربية ويمكن تعديلها.</p>
    </div>
    <template #footer
      ><button class="btn solid apply-field" :disabled="!!fieldError" @click="applyField">إضافة الحقل</button
      ><button class="btn plain" @click="s.modal = ''">إلغاء</button></template
    >
  </Modal>
  <Modal v-if="s.modal === 'pick-clause'" title="نسخ بند من المكتبة" :width="920" @close="s.modal = ''"
    ><Library mode="pick" :type="r.type" @select="add"
  /></Modal>
</template>
