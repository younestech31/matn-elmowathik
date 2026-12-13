import { check, minor } from './amount.mjs';
import { exact, validDay } from './tariffs.mjs';
const zone = 'Africa/Algiers';
const date = new Intl.DateTimeFormat('sv-SE', { timeZone: zone });
export const officeDay = (at) => date.format(new Date(at));
export const range = (body) => {
  check(
    exact(body, ['from', 'to', 'method']) &&
      validDay(body.from) &&
      validDay(body.to) &&
      body.from >= '2000-01-01' &&
      body.to < '2100-01-01' &&
      body.from <= body.to &&
      Date.parse(body.to) - Date.parse(body.from) <= 365 * 86400000 &&
      ['all', 'cash', 'cheque', 'transfer'].includes(body.method),
    'PERIOD',
    'اختر فترة صحيحة لا تتجاوز 366 يومًا ووسيلة دفع معروفة.',
  );
  return body;
};
export function register({ body, entries, office }, digest) {
  const { from, to, method } = range(body);
  const rows = [];
  let gross = 0n,
    undo = 0n,
    study = 0n,
    third = 0n;
  const seen = new Set();
  for (const { dossier, entry } of entries) {
    const { sha, ...rest } = entry;
    check(
      entry.office === office && sha === digest(rest),
      'LEDGER_MISMATCH',
      'توقّف الاستخراج لعدم تطابق بصمة الحركة.',
    );
    const d = entry.data,
      day = officeDay(entry.at);
    if (day < from || day > to || !d.receiptNo || (method !== 'all' && method !== d.method)) continue;
    const reverse = d.state === 'reversed',
      sign = reverse ? -1n : 1n;
    check(
      !seen.has(d.receiptNo) &&
        ['cleared', 'reversed'].includes(d.state) &&
        d.delta === String(sign * minor(d.amountMinor)) &&
        minor(d.amountMinor) === minor(d.officeMinor) + minor(d.thirdMinor),
      'LEDGER_MISMATCH',
      'الحركة لا تطابق توزيع التحصيل.',
    );
    seen.add(d.receiptNo);
    check(seen.size <= 2000, 'PERIOD_LIMIT', 'الفترة تتضمن أكثر من 2000 تسوية. اختر فترة أقصر.');
    const a = minor(d.officeMinor) * sign,
      b = minor(d.thirdMinor) * sign;
    study += a;
    third += b;
    if (reverse) undo += minor(d.amountMinor);
    else gross += minor(d.amountMinor);
    rows.push({
      dossier,
      ref: entry.ref,
      actId: entry.actId,
      day,
      at: entry.at,
      seq: entry.seq,
      by: entry.by,
      method: d.method,
      receiptNo: d.receiptNo,
      against: d.against,
      amount: d.delta,
      officeMinor: String(a),
      thirdMinor: String(b),
      sha,
    });
  }
  rows.sort(
    (x, y) =>
      Date.parse(y.at) - Date.parse(x.at) || (x.ref === y.ref ? y.seq - x.seq : x.ref < y.ref ? 1 : -1),
  );
  const sums = {
    gross: String(gross),
    reversed: String(undo),
    net: String(gross - undo),
    office: String(study),
    third: String(third),
  };
  const statement = { trainingOnly: true, currency: 'DZD', office, zone, from, to, method, rows, sums };
  return { ...statement, sha: digest(statement) };
}
