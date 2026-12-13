import { digits } from '../domain/document.mjs';
import { fromDzd, decimal, minor, displayMinor } from '../domain/amount.mjs';
import { download } from './common';
export const payMethods = {
  cash: ['نقدًا', 'Banknote'],
  cheque: ['صك', 'NotebookPen'],
  transfer: ['تحويل', 'Landmark'],
};
export const movements = { pay: 'إدخال الدفعة', settle: 'تسوية', reject: 'رفض', reverse: 'عكس التسوية' };
export const paymentStates = { cleared: 'مسوّاة', pending: 'معلّقة', rejected: 'مرفوضة', reversed: 'معكوسة' };
export const summands = [
  ['paid', 'المسدّد', 'green'],
  ['pending', 'المعلّق', 'gold'],
  ['available', 'متاح للتحصيل', 'frost'],
];
export const badges = { ready: 'دون ترحيل', settled: 'مسدّد', pending: 'معلّق', open: 'مفتوح' };
export const badgeOf = (f) =>
  !f?.posted ? 'ready' : f.pending ? 'pending' : f.amounts.outstanding === '0' ? 'settled' : 'open';
export const day = (date = Date.now()) =>
  new Intl.DateTimeFormat('sv-SE', { timeZone: 'Africa/Algiers' }).format(new Date(date));
export function parseAmount(text) {
  let v = digits(String(text)).replace(/[,٫]/g, '.');
  if (/^\d{1,3}([ \u00a0\u202f٬]\d{3})+(\.\d+)?$/.test(v)) v = v.replace(/[ \u00a0\u202f٬]/g, '');
  try {
    return fromDzd(v.replace(/^0+(?=\d)/, ''));
  } catch {
    return null;
  }
}
export const fmt = (s) => {
  if (s == null) return '—';
  if (s.length <= 18) return displayMinor(s);
  // A dashboard can aggregate many independent, bounded ledgers.
  return (BigInt(s) / 100n).toString().replace(/\B(?=(\d{3})+(?!\d))/g, '\u202f') + ',' + s.slice(-2);
};
export function sums(rows, part = 'amounts') {
  return Object.fromEntries(
    ['paid', 'pending', 'available', 'outstanding', 'total'].map((k) => [
      k,
      String(rows.reduce((n, r) => n + minor(r.state?.[part]?.[k] || '0'), 0n)),
    ]),
  );
}
export const pct = (a, t) =>
  t === '0' ? 0 : Number((BigInt(a) * 10000n + BigInt(t) / 2n) / BigInt(t)) / 100;
export const exportJson = (d, id) =>
  download(new Blob([JSON.stringify(d, null, 2) + '\n'], { type: 'application/json' }), id + '.json');
export function saveTable(rows, office) {
  // No arbitrary text from forms, only generated file references, status and exact numeric fields.
  const data = [
    [
      'training_only',
      'office',
      'file',
      'state',
      'total_DZD',
      'cleared_DZD',
      'pending_DZD',
      'outstanding_DZD',
      'available_DZD',
      'office_open_DZD',
      'third_open_DZD',
    ],
    ...rows.map(({ f, state, badge }) => [
      'SIMULATION',
      office,
      f.ref,
      badge,
      ...['total', 'paid', 'pending', 'outstanding', 'available'].map((k) =>
        state?.posted ? decimal(state.amounts[k]) : '',
      ),
      ...['office', 'third'].map((k) => (state?.posted ? decimal(state[k].outstanding) : '')),
    ]),
  ];
  download(
    new Blob(
      [
        '\uFEFF' +
          data.map((row) => row.map((x) => '"' + x.replaceAll('"', '""') + '"').join(';')).join('\r\n') +
          '\r\n',
      ],
      { type: 'text/csv;charset=utf-8' },
    ),
    'ActaNext-SIM-' + office + '-' + day() + '.csv',
  );
}
export const rateText = (bps) => String(bps / 100).replace('.', ',') + '%';
export const formula = (l) => {
  if (l.op === 'flat') return 'مبلغ ثابت';
  if (l.op === 'units')
    return l.price === null ? 'سعر الوحدة غير محدّد' : l.units + ' × ' + fmt(l.price) + ' دج';
  const caption =
    l.op === 'progressive'
      ? l.tiers.map((t) => rateText(t.bps)).join(' ثم ')
      : rateText(l.bps) + (l.basis === 'fee' ? ' من الأتعاب' : ' من الثمن');
  return caption + (l.limit === 'floor' ? ' · الحد الأدنى' : l.limit === 'cap' ? ' · السقف' : '');
};
