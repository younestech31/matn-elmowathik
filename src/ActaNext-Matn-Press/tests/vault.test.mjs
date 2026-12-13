import test from 'node:test';
import assert from 'node:assert/strict';
import { randomBytes, createDecipheriv, pbkdf2Sync } from 'node:crypto';
import { open, read } from '../tools/env.mjs';
import { nodeType } from '../tools/node-type.mjs';
import { prepare } from '../src/run.mjs';
import { sha, utf8, equal } from '../src/inputs.mjs';
import {
  append,
  totals,
  reopen,
  packedLength,
  caps,
  encryptVault,
  restoreVault,
  passwordBytes,
} from '../src/vault.mjs';
import { fold, search } from '../src/search.mjs';
import { json, axf, draft, agents, book, contract, asSource, prefix } from './factory.mjs';
const type = nodeType();
const engine = { open, render: (s, k) => prepare(s, k, type) };
const secret = 'عبارة مؤقتة ' + randomBytes(14).toString('hex');
const plan = json('examples/plan.json');
const add = (items, raw, selection, office = 'oran') => {
  const s = open(raw);
  const out = engine.render(s, selection || s.defaultKey);
  return append(items, office, raw, s, out);
};
const fault = (f, key) => assert.throws(f, (x) => x.press === key, key);
const refuses = (f, key) => assert.rejects(f, (x) => x.press === key, key);
const sample = plan.records.reduce((a, d) => add(a, read('examples/' + d.source), d.selection), []);
const pin = 'dff46dbc495b2d1d2edd67d721ab4eb00f933e422b93857d69db76a358328619';
const first = sample.slice(0, 1);
test('Six-item archive: ordered anchors, explicit scope and no implied approval', () => {
  assert.deepEqual(totals(sample), { count: 6, office: 'oran', seal: pin, pages: 10, documents: 9 });
  assert.deepEqual(totals([]), { count: 0, office: null, seal: null, pages: 0, documents: 0 });
  assert.deepEqual(
    sample.map((e) => e.meta.scope),
    ['axf', 'assigned', 'axf', 'axf', 'axf', 'assigned'],
  );
  for (const [i, e] of sample.entries()) {
    const { hash, ...parts } = e.meta;
    assert.equal(hash, sha(JSON.stringify(parts)));
    assert.equal(parts.no, 1 + i);
    assert.equal(parts.previous, sample[i - 1]?.meta.hash || null);
    const { out, s } = reopen(e, engine);
    assert.equal(s.sourceSha, parts.source);
    assert.equal(out.trace.pdf.sha256, parts.pdf);
    assert.equal(sha(out.bundle()), parts.zip);
    assert.ok(equal(out.bundle(), e.zip));
  }
  assert.equal(packedLength(sample), 2714027);
});
test('Fold only the search copy, including French accents, Arabic hamza, vowels, tatweel and both numeral sets', () => {
  assert.equal(fold('إثبات'), fold('اثْبــات'));
  assert.equal(fold('Reçu à RÉGLER'), fold('recu a regler'));
  assert.equal(fold('۱۲\u202f٥٠٠\u202f٠٠٠,٠٠'), fold('12500000,00'));
  assert.equal(search(sample, 'التمثيل').length, 1);
  assert.equal(search(sample, '٦٠٠٠').length, 4);
  assert.equal(search(sample, '', 'finance').length, 4);
  assert.equal(search(sample, '', 'contract').length, 2);
  assert.equal(search(sample, 'SIM-933/2026-A')[0].entry.meta.no, 2);
  assert.deepEqual(
    search(sample, 'CONTREPASSATION').map((x) => x.entry.meta.no),
    [4, 1],
  );
  assert.equal(search(sample, 'Contrepassation').at(-1).document, 2);
  assert.equal(search(sample, 'SIM-POA-572', 'finance').length, 0);
  assert.ok(search(sample, '12500000,00')[0].sample.includes('12\u202f500\u202f000,00'));
  assert.equal(search(sample, 'fp-oran-act-2026-0014-10')[0].entry.meta.no, 3);
});
test('Refuse duplicate selections, divergent ledgers and conflicting Word revision; no overwrite', () => {
  fault(() => add(sample, read(axf), 'receipt:11'), 'VAULT_DUPLICATE');
  fault(() => add(sample, read(agents)), 'VAULT_DUPLICATE');
  fault(() => add(sample, read('tests/data/office/download-r2.docx')), 'VAULT_CONFLICT');
  fault(() => add(sample, read('tests/data/office/finance-local-bundle.json')), 'VAULT_FORK');
  assert.equal(totals(sample).seal, pin);
});
test('Extension of an existing journal is allowed, but not a duplicate historic print taken from a longer source', () => {
  let a = add([], asSource(prefix(10)), 'receipt:10');
  a = add(a, read(axf), 'receipt:11');
  assert.equal(a.length, 2);
  fault(() => add(a, read(axf), 'receipt:10'), 'VAULT_DUPLICATE');
  const two = add(add([], asSource(prefix(10)), 'collection'), read(axf), 'collection');
  assert.deepEqual(
    two.map((e) => e.meta.identity),
    ['collection:10', 'collection:11'],
  );
});
test('Office assignment cannot override the journal; second office and undeclared draft office refused', () => {
  fault(() => add([], read(axf), 'collection', 'tlemcen'), 'VAULT_OFFICE');
  fault(() => add(sample, read(draft), 'contract', 'tlemcen'), 'VAULT_OFFICE');
  fault(() => add([], read(draft), 'contract', ''), 'VAULT_OFFICE');
  const a = add([], asSource(book({ cash: 1 })), null, 'tlemcen');
  assert.equal(totals(a).office, 'tlemcen');
  assert.equal(add(a, read(agents), null, 'tlemcen').length, 2);
  fault(() => add(a, read(axf), 'collection'), 'VAULT_OFFICE');
});
test('Enforce member, total-page and byte ceilings and guard against a mismatched input', () => {
  const r = read(draft),
    s = open(r),
    v = engine.render(s, 'contract');
  fault(() => append(Array(caps.count).fill(first[0]), 'oran', r, s, v), 'VAULT_COUNT');
  fault(() => append([first[0]], 'oran', read(agents), s, v), 'VAULT_SOURCE');
  fault(() => append([], 'oran', new Uint8Array(caps.source + 1), s, v), 'VAULT_SIZE');
  const snapshot = add([], contract({ body: 'سطر تجريبي\n'.repeat(855) }));
  assert.ok(snapshot[0].meta.pages > 32);
  fault(
    () => add(snapshot, contract({ ref: 'ACT-2026-0700', body: 'فحص إضافي\n'.repeat(840) })),
    'VAULT_PAGES',
  );
});
test('Backup always encrypts original inputs as well as output ZIPs; fresh salt, IV and ciphertext per save', async () => {
  const a = await encryptVault(first, secret),
    b = await encryptVault(first, secret);
  assert.equal(a.length, packedLength(first));
  assert.notEqual(sha(a), sha(b));
  assert.equal(utf8(a.slice(0, 8)), 'AXV1\r\n\x1a\n');
  assert.ok(!equal(a.slice(8, 24), b.slice(8, 24)));
  assert.ok(!equal(a.slice(24, 36), b.slice(24, 36)));
  for (const s of [secret, 'ACT-2026-0014', 'AXF-BUNDLE/1', first[0].meta.hash, 'تجريبي', 'trace.json'])
    assert.ok(!Buffer.from(a).includes(s));
  // Independent Node crypto API interpretation of the documented sealed format.
  const key = pbkdf2Sync(secret, a.slice(8, 24), 600000, 32, 'sha256');
  const decipher = createDecipheriv('aes-256-gcm', key, a.slice(24, 36));
  decipher.setAAD(a.slice(0, 36));
  decipher.setAuthTag(a.slice(-16));
  const m = Buffer.concat([decipher.update(a.slice(36, -16)), decipher.final()]);
  let i = 0;
  function take() {
    const n = m.readUInt32BE(i);
    i += 4;
    const d = m.subarray(i, i + n);
    i += n;
    return d;
  }
  const head = JSON.parse(utf8(take()));
  assert.equal(head.seal, totals(first).seal);
  assert.equal(head.schema, 'AXV/1');
  assert.deepEqual(JSON.parse(utf8(take())), first[0].meta);
  assert.ok(equal(take(), read(axf)));
  assert.ok(equal(take(), first[0].zip));
  assert.equal(i, m.length);
});
test('Full restore replays each source, including two original Word documents, and rebuilds the searchable index', async () => {
  const encrypted = await encryptVault(sample, secret);
  const progress = [];
  const restored = await restoreVault(encrypted, secret, engine, {
    pin,
    progress: (a, b) => progress.push([a, b]),
  });
  assert.deepEqual(totals(restored), totals(sample));
  assert.deepEqual(progress, [
    [1, 6],
    [2, 6],
    [3, 6],
    [4, 6],
    [5, 6],
    [6, 6],
  ]);
  assert.deepEqual(
    restored.map((k) => sha(k.zip)),
    sample.map((k) => k.meta.zip),
  );
  assert.equal(search(restored, 'سندات التمثيل')[0].entry.meta.no, 6);
});
test('Wrong secret, changed salt/IV/content/tag, truncation and older but valid ciphertext fail closed when pinned', async () => {
  const b = await encryptVault(first, secret);
  await refuses(() => restoreVault(b, secret + 'x', engine), 'VAULT_AUTH');
  for (const offset of [8, 28, 71, b.length - 1]) {
    const copy = b.slice();
    copy[offset] ^= 8;
    await refuses(() => restoreVault(copy, secret, engine), 'VAULT_AUTH');
  }
  await refuses(() => restoreVault(b.slice(0, -5), secret, engine), 'VAULT_AUTH');
  await refuses(() => restoreVault(b, secret, engine, { pin }), 'VAULT_PIN');
  assert.equal((await restoreVault(b, secret, engine)).length, 1);
});
test('Logical integrity is checked even for a decryptable file; a bad last pack cannot yield a partial restore', async () => {
  const z = sample.slice(0, 2).map((e) => ({ ...e, zip: e.zip.slice() }));
  z[1].zip[250] ^= 1;
  const a = await encryptVault(z, secret);
  const progress = [];
  await refuses(
    () => restoreVault(a, secret, engine, { progress: (i) => progress.push(i) }),
    'VAULT_DAMAGED',
  );
  assert.deepEqual(progress, [1, 2]);
  fault(() => reopen(z[1], engine), 'VAULT_DAMAGED');
  const reordered = await encryptVault([sample[1], sample[0]], secret);
  await refuses(() => restoreVault(reordered, secret, engine), 'VAULT_DAMAGED');
});
test('No plaintext fallback: password syntax, WebCrypto, archive length, magic, pin and count are mandatory checks', async () => {
  assert.ok(equal(passwordBytes('preuve française 2026'), passwordBytes('preuve franc\u0327aise 2026')));
  for (const v of [
    'pass',
    ' '.repeat(30),
    'a'.repeat(129),
    'a'.repeat(12) + '\u200f',
    'a'.repeat(12) + '\n',
    null,
  ])
    fault(() => passwordBytes(v), 'VAULT_PASSWORD');
  await refuses(() => encryptVault(first, secret, {}), 'VAULT_CRYPTO');
  await refuses(() => encryptVault([], secret), 'VAULT_COUNT');
  await refuses(() => restoreVault(new Uint8Array(22), secret, engine), 'VAULT_SIZE');
  await refuses(() => restoreVault(new Uint8Array(100), secret, engine), 'VAULT_FORMAT');
  await refuses(() => restoreVault(new Uint8Array(100), secret, engine, { pin: 'bad' }), 'VAULT_PIN');
});
