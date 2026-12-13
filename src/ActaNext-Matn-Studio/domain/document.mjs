import { withRepresentation, partyProjection, representationProofs, inspectAgents } from './mandates.mjs';
import C from './core.cjs';
export const catalog = [
  {
    id: 'flat',
    title: 'بيع شقة سكنية',
    label: 'شقة سكنية',
    category: 'ملكية مشتركة',
    version: '1.2.0',
    template: 'sale.flat.v1_2',
    intro: 'تعيين الشقة وعنوانها ومساحتها والحقوق المشتركة التابعة لها.',
    special:
      'تشمل هذه المسودة ملحقات الشقة وحصتها في الأجزاء المشتركة بالقدر الثابت في سند الملكية، بعد مراجعة بيان التقسيم.',
  },
  {
    id: 'land',
    title: 'بيع قطعة أرض',
    label: 'قطعة أرض',
    category: 'عقار غير مبني',
    version: '1.1.0',
    template: 'sale.land.v1_1',
    intro: 'الحدود والمساحة ومرجع السند ومطابقة مخطط القطعة الأرضية.',
    special:
      'تُراجع حدود القطعة وموقعها على مخطط المسح وأي حقوق ارتفاق، قبل تثبيت وصف العقار في النسخة النهائية.',
  },
  {
    id: 'house',
    title: 'بيع منزل فردي',
    label: 'منزل فردي',
    category: 'عقار مبني',
    version: '1.0.0',
    template: 'sale.house.v1',
    intro: 'تعيين المنزل والملحقات والأرض المقام عليها ومطابقة البناء.',
    special: 'يشمل التعيين أرض البناء والمنزل وملحقاته في حدود سند الملكية، بعد التحقق من مستندات المطابقة.',
  },
];
export const evidence = [
  { key: 'sellerId', label: 'إثبات هوية البائع', required: true },
  { key: 'buyerId', label: 'إثبات هوية المشتري', required: true },
  { key: 'title', label: 'سند الملكية', required: true },
  { key: 'plan', label: 'مخطط المسح العقاري', required: false },
];
export function evidenceFor(source, plan = false) {
  return [
    ...evidence.map((e) =>
      e.key === 'plan' && (source?.edition?.plan || plan) ? { ...e, required: true } : e,
    ),
    ...representationProofs(source),
  ];
}
export const getTemplate = (id) => catalog.find((t) => t.id === id || t.template === id) || catalog[0];
export const immutable = (f) => f.id.startsWith('share.');
export const sellerKey = (i) => (i ? 'seller' + (i + 1) : 'seller');
export const ord = (i) => C.prefix(i);
export const fieldValue = (f) =>
  !f
    ? '؟'
    : C.norm(f.value)
      ? C.format({ ...f, label: f.labels.ar })
      : f.required
        ? '[' + f.labels.ar + ']'
        : '—';
export const arTitle = (d) => d.title.ar;
export const keygen = (prefix = 'u') => prefix + '.' + (globalThis.crypto?.randomUUID?.() || C.id());
export const textRun = (text, bold = false) => ({ type: 'text', text, bold });
export const fieldRun = (key, uid = keygen('o'), bold = false) => ({
  type: 'fieldRef',
  uid,
  key,
  format: 'display',
  bold,
});
export function toPlain(d) {
  return d.clauses.map((s, i) => ({
    uid: s.uid,
    title: s.variants.ar.title,
    align: s.align,
    head: ord(i) + ' · ' + s.variants.ar.title,
    runs: s.variants.ar.runs.map((r) =>
      r.type === 'text'
        ? { text: r.text, bold: r.bold }
        : { text: fieldValue(d.fields.find((f) => f.id === r.key)), bold: r.bold, key: r.key },
    ),
  }));
}
export function reviewView(d) {
  return {
    title: d.title.ar,
    ref: d.ref,
    sample: true,
    notice: C.notice({ sample: true }) + (d.edition ? ' · نموذج ' + d.edition.version : ''),
    sections: toPlain(d).map(({ uid, ...rest }) => ({ id: uid, ...rest })),
  };
}
export function slotCounts(d) {
  let o = {};
  for (const s of d.clauses)
    for (const r of s.variants.ar.runs) if (r.type === 'fieldRef') o[r.key] = (o[r.key] || 0) + 1;
  return o;
}
export const digits = (x) =>
  C.norm(x)
    .replace(/[٠-٩]/g, (v) => String(v.charCodeAt(0) - 1632))
    .replace(/[۰-۹]/g, (v) => String(v.charCodeAt(0) - 1776));
export function fraction(t) {
  let m = /^([1-9]\d{0,6})\s*\/\s*([1-9]\d{0,6})$/.exec(digits(t).trim());
  return m && Number(m[1]) <= Number(m[2]) ? [+m[1], +m[2]] : null;
}
export function shareError(a) {
  let n = 0n,
    d = 1n;
  for (const s of a) {
    let p = fraction(s.share);
    if (!p) return 'اكتب الحصة على شكل كسر صحيح مثل 1/2.';
    n = n * BigInt(p[1]) + d * BigInt(p[0]);
    d *= BigInt(p[1]);
  }
  return n !== d ? 'يتطلب بيع العقار كاملًا أن يساوي مجموع حصص البائعين واحدًا.' : '';
}
export function blankForm(type = 'flat') {
  return {
    type,
    city: 'وهران',
    date: new Intl.DateTimeFormat('sv-SE', { timeZone: 'Africa/Algiers' }).format(new Date()),
    delivery: '',
    sellers: [{ name: '', share: '1/1', kind: 'person' }],
    buyer: { name: '', kind: 'person' },
    address: '',
    titleNo: '',
    area: '',
    price: '',
  };
}
export function createDoc(f, ref) {
  const t = getTemplate(f.type),
    fields = [],
    roles = [],
    shares = [];
  let j = 0;
  const add = (id, label, kind, group, value, roleId = null, assetId = null, required = true) =>
    fields.push({ id, labels: { ar: label }, kind, group, required, value: value ?? '', roleId, assetId });
  const party = (id, role, label, name) => {
    roles.push({
      id,
      role,
      capacity: 'self',
      partyVersionId: 'init.' + id,
      representsRoleId: null,
      mandateVersionId: null,
    });
    add(id, label, 'person', 'الأطراف', name, id);
  };
  const joint = f.sellers.length > 1;
  f.sellers.forEach((s, i) => {
    const id = sellerKey(i);
    party(id, 'seller', 'اسم البائع' + (joint ? ' ' + (i + 1) : ''), s.name);
    const [numerator, denominator] = fraction(s.share);
    shares.push({ roleId: id, numerator, denominator });
  });
  party('buyer', 'buyer', 'اسم المشتري', f.buyer.name);
  if (joint)
    shares.forEach((share, i) =>
      add(
        'share.' + share.roleId,
        'حصة البائع ' + (i + 1),
        'code',
        'الأطراف',
        share.numerator + '/' + share.denominator,
        share.roleId,
      ),
    );
  add('address', 'عنوان العقار', 'text', 'العقار', f.address, null, 'property');
  add('area', 'المساحة', 'area', 'العقار', f.area, null, 'property');
  add('titleNo', 'مرجع السند', 'code', 'العقار', f.titleNo, null, 'property');
  add('price', 'ثمن البيع', 'money', 'البيع والتسليم', f.price);
  add('delivery', 'تاريخ التسليم', 'date', 'البيع والتسليم', f.delivery, null, null, false);
  add('date', 'تاريخ التحرير', 'date', 'بيانات العقد', f.date);
  add('city', 'مدينة التحرير', 'text', 'بيانات العقد', f.city);
  const cl = (uid, title, ...bits) => ({
    uid,
    originVersionId: t.template + '.' + uid,
    lock: uid === 'review' ? 'protected' : 'open',
    align: 'justify',
    variants: {
      ar: {
        title,
        runs: bits
          .flat()
          .map((x) =>
            typeof x === 'string'
              ? x.startsWith('$')
                ? fieldRun(x.slice(1), 'initial.' + ++j)
                : textRun(x)
              : x,
          ),
      },
    },
  });
  const names = (withShare) =>
    f.sellers.flatMap((s, i) => [
      ...(i ? [' و'] : []),
      '$' + sellerKey(i),
      ...(joint && withShare ? [' بحصة ', '$share.' + sellerKey(i)] : []),
    ]);
  return withRepresentation(
    {
      format: 'actanext.cdm',
      version: 2,
      ref,
      title: { ar: 'عقد ' + t.title },
      testOnly: true,
      templateVersionId: t.template,
      roles,
      assets: [{ id: 'property', assetVersionId: 'init.property', scope: 'whole', evidenceId: null, shares }],
      fields,
      clauses: [
        cl(
          'parties',
          'أطراف العقد',
          'حُرّرت هذه المسودة بمدينة ',
          '$city',
          '، بتاريخ ',
          '$date',
          '، بين كل من:\n',
          textRun('الطرف الأول: ', true),
          names(true),
          '، ويُشار إليه فيما يلي بـ«الطرف البائع».\n',
          textRun('الطرف الثاني: ', true),
          '$buyer',
          '، ويُشار إليه فيما يلي بـ«الطرف المشتري».',
        ),
        cl(
          'purpose',
          'موضوع البيع',
          'اتّفق الطرف البائع، ',
          names(false),
          '، والطرف المشتري، ',
          '$buyer',
          '، على بيع العقار المبيّن في البند التالي وفق الشروط الواردة في هذه المسودة.',
        ),
        cl(
          'property',
          'تعيين العقار',
          'موضوع البيع ' + t.label + '، العنوان: ',
          '$address',
          '، بمساحة إجمالية قدرها ',
          '$area',
          '، حسب سند الملكية ذي المرجع ',
          '$titleNo',
          '. ' + t.special,
        ),
        cl(
          'payment',
          'الثمن وطريقة الدفع',
          'حدد الطرفان الثمن الإجمالي للبيع بمبلغ ',
          '$price',
          '. تُراجع طريقة الدفع ووسيلة إثباتها مع الطرفين قبل اعتماد الصيغة النهائية.',
        ),
        cl(
          'delivery',
          'التسليم والحيازة',
          'يسلّم الطرف البائع، ',
          names(false),
          '، العقار إلى ',
          '$buyer',
          '، في الموعد المتفق عليه. تاريخ التسليم المقترح: ',
          '$delivery',
          '.',
        ),
        cl(
          'review',
          'أحكام ختامية',
          'تُعرض هذه المسودة على الطرفين لمراجعة البيانات والشروط. هذا النص للتجربة الداخلية فقط، ولا يُعدّ عقدًا رسميًا أو إثباتًا لانتقال الملكية ولا يصلح للتوقيع.',
        ),
      ],
    },
    f,
  );
}
export function assess(d, proofs = [], checked = []) {
  const errors = [],
    notes = [],
    counts = slotCounts(d),
    by = Object.fromEntries(d.fields.map((f) => [f.id, f]));
  const error = (message, key = '', uid = '', type = 'field') => errors.push({ message, key, uid, type });
  if (!C.norm(d.title.ar)) error('أدخل عنوان العقد.', '', '', 'title');
  for (const f of d.fields) {
    const v = C.valueCheck(f);
    if (v.error) error(f.labels.ar + ' · ' + v.error, f.id);
    else if (f.kind === 'money' && v.value === '0') error('ثمن البيع يجب أن يكون أكبر من صفر.', f.id);
    if (!counts[f.id]) {
      if (f.required) error('لا يوجد موضع مستخدم لحقل «' + f.labels.ar + '».', f.id);
      else notes.push('حقل غير مستخدم: ' + f.labels.ar);
    }
  }
  if (
    by.delivery?.value &&
    by.date?.value &&
    !C.valueCheck(by.delivery).error &&
    !C.valueCheck(by.date).error &&
    by.delivery.value < by.date.value
  )
    error('موعد التسليم يسبق تاريخ التحرير.', 'delivery');
  // The displayed fractions are locked projections of the role-linked shares, never free text.
  for (const f of d.fields.filter(immutable)) {
    let seen = 0,
      valid = true;
    for (const section of d.clauses) {
      let prev = '';
      for (const r of section.variants.ar.runs) {
        if (r.type !== 'fieldRef') continue;
        if (r.key === f.id) {
          seen++;
          if (prev !== f.roleId) valid = false;
        }
        prev = r.key;
      }
    }
    if (!seen || !valid)
      error('تجب كتابة ' + f.labels.ar + ' بعد موضع اسم صاحبها مباشرةً.', f.id, 'parties', 'share');
  }
  const names = d.fields
    .filter((f) => f.roleId && f.kind === 'person' && f.value)
    .map((f) => C.label(f.value));
  if (new Set(names).size < names.length) notes.push('اسمان متطابقان: راجع هوية كل طرف وصفته، لم يُدمجا.');
  for (const s of d.clauses) {
    const { title, runs } = s.variants.ar;
    if (!C.norm(title)) error('بند دون عنوان.', '', s.uid, 'clause');
    if (!runs.some((r) => r.type === 'fieldRef' || C.norm(r.text)))
      error('متن فارغ: ' + title, '', s.uid, 'clause');
    if (runs.some((r) => r.type === 'text' && /\{\{|\}\}/.test(r.text)))
      error('علامة غير مرتبطة في ' + title + '؛ استعمل إدراج حقل.', '', s.uid, 'clause');
  }
  inspectAgents(d, by, error, notes, checked);
  for (const a of evidenceFor(d))
    if (a.required && !proofs.includes(a.key)) error('وثيقة ناقصة: ' + a.label, a.key, '', 'proof');
  return { errors, notes, ready: errors.length === 0, counts };
}
export function updateProjection(form, d) {
  const vals = Object.fromEntries(d.fields.map((f) => [f.id, f.value]));
  return {
    ...form,
    ...Object.fromEntries(
      ['date', 'city', 'price', 'address', 'area', 'titleNo', 'delivery'].map((k) => [k, vals[k]]),
    ),
    sellers: form.sellers.map((p, i) => partyProjection(p, sellerKey(i), vals)),
    buyer: partyProjection(form.buyer, 'buyer', vals),
  };
}
export function reportDiff(base, next) {
  if (!base || !next) return [];
  const out = [];
  let delta = (k, a, b, type = 'field') => {
    if (a !== b) out.push({ label: k, before: a || '—', after: b || '—', type });
  };
  delta('عنوان العقد', base.title.ar, next.title.ar);
  const ids = new Set(base.fields.concat(next.fields).map((f) => f.id));
  for (const id of ids) {
    let a = base.fields.find((f) => f.id === id),
      b = next.fields.find((f) => f.id === id);
    delta((b || a).labels.ar, a?.value, b?.value);
  }
  const asText = (x) =>
    x
      ? x.variants.ar.title +
        ' · ' +
        x.variants.ar.runs.map((r) => (r.type === 'text' ? r.text : '[' + r.key + ']')).join('')
      : '';
  for (const id of new Set(base.clauses.concat(next.clauses).map((s) => s.uid))) {
    let a = base.clauses.find((s) => s.uid === id),
      b = next.clauses.find((s) => s.uid === id);
    if (asText(a) !== asText(b))
      delta('البند: ' + (b || a).variants.ar.title, asText(a), asText(b), 'clause');
    else if (
      a.align !== b.align ||
      JSON.stringify(a.variants.ar.runs.map((r) => [r.uid, r.bold])) !==
        JSON.stringify(b.variants.ar.runs.map((r) => [r.uid, r.bold]))
    )
      delta('ضبط ' + b.variants.ar.title, 'تنسيق سابق', 'تنسيق أو مواضع جديدة', 'clause');
  }
  if (base.clauses.map((c) => c.uid).join('|') !== next.clauses.map((c) => c.uid).join('|'))
    delta(
      'ترتيب البنود',
      base.clauses.map((s) => s.variants.ar.title).join(' • '),
      next.clauses.map((s) => s.variants.ar.title).join(' • '),
      'order',
    );
  return out;
}
export { C };
