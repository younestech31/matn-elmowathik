// DZD / integers only. No amounts are converted to binary floating point.
export function stop(code, message) {
  throw Object.assign(new Error(message), { code, public: true, detail: [] });
}
export const check = (ok, code = 'BAD_MONEY', msg = 'راجع مبلغ العملية بالسنتيم.') => {
  if (!ok) stop(code, msg);
};
export function minor(s) {
  check(typeof s === 'string' && /^(0|[1-9]\d{0,17})$/.test(s));
  return BigInt(s);
}
export function bounded(n) {
  check(typeof n === 'bigint' && n >= 0n && n < 10n ** 18n, 'MONEY_RANGE', 'خرج المبلغ عن المجال المسموح.');
  return String(n);
}
export function fromDzd(v) {
  check(
    typeof v === 'string' && /^(0|[1-9]\d{0,15})(\.\d{1,2})?$/.test(v),
    'DECIMAL',
    'اكتب مبلغًا بالدينار مع منزلتين عشريتين على الأكثر.',
  );
  const [d, c = ''] = v.split('.');
  return bounded(BigInt(d) * 100n + BigInt(c.padEnd(2, '0')));
}
export function decimal(s) {
  const v = minor(s);
  return `${v / 100n}.${String(v % 100n).padStart(2, '0')}`;
}
export function displayMinor(s) {
  if (s == null) return '—';
  const [d, c] = decimal(s).split('.');
  return d.replace(/\B(?=(\d{3})+(?!\d))/g, '\u202f') + ',' + c;
}
const french = [
  'zéro',
  'un',
  'deux',
  'trois',
  'quatre',
  'cinq',
  'six',
  'sept',
  'huit',
  'neuf',
  'dix',
  'onze',
  'douze',
  'treize',
  'quatorze',
  'quinze',
  'seize',
];
const ftens = ['', '', 'vingt', 'trente', 'quarante', 'cinquante', 'soixante'];
// Only bounded groups of at most three digits are converted to Number for grammar.
function fr100(n, last) {
  if (n < 17) return french[n];
  if (n < 20) return 'dix-' + french[n - 10];
  if (n < 70)
    return ftens[Math.floor(n / 10)] + (n % 10 ? (n % 10 === 1 ? ' et ' : '-') + french[n % 10] : '');
  if (n < 80) return 'soixante' + (n === 71 ? ' et ' : '-') + fr100(n - 60, true);
  return 'quatre-vingt' + (n === 80 ? (last ? 's' : '') : '-' + fr100(n - 80, true));
}
function frGroup(n, last) {
  const c = Math.floor(n / 100),
    r = n % 100;
  return [
    c ? (c > 1 ? french[c] + ' ' : '') + 'cent' + (c > 1 && last && !r ? 's' : '') : '',
    r ? fr100(r, last) : '',
  ]
    .filter(Boolean)
    .join(' ');
}
function groups(n) {
  const parts = [];
  for (let i = 0; n > 0n; i++, n /= 1000n) if (n % 1000n) parts.unshift([Number(n % 1000n), i]);
  return parts;
}
function fr(n, unit) {
  const nums = groups(n).map(([v, i]) => {
    if (i === 1) return v === 1 ? 'mille' : frGroup(v, false) + ' mille';
    return (
      frGroup(v, true) +
      (i ? ' ' + ['', '', 'million', 'milliard', 'billion', 'billiard'][i] + (v > 1 ? 's' : '') : '')
    );
  });
  return (
    (nums.join(' ') || 'zéro') + (n > 0n && n % 1000000n === 0n ? ' de ' : ' ') + unit + (n > 1n ? 's' : '')
  );
}
const ar1 = [
  'صفر',
  'واحد',
  'اثنان',
  'ثلاثة',
  'أربعة',
  'خمسة',
  'ستة',
  'سبعة',
  'ثمانية',
  'تسعة',
  'عشرة',
  'أحد عشر',
  'اثنا عشر',
];
const ar10 = ['', '', 'عشرون', 'ثلاثون', 'أربعون', 'خمسون', 'ستون', 'سبعون', 'ثمانون', 'تسعون'];
const ar100 = [
  '',
  'مائة',
  'مائتان',
  'ثلاثمائة',
  'أربعمائة',
  'خمسمائة',
  'ستمائة',
  'سبعمائة',
  'ثمانمائة',
  'تسعمائة',
];
const scales = [
  null,
  ['ألف', 'ألفان', 'آلاف', 'ألفًا'],
  ['مليون', 'مليونان', 'ملايين', 'مليونًا'],
  ['مليار', 'ملياران', 'مليارات', 'مليارًا'],
  ['تريليون', 'تريليونان', 'تريليونات', 'تريليونًا'],
  ['كوادريليون', 'كوادريليونان', 'كوادريليونات', 'كوادريليونًا'],
];
function arSmall(n) {
  if (n <= 12) return ar1[n];
  if (n < 20) return ar1[n - 10] + ' عشر';
  return [ar1[n % 10] && n % 10 ? ar1[n % 10] : '', ar10[Math.floor(n / 10)]].filter(Boolean).join(' و');
}
// Nominative reading, masculine counted nouns, separate dinars and centimes.
function arGroup(n, u, scale, construct) {
  const c = Math.floor(n / 100),
    r = n % 100,
    parts = [];
  // 101 thousand = a hundred thousand AND a thousand, not a hundred AND a thousand.
  if (c && scale && (r === 1 || r === 2)) parts.push((c === 2 ? 'مائتا' : ar100[c]) + ' ' + u[0]);
  else if (c) parts.push(c === 2 && !r ? 'مائتا' : ar100[c]);
  if (!r) return parts.join(' و') + ' ' + u[0];
  if (r === 1 || r === 2) {
    if (scale) parts.push(r === 1 ? u[0] : construct ? u[1].slice(0, -1) : u[1]);
    else parts.push(r === 1 ? u[0] + ' واحد' : u[1] + ' اثنان');
  } else parts.push(arSmall(r) + ' ' + (r <= 10 ? u[2] : construct && scale ? u[0] : u[3]));
  return parts.join(' و');
}
function ar(n, unit) {
  if (n === 0n) return 'صفر ' + unit[0];
  const arr = groups(n),
    noRemainder = n % 1000n === 0n;
  const text = arr
    .map(([v, i], k) => arGroup(v, i ? scales[i] : unit, i, noRemainder && k === arr.length - 1))
    .join(' و');
  return text + (noRemainder ? ' ' + unit[0] : '');
}
export function moneyWords(s) {
  const v = minor(s),
    d = v / 100n,
    c = v % 100n;
  const arD = ['دينار', 'ديناران', 'دنانير', 'دينارًا'],
    arC = ['سنتيم', 'سنتيمان', 'سنتيمات', 'سنتيمًا'];
  return {
    ar: ar(d, arD) + (c ? ' و' + ar(c, arC) : ''),
    fr: fr(d, 'dinar') + (c ? ' et ' + fr(c, 'centime') : ''),
  };
}
