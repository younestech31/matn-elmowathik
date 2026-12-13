/* AXJ/1 design example. Input is an already parsed and schema-checked JSON value.
   In production the raw decoder must ALSO reject duplicate keys and unsafe numbers
   before constructing an object. This is NOT JCS, a signature or evidence of time. */
'use strict';
const { createHash } = require('node:crypto');
const fail = (code) => {
  throw Error(code);
};
function canonical(data, depth = 0) {
  if (depth > 64) fail('DEPTH');
  if (data === null || typeof data === 'boolean') return String(data);
  if (typeof data === 'string') {
    if (/[\uD800-\uDFFF\uFFFE\uFFFF]/u.test(data)) fail('INVALID_UNICODE');
    return JSON.stringify(data.replace(/\r\n?/g, '\n').normalize('NFC'));
  }
  if (typeof data === 'number') {
    if (!Number.isSafeInteger(data) || Object.is(data, -0)) fail('INTEGER_ONLY');
    return String(data);
  }
  if (Array.isArray(data)) return '[' + data.map((v) => canonical(v, depth + 1)).join(',') + ']';
  if (typeof data !== 'object' || Object.getPrototypeOf(data) !== Object.prototype)
    fail('JSON_ONLY');
  const keys = Object.keys(data).sort();
  return (
    '{' +
    keys
      .map((k) => {
        if (!/^[A-Za-z][A-Za-z0-9_.-]{0,79}$/.test(k)) fail('KEY_ALPHABET');
        return JSON.stringify(k) + ':' + canonical(data[k], depth + 1);
      })
      .join(',') +
    '}'
  );
}
const digest = (data) => createHash('sha256').update(canonical(data), 'utf8').digest('hex');
module.exports = { digest, canonical };
