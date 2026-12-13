<script setup>
import { ref, computed } from 'vue';
import {
  s,
  modal,
  inbox,
  waiting,
  missing,
  gaps,
  folderOf,
  go,
  showFolder,
  addDialog,
  output,
} from './state.mjs';
import {
  prettyState,
  pageLabel,
  documents,
  byteLabel,
  slotName,
  short,
  compactTime,
  officeName,
  languages,
} from './labels.mjs';
import { fold } from '../core/search.mjs';
const channels = {
  cheque: 'صك معلّق',
  registration: 'التسجيل',
  chahr: 'الشهر العقاري',
  nrg: 'النشرة الرسمية',
  press: 'الجريدة',
  fiscal: 'ورقة العمل',
  drift: 'تغيّر أساس المتابعة',
};
const tasks = computed(() => [
  ['mine', 'بانتظاري', 'tasks', inbox.value],
  ['queue', 'طلبات القراءة', 'scan', waiting.value],
  ['review', 'أُحيلت للمراجع', 'clock', s.cards.filter((c) => prettyState(c) === 'review')],
  ['alerts', 'نواقص الإيداع', 'bell', missing.value],
  ['gaps', 'بلا وثائق أرشيف', 'folder', gaps.value],
  ...(!s.device ? [['due', 'تنبيهات المكتب', 'clock', s.reminders]] : []),
  ['closed', 'للمتابعة', 'flag', s.cards.filter((c) => c.stale || ['held', 'failed'].includes(c.state))],
]);
const selected = computed(() => tasks.value.find((t) => t[0] === s.task) || tasks.value[0]);
const count = (f) => s.cards.filter((c) => c.folder === f.id).length;
const group = computed(() => {
  const q = fold(s.folderQuery);
  return s.folders.filter(
    (f) =>
      (!s.incomplete || (!f.archived && f.missing.length)) && (!q || fold(f.ref + ' ' + f.address).includes(q)),
  );
});
const pageCount = computed(() => s.cards.reduce((n, c) => n + c.count, 0));
const bytes = computed(() => s.cards.reduce((n, c) => n + c.bytes, 0));
const vaultRows = computed(() => s.cards.filter((c) => c.state === 'approved' && !c.stale).length);
const vaultCmd = {
  protect: 'python3 tools/lab.py protect --vault /private/office.axpdb',
  recover: 'python3 tools/lab.py recover --vault /private/office.axpdb',
  reindex: 'python3 tools/lab.py reindex',
};
</script>
<template>
  <div v-if="s.point === 'folders'" class="panel area groups">
    <div class="section-line">
      <label class="find"
        ><I n="search" /><input
          data-id="folder-search"
          v-model="s.folderQuery"
          placeholder="بحث بالمرجع أو وصف العقار…"
          aria-label="بحث الملفات"
          maxlength="100" /><button
          v-if="s.folderQuery"
          class="ico tiny"
          @click.prevent="s.folderQuery = ''"
          aria-label="مسح"
        >
          <I n="x" :z="16" /></button
      ></label>
      <button
        class="scope"
        data-id="only-missing"
        :aria-pressed="s.incomplete"
        :class="{ on: s.incomplete }"
        @click="s.incomplete = !s.incomplete"
      >
        <I n="checkList" :z="17" />نواقص الإيداع <b>{{ missing.length }}</b>
      </button>
      <span class="push muted">{{ group.length }} / {{ s.folders.length }}</span>
      <button class="link" v-if="missing.length" data-id="missing-csv" @click="output('missing')">
        <I n="download" :z="16" />تقرير النواقص
      </button>
    </div>
    <div class="group-head">
      <span>مرجع الملف</span><span>وصف العقار</span><span>قائمة الإيداع</span><span>وثائق الأرشيف</span
      ><span></span>
    </div>
    <button
      v-for="f of group"
      :key="f.id"
      class="group-row"
      :data-ref="f.ref.slice(-4)"
      @click="showFolder(f.id)"
    >
      <span class="dossier-link"
        ><I n="folder" :z="19" /><bdi>{{ f.ref }}</bdi></span
      ><b dir="auto">{{ f.address }}</b> <span v-if="f.origin === 'local'" class="muted">مرجع مستقل</span
      ><span v-else-if="f.archived" class="muted">ملف مؤرشف</span
      ><span v-else-if="f.missing.length" class="lacks"
        ><I n="alertIcon" :z="16" />ينقص {{ f.missing.length }} من {{ f.required.length }}</span
      ><span v-else class="good"><I n="circle" :z="16" /> مكتملة</span>
      <span class="num-docs"
        ><I n="doc" :z="15" v-if="count(f)" />{{ count(f) ? documents(count(f)) : '—' }}</span
      ><I n="left" :z="17" />
    </button>
    <div v-if="!group.length" class="empty mini"><I n="folder" :z="27" />لا ملف يطابق البحث.</div>
  </div>
  <div v-else-if="s.point === 'tasks'" class="task-layout area">
    <section class="panel task-filters">
      <h2>قوائم العمل</h2>
      <button
        v-for="[k, name, ic, list] of tasks"
        :key="k"
        :data-task="k"
        :aria-pressed="s.task === k"
        :class="{ on: k === s.task }"
        @click="s.task = k"
      >
        <I :n="ic" :z="19" />{{ name }}<b>{{ list.length }}</b>
      </button>
      <p>تُحسب التنبيهات من حالة النص وقائمة الوثائق في الملفات المكلّف بها. لا تُرسل أي رسالة للخارج.</p>
    </section>
    <div class="panel task-list">
      <div class="section-line">
        <h2>{{ selected[1] }}</h2>
        <span class="chip">{{ selected[3].length }}</span
        ><button v-if="s.task === 'alerts' && missing.length" class="link push" @click="output('missing')">
          <I n="download" :z="15" />تقرير النواقص
        </button>
      </div>
      <template v-if="s.task === 'due'">
        <p class="micro-note">
          <I n="bell" />تظهر المهام المتأخّرة أو المستحقّة خلال سبعة أيام للدور الحالي، وتغيّر أساس المتابعة
          للمراجع، وأول عشرة صكوك معلّقة في النطاق. المواعيد للتدريب وليست آجالًا قانونية.
        </p>
        <button
          v-for="(r, i) of selected[3]"
          class="todo"
          :key="i"
          :data-due="r.kind"
          @click="go('office', r.folder, r.kind === 'cheque' ? 'cheque' : 'flow')"
        >
          <span class="symbol"><I :n="r.kind === 'drift' ? 'alert' : 'clock'" :z="23" /></span
          ><span class="grow"
            ><b>{{ channels[r.kind] }}</b
            ><small
              ><bdi>{{ folderOf(r.folder).ref }}</bdi> · {{ folderOf(r.folder).address }}</small
            ></span
          ><bdi :class="r.late ? 'lacks' : 'good'">{{ r.due || 'للمراجعة' }}</bdi
          ><I n="arrow" />
        </button>
      </template>
      <template v-else-if="['alerts', 'gaps'].includes(s.task)">
        <button v-for="f of selected[3]" class="todo" :key="f.id" @click="showFolder(f.id)">
          <span class="symbol"><I n="folder" :z="23" /></span
          ><span class="grow"
            ><b>{{ f.address }}</b
            ><small
              ><bdi>{{ f.ref }}</bdi> ·
              {{
                s.task === 'alerts' ? f.missing.map(slotName).join('، ') : 'لا توجد وثيقة نشطة في الأرشيف'
              }}</small
            ></span
          ><I n="left" />
        </button>
      </template>
      <template v-else
        ><button
          v-for="z of selected[3]"
          class="todo"
          :key="z.id"
          :data-open="z.source.key"
          @click="go('documents', z.id)"
        >
          <span class="symbol"><I n="doc" :z="22" /></span
          ><span class="grow"
            ><b>{{ z.title }}</b
            ><small
              ><bdi>{{ z.ref }}</bdi> · {{ compactTime(z.at) }}</small
            ></span
          ><Badge :state="prettyState(z)" /><I n="left" /></button
      ></template>
      <div v-if="!selected[3].length" class="empty">
        <span class="round-illus"><I n="checkList" :z="30" /></span>
        <h2>لا عناصر هنا حاليًا</h2>
        <button class="link" @click="go('documents')">العودة للوثائق</button>
      </div>
    </div>
  </div>
  <section v-else class="area custody">
    <div class="panel totals">
      <div
        v-for="[ic, title, n] of [
          ['archive', 'أصول محفوظة', s.cards.length],
          ['files', 'صفحات حالية', pageCount],
          ['seal', 'نصوص معتمدة', vaultRows],
          ['device', 'حجم الأصول', byteLabel(bytes)],
        ]"
        :key="ic"
      >
        <div class="symbol"><I :n="ic" :z="23" /></div>
        <div>
          <small>{{ title }}</small
          ><b>{{ n }}</b>
        </div>
      </div>
    </div>
    <div class="vault-layout">
      <article class="panel section-pad protect">
        <div class="vault-title">
          <span class="round-illus"><I n="data" :z="26" /></span>
          <div>
            <h2>{{ s.device ? 'نسخة محلية مشفّرة' : 'نسخ خادم المكتب' }}</h2>
            <p>
              {{
                s.device
                  ? 'تخص ' + officeName(s.actor.office) + ' على الجهاز الحالي'
                  : 'إجراء محلي لمسؤول المختبر بعد إيقاف الخدمات'
              }}
            </p>
          </div>
        </div>
        <template v-if="s.device">
          <p>
            تحفظ نسخة <bdi>.axr</bdi> بايتات الأصول والمعاينات والقراءات والتصحيحات والقيود لكل وثائق هذا
            المكتب. يُعاد بناء فهرس البحث عند الفتح. لا تُحفظ عبارة المرور.
          </p>
          <div v-if="s.stats" class="box-detail">
            <div class="line-between">
              <b>بصمة سجلّ المكتب</b><small>{{ s.stats.events }} قيدًا</small>
            </div>
            <code>{{ s.stats.root }}</code>
          </div>
          <div class="note" v-if="!s.crypt || !s.persist">
            <I n="info" /><span>{{
              !s.crypt
                ? 'التشفير غير مدعوم في هذه الصفحة. افتح الملف على جهازك بمتصفح حديث.'
                : 'هذه الجلسة مؤقتة. افتح الملف في متصفح على جهازك للتنزيل والحفظ.'
            }}</span>
          </div>
          <div class="note" v-if="waiting.length"><I n="clock" />أكمل مهام القراءة قبل الحفظ أو الاسترجاع.</div>
          <div class="row wrap">
            <button
              class="btn primary"
              data-id="protect"
              :disabled="!s.crypt || waiting.length > 0 || s.saving"
              @click="modal('protect')"
            >
              <I n="lock" :z="17" />حفظ نسخة مشفّرة</button
            ><button
              class="btn"
              data-id="recover"
              :disabled="!s.crypt || waiting.length > 0 || s.saving"
              @click="modal('recover')"
            >
              <I n="upload" :z="17" />فحص واسترجاع
            </button>
          </div>
          <p class="muted">
            يحظر الاسترجاع استبدال قيود مختلفة أو الرجوع إلى سجلّ أقدم. استخدم نسخة صُنعت بواسطتك فقط. التخزين
            في المتصفح ليس مشفّرًا بهذا المفتاح.
          </p>
        </template>
        <template v-else>
          <p>
            لا يُنزّل المتصفح قاعدة المكتب. من مجلد <bdi>office/</bdi> في التثبيت المحلي، اختر مسارًا خاصًا
            موجودًا واسمًا جديدًا. لا تكتب العبارة في سطر الأوامر.
          </p>
          <div
            class="codes"
            v-for="[title, k] of [
              ['حفظ القاعدة دون الجلسات', 'protect'],
              ['استرجاع في تثبيت فارغ فقط', 'recover'],
              ['إعادة بناء فهرس النصوص', 'reindex'],
            ]"
          >
            <b>{{ title }}</b
            ><code dir="ltr">{{ vaultCmd[k] }}</code>
          </div>
          <p class="note">
            <I n="lock" />تضم النسخة المكتبيّة مكتبَي التدريب معًا. لا تُفتح هنا ولا في الأداة المحلية. استعمل
            نسختك الموثوقة فقط.
          </p>
        </template>
      </article>
      <article class="panel section-pad">
        <h2>تصدير الفهارس</h2>
        <p>سجلات غير مشفّرة لمكتبك الحالي. لا تحتوي على صور المسح أو النصوص الكاملة.</p>
        <button
          data-id="register-csv"
          class="option"
          @click="output('register')"
          :disabled="!s.cards.length || s.saving"
        >
          <I n="register" /><span
            ><b>فهرس الوثائق · CSV</b><small>المراجع والعناوين والحالات والبصمات</small></span
          ><I n="download" />
        </button>
        <button class="option" @click="output('missing')" :disabled="!missing.length || s.saving">
          <I n="checkList" /><span
            ><b>نواقص الإيداع · CSV</b><small>{{ missing.length }} من الملفات النشطة</small></span
          ><I n="download" />
        </button>
        <button class="option" data-id="pair" @click="modal('pair')" :disabled="s.saving">
          <I n="hash" /><span><b>مطابقة سجل بأصله</b><small>فحص ملفين على جهازك دون رفع أو استيراد</small></span
          ><I n="left" />
        </button>
        <hr />
        <h3>التحقق من أصل منفرد</h3>
        <p>افتح الوثيقة ثم اضغط رمز البصمة. اختر الملف المراد مقارنته. لا يخرج الملف من المتصفح لهذا الفحص.</p>
        <button class="link" @click="go('documents')">اذهب إلى الوثائق <I n="left" :z="16" /></button>
      </article>
    </div>
  </section>
</template>
