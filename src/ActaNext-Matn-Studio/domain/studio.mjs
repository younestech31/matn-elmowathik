// Office recipes are data. No HTML, executable expressions, remote lookup or automatic legal choices.
import {
  catalog,
  getTemplate,
  blankForm,
  createDoc,
  sellerKey,
  fieldRun,
  textRun,
  keygen,
  C,
} from './document.mjs';
import { sampleAgent, formAgents } from './mandates.mjs';
export const conditions = {
  always: 'دائمًا',
  joint: 'عند تعدّد البائعين',
  single: 'مع بائع واحد',
  represented: 'عند وجود تمثيل',
  company: 'مع شخص معنوي',
  personal: 'عند الحضور بالأصالة',
};
export const categories = ['التسليم', 'الأطراف', 'التمثيل', 'العقار', 'الثمن', 'المراجعة'];
export const fieldTypes = {
  text: 'نص',
  code: 'مرجع',
  number: 'عدد صحيح',
  date: 'تاريخ',
  money: 'مبلغ',
  area: 'مساحة',
};
export const tokens = {
  owners: 'البائعون وحصصهم',
  sellers: 'أسماء البائعين',
  buyer: 'اسم المشتري',
  address: 'العنوان',
  city: 'مدينة التحرير',
  date: 'تاريخ التحرير',
  titleNo: 'مرجع السند',
  area: 'المساحة',
  price: 'الثمن',
  delivery: 'موعد التسليم',
};
export const coreSlots = {
  parties: ['owners', 'buyer', 'city', 'date'],
  purpose: ['sellers', 'buyer'],
  property: ['address', 'area', 'titleNo'],
  payment: ['price'],
  delivery: ['delivery'],
};
export const isCore = (id) => Object.hasOwn(coreSlots, id);
export const actionNames = {
  save: 'حفظ المسودة',
  submit: 'إحالة للمراجعة',
  return: 'إعادة للتعديل',
  publish: 'نشر داخلي',
  revise: 'بدء نسخة جديدة',
};
export const stateLabels = { draft: 'مسودة', review: 'بانتظار المراجعة', published: 'منشور داخليًا' };
export function fits(condition, f) {
  const represented = formAgents(f).length > 0;
  return !!{
    always: true,
    joint: f.sellers.length > 1,
    single: f.sellers.length === 1,
    represented,
    company: formAgents(f).some(({ p }) => p.kind === 'organization'),
    personal: !represented,
  }[condition];
}
export const canUse = (r, f) => (r.type === 'all' || f.type === r.type) && fits(r.when, f);
export const recommendation = (r, f) => {
  if (r.type !== 'all' && r.type !== f.type) return 'خاص بـ' + getTemplate(r.type).label;
  if (!fits(r.when, f)) return 'يتاح ' + conditions[r.when];
  return r.when !== 'always'
    ? conditions[r.when]
    : r.type !== 'all'
      ? 'خاص بـ' + getTemplate(r.type).label
      : 'يناسب كل ملفات البيع';
};
export const builtins = [
  [
    'keys',
    'تسليم المفاتيح',
    'التسليم',
    'flat',
    'always',
    'يتحقّق الطرفان عند التسليم من مفاتيح الشقة الكائنة في {{address}}، وتُدوّن نتيجة المعاينة في محضر مستقل. الموعد المقترح: {{delivery}}.',
  ],
  [
    'coowners',
    'مراجعة الحصص',
    'الأطراف',
    'all',
    'joint',
    'تُطابق حصص البائعين، وهم {{owners}}، مع أصل السند ذي المرجع {{titleNo}} قبل تثبيت الصيغة.',
  ],
  [
    'authority',
    'حدود التمثيل',
    'التمثيل',
    'all',
    'represented',
    'تُراجع أصول سندات التمثيل المذكورة في هذه المسودة، ومدى شمولها للتصرف في العقار محل السند {{titleNo}} وللشروط المتعلقة بثمنه.',
  ],
  [
    'entity',
    'صلاحيات ممثّل الشخص المعنوي',
    'التمثيل',
    'all',
    'company',
    'تُراجع صفة الممثّل وبيانات القيد وحدود التكليف والوثائق الداخلية ذات الصلة بتاريخ {{date}}.',
  ],
  [
    'bounds',
    'حدود القطعة',
    'العقار',
    'land',
    'always',
    'تُطابق مساحة القطعة، وهي {{area}}، وحدودها الميدانية ببيانات السند {{titleNo}} ومخطط المسح.',
  ],
  [
    'dependencies',
    'تعيين الملحقات',
    'العقار',
    'house',
    'always',
    'تُحصر ملحقات المنزل الكائن في {{address}} وتُقارن بوصف العقار الوارد في السند {{titleNo}}.',
  ],
  [
    'division',
    'بيان التقسيم',
    'العقار',
    'flat',
    'always',
    'تُراجع أرقام الحصص والأجزاء المفرزة والمشتركة في بيان التقسيم قبل اعتماد وصف الشقة ومساحتها البالغة {{area}}.',
  ],
  [
    'consideration',
    'مراجعة وسيلة الدفع',
    'الثمن',
    'all',
    'always',
    'يُراجع الطرفان وسيلة إثبات الثمن المدوّن، وقدره **{{price}}**. لا يُفهم من هذه المسودة حصول الوفاء أو الإبراء.',
  ],
  [
    'inspection',
    'المعاينة',
    'العقار',
    'all',
    'always',
    'يُستكمل وصف حالة العقار الكائن في {{address}} بملاحظات المعاينة التي يقدّمها {{buyer}} قبل اعتماد الصيغة.',
  ],
  [
    'utilities',
    'قراءات العدّادات',
    'التسليم',
    'all',
    'always',
    'يقارن {{sellers}} و{{buyer}} قراءات العدّادات عند تسليم العقار ويدوّنون الفروق في محضر التسليم.',
  ],
  [
    'direct',
    'حضور الأطراف بالأصالة',
    'الأطراف',
    'all',
    'personal',
    'يُراجع الحضور المباشر لكل من {{sellers}} و{{buyer}} وتُطابق الهويات مع أصول الوثائق المقدّمة.',
  ],
  [
    'pending',
    'المستندات المكملة',
    'المراجعة',
    'all',
    'always',
    'تُرفق المستندات الداعمة بملف البيع ويُراجع تطابقها مع السند {{titleNo}} وتاريخ تحرير المسودة {{date}}.',
  ],
].map(([id, name, category, type, when, text]) => ({
  id: 'lib.' + id + '.1',
  releaseId: 'lib.' + id + '.1',
  kind: 'clause',
  version: '1.0.0',
  state: 'published',
  system: true,
  recipe: { kind: 'clause', name, category, type, when, text },
}));
export const emptyStudio = () => ({ items: [], releases: [], log: [] });
export const latestReleases = (studio, kind) => {
  const map = new Map();
  for (const r of studio?.releases || [])
    if (r.kind === kind && r.state === 'published' && (!map.has(r.id) || map.get(r.id).seq < r.seq))
      map.set(r.id, r);
  return [...map.values()];
};
export const libraryItems = (studio) => [...latestReleases(studio, 'clause'), ...builtins];
export const releaseById = (s, id) =>
  s?.releases?.find((v) => v.releaseId === id) || builtins.find((v) => v.releaseId === id);
export function asSection(recipe) {
  return { uid: keygen('part'), title: recipe.name, when: recipe.when, text: recipe.text };
}
export const blankSnippet = () => ({
  kind: 'clause',
  category: 'المراجعة',
  type: 'all',
  name: 'بند جديد',
  when: 'always',
  text: '',
});
export function newRecipe(type = 'flat') {
  const t = getTemplate(type),
    d = createDoc(blankForm(type), '');
  const clauses = d.clauses
    .filter((c) => c.lock === 'open')
    .map((c) => ({
      uid: c.uid,
      title: c.variants.ar.title,
      when: 'always',
      text: c.variants.ar.runs
        .map((r) => {
          const key =
            r.type === 'fieldRef'
              ? r.key === 'seller'
                ? c.uid === 'parties'
                  ? 'owners'
                  : 'sellers'
                : r.key
              : null;
          let text = key ? '{{' + key + '}}' : r.text;
          return r.bold ? '**' + text + '**' : text;
        })
        .join(''),
    }));
  return {
    kind: 'template',
    name: t.title + ' · نسخة المكتب',
    title: d.title.ar,
    type: t.id,
    plan: false,
    requiredDelivery: false,
    fields: [],
    clauses,
  };
}
export function advancedRecipe() {
  let t = newRecipe();
  t.name = 'شقة مع محضر تسليم';
  t.plan = true;
  t.requiredDelivery = true;
  t.fields = [
    { key: 'extra.keys', label: 'عدد المفاتيح', kind: 'number', required: true },
    { key: 'extra.receipt', label: 'مرجع محضر التسليم', kind: 'code', required: false },
  ];
  t.clauses.push({
    uid: 'part.keys',
    title: 'بيانات محضر التسليم',
    when: 'always',
    text: 'عدد المفاتيح المقترح تسليمها إلى {{buyer}}: **{{extra.keys}}**. يدوّن الطرفان مرجع محضر التسليم عند توفره: {{extra.receipt}}.',
  });
  t.clauses.push({ ...asSection(builtins[2].recipe), uid: 'part.representation' });
  return t;
}
export function exampleForm(type = 'flat', scenario = 'single') {
  const company = scenario === 'company';
  const f = {
    ...blankForm(type),
    date: '2026-12-12',
    address:
      type === 'land'
        ? 'القطعة 12، وهران'
        : type === 'house'
          ? 'حي الأمل، منزل 7، وهران'
          : 'إقامة النسيم، شقة 12، وهران',
    titleNo: 'SIM-3104',
    price: '9500000',
    area: type === 'land' ? '300' : '107.5',
    delivery: '2027-02-01',
  };
  f.sellers = [
    {
      kind: company ? 'organization' : 'person',
      name: company ? 'مؤسسة المثال للتدريب' : 'رشيد بن عمر',
      share: '1/1',
    },
  ];
  f.buyer = { kind: 'person', name: 'هند مرابط' };
  if (scenario === 'joint') {
    f.sellers[0].share = '1/3';
    f.sellers.push({ kind: 'person', name: 'سمير بن عمر', share: '2/3' });
  }
  if (company || scenario === 'represented') f.sellers[0].agent = sampleAgent(false, company);
  return f;
}
const safeName = /^[a-zA-Z][a-zA-Z0-9._-]{0,54}$/;
const validId = (s) =>
  typeof s === 'string' &&
  safeName.test(s) &&
  !['prototype', 'constructor', '__proto__', 'authority', 'review'].includes(s);
function issue(message, code = 'BAD_RECIPE') {
  throw Object.assign(new Error(message), { public: true, code, detail: [] });
}
function must(cond, msg = 'راجع بنية النموذج.', code) {
  if (!cond) issue(msg, code);
}
function line(v, max, multi = false) {
  must(
    typeof v === 'string' &&
      v.length <= max &&
      !/[\u0000-\u0008\u000b-\u001f\u007f\u202a-\u202e\u2066-\u2069\ufffe\uffff\ud800-\udfff]/u.test(v) &&
      (multi || !/[\n\t]/.test(v)),
    'تحقّق من طول النص والمحارف المدخلة.',
  );
  return v.normalize('NFC').trim();
}
export function recipeData(r) {
  must(r && ['template', 'clause'].includes(r.kind));
  const templ = r.kind === 'template',
    type = r.type;
  must(catalog.some((t) => t.id === type) || (!templ && type === 'all'), 'صنف العقار غير صالح.');
  const name = line(r.name, 90);
  must(name, 'أعطِ المسودة اسمًا قبل حفظها.');
  const when = (k) => {
    must(Object.hasOwn(conditions, k) && typeof k === 'string', 'شرط ظهور غير معروف.');
    return k;
  };
  if (!templ) {
    must(categories.includes(r.category));
    return {
      kind: r.kind,
      type,
      name,
      category: r.category,
      when: when(r.when),
      text: line(r.text, 6000, true),
    };
  }
  must(typeof r.plan === 'boolean' && typeof r.requiredDelivery === 'boolean');
  must(
    Array.isArray(r.fields) && r.fields.length <= 8 && Array.isArray(r.clauses) && r.clauses.length <= 35,
    'الحد 8 حقول إضافية و35 بندًا.',
  );
  const ids = new Set();
  const fields = r.fields.map((f) => {
    must(
      !!f &&
        validId(f.key) &&
        /^extra\.[a-zA-Z][a-zA-Z0-9_]{0,24}$/.test(f.key) &&
        !ids.has(f.key) &&
        Object.hasOwn(fieldTypes, f.kind) &&
        typeof f.kind === 'string' &&
        typeof f.required === 'boolean',
      'رمز الحقل الإضافي أو نوعه غير صالح أو مكرّر.',
    );
    ids.add(f.key);
    return { key: f.key, label: line(f.label, 62), kind: f.kind, required: f.required };
  });
  const clauses = r.clauses.map((c) => {
    must(
      !!c && validId(c.uid) && !ids.has(c.uid) && (isCore(c.uid) || c.uid.startsWith('part.')),
      'هوية بند مكرّرة أو محجوزة.',
    );
    ids.add(c.uid);
    return { uid: c.uid, title: line(c.title, 130), text: line(c.text, 6000, true), when: when(c.when) };
  });
  must(clauses.reduce((n, c) => n + c.text.length, 0) <= 70000, 'حجم متن القالب أكبر من حد التجربة.');
  return {
    kind: r.kind,
    type,
    name,
    title: line(r.title, 130),
    plan: r.plan,
    requiredDelivery: r.requiredDelivery,
    fields,
    clauses,
  };
}
export const markers = (text) => [...text.matchAll(/\{\{([a-zA-Z][\w.-]*)\}\}/g)].map((m) => m[1]);
export function lintRecipe(recipe) {
  let r;
  try {
    r = recipeData(recipe);
  } catch (e) {
    return [e.message];
  }
  const errors = [],
    slots = new Set(Object.keys(tokens)),
    names = new Set(
      [...Object.values(tokens), 'اسم البائع', 'عنوان العقار', 'ثمن البيع', 'تاريخ التسليم'].map(C.label),
    ),
    used = new Set();
  const clean = (s) => !/[{}]|<\/?[a-z][^>]*>/i.test(s);
  if (!clean(r.name)) errors.push('اسم المسودة لا يقبل ترميزًا.');
  for (const f of r.fields || []) {
    slots.add(f.key);
    if (!f.label || names.has(C.label(f.label)) || !clean(f.label))
      errors.push('أعطِ كل حقل اسمًا فريدًا دون ترميز.');
    names.add(C.label(f.label));
  }
  const template = r.kind === 'template';
  if (template) {
    if (!r.title || !clean(r.title)) errors.push('عنوان العقد يجب أن يكون نصًا واضحًا.');
    for (const k of Object.keys(coreSlots))
      if (!r.clauses.some((c) => c.uid === k && c.when === 'always'))
        errors.push('أحد البنود الأساسية مفقود أو مشروط: ' + k);
  }
  let weight = 0;
  for (const c of template ? r.clauses : [{ ...r, title: r.name }]) {
    const warn = (m) => errors.push((c.title || 'بند غير مسمّى') + ' · ' + m);
    if (!c.title || !clean(c.title)) warn('راجع العنوان.');
    if (!C.norm(c.text.replaceAll('**', ''))) warn('اكتب متن البند.');
    const keys = markers(c.text);
    if (!clean(c.text.replace(/\{\{[a-zA-Z][\w.-]*\}\}/g, '')))
      warn('قوس ناقص أو ترميز غير مسموح. استخدم شرائح الحقول.');
    if ((c.text.match(/\*\*/g) || []).length % 2) warn('علامتا التغليظ غير متوازنتين.');
    for (const k of new Set(keys)) {
      if (!slots.has(k)) warn('حقل غير معروف: ' + k);
      if (c.when === 'always') used.add(k);
    }
    for (const key of isCore(c.uid) ? coreSlots[c.uid] : [])
      if (!keys.includes(key)) warn('أعد حقل «' + tokens[key] + '».');
    weight += keys.reduce((n, k) => n + (k === 'owners' ? 10 : k === 'sellers' ? 5 : 1), 0);
  }
  if (weight > 1000) errors.push('تجاوزت مواضع الحقول حدّ القالب.');
  for (const f of r.fields || [])
    if (!used.has(f.key)) errors.push('أدرج «' + f.label + '» في بند دائم واحد على الأقل.');
  return [...new Set(errors)];
}
export function alreadyIn(doc, item) {
  const key = item.system ? item.releaseId : item.id;
  return !!doc?.clauses.some(
    (c) =>
      c.originVersionId === item.releaseId ||
      (!item.system && c.originVersionId?.startsWith(key + '.v')) ||
      (c.lock === 'open' && C.label(c.variants.ar.title) === C.label(item.recipe.name)),
  );
}
function expand(source, form, next) {
  let bold = false;
  const runs = [];
  const ref = (k) => runs.push(fieldRun(k, next(), bold));
  for (const a of source.split(/(\*\*|\{\{[a-zA-Z][\w.-]*\}\})/g)) {
    if (a === '**') {
      bold = !bold;
      continue;
    }
    if (!a) continue;
    if (!a.startsWith('{{')) {
      runs.push(textRun(a, bold));
      continue;
    }
    const k = a.slice(2, -2);
    if (k === 'owners' || k === 'sellers')
      form.sellers.forEach((s, i) => {
        if (i) runs.push(textRun(' و', bold));
        ref(sellerKey(i));
        if (k === 'owners' && form.sellers.length > 1) {
          runs.push(textRun(' بحصة ', bold));
          ref('share.' + sellerKey(i));
        }
      });
    else ref(k);
  }
  return runs;
}
export function materialize(recipe, form, ref = 'معاينة', release = null) {
  const issues = lintRecipe(recipe);
  must(!issues.length, issues[0]);
  const r = recipeData(recipe);
  const d = createDoc(form, ref);
  let counter = 0;
  const next = () => 'model.' + ++counter;
  if (r.kind === 'clause') {
    const runs = expand(r.text, form, next);
    d.clauses = [
      {
        uid: 'clause',
        originVersionId: null,
        lock: 'open',
        align: 'justify',
        variants: { ar: { title: r.name, runs } },
      },
    ];
    d.title.ar = r.name;
    return d;
  }
  must(r.type === form.type, 'اختر نموذجًا من صنف العقار نفسه.');
  d.title.ar = r.title;
  d.templateVersionId = release?.releaseId || 'draft.preview';
  d.edition = {
    assetType: r.type,
    name: r.name,
    version: release?.version || '1.0.0',
    sourceSha: release?.sourceSha || '0'.repeat(64),
    plan: r.plan,
  };
  d.fields.find((f) => f.id === 'delivery').required = r.requiredDelivery;
  for (const f of r.fields)
    d.fields.push({
      id: f.key,
      labels: { ar: f.label },
      kind: f.kind,
      group: 'حقول النموذج',
      value: '',
      roleId: null,
      assetId: null,
      required: f.required,
    });
  const rows = r.clauses.flatMap((c, i) =>
    fits(c.when, form)
      ? [
          {
            uid: c.uid,
            originVersionId: d.templateVersionId + '.n' + (i + 1),
            lock: 'open',
            align: 'justify',
            variants: { ar: { title: c.title, runs: expand(c.text, form, next) } },
          },
        ]
      : [],
  );
  d.clauses = [...rows, ...d.clauses.filter((c) => c.lock === 'protected')];
  return d;
}
export function placeClause(base, release, form, after) {
  const r = release.recipe;
  must(
    r.kind === 'clause' && release.state === 'published' && canUse(r, form),
    'البند غير متاح لهذه الحالة.',
  );
  must(!alreadyIn(base, release), 'هذا البند أو بند بالعنوان نفسه موجود في العقد.');
  const at =
    after === null
      ? base.clauses.findIndex((c) => c.lock === 'protected') - 1
      : base.clauses.findIndex((c) => c.uid === after && c.lock === 'open');
  must(after === null || at >= 0, 'بند الإدراج غير متاح.');
  let doc = C.clone(base);
  const uid = keygen('c');
  const runs = expand(r.text, form, () => keygen('o'));
  doc.clauses.splice(at + 1, 0, {
    uid,
    lock: 'open',
    align: 'justify',
    originVersionId: release.releaseId,
    variants: { ar: { title: r.name, runs } },
  });
  return { doc, uid };
}
export function recipeDiff(a, b) {
  if (!a || !b) return [];
  const out = [];
  const delta = (label, x, y) => {
    if (x !== y) out.push({ label, before: x || '—', after: y || '—' });
  };
  for (const [k, label] of Object.entries({
    name: 'الاسم',
    title: 'عنوان العقد',
    category: 'التصنيف',
    text: 'المتن',
  }))
    delta(label, a[k], b[k]);
  delta('شرط الإدراج', conditions[a.when], conditions[b.when]);
  for (const [k, label] of [
    ['plan', 'مخطط المسح'],
    ['requiredDelivery', 'موعد التسليم'],
  ])
    delta(label, a[k] ? 'مطلوب' : 'اختياري', b[k] ? 'مطلوب' : 'اختياري');
  const describe = (r) =>
    r.fields
      ?.map((f) => f.label + ' · ' + f.key + ' · ' + fieldTypes[f.kind] + (f.required ? ' *' : ''))
      .join('\n');
  delta('الحقول', describe(a), describe(b));
  const map = new Set([...(a.clauses || []), ...(b.clauses || [])].map((c) => c.uid));
  for (const k of map) {
    const line = (r) => {
      const i = r.clauses.findIndex((x) => x.uid === k);
      if (i < 0) return '';
      const c = r.clauses[i];
      return i + 1 + '. ' + c.title + ' · ' + conditions[c.when] + '\n' + c.text;
    };
    delta(
      'بند · ' + (b.clauses.find((c) => c.uid === k) || a.clauses.find((c) => c.uid === k)).title,
      line(a),
      line(b),
    );
  }
  return out;
}
export function studioTransition({ current, id, input, actor, at, space, command }, digest, templateHash) {
  const c = current,
    action = input.action;
  must(Object.hasOwn(actionNames, action) && typeof action === 'string', 'عملية غير معروفة.');
  const editor = ['revise', 'save', 'submit'].includes(action);
  must(
    editor
      ? actor.duty === 'writer' && (!c || c.creator === actor.id)
      : actor.duty === 'reviewer' && c?.creator !== actor.id,
    'هذا الإجراء يحتاج إلى حساب مختلف.',
    'DENIED',
  );
  must(
    (!c && action === 'save' && input.expected === 0) ||
      (c && c.id === id && c.seq === input.expected && c.eventSha === input.eventSha),
    'هناك نسخة أحدث. احتفظ بنصك ثم حدّث السجل.',
    'STUDIO_STALE',
  );
  if (c) verifySnapshot(c, space, digest, templateHash);
  const from = c?.state || 'draft';
  must(
    from === (action === 'revise' ? 'published' : editor ? 'draft' : 'review'),
    'حالة المسودة لا تسمح بهذا القرار.',
    'STUDIO_STATE',
  );
  if (action !== 'save') must(!Object.hasOwn(input, 'recipe'), 'يتم القرار على النسخة المحفوظة وحدها.');
  const recipe = action === 'save' ? recipeData(input.recipe) : c.recipe;
  must(
    !c || (c.recipe.kind === recipe.kind && c.recipe.type === recipe.type),
    'لا يتغير نوع المورد أو صنفه بعد الحفظ.',
  );
  const state = action === 'submit' ? 'review' : action === 'publish' ? 'published' : 'draft';
  const reason = action === 'return' ? line(input.reason || '', 460) : '';
  if (action === 'return') must(reason, 'اذكر سبب الإعادة.');
  if (state !== 'draft') {
    const errs = lintRecipe(recipe);
    must(!errs.length, errs[0]);
  }
  const minor = (c?.minor ?? 0) + (action === 'revise' ? 1 : 0),
    version = `1.${minor}.0`;
  const recipeSha = digest(recipe);
  if (action === 'save' && c && recipeSha === c.recipeSha) return { entry: c, changed: false };
  if (action === 'submit' && c?.baseSha)
    must(recipeSha !== c.baseSha, 'لم يتغيّر المحتوى عن آخر إصدار منشور.');
  const sourceSha = digest({ space, id, version, recipe, templateHash });
  if (from === 'review' || action === 'submit')
    must(sourceSha === c.sourceSha, 'تغيّرت البصمة أو نسخة محرّك القوالب.', 'STUDIO_STATE');
  const entry = {
    id,
    kind: recipe.kind,
    seq: (c?.seq || 0) + 1,
    creator: c?.creator || actor.id,
    by: actor.id,
    at,
    action,
    state,
    reason,
    minor,
    version,
    recipe,
    recipeSha,
    sourceSha,
    baseSha: action === 'revise' ? c.recipeSha : c?.baseSha || null,
    releaseId: state === 'published' ? id + '.v' + minor : null,
    previous: c?.eventSha || null,
    command,
  };
  entry.eventSha = digest({ space, entry });
  return { changed: true, entry };
}
export function verifySnapshot(entry, space, digest, templateHash) {
  const { eventSha, ...rest } = entry;
  must(
    eventSha === digest({ space, entry: rest }) &&
      entry.recipeSha === digest(entry.recipe) &&
      entry.sourceSha ===
        digest({ space, id: entry.id, version: entry.version, recipe: entry.recipe, templateHash }),
    'بصمة مورد المكتب غير متطابقة.',
    'STUDIO_STATE',
  );
  return true;
}
