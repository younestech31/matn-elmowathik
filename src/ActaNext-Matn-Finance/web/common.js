import { getTemplate, C } from '../domain/document.mjs';
export const role = { writer: 'كاتب العقود', reviewer: 'مراجع مستقل', reader: 'قراءة فقط' };
export const states = {
  intake: 'وارد',
  draft: 'مسودة',
  review: 'قيد المراجعة',
  approved: 'معتمد داخليًا',
  archived: 'مؤرشف',
};
export const routes = {
  home: 'الرئيسية',
  finance: 'المصاريف والتحصيل',
  files: 'الملفات',
  review: 'المراجعات',
  parties: 'الأطراف',
  models: 'النماذج',
  archive: 'الأرشيف',
  activity: 'سجل النشاط',
  team: 'فريق المكتب',
  help: 'دليل الاستخدام',
  intake: 'فتح ملف جديد',
  file: 'الملف',
};
export const mainNav = [
  ['home', 'LayoutGrid'],
  ['files', 'Folders'],
  ['review', 'ClipboardCheck'],
  ['finance', 'Wallet'],
  ['parties', 'UsersRound'],
  ['models', 'PanelsTopLeft'],
  ['archive', 'Archive'],
];
export const auxNav = [
  ['activity', 'History'],
  ['team', 'Users'],
];
export const typeIcon = { flat: 'Building2', house: 'House', land: 'LandPlot' };
export const stateIcon = {
  intake: 'FolderInput',
  draft: 'FilePenLine',
  review: 'Clock3',
  approved: 'BadgeCheck',
  archived: 'Archive',
};
export const events = {
  FeesCalculated: ['حساب تقدير تدريبي', 'Calculator', 'blue'],
  FeesPosted: ['ترحيل التقدير التدريبي', 'ReceiptText', 'ochre'],
  PaymentLogged: ['إدخال دفعة تدريبية', 'Wallet', 'blue'],
  PaymentSettled: ['تسوية أداة دفع', 'CircleCheck', ''],
  PaymentRejected: ['رفض أداة دفع', 'CircleX', 'red'],
  PaymentReversed: ['عكس تسوية', 'RotateCcw', 'red'],
  MandateChecked: ['فحص سند التمثيل', 'ShieldCheck', ''],
  MandateRejected: ['إعادة سند للتدقيق', 'Undo2', 'red'],
  DossierCreated: ['فتح ملف جديد', 'FolderPlus', ''],
  IntakeUpdated: ['تحديث بيانات الملف', 'ClipboardPenLine', ''],
  EvidenceAdded: ['إرفاق وثيقة', 'Paperclip', 'blue'],
  EvidenceRemoved: ['سحب وثيقة', 'Paperclip', 'ochre'],
  ActCreated: ['إنشاء مسودة عقد', 'FilePlus2', ''],
  VersionSaved: ['حفظ إصدار جديد', 'FilePenLine', 'blue'],
  Restored: ['استعادة إصدار', 'History', 'blue'],
  Archived: ['أرشفة الملف', 'Archive', ''],
  Unarchived: ['إرجاع الملف من الأرشيف', 'ArchiveRestore', ''],
  Submitted: ['إرسال للمراجعة', 'Send', 'ochre'],
  Returned: ['إعادة للتعديل', 'Undo2', 'red'],
  Approved: ['اعتماد داخلي', 'BadgeCheck', ''],
  Reopened: ['إعادة فتح العقد', 'LockOpen', 'ochre'],
  CommentAdded: ['إضافة ملاحظة', 'MessageSquareText', 'violet'],
  RenderQueued: ['طلب مسودة Word', 'FileDown', 'blue'],
  WordCreated: ['تجهيز مسودة Word', 'FileCheck2', 'blue'],
  RenderFailed: ['تعذّر إخراج المسودة', 'CircleAlert', 'red'],
  MemberGranted: ['منح صلاحية', 'UserPlus', ''],
  MemberRevoked: ['سحب صلاحية', 'UserMinus', 'red'],
};
export const clone = C.clone;
export const stamp = (x) =>
  String(x || '')
    .split(/\s+/)
    .map((v) => v[0])
    .slice(0, 2)
    .join(' ');
export const sell = (f) => f.sellers?.[0]?.name || 'دون اسم';
export const fileTitle = (f) => f.document?.edition?.name || f.modelName || getTemplate(f.form.type).title;
export const people = (f) =>
  sell(f.form) +
  (f.form.sellers.length > 1 ? ' +' + (f.form.sellers.length - 1) : '') +
  ' ← ' +
  (f.form.buyer.name || 'دون اسم');
export const ar = (x) =>
  String(x ?? '')
    .toLowerCase()
    .replace(/[إأآ]/g, 'ا')
    .replace(/[ً-ٟـ]/g, '')
    .trim();
export const matches = (f, q) =>
  ar(
    [
      f.ref,
      fileTitle(f),
      ...f.form.sellers.map((p) => p.name),
      f.form.buyer.name,
      ...[...f.form.sellers, f.form.buyer].flatMap((p) =>
        p.agent ? [p.agent.name, p.agent.number, p.agent.registration] : [],
      ),
      f.form.address,
      f.form.titleNo,
      f.form.city,
    ].join(' '),
  ).includes(ar(q));
export const fmtDay = (t = new Date(), kind = 'full') =>
  new Intl.DateTimeFormat('ar-DZ-u-nu-latn', {
    timeZone: 'Africa/Algiers',
    ...(kind === 'full'
      ? { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' }
      : kind === 'time'
        ? { hour: '2-digit', minute: '2-digit', hour12: false }
        : { day: 'numeric', month: 'short', year: 'numeric' }),
  }).format(new Date(t));
export const stampTime = (t) => fmtDay(t, 'short') + '، ' + fmtDay(t, 'time');
export const age = (t, now = Date.now()) => {
  const m = Math.floor((now - new Date(t)) / 60000);
  if (m < 1) return 'الآن';
  if (m === 1) return 'منذ دقيقة';
  if (m === 2) return 'منذ دقيقتين';
  if (m < 60) return `منذ ${m} ${m < 11 ? 'دقائق' : 'دقيقة'}`;
  let h = Math.floor(m / 60);
  if (h === 1) return 'منذ ساعة';
  if (h === 2) return 'منذ ساعتين';
  if (h < 24) return `منذ ${h} ${h < 11 ? 'ساعات' : 'ساعة'}`;
  let d = Math.floor(h / 24);
  return d === 1 ? 'منذ يوم' : d === 2 ? 'منذ يومين' : d < 8 ? `منذ ${d} أيام` : fmtDay(t, 'short');
};
export const money = (value, kind = 'money') => (value ? C.format({ kind, value }) : '—');
export const key = () => globalThis.crypto?.randomUUID?.() || C.id() + '.' + C.id();
export const prettySize = (n) =>
  n < 1024 ? n + ' B' : n < 1048576 ? (n / 1024).toFixed(1) + ' KB' : (n / 1048576).toFixed(1) + ' MB';
export function download(data, label) {
  let u = URL.createObjectURL(data);
  const a = document.createElement('a');
  a.href = u;
  a.download = label;
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(u), 20000);
}
export const pin = (a) => ({ revisionId: a.revisionId || a.id, contentSha256: a.contentSha256 || a.sha });
export const session = {
  get: () => {
    try {
      return sessionStorage.getItem('ax.session') || '';
    } catch {
      return '';
    }
  },
  set: (v) => {
    try {
      if (v) sessionStorage.setItem('ax.session', v);
      else sessionStorage.removeItem('ax.session');
    } catch {}
  },
};
export const equal = (a, b) => JSON.stringify(a) === JSON.stringify(b);
export function snapshot(d) {
  return { title: clone(d.title), values: d.fields.map((f) => f.value), clauses: clone(d.clauses) };
}
export function assignSnap(d, v) {
  d.title = clone(v.title);
  d.fields.forEach((f, i) => (f.value = v.values[i]));
  d.clauses = clone(v.clauses);
}
const plainClauses = (cs) =>
  cs
    .map(
      (c) =>
        c.variants.ar.title +
        ': ' +
        c.variants.ar.runs.map((r) => (r.type === 'text' ? r.text : '[' + r.key + ']')).join(''),
    )
    .join('\n');
export function optionsFor(base, mine, theirs) {
  const out = [];
  function add(id, label, b, m, t, show = String) {
    if (equal(m, t)) return;
    const conflict = !equal(b, m) && !equal(b, t);
    out.push({
      id,
      label,
      conflict,
      choice: conflict ? '' : equal(b, m) ? 'server' : 'mine',
      mine: show(m),
      server: show(t),
      base: show(b),
    });
  }
  add('title', 'عنوان العقد', base.title.ar, mine.title.ar, theirs.title.ar);
  base.fields.forEach((f, i) =>
    add(f.id, f.labels.ar, f.value, mine.fields[i].value, theirs.fields[i].value),
  );
  add('clauses', 'البنود وترتيبها وتنسيقها', base.clauses, mine.clauses, theirs.clauses, plainClauses);
  return out;
}
