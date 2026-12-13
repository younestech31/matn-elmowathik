// AXR device and PostgreSQL backups use different magic values and KDF domains.
// Encrypted, NOT signed. Do not restore files of unknown origin or from a third party.
import { need, utf8, byteString, limit } from './base.mjs';
const magic = { device: 'AXR1-DEV', postgres: 'AXR1-PG!' };
const bodyLimit = (type) => (type === 'device' ? limit.archive : 160000000);
export const iterations = 600000;
export const cryptoOK = () =>
  typeof globalThis.crypto?.subtle?.deriveKey === 'function' &&
  typeof globalThis.crypto?.getRandomValues === 'function';
export function password(s) {
  need(typeof s === 'string', 'عبارة المرور مطلوبة.');
  let p = s.normalize('NFC');
  need(
    p === p.trim() &&
      Array.from(p).length >= 12 &&
      Array.from(p).length <= 128 &&
      !/[\p{C}\p{Zl}\p{Zp}]/u.test(p),
    'اختر عبارة من 12 إلى 128 حرفًا دون مسافات طرفية أو حروف مخفية.',
    'ARC_PASSWORD',
  );
  return p;
}
function available(type) {
  need(
    Object.hasOwn(magic, type) && cryptoOK(),
    'التشفير غير متاح هنا. افتح الملف على جهازك بمتصفح حديث.',
    'ARC_CRYPTO',
  );
}
async function key(phrase, header, usage) {
  let secret = utf8(password(phrase));
  let input;
  try {
    input = await crypto.subtle.importKey('raw', secret, 'PBKDF2', false, ['deriveKey']);
  } finally {
    secret.fill(0);
  }
  return crypto.subtle.deriveKey(
    { name: 'PBKDF2', salt: header.slice(0, 24), iterations, hash: 'SHA-256' },
    input,
    { name: 'AES-GCM', length: 256 },
    false,
    [usage],
  );
}
const options = (header) => ({
  name: 'AES-GCM',
  iv: header.slice(24, 36),
  additionalData: header,
  tagLength: 128,
});
export async function seal(type, plain, phrase) {
  available(type);
  need(
    plain instanceof Uint8Array && plain.length > 0 && plain.length <= bodyLimit(type),
    'النسخة أكبر من السعة المسموحة.',
    'ARC_LENGTH',
  );
  let header = new Uint8Array(40);
  header.set(utf8(magic[type]));
  crypto.getRandomValues(header.subarray(8, 36));
  new DataView(header.buffer).setUint32(36, plain.length);
  const enc = await crypto.subtle.encrypt(options(header), await key(phrase, header, 'encrypt'), plain);
  const buf = new Uint8Array(40 + enc.byteLength);
  buf.set(header);
  buf.set(new Uint8Array(enc), 40);
  return buf;
}
export function validEnvelope(type, data) {
  return (
    Object.hasOwn(magic, type) &&
    data instanceof Uint8Array &&
    data.length > 56 &&
    data.length <= bodyLimit(type) + 56 &&
    utf8(magic[type]).every((n, i) => n === data[i]) &&
    new DataView(data.buffer, data.byteOffset, data.length).getUint32(36) === data.length - 56
  );
}
export async function open(type, cipher, phrase) {
  available(type);
  need(validEnvelope(type, cipher), 'النسخة ناقصة أو ليست من هذه الأداة.', 'ARC_ENVELOPE');
  const header = new Uint8Array(cipher.subarray(0, 40));
  const secret = await key(phrase, header, 'decrypt');
  try {
    return new Uint8Array(await crypto.subtle.decrypt(options(header), secret, cipher.subarray(40)));
  } catch {
    need(false, 'لم ينجح التحقق. راجع عبارة المرور وسلامة الملف.', 'ARC_DECRYPT');
  }
}
export function jsonStrict(data) {
  const s = byteString(data);
  const value = JSON.parse(s);
  need(JSON.stringify(value) === s, 'يجب أن يطابق المحتوى تنسيق النسخة بدقّة.');
  return value;
}
