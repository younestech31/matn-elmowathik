<script setup>
import { computed, watch, ref, nextTick } from 'vue';
import { useDesk } from '../store';
import { blankForm, C, catalog, shareError, getTemplate } from '../../domain/document.mjs';
import { typeIcon, money, clone, key, equal, ar } from '../common';
import { get, send } from '../api';
import AgentForm from './AgentForm.vue';
import { latestReleases, releaseById, materialize, exampleForm } from '../../domain/studio.mjs';
import { formAgents } from '../../domain/mandates.mjs';
import Proofs from './Proofs.vue';
const s = useDesk(),
  step = ref(0),
  saved = ref(clone(s.newFile)),
  error = ref('');
const f = computed(() => s.newFile),
  model = computed(() => getTemplate(f.value.type));
const selected = computed(() => releaseById(s.studio, f.value.chosen));
const variants = computed(() => {
  let list = latestReleases(s.studio, 'template').filter((v) => v.recipe.type === f.value.type);
  if (selected.value && !list.some((x) => x.releaseId === selected.value.releaseId))
    list.push(selected.value);
  return list;
});
const chosen = computed({
  get: () => f.value.chosen || '',
  set(v) {
    if (v) f.value.chosen = v;
    else delete f.value.chosen;
  },
});
const clauseCount = computed(() =>
  selected.value
    ? materialize(selected.value.recipe, f.value).clauses.length
    : 6 + (formAgents(f.value).length ? 1 : 0),
);
function pickType(t) {
  if (t !== f.value.type) {
    delete f.value.chosen;
    f.value.type = t;
  }
}
const steps = [
  ['FolderPlus', 'الاستقبال'],
  ['UsersRound', 'الأطراف'],
  ['LandPlot', 'العقار والبيع'],
  ['FileText', 'النموذج والوثائق'],
];
const share = computed(() => shareError(f.value.sellers)),
  duplicate = computed(() => {
    const names = [...f.value.sellers, f.value.buyer].map((p) => C.label(p.name)).filter(Boolean);
    return names.length !== new Set(names).size;
  });
const missing = computed(
  () =>
    [
      ...f.value.sellers.map((p) => p.name),
      f.value.buyer.name,
      ...['city', 'date', 'price', 'address', 'area', 'titleNo'].map((k) => f.value[k]),
    ].filter((v) => !v?.trim()).length,
);
const val = (k) => {
  const v = f.value[k];
  if (!v) return '';
  let c = C.valueCheck({ kind: k === 'area' ? 'area' : 'money', value: v });
  return c.error || (c.value === '0' ? 'يجب إدخال قيمة أكبر من صفر.' : '');
};
watch(
  () => s.newFile,
  () => {
    if (f.value) s.formDirty = !equal(saved.value, f.value);
    error.value = '';
  },
  { deep: true, flush: 'sync' },
);
function split() {
  let n = f.value.sellers.length;
  for (let p of f.value.sellers) p.share = '1/' + n;
}
function addSeller() {
  const n = f.value.sellers.length;
  const equalNow = f.value.sellers.every((p) => p.share === '1/' + n);
  f.value.sellers.push({ name: '', kind: 'person', share: '' });
  if (equalNow) split();
}
function remove(i) {
  f.value.sellers.splice(i, 1);
  if (f.value.sellers.length === 1) split();
}
async function example(company = false) {
  if (
    (s.file || s.formDirty) &&
    !(await s.ask({
      title: 'تعبئة بيانات المثال؟',
      body: 'ستُستبدل قيم الحقول الحالية بمثال تدريبي دون تغيير نوع العقار.',
      ok: 'تعبئة المثال',
    }))
  )
    return;
  const type = f.value.type;
  const keep = f.value.chosen ? { chosen: f.value.chosen } : {};
  if (company) {
    s.newFile = { ...exampleForm(type, 'company'), ...keep };
    s.notify('عُبّئ مثال تمثيل شخص معنوي');
    return;
  }
  let sample = blankForm(type);
  const address = {
    flat: 'إقامة الأفق، شقة 4، وهران',
    land: 'تجزئة النور، القطعة 8، عين الترك',
    house: 'حي الواحة، المنزل 9، بئر الجير',
  }[type];
  s.newFile = {
    ...sample,
    ...keep,
    address,
    area: type === 'flat' ? '106.5' : type === 'land' ? '325' : '175',
    titleNo: 'SIM-087/26',
    price: type === 'flat' ? '8500000' : '14250000',
    sellers: [{ name: 'كمال بن عيسى', kind: 'person', share: '1/1' }],
    buyer: { name: 'ريم عبدلي', kind: 'person' },
    delivery: new Date(+new Date(sample.date) + 45 * 86400000).toISOString().slice(0, 10),
  };
  s.notify('عُبّئ مثال مصطنع يمكنك تعديله');
}
let attempt = null;
async function proceed(target, open = false) {
  if (s.formSaving || s.busy) return;
  if ((target === 3 || open) && share.value) {
    step.value = 1;
    error.value = share.value;
    return;
  }
  s.formSaving = true;
  error.value = '';
  const requestForm = clone(f.value);
  try {
    let id = s.file?.id;
    if (!id || s.formDirty) {
      const body = { form: requestForm, ...(id ? { generation: s.file.generation } : {}) };
      if (!attempt || !equal(attempt.body, body)) attempt = { key: key(), body };
      const res = await send(id ? 'dossiers/' + id + '/intake' : 'dossiers', body, {
        method: id ? 'PUT' : 'POST',
        requestKey: attempt.key,
      });
      id = res.id;
      const b = await get('dossiers/' + id);
      s.file = b;
      saved.value = clone(b.form);
      s.newFile = clone(b.form);
      s.formDirty = false;
      attempt = null;
      s.updateUrl(true);
      await s.reload();
    }
    if (open) {
      await send('dossiers/' + id + '/acts', {
        generation: s.file.generation,
        templateVersionId: f.value.chosen || model.value.template,
      });
      s.formDirty = false;
      await s.reload();
      await s.go('file', id, 'edit', true, true);
      s.notify('أُنشئ العقد وحُفظ إصداره الأول');
      return;
    }
    if (target === -1) {
      await s.go('file', id, 'info', true, true);
      s.notify('حُفظ ملف الاستقبال');
      return;
    }
    step.value = target;
    await nextTick();
    window.scrollTo(0, 0);
  } catch (e) {
    error.value = e.message;
    if (e.status === 401) s.error(e);
  } finally {
    s.formSaving = false;
  }
}
</script>
<template>
  <section class="desk-body intake">
    <div class="page-title">
      <div>
        <h1>
          {{ s.file ? 'استكمال الملف' : 'فتح ملف جديد'
          }}<span v-if="s.file" class="tiny-tag"
            ><bdi>{{ s.file.ref }}</bdi></span
          >
        </h1>
        <p>بيع عقاري · بيانات تدريبية فقط. يمكن إكمال الحقول الناقصة من المحرّر.</p>
      </div>
      <div class="actions">
        <button class="btn plain" @click="s.go('files')">إلغاء</button
        ><button class="btn" @click="proceed(-1)" :disabled="s.formSaving || s.busy">
          <I name="Save" :size="17" />حفظ ومغادرة
        </button>
      </div>
    </div>
    <div class="steps panel">
      <template v-for="([icon, label], i) in steps"
        ><button
          :class="{ here: i === step, past: i < step }"
          :disabled="i >= step || s.formSaving || s.busy"
          @click="step = i"
        >
          <span><I :name="i < step ? 'Check' : icon" :size="19" /></span><b>{{ label }}</b></button
        ><i v-if="i < 3" :class="{ done: i < step }"></i
      ></template>
    </div>
    <div class="intake-grid">
      <form class="panel step-panel" @submit.prevent="proceed(step + 1, step === 3)">
        <fieldset :disabled="s.formSaving || s.busy">
          <div class="block-title">
            <h2>{{ ['بيانات الاستقبال', 'أطراف البيع', 'بيانات العقار والبيع', 'نموذج العقد'][step] }}</h2>
            <span class="soft">الخطوة {{ step + 1 }} من 4</span>
          </div>
          <template v-if="step === 0">
            <h4>نوع العقار</h4>
            <div class="tselect">
              <button
                type="button"
                v-for="t in catalog"
                :data-type="t.id"
                :class="{ chosen: f.type === t.id }"
                @click="pickType(t.id)"
              >
                <I :name="typeIcon[t.id]" :size="29" :stroke="1.65" /><b>{{ t.label }}</b
                ><small>{{ t.category }}</small
                ><I class="radio" :name="f.type === t.id ? 'CircleCheck' : 'CircleDashed'" :size="17" />
              </button>
            </div>
            <div class="two">
              <label class="label"
                >مدينة التحرير<input
                  placeholder="مثال: وهران"
                  v-model="f.city"
                  maxlength="120"
                  name="city" /></label
              ><label class="label"
                >تاريخ التحرير<input
                  type="date"
                  v-model="f.date"
                  name="date"
                  min="0001-01-01"
                  max="9999-12-31"
              /></label>
            </div>
            <div class="notice info">
              <I name="Info" /><span
                >{{
                  s.file
                    ? 'يمكنك مراجعة البيانات قبل إنشاء عقد البيع.'
                    : 'عند المتابعة، يفتح المكتب ملفًا واردًا ويُسند إليه مرجعًا فريدًا.'
                }}
                البيع لكامل العقار، بالأصالة أو بالتمثيل.</span
              >
            </div>
          </template>
          <template v-if="step === 1">
            <div class="flex between">
              <h3>الطرف البائع</h3>
              <button type="button" v-if="f.sellers.length < 5" class="textbtn" @click="addSeller">
                <I name="UserPlus" :size="17" />إضافة بائع
              </button>
            </div>
            <div class="seller-block" v-for="(p, i) in f.sellers" :key="i">
              <div class="sellerline">
                <label class="label"
                  >اسم البائع {{ f.sellers.length > 1 ? i + 1 : ''
                  }}<input
                    v-model="p.name"
                    :name="'seller' + i"
                    placeholder="الاسم الكامل أو التسمية"
                    maxlength="160"
                /></label>
                <label class="label"
                  >الصفة<select v-model="p.kind">
                    <option value="person">شخص طبيعي</option>
                    <option value="organization">شخص معنوي</option>
                  </select></label
                >
                <label class="label"
                  >الحصة<input
                    dir="ltr"
                    placeholder="1/2"
                    v-model="p.share"
                    :name="'share' + i"
                    maxlength="22"
                /></label>
                <button
                  type="button"
                  class="iconbtn remove"
                  aria-label="حذف البائع"
                  v-if="f.sellers.length > 1"
                  @click="remove(i)"
                >
                  <I name="Trash2" />
                </button>
              </div>
              <AgentForm :party="p" :role-id="i ? 'seller' + (i + 1) : 'seller'" />
            </div>
            <div class="flex between allow-wrap">
              <small v-if="share" class="bad">{{ share }}</small
              ><small v-else class="good">مجموع الحصص صحيح: 100٪</small
              ><button v-if="f.sellers.length > 1" type="button" class="textbtn" @click="split">
                توزيع بالتساوي
              </button>
            </div>
            <hr />
            <h3>الطرف المشتري</h3>
            <div class="two buyerline">
              <label class="label"
                >اسم المشتري<input
                  v-model="f.buyer.name"
                  name="buyer"
                  maxlength="160"
                  placeholder="الاسم الكامل أو التسمية" /></label
              ><label class="label"
                >الصفة<select v-model="f.buyer.kind">
                  <option value="person">شخص طبيعي</option>
                  <option value="organization">شخص معنوي</option>
                </select></label
              >
            </div>
            <AgentForm :party="f.buyer" role-id="buyer" />
            <div v-if="duplicate" class="notice warning">
              <I name="Info" />تطابق اسمين لا يعني أنهما شخص واحد. سيحتفظ كل طرف بدوره وحصته.
            </div>
            <p v-if="s.file?.proofs.some((p) => p.key.startsWith('mandate.'))" class="note">
              إذا تغيّرت بيانات الأطراف تُفصل شواهد التمثيل السابقة عند الحفظ لإرفاقها من جديد.
            </p>
          </template>
          <template v-if="step === 2">
            <label class="label"
              >عنوان العقار<input
                v-model="f.address"
                name="address"
                placeholder="الحي، الشارع، المبنى، البلدية..."
                maxlength="280"
            /></label>
            <div class="two">
              <label class="label"
                >المساحة (م²)<input
                  inputmode="decimal"
                  dir="ltr"
                  name="area"
                  v-model="f.area"
                  placeholder="100,50"
                  maxlength="22"
                /><small v-if="val('area')" class="bad">{{ val('area') }}</small></label
              ><label class="label"
                >مرجع سند الملكية<input
                  dir="auto"
                  name="titleNo"
                  placeholder="SIM-001/26"
                  v-model="f.titleNo"
                  maxlength="120"
              /></label>
            </div>
            <div class="two">
              <label class="label"
                >ثمن البيع (دج)<input
                  dir="ltr"
                  inputmode="decimal"
                  name="price"
                  v-model="f.price"
                  placeholder="8 500 000"
                  maxlength="24"
                /><small v-if="val('price')" class="bad">{{ val('price') }}</small></label
              ><label class="label"
                >تاريخ التسليم (اختياري)<input
                  type="date"
                  name="delivery"
                  v-model="f.delivery"
                  min="0001-01-01"
                  max="9999-12-31"
              /></label>
            </div>
            <div class="notice info">
              <I name="Coins" />يقبل المبلغ منزلتين عشريتين. هذه القيمة لإدراج الثمن في المسودة، وليست حسابًا
              للرسوم.
            </div>
          </template>
          <template v-if="step === 3">
            <label class="label model-choice" v-if="variants.length"
              >القالب المستخدم
              <select v-model="chosen" name="chosen">
                <option value="">{{ model.title }} · القالب الأساسي</option>
                <option v-for="v of variants" :value="v.releaseId">
                  {{ v.recipe.name }} · {{ v.version }}
                </option>
              </select></label
            >
            <div class="model-selected">
              <FileMark :type="model.id" />
              <div>
                <h3>{{ selected?.recipe.name || model.title }}</h3>
                <small
                  >{{ selected ? 'إصدار المكتب' : model.category }} · البنود: {{ clauseCount }} ·
                  <bdi>v{{ selected?.version || model.version }}</bdi></small
                >
              </div>
              <I class="push good" name="CircleCheck" />
            </div>
            <p class="note">
              {{ selected ? 'سيُثبّت هذا الإصدار داخل العقد. أي نشر لاحق لا يغيّر المسودة.' : model.intro }}
              <span v-if="selected?.recipe.fields.length"
                >الحقول الإضافية في مَتْن:
                {{ selected.recipe.fields.map((k) => k.label + (k.required ? ' *' : '')).join('، ') }}.</span
              ><span v-if="selected?.recipe.requiredDelivery"> موعد التسليم إلزامي.</span>
            </p>
            <button type="button" class="btn" @click="s.previewTemplate(model)">
              <I name="Eye" />معاينة النموذج
            </button>
            <div class="notice warning">
              <I name="LockKeyhole" />بعد إنشاء العقد يثبت صنف العقار وعدد الأطراف وصفاتهم وحصصهم، ويمكن تعديل
              الأسماء والبيانات النصية في مَتْن.
            </div>
          </template>
          <div v-if="error" role="alert" class="notice error"><I name="CircleAlert" />{{ error }}</div>
          <div class="step-actions">
            <button
              type="button"
              class="btn plain"
              v-if="step"
              @click="
                step--;
                error = '';
              "
            >
              <I name="ArrowRight" />السابق</button
            ><button
              type="submit"
              @click.prevent="$event.currentTarget.form.reportValidity() && proceed(step + 1, step === 3)"
              class="btn solid push"
              :disabled="step === 1 && !!share"
            >
              <I v-if="s.formSaving" class="spin" name="LoaderCircle" />{{
                step === 3 ? 'إنشاء المسودة وفتح مَتْن' : 'حفظ ومتابعة'
              }}
              <I name="ArrowLeft" :size="17" />
            </button>
          </div>
        </fieldset>
      </form>
      <aside class="stack">
        <div class="panel pad summary" v-if="step !== 3">
          <h3>ملخّص الملف</h3>
          <div class="summary-row">
            <FileMark :type="model.id" />
            <div>
              <b>{{ selected?.recipe.name || model.title }}</b
              ><small>{{ f.city || 'دون مدينة' }} · {{ f.date || 'دون تاريخ' }}</small>
            </div>
          </div>
          <dl>
            <div>
              <dt>البائع</dt>
              <dd>
                {{ f.sellers[0].name || '—' }}
                <span v-if="f.sellers.length > 1">+ {{ f.sellers.length - 1 }}</span>
              </dd>
            </div>
            <div>
              <dt>المشتري</dt>
              <dd>{{ f.buyer.name || '—' }}</dd>
            </div>
            <div>
              <dt>المساحة</dt>
              <dd>{{ money(f.area, 'area') }}</dd>
            </div>
            <div>
              <dt>الثمن</dt>
              <dd>{{ money(f.price) }}</dd>
            </div>
          </dl>
          <button v-if="s.demo" class="btn softgreen" @click="example()" :disabled="s.formSaving">
            <I name="FlaskConical" :size="17" />تعبئة مثال تدريبي
          </button>
          <button
            v-if="s.demo"
            class="textbtn example-entity"
            @click="example(true)"
            :disabled="s.formSaving"
          >
            <I name="Building2" :size="16" />مثال شخص معنوي
          </button>
        </div>
        <Proofs v-if="step === 3 && s.file" />
        <div class="hint">
          <I name="Lightbulb" :size="18" /><span>{{
            step === 3
              ? 'يمكنك إرفاق الوثائق لاحقًا. لن يُرسل العقد للمراجعة ما لم تكتمل العينات المطلوبة.'
              : missing
                ? 'لديك حقول غير مكتملة. يمكنك حفظ الملف ومتابعة العمل لاحقًا.'
                : 'يمكنك استعراض النموذج في آخر خطوة قبل إنشاء العقد.'
          }}</span>
        </div>
      </aside>
    </div>
  </section>
</template>
