<script setup>
import { computed, ref, watch } from 'vue';
import { useDesk } from '../store';
import { matches, ar, people, fmtDay } from '../common';
import { adjust } from '../../domain/flow.mjs';
import { stageTitles, asset, canAct, priority, todo, alerts, timeTo } from './model';
import Postmark from './Postmark.vue';
const p = defineProps({ board: Object }),
  s = useDesk(),
  q = ref(''),
  filter = ref('active'),
  stage = ref(''),
  page = ref(1),
  perPage = 7;
const files = computed(() => new Map(s.files.map((f) => [f.id, f])));
const rows = computed(() =>
  p.board.items
    .map((card) => {
      const file = files.value.get(card.source.caseId);
      return {
        card,
        file: file?.act === card.source.act ? file : null,
        key: priority(card, s.user.duty),
        task: todo(card, s.user.duty),
        mine: canAct(card, s.user.duty),
      };
    })
    .filter((x) => x.file)
    .sort((a, b) => a.key.localeCompare(b.key)),
);
const active = computed(() => rows.value.filter((x) => !x.card.archived));
const upcoming = computed(() =>
  alerts(
    rows.value.map((x) => x.card),
    s.user,
  ),
);
const ongoing = (x) => ['registration', 'publication', 'worksheet'].includes(x.card.stage);
const best = computed(
  () =>
    active.value.find((x) => x.mine && x.file) ||
    active.value.find((x) => x.file && (ongoing(x) || x.card.stage === 'ready' || x.card.stage === 'done')),
);
const labels = computed(() => [
  ['active', 'النشطة', active.value],
  ['mine', 'دوري', active.value.filter((x) => x.mine)],
  [
    'due',
    'خلال أسبوع',
    active.value.filter(({ card }) => card.jobInfo.some((t) => t.due <= adjust(card.today, 7))),
  ],
  ['archived', 'المؤرشفة', rows.value.filter((x) => x.card.archived)],
]);
const groups = computed(() =>
  [
    ['ready', 'جاهز للبدء', '#088676'],
    ['ongoing', 'قيد المتابعة', '#518ac3'],
    ['done', 'مكتمل', '#c28b35'],
    ['blocked', 'غير جاهز', '#adbfc7'],
    ['stale', 'تغيّر الأساس', '#bd505c'],
  ]
    .map(([k, text, color]) => ({ k, text, color, count: active.value.filter((x) => inStage(x, k)).length }))
    .filter((x) => x.k !== 'stale' || x.count),
);
function inStage(x, k) {
  return !k || (k === 'ongoing' ? ongoing(x) : k === x.card.stage);
}
const filtered = computed(() =>
  labels.value
    .find((x) => x[0] === filter.value)[2]
    .filter(
      (x) =>
        inStage(x, stage.value) &&
        (!q.value ||
          (x.file && matches(x.file, q.value)) ||
          ar(
            [
              x.card.source.ref,
              x.task.text,
              x.task.by,
              asset[x.card.source.asset],
              stageTitles[x.card.stage],
            ].join(' '),
          ).includes(ar(q.value))),
    ),
);
const shown = computed(() => filtered.value.slice((page.value - 1) * perPage, page.value * perPage));
const total = computed(() => Math.ceil(filtered.value.length / perPage));
watch([q, stage, filter], () => (page.value = 1));
function pick(k) {
  stage.value = filter.value === 'active' && stage.value === k ? '' : k;
  filter.value = 'active';
  q.value = '';
  page.value = 1;
}
function reset() {
  q.value = '';
  stage.value = '';
  filter.value = 'active';
  page.value = 1;
}
function open(row) {
  return s.go('flow', row.card.source.caseId);
}
function turn(x) {
  if (x.mine)
    return x.card.stage === 'ready'
      ? 'بدء المتابعة'
      : x.card.stage === 'stale'
        ? 'فحص التغيّر'
        : s.reviewer
          ? 'مراجعة القيد'
          : 'إكمال الإجراء';
  return 'عرض المتابعة';
}
</script>
<template>
  <section class="fl-board">
    <div class="fl-lead">
      <Postmark />
      <div class="fl-focus" v-if="best">
        <div class="fl-kicker">
          <span class="fl-dot"></span>{{ best.mine ? 'الخطوة التالية لك' : 'من ملفات المكتب' }}<i></i
          ><b>{{ stageTitles[best.card.stage] }}</b>
        </div>
        <h2>
          {{ asset[best.card.source.asset] }}<bdi dir="ltr">{{ best.card.source.ref }}</bdi>
        </h2>
        <p>
          {{
            best.card.stage === 'ready'
              ? 'اعتماد داخلي ووثائق مكتملة وسداد تام.'
              : best.task.text + (best.task.by ? ' · ' + best.task.by : '')
          }}
        </p>
        <button class="btn fl-open-best" @click="open(best)">
          {{ turn(best) }}<I name="ArrowLeft" :size="17" />
        </button>
      </div>
      <div class="fl-focus" v-else>
        <div class="fl-kicker"><span class="fl-dot"></span>حالة المكتب</div>
        <h2>لا ملف جاهز حاليًا</h2>
        <p>راجع الوثائق والاعتماد والسداد في قائمة الملفات.</p>
        <button class="btn" @click="s.go('files')">عرض الملفات<I name="ArrowLeft" :size="16" /></button>
      </div>
    </div>
    <section class="panel fl-stats">
      <div class="fl-title">
        <h2>حالة العقود</h2>
        <b class="fl-qty">{{ active.length }} نشط</b>
      </div>
      <div class="fl-bartrack" aria-hidden="true">
        <i
          v-for="g of groups.filter((x) => x.count)"
          :style="{ flex: g.count, backgroundColor: g.color }"
        ></i>
      </div>
      <div class="fl-breakdown">
        <button
          v-for="g in groups"
          :key="g.k"
          :class="{ chosen: stage === g.k && filter === 'active' }"
          :aria-pressed="stage === g.k && filter === 'active'"
          :data-phase="g.k"
          @click="pick(g.k)"
        >
          <span :style="{ backgroundColor: g.color }"></span>{{ g.text }}<b>{{ g.count }}</b>
        </button>
      </div>
    </section>
    <section class="panel fl-records">
      <div class="fl-title">
        <h2>
          قائمة المتابعة <span class="num">{{ filtered.length }}</span>
        </h2>
        <label class="text-search fl-search"
          ><I name="Search" :size="17" /><input
            v-model="q"
            type="search"
            aria-label="بحث في المتابعة"
            placeholder="رقم العقد أو اسم الطرف"
        /></label>
      </div>
      <div class="fl-filters">
        <div class="fl-tabs">
          <button
            v-for="[k, t, set] of labels"
            :aria-pressed="filter === k"
            :data-filter="k"
            @click="
              filter = k;
              stage = '';
            "
          >
            {{ t }}<b v-if="k === 'mine' && set.length">{{ set.length }}</b>
          </button>
        </div>
        <label class="fl-select"
          ><I name="ListFilter" :size="16" /><select v-model="stage" aria-label="مرحلة المتابعة">
            <option value="">كل المراحل</option>
            <option v-for="[k, t] of Object.entries(stageTitles)" :value="k">{{ t }}</option>
            <option value="ongoing">قيد المتابعة</option>
          </select></label
        >
      </div>
      <div class="fl-line fl-labels">
        <span>العقد والطرفان</span><span>المرحلة</span><span>الإجراء التالي</span><span>الموعد</span
        ><span></span>
      </div>
      <button
        class="fl-line fl-row"
        v-for="x in shown"
        :key="x.card.source.act"
        :data-case="x.card.source.ref"
        :data-state="x.card.stage"
        @click="open(x)"
      >
        <span class="fl-who"
          ><FileMark :type="x.card.source.asset" /><span
            ><bdi dir="ltr">{{ x.card.source.ref }}</bdi
            ><small :title="x.file ? people(x.file) : ''">{{
              x.file ? people(x.file) : asset[x.card.source.asset]
            }}</small></span
          ></span
        >
        <span
          ><span :class="'fl-tag fl-' + x.card.stage"><i></i>{{ stageTitles[x.card.stage] }}</span></span
        >
        <span class="fl-job"
          ><span>{{ x.task.text }}</span
          ><small v-if="x.task.by" :class="{ 'fl-mine': x.mine }"
            >{{ x.mine ? 'دورك' : x.task.by
            }}<template v-if="x.card.trackCount">
              · {{ x.card.verified }} من {{ x.card.trackCount }}</template
            ></small
          ></span
        >
        <span class="fl-date" :class="{ soon: x.task.due && x.task.due <= x.card.today }"
          ><bdi v-if="x.task.due" :title="x.task.due">{{ timeTo(x.task.due, x.card.today) }}</bdi
          ><template v-else>—</template></span
        ><I name="ChevronLeft" :size="16" />
      </button>
      <Empty v-if="!shown.length" text="لا عقود بهذا الاختيار" sub="جرّب اسمًا أقصر أو غيّر نطاق المتابعة."
        ><button class="textbtn" @click="reset">إزالة التصفية</button></Empty
      >
      <div class="fl-pager" v-if="total > 1">
        <button class="btn" :disabled="page === 1" @click="page--">
          <I name="ChevronRight" :size="16" />السابق</button
        ><span>{{ page }} من {{ total }}</span
        ><button class="btn fl-next" :disabled="page >= total" @click="page++">
          التالي<I name="ChevronLeft" :size="16" />
        </button>
      </div>
    </section>
    <aside class="fl-stack fl-aside">
      <section class="panel fl-agenda">
        <div class="fl-title">
          <h2><I name="CalendarClock" :size="19" />مواعيدي</h2>
          <span class="fl-qty">{{ upcoming.length }}</span>
        </div>
        <p>{{ fmtDay(board.asOf) }}</p>
        <button
          v-for="item in upcoming.slice(0, 6)"
          :key="item.id + item.desc"
          class="fl-agenda-item"
          @click="s.go('flow', item.id)"
        >
          <span
            ><bdi dir="ltr">{{ item.ref }}</bdi
            ><small>{{ item.desc }}</small></span
          ><b :class="item.late ? 'bad' : 'good'">{{ item.when }}</b
          ><I name="ChevronLeft" :size="14" />
        </button>
        <div v-if="!upcoming.length" class="fl-free">
          <I name="CircleCheck" :size="21" /><span
            >لا مهام مستحقّة لدورك حتى نهاية الأيام السبعة القادمة.</span
          >
        </div>
        <small>مواعيد داخلية يحدّدها الفريق، وليست آجالًا قانونية.</small>
      </section>
      <section class="panel fl-route">
        <div class="fl-title">
          <h2>مراحل المتابعة</h2>
          <I name="ListChecks" :size="19" />
        </div>
        <div
          v-for="[i, a, b] in [
            ['١', 'التسجيل', 'إيداع، ردّ ثم مراجعة.'],
            ['٢', 'الشهر والنشر', 'تأكيد كل قناة مختارة.'],
            ['٣', 'ورقة العمل الجبائية', 'مراجعة البيانات قبل التصدير.'],
          ]"
          class="fl-step"
        >
          <b>{{ i }}</b
          ><span
            >{{ a }}<small>{{ b }}</small></span
          >
        </div>
        <button class="textbtn" @click="s.go('finance')">
          المصاريف والتحصيل<I name="ArrowLeft" :size="15" />
        </button>
      </section>
    </aside>
  </section>
</template>
