// The parent owns only one current transfer, not a second database. No source
// files, PINs or tokens are put in a URL, browser storage or history state.
import { shallowReactive } from 'vue';
export const tools = shallowReactive({ current: null, stored: 0, reset: 0 });
let id = 0;
export function detach() {
  tools.current = null;
  tools.stored = 0;
  tools.reset++;
}
export async function canChangeIdentity(s) {
  if (tools.current || s.switching) return false;
  if (!tools.stored) return true;
  const actor = s.user?.login;
  const accept = await s.ask({
    title: 'إفراغ خزانة المستندات أولًا؟',
    body:
      'لديك ' +
      tools.stored +
      ' من الحزم المؤقتة. تغيير الحساب يفرغها. ألغِ الآن واحفظ نسخة مشفّرة من «الطباعة والمطابقة» إن أردت الاحتفاظ بها.',
    ok: 'إفراغ ومتابعة',
    danger: true,
  });
  return !!accept && s.user?.login === actor && !tools.current && !s.reauth && !s.switching && !s.busy;
}
function visible(s) {
  return s.user && !s.reader && !s.switching && !s.loading && !s.reauth && !tools.current;
}
function open(s, pkg, restore = '.docs-center') {
  if (!visible(s)) return false;
  s.drawer = false;
  s.popup = '';
  tools.current = Object.freeze({
    id: ++id,
    account: s.user.login,
    office: s.user.office,
    scope: s.scope,
    restore,
    pkg,
  });
  return true;
}
export function localTools(s) {
  if (!s.wordBusy && !s.busy) open(s, null);
}
const mime = 'application/vnd.openxmlformats-officedocument.wordprocessingml.document';
function contractFile(blob, name) {
  if (!(blob instanceof Blob) || !blob.size || blob.size > 2000000)
    throw Error('ملف Word غير صالح أو يتجاوز حد الطباعة.');
  return new File([blob], name + '.docx', { type: mime });
}
export function draft(s, blob, ref, revision, historical = false) {
  if (!visible(s) || ref !== s.file?.ref || !Number.isSafeInteger(revision)) return false;
  const doc = contractFile(blob, ref + '-r' + revision);
  return open(
    s,
    Object.freeze({ type: 'contract', key: 'contract', office: s.user.office, revision, ref, doc }),
    historical ? '.desk-version' : '.desk-draft',
  );
}
function localJson(value, name) {
  const file = new File([JSON.stringify(value, null, 2) + '\n'], name + '.json', {
    type: 'application/json',
  });
  if (!file.size || file.size > 24000000) throw Error('حجم البيانات أكبر من السعة التجريبية.');
  return file;
}
export function finance(s, file, doc, seq, kind, period = null) {
  if (!visible(s) || file.office !== s.user.office) return false;
  if (period) {
    const { row, report } = period;
    const movement = file.entries?.[seq - 1];
    if (
      s.page !== 'finance' ||
      row.seq !== seq ||
      row.actId !== file.actId ||
      row.ref !== file.ref ||
      row.sha !== movement?.sha ||
      row.receiptNo !== movement?.data.receiptNo ||
      !doc ||
      kind !== 'receipt' ||
      report.office !== file.office ||
      !report.rows.includes(row) ||
      !report.trainingOnly
    )
      throw Error('لم يتطابق صف الكشف مع الحركة المطلوبة.');
  } else if (s.page !== 'file' || s.tab !== 'money' || s.file?.ref !== file.ref || s.act?.id !== file.actId)
    return false;
  const { ref, office, ledger } = file;
  if (
    !file.trainingOnly ||
    file.schema !== 'AXF-BUNDLE/1' ||
    !ledger?.seq ||
    !!ledger.posted !== !!doc ||
    !['card', 'receipt'].includes(kind) ||
    !Number.isInteger(seq) ||
    seq < 1 ||
    seq > ledger.seq
  )
    throw Error('لم تتطابق هوية السجل مع نوع المخرج.');
  const book = localJson(file, `SIM-${office}-${ref}-ledger-${ledger.seq}`);
  const statement = period
    ? localJson(
        period.report,
        `SIM-${office}-${period.report.from}-${period.report.to}-${period.report.method}`,
      )
    : null;
  if (book.size + (doc?.size || 0) + (statement?.size || 0) > 42000000)
    throw Error('تتجاوز الملفات حد المطابقة. اختصر الفترة.');
  const key = doc ? `${kind}:${seq}` : null;
  return open(
    s,
    Object.freeze({
      type: 'finance',
      ref,
      office,
      book,
      doc: doc ? contractFile(doc, ref + '-' + kind + '-' + seq) : null,
      key,
      statement,
      statementTip: period?.report.sha ?? null,
      seal: file.sha,
      tip: ledger.last,
      revision: ledger.posted?.calculation.ordinal ?? null,
      count: ledger.seq,
    }),
    period ? '.reg-slip' : kind === 'receipt' ? `[data-origin-movement="${seq}"]` : '.desk-finance',
  );
}
