// Representation is a distinct role and a source record, never a rewrite of the principal's name.
// These gates are training assumptions, not a finding about legal validity or authority.
export const scopes = ['غير محدد', 'بيع', 'شراء', 'بيع وشراء'];
export const declarations = ['قيد التحقق', 'سارٍ حسب التصريح', 'مسحوب'];
export const emptyAgent = () => ({
  name: '',
  number: '',
  issuer: '',
  issued: '',
  expires: '',
  scope: scopes[0],
  status: declarations[0],
  registration: '',
});
export const sampleAgent = (buyer = false, company = false) => ({
  name: buyer ? 'وفاء منصوري' : 'بلال حمدي',
  number: company ? 'SIM-ENT-908' : buyer ? 'SIM-POA-572' : 'SIM-POA-351',
  issuer: 'جهة تدريبية بوهران',
  issued: '2025-02-10',
  expires: '2035-12-31',
  scope: buyer ? 'شراء' : 'بيع',
  status: declarations[1],
  registration: company ? 'SIM-RC-3102' : '',
});
export const choiceValues = (key) =>
  key.startsWith('power.scope.') ? scopes : key.startsWith('power.status.') ? declarations : null;
export const partyAt = (form, id) =>
  id === 'buyer' ? form.buyer : form.sellers[id === 'seller' ? 0 : Number(id.slice(6)) - 1];
export const representatives = (doc) => doc?.roles?.filter((r) => r.capacity === 'representative') || [];
export const principalLabel = (d, id) =>
  id === 'buyer'
    ? 'المشتري'
    : (d.roles?.filter((r) => r.role === 'seller').length ?? d.sellers?.length) > 1
      ? 'البائع ' + (id.slice(6) || '1')
      : 'البائع';
export function formAgents(form) {
  if (!form?.sellers) return [];
  return [
    ...form.sellers.map((p, i) => ({ p, id: i ? 'seller' + (i + 1) : 'seller' })),
    { p: form.buyer, id: 'buyer' },
  ].filter((x) => x.p.agent || x.p.kind === 'organization');
}
export function agentData(form, agent, check, text) {
  const x = agent ?? emptyAgent();
  check(typeof x === 'object' && !Array.isArray(x), 'راجع بيانات التمثيل.');
  const a = {};
  for (const [key, fallback] of Object.entries(emptyAgent()))
    a[key] = text(x[key] ?? fallback, key === 'issuer' ? 240 : 160);
  check(scopes.includes(a.scope) && declarations.includes(a.status), 'نطاق السند أو حالته غير معروف.');
  if (form.kind === 'person') a.registration = '';
  return a;
}
const suffix = (k, id) => 'power.' + k + '.' + id;
export function withRepresentation(doc, form) {
  const agents = formAgents(form);
  if (!agents.length) return doc;
  const runs = [];
  let next = 0;
  const t = (text, bold = false) => runs.push({ type: 'text', text, bold });
  const f = (key) =>
    runs.push({ type: 'fieldRef', uid: 'authority.' + ++next, key, format: 'display', bold: false });
  for (const { p, id } of agents) {
    const company = p.kind === 'organization',
      a = p.agent || emptyAgent(),
      key = 'agent.' + id;
    const label = principalLabel(doc, id),
      mode = company ? 'الممثّل' : 'الوكيل';
    doc.roles.find((r) => r.id === id).capacity = 'other';
    doc.roles.push({
      id: key,
      role: company ? 'manager' : 'agent',
      capacity: 'representative',
      representsRoleId: id,
      partyVersionId: 'init.' + key,
      mandateVersionId: 'init.mandate.' + id,
    });
    const field = (key, label, kind, value, required = true) =>
      doc.fields.push({
        id: key,
        labels: { ar: label },
        kind,
        group: 'تمثيل ' + principalLabel(doc, id),
        value: value ?? '',
        roleId: 'agent.' + id,
        assetId: null,
        required,
      });
    field(key, 'اسم ' + mode + ' عن ' + label, 'person', a.name);
    if (company) field(suffix('registration', id), 'مرجع قيد ' + label, 'code', a.registration);
    for (const [code, name, kind] of [
      ['number', 'مرجع السند', 'code'],
      ['issuer', 'جهة الإصدار', 'text'],
      ['issued', 'تاريخ السند', 'date'],
      ['expires', 'نهاية المدة إن وُجدت', 'date'],
      ['scope', 'نطاق التمثيل', 'code'],
      ['status', 'حالة السند المصرّح بها', 'code'],
    ])
      field(suffix(code, id), name + ' · ' + label, kind, a[code], code !== 'expires');
    if (runs.length) t('\n\n');
    t('عن ' + label + ' ', true);
    f(id);
    if (company) {
      t('، شخص معنوي بقيد ');
      f(suffix('registration', id));
    }
    t('، يحضر ' + mode + ' ');
    f(key);
    t(company ? '، وفق سند التمثيل رقم ' : '، بموجب الوكالة رقم ');
    f(suffix('number', id));
    t('، الصادر عن ');
    f(suffix('issuer', id));
    t(' بتاريخ ');
    f(suffix('issued', id));
    t('. نهاية المدة المدوّنة: ');
    f(suffix('expires', id));
    t('. النطاق: ');
    f(suffix('scope', id));
    t('. الحالة: ');
    f(suffix('status', id));
    t('.');
  }
  t('\nبيانات تمثيل تدريبية. يلزم التحقّق المستقل من أصل السند وحدوده وسريانه.');
  doc.clauses.splice(doc.clauses.length - 1, 0, {
    uid: 'authority',
    lock: 'protected',
    originVersionId: 'authority.ar.1',
    align: 'justify',
    variants: { ar: { title: 'الصفات وسندات التمثيل', runs } },
  });
  return doc;
}
export function partyProjection(p, id, values) {
  const out = { ...p, name: values[id] };
  if (p.agent) {
    const a = { ...p.agent, name: values['agent.' + id] };
    for (const k of Object.keys(emptyAgent())) if (k !== 'name') a[k] = values[suffix(k, id)] ?? '';
    out.agent = a;
  }
  return out;
}
export function representationProofs(x) {
  const data = x?.roles
    ? representatives(x).map((r) => [r.representsRoleId, r.role === 'manager'])
    : formAgents(x).map(({ id, p }) => [id, p.kind === 'organization']);
  return data.flatMap(([id, company]) => [
    {
      key: 'mandate.' + id,
      required: true,
      label: (company ? 'سند التمثيل' : 'سند الوكالة') + ' · ' + principalLabel(x, id),
    },
    ...(company
      ? [
          {
            key: 'register.' + id,
            required: true,
            label: 'إثبات قيد الشخص المعنوي · ' + principalLabel(x, id),
          },
        ]
      : []),
  ]);
}
export function inspectAgents(doc, by, error, notes, checked) {
  const reps = representatives(doc);
  for (const r of reps) {
    const id = r.representsRoleId,
      label = principalLabel(doc, id),
      need = id === 'buyer' ? 'شراء' : 'بيع';
    const v = (k) => by[suffix(k, id)]?.value || '';
    const problem = (message, k) => error(label + ' · ' + message, suffix(k, id), 'authority', 'mandate');
    if (v('status') !== declarations[1])
      problem(
        v('status') === declarations[2] ? 'السند مسحوب حسب التصريح.' : 'تحقّق من الحالة المصرح بها للسند.',
        'status',
      );
    if (![need, 'بيع وشراء'].includes(v('scope')))
      problem('النطاق المدخل لا يتضمن عملية ال' + need + '.', 'scope');
    if (v('issued') && by.date?.value && v('issued') > by.date.value)
      problem('تاريخ السند يلي تاريخ العقد.', 'issued');
    if (v('expires') && v('issued') && v('expires') < v('issued'))
      problem('نهاية المدة تسبق إصدار السند.', 'expires');
    else if (v('expires') && by.date?.value && v('expires') < by.date.value)
      problem('انتهت المدة المدوّنة قبل تاريخ العقد.', 'expires');
    if (!v('expires')) notes.push(label + ' · لا تاريخ انتهاء مدخلًا. يلزم فحص مدة السند يدويًا.');
    if (!checked.includes(id))
      error('ينتظر التمثيل عن ' + label + ' فحص المراجع لهذا الإصدار.', id, 'authority', 'verification');
  }
}
export function bindMandates(doc, space, digest, check) {
  const people = new Map(doc.roles.map((r) => [r.id, r]));
  const used = new Set();
  check(people.size === doc.roles.length, 'هوية صفة مكرّرة.');
  for (const r of representatives(doc)) {
    const id = r.representsRoleId,
      parent = people.get(id);
    check(
      parent &&
        !used.has(id) &&
        parent.capacity === 'other' &&
        ['buyer', 'seller'].includes(parent.role) &&
        !parent.representsRoleId &&
        !parent.mandateVersionId &&
        ['agent', 'manager'].includes(r.role) &&
        r.id === 'agent.' + id,
      'لا يُسمح بالتمثيل المتسلسل أو المكرّر.',
    );
    used.add(id);
    const fields = doc.fields.filter((f) => f.roleId === r.id);
    for (const f of fields) {
      const choices = choiceValues(f.id);
      if (choices) check(choices.includes(f.value), 'اختيار نطاق السند أو حالته غير صالح.');
    }
    const source = {
      space,
      principal: id,
      identity: parent.partyVersionId,
      agent: r.partyVersionId,
      kind: r.role,
      fields: fields.map((f) => [f.id, f.value]),
    };
    r.mandateVersionId = 'm.' + digest(source).slice(0, 48);
  }
  for (const r of doc.roles)
    if (r.capacity !== 'representative')
      check(
        !r.representsRoleId && !r.mandateVersionId && r.capacity === (used.has(r.id) ? 'other' : 'self'),
        'ارتباط الصفة غير صحيح.',
      );
}
export const validChecks = (f) => {
  const byRole = new Map();
  for (const c of f?.checks || [])
    if (f.act?.revisionId === c.revision && c.generation === f.generation && !byRole.has(c.role))
      byRole.set(c.role, c);
  return byRole;
};
export const checkedRoles = (f) =>
  [...validChecks(f).values()].filter((c) => c.verdict === 'verify').map((c) => c.role);
export const textBlocker = (e) => !['proof', 'verification'].includes(e.type);
