<script setup>
import { ref, computed } from 'vue';
import { useDesk } from '../store';
import { ar, clone } from '../common';
import { catalog, getTemplate, toPlain } from '../../domain/document.mjs';
import {
  libraryItems,
  conditions,
  canUse,
  alreadyIn,
  markers,
  categories,
  recommendation,
  materialize,
} from '../../domain/studio.mjs';
import RecipeText from './RecipeText.vue';
const props = defineProps({ mode: { type: String, default: 'browse' }, type: String });
const emit = defineEmits(['select']);
const s = useDesk(),
  q = ref(''),
  category = ref(''),
  type = ref(''),
  only = ref(props.mode === 'insert'),
  expanded = ref('');
const icons = {
  التسليم: 'CalendarDays',
  الأطراف: 'UsersRound',
  التمثيل: 'ShieldCheck',
  العقار: 'Landmark',
  الثمن: 'Banknote',
  المراجعة: 'ClipboardCheck',
};
const all = computed(() => libraryItems(s.studio));
const applicable = computed(() => {
  const form = props.mode === 'insert' ? s.file.form : null;
  return all.value
    .map((v) => {
      const r = v.recipe;
      const subject = props.mode === 'insert' ? form.type : props.mode === 'pick' ? props.type : type.value;
      const matched = !subject || r.type === 'all' || subject === r.type;
      const exists = form && alreadyIn(s.doc, v);
      const fits = matched && (!form || canUse(r, form));
      const phrase = exists
        ? 'موجود في العقد'
        : form
          ? recommendation(r, form)
          : [r.type === 'all' ? 'كل العقارات' : getTemplate(r.type).label, conditions[r.when]].join(' · ');
      const rank =
        (!fits ? -30 : 0) +
        (exists ? -50 : 0) +
        (v.system ? 0 : 6) +
        (r.when === 'always' ? 0 : 3) +
        (r.type === 'all' ? 0 : 2);
      return { v, r, matched, fits, exists, enabled: fits && !exists, phrase, rank };
    })
    .filter((o) => props.mode === 'insert' || o.matched)
    .sort((a, b) => (props.mode === 'insert' ? b.rank - a.rank : 0));
});
const results = computed(() =>
  applicable.value.filter(
    ({ v, r, enabled, phrase }) =>
      (!only.value || enabled) &&
      (!category.value || r.category === category.value) &&
      ar([r.name, r.text, r.category, phrase, v.system ? '' : 'المكتب'].join(' ')).includes(ar(q.value)),
  ),
);
const linked = computed(() => {
  if (!expanded.value || props.mode !== 'insert') return [];
  const v = all.value.find((v) => v.releaseId === expanded.value);
  if (!v) return [];
  return toPlain(materialize(v.recipe, s.file.form))[0].runs;
});
function reset() {
  q.value = type.value = category.value = '';
  only.value = false;
}
</script>
<template>
  <section class="library" :class="'library-' + mode">
    <div class="library-filter">
      <label class="text-search"
        ><I name="Search" :size="18" /><input
          v-model="q"
          type="search"
          placeholder="ابحث في العنوان أو متن البند…"
          aria-label="البحث في البنود"
      /></label>
      <select aria-label="تصنيف البنود" v-model="category">
        <option value="">كل التصنيفات</option>
        <option v-for="c in categories" :value="c">{{ c }}</option>
      </select>
      <select v-if="mode === 'browse'" aria-label="تصفية حسب العقار" v-model="type">
        <option value="">كل العقارات</option>
        <option v-for="t in catalog" :value="t.id">{{ t.label }}</option>
      </select>
      <label v-if="mode === 'insert'" class="check-inline"
        ><input type="checkbox" v-model="only" />المناسبة فقط</label
      >
    </div>
    <div class="between allow-wrap results-title">
      <b
        >البنود {{ mode === 'insert' && only ? 'المقترحة' : 'المتاحة' }}
        <span class="num">{{ results.length }}</span></b
      >
      <small>{{
        mode === 'insert'
          ? 'الترشيح حسب العقار وعدد البائعين والتمثيل. تأكّد من الصيغة قبل الإدراج.'
          : mode === 'pick'
            ? 'يُنسخ النص والشرط إلى القالب دون تحديث تلقائي.'
            : 'نصوص تدريبية. يمكن نسخ البند وتحريره قبل نشره باسم المكتب.'
      }}</small>
    </div>
    <div class="library-list" v-if="results.length">
      <article
        v-for="{ v, r, phrase, enabled, exists } in results"
        :key="v.releaseId"
        :data-snippet="v.releaseId"
        class="panel library-card"
        :class="{ unfit: !enabled, featured: !v.system, chosen: expanded === v.releaseId }"
      >
        <div class="flex library-card-title">
          <span class="mini-book" :class="'group' + categories.indexOf(r.category)"
            ><I :name="icons[r.category]" :size="20"
          /></span>
          <div class="fill">
            <small
              >{{ r.category }} · {{ v.system ? 'أساسي' : 'المكتب' }} <bdi>v{{ v.version }}</bdi></small
            >
            <h3>{{ r.name }}</h3>
          </div>
        </div>
        <p class="library-body" :class="{ full: expanded === v.releaseId }"><RecipeText :text="r.text" /></p>
        <div v-if="expanded === v.releaseId && mode === 'insert'" class="lib-resolved">
          <small>بقيم هذا العقد</small>
          <p>
            <span v-for="r in linked" :class="{ bold: r.bold, marked: r.key }">{{ r.text }}</span>
          </p>
        </div>
        <div class="lib-rule">
          <I :name="exists ? 'CircleCheck' : enabled ? 'Workflow' : 'Lock'" :size="15" />{{ phrase }}
        </div>
        <div class="library-actions">
          <button
            class="textbtn"
            @click="expanded = expanded === v.releaseId ? '' : v.releaseId"
            :aria-expanded="expanded === v.releaseId"
          >
            <I :name="expanded === v.releaseId ? 'ChevronUp' : 'Eye'" :size="16" />{{
              expanded === v.releaseId ? 'طيّ المعاينة' : mode === 'insert' ? 'معاينة القيم' : 'النص الكامل'
            }}
          </button>
          <template v-if="mode === 'browse'">
            <button v-if="!v.system" class="textbtn" @click="s.go('models', v.releaseId, 'library')">
              عرض الإصدار
            </button>
            <button
              v-if="s.writer"
              class="btn compact copy-snippet"
              @click="s.newRecipe({ ...clone(r), name: ('نسخة · ' + r.name).slice(0, 90) })"
            >
              <I name="CopyPlus" :size="15" />نسخ وتحرير
            </button>
          </template>
          <button
            v-else
            class="btn compact choose-snippet"
            :class="enabled ? 'softgreen' : ''"
            :disabled="!enabled || s.busy || s.commandPending"
            @click="emit('select', v)"
          >
            <I name="Plus" :size="16" />{{ mode === 'insert' ? 'إدراج البند' : 'نسخ إلى القالب' }}
          </button>
        </div>
      </article>
    </div>
    <Empty v-else icon="BookOpen" text="لا بنود تطابق هذه التصفية"
      ><button class="textbtn" @click="reset">عرض الكل</button></Empty
    >
  </section>
</template>
