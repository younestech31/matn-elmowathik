<script setup>
import { ref, computed } from 'vue';
import { useDesk } from '../store';
import { role, routes, typeIcon, ar } from '../common';
import { catalog } from '../../domain/document.mjs';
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
    ])
    .filter(
      (p) =>
        p.name &&
        (!party.value || party.value === p.title) &&
        ar(p.name + ' ' + p.f.ref).includes(ar(q.value)),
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
    'لا يملك قبول عمله أو تعديل عقد قيد المراجعة.',
  ],
  reviewer: [
    'إضافة الملاحظات ومقارنة الإصدارات.',
    'الاعتماد الداخلي أو الإعادة للتعديل مع السبب.',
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
          <div class="segmented">
            <button
              v-for="(v, k) of { '': 'الكل', بائع: 'البائعون', مشتري: 'المشترون' }"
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
            ><small>{{ p.kind === 'person' ? 'شخص طبيعي' : 'شخص معنوي' }}</small></span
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
    <div v-if="s.page === 'models'" class="models">
      <article class="panel" v-for="t in catalog">
        <div class="model-ill" :class="t.id">
          <span><I :name="typeIcon[t.id]" :size="49" :stroke="1.25" /></span>
        </div>
        <div class="pad">
          <div class="flex">
            <h2>{{ t.title }}</h2>
            <bdi class="version">v{{ t.version }}</bdi>
          </div>
          <p>{{ t.intro }}</p>
          <div class="model-tags">
            <span>6 بنود</span><span>عربي</span><span>{{ t.category }}</span>
          </div>
          <div class="actions">
            <button class="btn solid" v-if="s.writer" @click="s.go('intake', '', t.id)">
              <I name="Plus" />استخدام</button
            ><button class="btn" @click="s.previewTemplate(t)"><I name="Eye" />معاينة</button>
          </div>
        </div>
      </article>
    </div>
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
