<script setup>
import { computed, ref, watch, nextTick } from 'vue';
import { useDesk } from '../store';
import { clone, stampTime, key, equal } from '../common';
import { send } from '../api';
import { getTemplate, slotCounts } from '../../domain/document.mjs';
import {
  actionNames,
  stateLabels,
  conditions,
  exampleForm,
  lintRecipe,
  materialize,
  recipeDiff,
  canUse,
} from '../../domain/studio.mjs';
import RecipeEditor from './RecipeEditor.vue';
import Preview from './Preview.vue';
const s = useDesk();
const work = computed(() => s.designer),
  r = computed(() => work.value.recipe),
  entry = computed(() => work.value.entry),
  template = computed(() => r.value.kind === 'template');
const state = computed(() => entry.value?.state || 'draft'),
  owner = computed(
    () => s.writer && (!entry.value || entry.value.creator === s.user.id) && !work.value.archive,
  );
const editing = computed(() => owner.value && state.value === 'draft'),
  decision = computed(() => s.reviewer && state.value === 'review' && entry.value?.creator !== s.user.id);
const trouble = ref(''),
  stale = ref(false),
  tab = ref(editing.value ? 'edit' : 'preview'),
  busy = ref(false);
const current = computed(() => s.studio.items.find((x) => x.id === entry.value?.id));
const behind = computed(
  () =>
    stale.value || (!work.value.archive && !!entry.value && current.value?.eventSha !== entry.value.eventSha),
);
const issues = computed(() => lintRecipe(r.value));
const previous = computed(
  () =>
    s.studio.releases
      .filter((v) => v.id === entry.value?.id && v.minor < entry.value.minor)
      .sort((a, b) => b.seq - a.seq)[0],
);
const differences = computed(() => recipeDiff(previous.value?.recipe, r.value));
const trail = computed(() => s.studio.log.filter((v) => v.id === entry.value?.id));
const activeTabs = computed(() => [
  ['edit', editing.value ? 'التحرير' : 'البنية والحقول', 'PencilRuler'],
  ['preview', 'المعاينة', 'Eye'],
  ...(previous.value ? [['diff', 'الفروق (' + differences.value.length + ')', 'GitCompare']] : []),
  ...(entry.value ? [['history', 'الإصدارات', 'History']] : []),
]);
const scenarios = {
  single: 'حضور بالأصالة',
  joint: 'بائعان بحصّتين',
  represented: 'بيع بالوكالة',
  company: 'شخص معنوي',
};
const decideScenario = () =>
  ({ company: 'company', represented: 'represented', joint: 'joint' })[r.value.when] || 'single';
const scenario = ref(decideScenario()),
  withExtras = ref(true);
const form = computed(() => exampleForm(r.value.type === 'all' ? 'flat' : r.value.type, scenario.value));
const snapshot = computed(() => {
  if (issues.value.length || (!template.value && !canUse(r.value, form.value))) return null;
  const d = materialize(r.value, form.value, 'تجربة القالب', entry.value?.releaseId ? entry.value : null);
  if (d.edition) d.edition.version = entry.value?.version || '1.0.0';
  const values = {
    text: 'مثال تدريبي',
    number: '3',
    area: '20.5',
    money: '35000',
    date: '2027-02-01',
    code: 'SIM-142',
  };
  if (withExtras.value) for (const f of d.fields) if (f.id.startsWith('extra.')) f.value = values[f.kind];
  return d;
});
const occurrences = computed(() =>
  snapshot.value ? Object.values(slotCounts(snapshot.value)).reduce((a, b) => a + b, 0) : 0,
);
const matchingReleases = computed(() =>
  s.studio.releases.filter((x) => x.id === entry.value?.id).sort((a, b) => b.seq - a.seq),
);
const messages = {
  save: 'حُفظت المسودة',
  submit: 'أُحيلت النسخة المحفوظة إلى المراجع',
  publish: 'نُشر الإصدار داخليًا دون تغيير العقود السابقة',
  return: 'أُعيدت المسودة إلى الكاتب',
  revise: 'فُتحت مسودة بإصدار جديد',
};
function back() {
  s.go('models', '', state.value === 'draft' && entry.value ? 'queue' : s.studioTab);
}
function copyRecipe() {
  s.newRecipe({ ...clone(r.value), name: ('نسخة · ' + r.value.name).slice(0, 90) });
}
const heads = {
  submit: ['إحالة للمراجعة؟', 'يتوقف تحرير النسخة حتى ينشرها المراجع أو يعيدها مع السبب.'],
  return: ['إعادة للتعديل؟', 'يصل سبب الإعادة إلى كاتب المسودة.'],
  publish: [
    'نشر هذا الإصدار للمكتب؟',
    'يظهر النص لملفات المكتب عند اختياره. لا يغيّر العقود السابقة، ولا يُعدّ صيغة قانونية معتمدة.',
  ],
  revise: ['بدء نسخة جديدة؟', 'يبقى الإصدار المنشور متاحًا. لن يتغير أي عقد أنشئ منه.'],
};
let pending;
async function act(action) {
  if (busy.value || s.busy || behind.value) return;
  const old = entry.value,
    active = work.value,
    scope = s.scope;
  const data = { action, expected: old?.seq || 0, ...(old ? { eventSha: old.eventSha } : {}) };
  if (action === 'save') data.recipe = clone(r.value);
  else {
    if (s.studioDirty || !entry.value) return;
    const answer = await s.ask({
      title: heads[action][0],
      body: old.recipe.name + ' · ' + old.version + ' — ' + heads[action][1],
      ok: actionNames[action],
      reason: action === 'return',
      label: 'سبب الإعادة',
    });
    if (!answer || s.scope !== scope || entry.value !== old) return;
    if (action === 'return') data.reason = answer;
  }
  if (!pending || !equal(pending.data, data)) pending = { data, key: key() };
  trouble.value = '';
  s.commandPending = true;
  s.busy++;
  busy.value = true;
  try {
    const result = await send('studio/items' + (old ? '/' + old.id + '/changes' : ''), data, {
      requestKey: pending.key,
    });
    await s.reload();
    if (s.scope !== scope || s.designer !== active) return;
    const saved = s.studio.items.find((x) => x.id === result.id);
    if (!saved || saved.eventSha !== result.eventSha) {
      stale.value = true;
      trouble.value = 'تم تنفيذ الطلب ثم وصل تغيير آخر. لم نكتب فوق عملك المحلي.';
      return;
    }
    pending = null;
    active.entry = clone(saved);
    active.recipe = clone(saved.recipe);
    s.updateUrl(true);
    if (action === 'revise' || action === 'return') tab.value = 'edit';
    if (action === 'submit' || action === 'publish') {
      tab.value = 'preview';
      scenario.value = decideScenario();
    }
    if (action !== 'save') nextTick(() => window.scrollTo(0, 0));
    s.notify(result.changed ? messages[action] : 'لم يتغيّر النص المحفوظ');
  } catch (e) {
    if (e.status === 401) s.error(e);
    if (e.code === 'STUDIO_STALE') {
      stale.value = true;
      await s.reload().catch(() => {});
    }
    if (e.status && e.status < 500 && e.status !== 401) pending = null;
    trouble.value = e.message || 'تعذّر إتمام الطلب.';
  } finally {
    s.commandPending = false;
    s.busy--;
    busy.value = false;
  }
}
</script>
<template>
  <section class="designer desk-body" v-if="s.designer">
    <div class="design-heading">
      <button class="iconbtn back-studio" title="العودة للاستوديو" @click="back">
        <I name="ArrowRight" />
      </button>
      <div class="design-title fill">
        <div class="flex allow-wrap">
          <small
            >{{ template ? 'قالب بيع' : 'بند مكتبة' }} ·
            {{ r.type === 'all' ? 'كل العقارات' : getTemplate(r.type).label }}</small
          ><bdi class="mini-version">v{{ entry?.version || '1.0.0' }}</bdi
          ><span :class="['mini-state', state]">{{ stateLabels[state] }}</span>
        </div>
        <h1>{{ r.name || 'بلا عنوان' }}</h1>
      </div>
      <div class="actions allow-wrap" v-if="editing">
        <button class="btn design-save" @click="act('save')" :disabled="busy || !s.studioDirty || behind">
          <I :name="busy ? 'LoaderCircle' : 'Save'" :size="17" />{{
            s.studioDirty ? 'حفظ المسودة' : 'محفوظة'
          }}
        </button>
        <button
          class="btn solid design-submit"
          @click="act('submit')"
          :disabled="
            busy ||
            s.studioDirty ||
            issues.length > 0 ||
            !entry ||
            behind ||
            (!!previous && !differences.length)
          "
          :title="s.studioDirty ? 'احفظ المسودة أولًا' : 'إرسال للمراجع المستقل'"
        >
          <I name="Send" :size="17" />إحالة للمراجعة
        </button>
      </div>
      <div class="actions allow-wrap" v-else-if="decision">
        <button class="btn design-return" :disabled="busy || behind" @click="act('return')">
          <I name="Undo2" :size="17" />إعادة للتعديل
        </button>
        <button
          class="btn solid design-publish"
          :disabled="busy || behind || issues.length > 0"
          @click="act('publish')"
        >
          <I name="BadgeCheck" :size="17" />نشر داخلي
        </button>
      </div>
      <div class="actions allow-wrap" v-else-if="s.writer">
        <button v-if="entry?.releaseId && template" class="btn" @click="s.go('intake', '', entry.releaseId)">
          <I name="Plus" :size="17" />استخدام القالب
        </button>
        <button
          v-if="state === 'published' && owner"
          :disabled="busy || behind"
          class="btn solid design-revise"
          @click="act('revise')"
        >
          <I name="Layers3" :size="17" />بدء نسخة جديدة
        </button>
        <button v-else-if="state === 'review' && s.demo" class="btn solid" @click="s.openSwitch">
          <I name="ArrowLeftRight" :size="17" />تجربة دور المراجع
        </button>
        <button v-else class="btn design-duplicate" @click="copyRecipe">
          <I name="CopyPlus" :size="17" />نسخ وتحرير
        </button>
      </div>
    </div>
    <nav class="studio-tabs" aria-label="أدوات القالب">
      <button
        v-for="[k, label, icon] of activeTabs"
        :class="{ on: tab === k }"
        :data-view="k"
        @click="tab = k"
      >
        <I :name="icon" :size="17" />{{ label }}
      </button>
    </nav>
    <div v-if="behind" class="notice warning stale-recipe">
      <I name="TriangleAlert" />
      <div class="fill">
        توفّر تعديل أحدث. احتفظنا بعملك المحلي دون الكتابة فوقه.
        <div class="actions allow-wrap">
          <button v-if="editing" class="textbtn" @click="copyRecipe">نسخ لمسودة مستقلة</button
          ><button class="textbtn" @click="s.go('models', entry?.id, s.studioTab)">قراءة أحدث نسخة</button>
        </div>
      </div>
    </div>
    <div class="notice error" role="alert" v-else-if="trouble"><I name="CircleAlert" />{{ trouble }}</div>
    <div class="notice warning" v-if="entry?.reason">
      <I name="MessageSquareText" /><span><b>سبب الإعادة:</b> {{ entry.reason }}</span>
    </div>
    <div class="notice info" v-if="work.archive">
      <I name="LockKeyhole" /><span
        >نسخة منشورة للقراءة فقط.
        <button v-if="current" class="textbtn" @click="s.go('models', current.id, s.studioTab)">
          فتح النسخة الجارية
        </button></span
      >
    </div>
    <div v-if="issues.length" class="lint-panel" role="status">
      <b><I name="CircleAlert" :size="17" />قبل الإحالة · {{ issues.length }} ملاحظات</b>
      <ul>
        <li v-for="e of issues">{{ e }}</li>
      </ul>
    </div>
    <div v-else-if="editing" class="design-status">
      <span class="good"><I name="CircleCheck" :size="16" />اكتمل فحص البنية</span>
      <span>{{
        s.studioDirty
          ? 'لديك تغييرات غير محفوظة'
          : previous && !differences.length
            ? 'غيّر المحتوى قبل إحالة الإصدار الجديد.'
            : 'حُفظت آخر التغييرات'
      }}</span>
      <span class="push" v-if="entry">الخطوة {{ entry.seq }} · {{ stampTime(entry.at) }}</span>
    </div>
    <div v-show="tab === 'edit'"><RecipeEditor :editable="editing && !behind" /></div>
    <div class="design-preview" v-if="tab === 'preview'">
      <div class="panel pad simulation">
        <h3 class="flex"><I name="FlaskConical" class="good" />تجربة الصياغة</h3>
        <label class="label"
          >حالة الأطراف<select name="scenario" v-model="scenario">
            <option v-for="(title, k) in scenarios" :value="k">{{ title }}</option>
          </select></label
        >
        <template v-if="snapshot">
          <label class="check-inline" v-if="r.fields?.length"
            ><input type="checkbox" v-model="withExtras" />قيم افتراضية للحقول الإضافية</label
          >
          <div class="sim-stats">
            <div>
              <b>{{ snapshot.clauses.length }}</b
              ><small>بنود ظاهرة</small>
            </div>
            <div>
              <b>{{ occurrences }}</b
              ><small>مواضع ربط</small>
            </div>
          </div>
        </template>
        <div class="preview-metadata" v-if="entry">
          <small>إعداد {{ s.person(entry.creator) }}</small
          ><small v-if="state === 'published'">نشر {{ s.person(entry.by) }}</small
          ><small>{{ stampTime(entry.at) }}</small
          ><code :title="entry.sourceSha">SHA-256 · {{ entry.sourceSha.slice(0, 14) }}</code>
        </div>
        <div class="preview-metadata" v-if="template">
          <small>{{ r.plan ? 'مخطط المسح مطلوب' : 'مخطط المسح اختياري' }}</small
          ><small>{{ r.requiredDelivery ? 'موعد التسليم إلزامي' : 'موعد التسليم اختياري' }}</small>
        </div>
        <small v-else>{{ r.category }} · {{ conditions[r.when] }}</small>
        <p class="note">تتغيّر المعاينة فقط، ولا تُحفظ بيانات المثال داخل القالب.</p>
        <button v-if="editing" class="textbtn" @click="tab = 'edit'">
          <I name="PenLine" :size="16" />العودة للتحرير
        </button>
        <button
          v-else-if="s.writer && state === 'published' && !work.archive && owner"
          class="textbtn"
          @click="copyRecipe"
        >
          <I name="CopyPlus" :size="16" />نسخ كمسودة مستقلة
        </button>
      </div>
      <div class="preview-surface">
        <Preview v-if="snapshot" :doc="snapshot" ordinal="تجريبية" /><Empty
          v-else-if="issues.length"
          text="أصلح الملاحظات لعرض المعاينة"
          icon="CircleAlert"
        /><Empty
          v-else
          text="لا يظهر هذا البند في الحالة المختارة"
          :sub="'شرط الإدراج: ' + conditions[r.when]"
          icon="Workflow"
        />
      </div>
    </div>
    <article class="panel pad release-diff" v-if="tab === 'diff' && previous">
      <div class="between allow-wrap">
        <h2>مقارنة مع آخر إصدار منشور</h2>
        <bdi class="version">{{ previous.version }} → {{ entry.version }}</bdi>
      </div>
      <div v-for="c of differences" class="diff-row">
        <h4>{{ c.label }}</h4>
        <div class="two">
          <div>
            <small>المنشور سابقًا</small>
            <p>{{ c.before }}</p>
          </div>
          <div>
            <small>النسخة الحالية</small>
            <p>{{ c.after }}</p>
          </div>
        </div>
      </div>
      <Empty v-if="!differences.length" text="لا فروق عن الإصدار السابق" icon="GitCompare" />
    </article>
    <section v-if="tab === 'history' && entry" class="stack">
      <article class="panel">
        <header class="box-head"><h2>الإصدارات المنشورة</h2></header>
        <button
          v-for="e of matchingReleases"
          class="work-row"
          @click="s.go('models', e.releaseId, s.studioTab)"
        >
          <span class="mini-book"><I name="BookMarked" /></span
          ><span class="fill"
            ><b
              >{{ e.recipe.name }} · <bdi>v{{ e.version }}</bdi></b
            ><small>{{ s.person(e.by) }} · {{ stampTime(e.at) }}</small></span
          ><code>{{ e.sourceSha.slice(0, 14) }}</code
          ><I name="Eye" />
        </button>
        <Empty v-if="!matchingReleases.length" icon="FileClock" text="لم يُنشر هذا المورد بعد" />
      </article>
      <article v-if="!s.reader" class="panel">
        <header class="box-head"><h2>أثر التعديلات والقرارات</h2></header>
        <details v-for="e of trail" :key="e.seq" class="details-event">
          <summary>
            <b>{{ e.seq }} · {{ actionNames[e.action] }}</b> · {{ s.person(e.by) }} · {{ stampTime(e.at) }}
          </summary>
          <p v-if="e.reason">{{ e.reason }}</p>
          <div>
            بصمة المحتوى <code>{{ e.sourceSha }}</code>
          </div>
          <div>
            بصمة العملية <code>{{ e.eventSha }}</code>
          </div>
        </details>
        <p class="power-foot">
          تظهر أحداث المورد من آخر 120 عملية في الاستوديو. يُحتفظ بتسلسل الحفظ والنشر في السجل.
        </p>
      </article>
    </section>
  </section>
</template>
