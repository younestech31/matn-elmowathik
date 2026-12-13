<script setup>
import { ref, computed } from 'vue';
import { useDesk } from '../store';
import { role, routes, typeIcon, ar } from '../common';
import { formAgents } from '../../domain/mandates.mjs';
import Timeline from './Timeline.vue';
const s = useDesk(),
  q = ref(''),
  party = ref(''),
  limit = ref(16);
const people = computed(() =>
  s.active
    .flatMap((f) => [
      ...f.form.sellers.map((p, i) => ({ ...p, idx: i + 1, title: 'بائع', f })),
      { ...f.form.buyer, title: 'مشتري', f },
      ...formAgents(f.form).map(({ p }) => ({
        kind: 'person',
        name: p.agent?.name,
        title: p.kind === 'organization' ? 'ممثّل' : 'وكيل',
        principal: p.name,
        f,
      })),
    ])
    .filter(
      (p) =>
        p.name &&
        (!party.value || party.value === p.title) &&
        ar(p.name + ' ' + (p.principal || '') + ' ' + p.f.ref).includes(ar(q.value)),
    ),
);
const desc = {
  models: 'نماذج بيع عقاري عربية للتدريب، وليست صيغًا معتمدة مهنيًا.',
  parties: 'أطراف ملفاتك النشطة حسب الصفة والملف. لا ندمج الأشخاص بسبب تطابق الأسماء.',
  team: 'أدوار العمل في ' + s.user.officeLabel + '، مع ضبط الوصول إلى كل ملف على حدة.',
  activity: 'آخر 160 عملية متاحة لحسابك. افتح العملية لعرض بصمتها.',
  help: 'اختبر دورة البيع من استقبال الملف إلى تنزيل مسودة Word.',
};
const permissions = {
  writer: [
    'إدخال الملف والأطراف والعقار، وإرفاق العينات.',
    'تعديل المسودة، وإدارة الإصدارات، وإرسال العقد للمراجعة.',
    'يعدّ قوالب المكتب وبنوده ويحيلها إلى المراجع.',
    'لا يملك قبول عمله أو تعديل عقد قيد المراجعة.',
  ],
  reviewer: [
    'إضافة الملاحظات ومقارنة الإصدارات.',
    'الاعتماد الداخلي أو الإعادة للتعديل مع السبب.',
    'فحص سندات التمثيل ونشر القوالب والبنود داخليًا أو إعادتها.',
    'تعديل تكليف الكاتب الثاني والقارئ من بيانات الملف.',
  ],
  reader: [
    'قراءة الملفات المكلّف بها فقط.',
    'استعراض المراجعات وتنزيل المخرجات المتاحة.',
    'لا يمكنه تعديل ملف أو إصدار قرار.',
  ],
};
const guide = [
  [
    'PencilRuler',
    'صمّم قالبًا للمكتب',
    'من «النماذج والبنود»، عدّل نسخة من قالب أو افتح «شقة مع محضر تسليم». أضف الحقول وأدرجها في بند دائم. اختبر المعاينة مع أكثر من حالة حضور. احفظ ثم أحِل المسودة.',
  ],
  [
    'Layers3',
    'انشر إصدارًا داخليًا',
    'انتقل إلى المراجع من «تبديل الحساب». قارن بالنص السابق وانشر أو أعِد مع السبب. لا تتبدل النصوص القديمة عند اختيار «بدء نسخة جديدة». النشر ليس اعتمادًا قانونيًا.',
  ],
  [
    'BookOpen',
    'اختر بندًا ملائمًا',
    'المكتبة تقترح بنودًا بحسب العقار والحضور وعدد البائعين. من شريط مَتْن اختر «مكتبة البنود»، ثم عاين القيم وحدّد موقع الإدراج. لا يُضاف شيء تلقائيًا.',
  ],
  [
    'NotebookPen',
    'حوّل بندًا إلى مسودة للمكتب',
    'حدّد بندًا مفتوحًا في مَتْن واختر «اقتراح بند للمكتبة» من قائمة خيارات البند. تحقّق من خلوّ العنوان والنص الحرّ من بيانات الملف. افتح المسودة في الاستوديو، راجع شرط الإدراج، ثم احفظها وأحِلها إلى المراجع.',
  ],
  [
    'ShieldCheck',
    'افحص التمثيل',
    'حدّد التمثيل في خطوة الأطراف. أكمل الحقول وأرفق الشواهد. قبل الإحالة افتح «بيانات الملف» بصفتك مراجعًا وسجّل نتيجة فحص كل سند. يتجدد الفحص عند تغيير الإصدار أو الوثائق.',
  ],
  [
    'FolderPlus',
    'افتح ملفًا',
    'من الرئيسية، اختر «فتح ملف جديد». يمكنك تعبئة مثال أو إدخال بيانات مصطنعة. يحفظ الانتقال بيانات الخطوة ويمنح الملف رقمًا.',
  ],
  [
    'UsersRound',
    'حدّد الأطراف والعقار',
    'يمكن إضافة خمسة بائعين كحد أقصى. يجب أن تساوي حصصهم واحدًا عند بيع العقار كله. لا ندمج شخصين يحملان الاسم نفسه.',
  ],
  [
    'Paperclip',
    'استكمل الوثائق',
    'اختر عينة لكل إثبات مطلوب من بيانات الملف. نقص الإثبات لا يمنع كتابة المسودة، لكنه يمنع إرسالها للمراجعة.',
  ],
  [
    'PenTool',
    'حرّر في مَتْن',
    'انقر أي قيمة ملوّنة لتحريرها في جميع مواضعها. استخدم «إدراج حقل» لإضافة موضع جديد. عند تعبئة المواضع دفعةً، اختر صراحةً عند وجود تعارض. تُحفظ الكتابة بعد التوقف قليلًا، أو استخدم Ctrl + S.',
  ],
  [
    'GitCompare',
    'قارن نسخة قديمة',
    'افتح الملف في نافذتين وعدّل الحقل في الأولى. عند حفظ النافذة الثانية، اختر القيمة التي تريد الاحتفاظ بها. استعادة إصدار سابق تسجّل إصدارًا جديدًا.',
  ],
  [
    'ClipboardCheck',
    'سلّم للمراجعة',
    'أرسل العقد، ثم اختر «تبديل الحساب» واختر المراجع في المكتب نفسه. سجّل ملاحظة، وأعِد للمراجعة أو اعتمد داخليًا. إعادة الفتح تستوجب سببًا.',
  ],
  [
    'FileDown',
    'نزّل نسخة محددة',
    'اختر «مسودة Word» أو إصدارًا أقدم من السجل. لا يتحوّل الملف إلى وثيقة رسمية بعد الاعتماد. راجع رقم الإصدار في رأس المسودة.',
  ],
];
</script>
<template>
  <section class="desk-body">
    <div class="page-title">
      <div>
        <h1>{{ routes[s.page] }}</h1>
        <p>{{ desc[s.page] }}</p>
      </div>
      <button v-if="s.page === 'team' && s.demo" class="btn solid" @click="s.openSwitch">
        <I name="ArrowLeftRight" />تبديل الحساب
      </button>
    </div>
    <Timeline v-if="s.page === 'activity'" />
    <template v-if="s.page === 'parties'"
      ><div class="panel">
        <div class="filters">
          <label class="text-search"
            ><I name="Search" /><input
              v-model="q"
              type="search"
              placeholder="ابحث باسم الطرف أو رقم الملف..."
          /></label>
          <div class="segmented allow-wrap">
            <button
              v-for="(v, k) of {
                '': 'الكل',
                بائع: 'البائعون',
                مشتري: 'المشترون',
                وكيل: 'الوكلاء',
                ممثّل: 'الممثّلون',
              }"
              :class="{ on: party === k }"
              @click="party = k"
            >
              {{ v }}
            </button>
          </div>
        </div>
        <button v-for="p of people.slice(0, limit)" class="personline" @click="s.open(p.f, 'info')">
          <Avatar :person="p.name" :tone="p.idx ? '' : 'lavender'" /><span class="fill"
            ><b>{{ p.name }}</b
            ><small
              >{{ p.principal ? 'عن ' + p.principal : p.kind === 'person' ? 'شخص طبيعي' : 'شخص معنوي'
              }}{{ p.agent ? ' · بالتمثيل' : '' }}</small
            ></span
          ><span>{{ p.title }} {{ p.idx && p.f.form.sellers.length > 1 ? p.idx : '' }}</span
          ><bdi>{{ p.share || '—' }}</bdi
          ><bdi class="ref-code">{{ p.f.ref }}</bdi
          ><I name="ChevronLeft" :size="17" />
        </button>
        <div class="pad" v-if="people.length > limit">
          <button class="textbtn" @click="limit += 16">عرض المزيد</button>
        </div>
        <Empty v-if="!people.length" /></div
    ></template>
    <div v-if="s.page === 'team'" class="team-grid">
      <article class="panel pad" v-for="p of s.team">
        <div class="flex">
          <Avatar :person="p.name" :tone="p.duty" /><span
            ><h3>{{ p.name }} <small v-if="p.id === s.user.id" class="tiny-tag">حسابك</small></h3>
            <small>{{ role[p.duty] }}</small></span
          >
        </div>
        <ul>
          <li v-for="t of permissions[p.duty]">{{ t }}</li>
        </ul>
      </article>
    </div>
    <div v-if="s.page === 'help'" class="guide">
      <div class="panel pad">
        <div class="step-help" v-for="([icon, title, text], i) in guide">
          <span class="svbox"><I :name="icon" /></span>
          <div>
            <h3>{{ i + 1 }}. {{ title }}</h3>
            <p>{{ text }}</p>
          </div>
        </div>
      </div>
      <div class="stack">
        <div class="panel pad">
          <h3>اختصارات لوحة المفاتيح</h3>
          <div
            class="shortcut"
            v-for="[key, t] in [
              ['Ctrl + K', 'البحث السريع'],
              ['Ctrl + S', 'حفظ التعديلات'],
              ['Ctrl + B', 'تغليظ النص'],
              ['Ctrl + Z', 'تراجع في المحرّر'],
              ['Ctrl + Y', 'إعادة'],
              ['Esc', 'إغلاق نافذة'],
            ]"
          >
            {{ t }}<kbd dir="ltr">{{ key }}</kbd>
          </div>
        </div>
        <div class="notice warning">
          <I name="FlaskConical" /><span
            ><b>للتجربة فقط</b><br />كل البيانات مشتركة بين مستعملي بيئة العرض. لا تستخدم بيانات أو وثائق
            حقيقية. هذه التجربة لا تشمل التوقيع أو الأموال أو الإيداع الرسمي.</span
          >
        </div>
      </div>
    </div>
  </section>
</template>
