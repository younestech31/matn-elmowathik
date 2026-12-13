// Pure shared primitives. Amounts and dates that occur on a scan have no accounting authority.
import { sha256 } from '@noble/hashes/sha2.js';
import { bytesToHex, utf8ToBytes } from '@noble/hashes/utils.js';
export const sha = (v) => bytesToHex(sha256(typeof v === 'string' ? utf8ToBytes(v) : v));
export const byteString = (v) => new TextDecoder('utf-8', { fatal: true, ignoreBOM: true }).decode(v);
export const utf8 = utf8ToBytes;
export const limit = {
  bytes: 4000000,
  pages: 5,
  sourcePixels: 12000000,
  side: 1800,
  docs: 32,
  total: 24000000,
  photos: 3200000,
  photo: 950000,
  events: 52,
  tries: 4,
  words: 1600,
  text: 14000,
  archive: 92000000,
};
export const languages = ['ara+fra', 'ara', 'fra'];
export const kinds = ['property', 'deposit', 'money', 'notice', 'other'];
export const layouts = ['block', 'auto'];
export const engine = 'Tesseract 5.1.0-284-g9c08 • js-core 6.1.2 • LSTM int / AXR1';
export const isSha = (s) => typeof s === 'string' && /^[a-f0-9]{64}$/.test(s);
export const key = (s) => typeof s === 'string' && /^[A-Za-z0-9][A-Za-z0-9_.-]{0,79}$/.test(s);
export const int = (n, min, max) => Number.isSafeInteger(n) && !Object.is(n, -0) && n >= min && n <= max;
export function need(t, msg = 'لم تطابق البيانات بنية إصدار الأرشيف.', code = 'ARC_FORMAT') {
  if (!t) throw Object.assign(new Error(msg), { public: true, code });
  return t;
}
export const shape = (v, s) =>
  !!v &&
  typeof v === 'object' &&
  !Array.isArray(v) &&
  Object.keys(v).every((k) => /^[a-zA-Z][a-zA-Z0-9_.-]*$/.test(k)) &&
  Object.keys(v).sort().join(' ') === (s ? s.split(' ').sort().join(' ') : '');
export function canonical(v, depth = 0) {
  need(depth <= 32);
  if (typeof v === 'string') return JSON.stringify(v.normalize('NFC').replace(/\r\n?/g, '\n'));
  if (v === null || typeof v === 'boolean' || int(v, -Number.MAX_SAFE_INTEGER, Number.MAX_SAFE_INTEGER))
    return JSON.stringify(v);
  if (Array.isArray(v)) return '[' + v.map((x) => canonical(x, depth + 1)).join(',') + ']';
  need(
    v &&
      typeof v === 'object' &&
      Object.keys(v).every(
        (k) => /^[a-zA-Z][a-zA-Z0-9_.-]{0,79}$/.test(k) && !['constructor', 'prototype'].includes(k),
      ),
  );
  return (
    '{' +
    Object.keys(v)
      .sort()
      .map((k) => JSON.stringify(k) + ':' + canonical(v[k], depth + 1))
      .join(',') +
    '}'
  );
}
export const digest = (x) => sha(canonical(x));
export const same = (a, b) => canonical(a) === canonical(b);
export const pack64 = (bytes) => {
  let s = '';
  for (let i = 0; i < bytes.length; i += 24576) s += String.fromCharCode(...bytes.subarray(i, i + 24576));
  return btoa(s);
};
export function from64(s, cap = limit.bytes) {
  need(
    typeof s === 'string' &&
      s.length > 0 &&
      s.length % 4 === 0 &&
      s.length <= 4 * Math.ceil(cap / 3) &&
      /^[A-Za-z0-9+/]+={0,2}$/.test(s),
  );
  const str = atob(s);
  need(str.length <= cap && btoa(str) === s);
  const b = new Uint8Array(str.length);
  for (let i = 0; i < b.length; i++) b[i] = str.charCodeAt(i);
  return b;
}
export const printJson = (x) => JSON.stringify(x, null, 2) + '\n';
export const clean = (s) =>
  s
    .replace(/\r\n?/g, '\n')
    .replace(/\t/g, ' ')
    .replace(/[\p{Cf}\p{Cs}\p{Zl}\p{Zp}]|[\u0000-\u0009\u000B-\u001F\u007F-\u009F]/gu, '')
    .normalize('NFC')
    .trim();
export const goodText = (s, min, max, multi = false) =>
  typeof s === 'string' && s.length >= min && s.length <= max && s === clean(s) && (multi || !s.includes('\n'));
export const validSetting = (x) =>
  shape(x, 'lang layout turn deskew') &&
  languages.includes(x.lang) &&
  layouts.includes(x.layout) &&
  [0, 90, 180, 270].includes(x.turn) &&
  typeof x.deskew === 'boolean';
export const config = (lang = 'ara+fra') => ({ lang, layout: 'auto', turn: 0, deskew: true });
export const dataURI = (bytes, mime = 'image/jpeg') => 'data:' + mime + ';base64,' + pack64(bytes);
export const media = { png: 'image/png', jpg: 'image/jpeg', pdf: 'application/pdf' };
export function sourceSize(w, h) {
  need(
    int(w, 80, 6000) && int(h, 80, 6000) && w * h <= limit.sourcePixels,
    'الصورة خارج الحدود: من 80 إلى 6000 بكسل للضلع، و12 مليون بكسل إجمالًا.',
    'ARC_PIXELS',
  );
  return { w, h };
}
// Validate sizes *before* invoking a decoder; no extension-based guessing or execution.
export function sniff(b) {
  need(
    b instanceof Uint8Array && b.length >= 40 && b.length <= limit.bytes,
    'ملف فارغ أو أكبر من 4 ميغابايت.',
    'ARC_LENGTH',
  );
  const v = new DataView(b.buffer, b.byteOffset, b.length),
    n = (i) => v.getUint32(i),
    m = (i) => v.getUint16(i);
  if (n(0) === 0x89504e47 && n(4) === 0x0d0a1a0a && n(8) === 13 && n(12) === 0x49484452) {
    need(n(b.length - 8) === 0x49454e44, 'ملف PNG غير مكتمل.');
    let p = 8;
    while (p + 12 <= b.length) {
      need(n(p + 4) !== 0x6163544c, 'استعمل صورة ثابتة فقط.');
      p += 12 + n(p);
    }
    need(p === b.length, 'تعذّرت قراءة مقاطع الصورة.');
    return { type: 'png', ...sourceSize(n(16), n(20)) };
  }
  if (m(0) === 0xffd8 && m(b.length - 2) === 0xffd9) {
    let pos = 2;
    while (pos + 9 < b.length && b[pos] === 255) {
      while (pos < b.length && b[pos] === 255) pos++;
      need(pos + 8 < b.length);
      const tag = b[pos++];
      if ([192, 193, 194].includes(tag)) return { type: 'jpg', ...sourceSize(m(pos + 5), m(pos + 3)) };
      if (tag === 218) break;
      const len = m(pos);
      if (len < 2) break;
      pos += len;
    }
  }
  if (n(0) === 0x25504446 && b[4] === 45 && /%%EOF[\t \r\n]*$/.test(String.fromCharCode(...b.subarray(-128))))
    return { type: 'pdf' };
  need(false, 'استخدم مسحًا ثابتًا بصيغة PNG أو JPEG، أو PDF محليًا غير مشفّر.', 'ARC_TYPE');
}
export function fit(w, h, pdf = false) {
  need(
    Number.isFinite(w) &&
      Number.isFinite(h) &&
      w >= 36 &&
      h >= 36 &&
      Math.max(w, h) <= 6000 &&
      Math.max(w, h) / Math.min(w, h) <= 12,
    'أبعاد الصفحة غير مدعومة.',
  );
  let s = Math.min(limit.side / Math.max(w, h), pdf ? 2 : Math.min(2, Math.max(1, 1250 / Math.max(w, h))));
  return [Math.round(w * s), Math.round(h * s)];
}
export const errorMessage = (e, fallback = 'تعذّر إتمام العملية. راجع المدخلات وأعد المحاولة.') =>
  e?.public ? e.message : fallback;
export const textOf = (p) => p.lines.map((l) => l.map((w) => w[0]).join(' ')).join('\n');
