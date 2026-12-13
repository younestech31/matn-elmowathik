const { test } = require('node:test'),
  assert = require('node:assert/strict');
const fs = require('node:fs'),
  path = require('node:path');
const load = (f) => JSON.parse(fs.readFileSync(path.join(__dirname, '../fixtures/', f)));
const { upgrade, report, semanticCheck, arabicProjection } = require('../reference/upgrade.cjs');
const old = require('../reference/v1/core.js'),
  word = require('../reference/v1/docx.js');
const { simulate, bps } = require('../reference/fees.cjs');
for (const name of ['sale', 'rent', 'debt', 'blank', 'lab'])
  test(
    'UP · ' + name + ' preserves v1 Arabic run projection, field IDs and order; no guessed roles',
    () => {
      const v1 = load('v1/' + name + '.matn.json'),
        v2 = load('v2/' + name + '.cdm.json');
      const next = upgrade(v1);
      assert.deepEqual(v2, next);
      assert(report(v1).sameArabicRuns);
      assert.deepEqual(next.roles, []);
      assert.deepEqual(
        next.fields.map((f) => f.id),
        v1.document.fields.map((f) => f.id),
      );
      assert.deepEqual(
        next.clauses.map((c) => c.uid),
        v1.document.sections.map((s) => s.id),
      );
    },
  );
test('SALE · exact legacy DOCX bytes before and after the Arabic projection bridge (no new official renderer)', () => {
  const v1 = load('v1/sale.matn.json'),
    next = upgrade(v1),
    pin = old.snap(old.commit(null, v1.document, 0), 1);
  assert.deepEqual(word.make(pin), word.make({ ...pin, view: arabicProjection(next) }));
  assert.equal(report(v1).slots, 12);
});
test('ROLES · equal names do not collapse distinct role IDs or assignments', () => {
  const d = load('v2/role-demo.cdm.json');
  assert(semanticCheck(d));
  const a = d.fields[0],
    b = d.fields.at(-1);
  assert.equal(a.value, b.value);
  assert.notEqual(a.roleId, b.roleId);
  b.value = 'طرف آخر';
  let names = arabicProjection(d).sections[0].runs.filter((r) => r.key);
  assert.equal(names[0].text, a.value);
  assert.equal(names[1].text, b.value);
});
test('SEMANTICS · orphan, duplicate occurrence, cycle, unknown protected origin and unsupported lexicalization fail closed', () => {
  const fixture = () => load('v2/role-demo.cdm.json');
  let d = fixture();
  d.fields[0].roleId = 'absent';
  assert.throws(() => semanticCheck(d), /MISSING_ROLE/);
  d = fixture();
  d.clauses[0].variants.ar.runs[3].uid = 'xA';
  assert.throws(() => semanticCheck(d), /DUPLICATE_OCCURRENCE/);
  d = fixture();
  d.roles[0].capacity = d.roles[1].capacity = 'representative';
  d.roles[0].mandateVersionId = d.roles[1].mandateVersionId = 't';
  d.roles[0].representsRoleId = d.roles[1].id;
  d.roles[1].representsRoleId = d.roles[0].id;
  assert.throws(() => semanticCheck(d), /ROLE_CYCLE/);
  d = fixture();
  d.clauses[0].originVersionId = null;
  assert.throws(() => semanticCheck(d), /MISSING_ORIGIN/);
  d = fixture();
  d.clauses[0].variants.ar.runs[1].format = 'words-ar';
  assert.throws(() => semanticCheck(d), /FORMAT_KIND/);
  d = fixture();
  d.clauses[0].variants.ar.runs[1].key = 'unknown';
  assert.throws(() => semanticCheck(d), /UNBOUND_FIELD/);
});
for (const t of load('cases.json').cases)
  test('BIND ' + t.id + ' · use the source core to reconcile before conversion', () => {
    const v1 = load('v1/lab.matn.json');
    const e = t.entered.map((value, i) => ({ value, key: i < 2 ? 'name' : 'reference' }));
    const result = old.reconcile(v1.document, e);
    assert.equal(result.ok, t.id === 'A');
    if (t.id !== 'A') {
      assert.deepEqual(result.doc, v1.document);
      assert.equal(result.conflicts[0].key, 'name');
    } else {
      const c = upgrade({ ...v1, document: result.doc });
      assert.deepEqual(
        arabicProjection(c).sections.flatMap((s) => s.runs.filter((r) => r.key).map((r) => r.text)),
        [t.rendered[0], t.rendered[2], t.rendered[1], t.rendered[3]],
      );
    }
  });
test('FEE · exact subtotal, unexplained delta and blocked total when missing one price', () => {
  const q = simulate();
  assert.equal(q.subtotalMinor, '32192500');
  assert.equal(BigInt(q.subtotalMinor) - 31275000n, 917500n);
  assert.equal(q.totalMinor, null);
  assert.equal(q.status, 'BLOCKED_MISSING_UNIT_PRICE');
});
test('FEE · integer rounding, cap, floor and a hypothetical input, never a posted result', () => {
  assert.equal(bps(50n, 100n), 1n);
  assert.equal(simulate({ basisMinor: '0' }).lines.fee, '200000');
  assert.equal(simulate({ basisMinor: '9000000000' }).lines.registration, '15000000');
  assert.throws(() => simulate({ basisMinor: 8500000 }));
  const q = simulate({ unitPriceMinor: '100' });
  assert.equal(q.totalMinor, '32192600');
  assert.equal(q.status, 'SIMULATION_ONLY');
});

test('SHARES · exact fractions, whole or partial, plus mandate version and no unknown asset', () => {
  const d = load('v2/role-demo.cdm.json');
  assert(semanticCheck(d));
  const a = d.assets[0];
  a.shares[0].numerator = 2;
  assert.throws(() => semanticCheck(d), /EXCESS_SHARE/);
  a.shares[0].denominator = 0;
  assert.throws(() => semanticCheck(d), /INVALID_SHARE/);
  a.shares[0].denominator = 8;
  assert.throws(() => semanticCheck(d), /INCOMPLETE_SHARES/);
  a.scope = 'partial';
  assert(semanticCheck(d));
  d.fields[0].assetId = 'missing';
  assert.throws(() => semanticCheck(d), /MISSING_ASSET/);
  d.fields[0].assetId = null;
  d.roles[0].capacity = 'representative';
  assert.throws(() => semanticCheck(d), /INCOMPLETE_MANDATE/);
  d.roles[0].representsRoleId = 'seller.B';
  d.roles[0].mandateVersionId = 'mandate.v2';
  assert(semanticCheck(d));
});
test('UP · filter syntax from the other proposal is not assumed to be supported by Matn v1', () => {
  const v1 = load('v1/sale.matn.json');
  v1.document.sections[0].text = '{{price|words:ar}}';
  assert.throws(() => upgrade(v1), /UNSUPPORTED_MARKUP/);
  v1.document.sections[0].text = '**unbalanced';
  assert.throws(() => upgrade(v1), /UNBALANCED_MARKUP/);
});
const { digest, canonical } = require('../reference/digest.cjs');
test('AXJ · object order, NFC and line endings are stable; arrays are ordered; no floats', () => {
  const a = { z: 'e\u0301\r\nس', a: [1, 2] };
  const b = { a: [1, 2], z: 'é\nس' };
  assert.equal(digest(a), digest(b));
  assert.equal(canonical(b), '{"a":[1,2],"z":"é\\nس"}');
  b.a.reverse();
  assert.notEqual(digest(a), digest(b));
  assert.throws(() => digest({ v: 0.1 }), /INTEGER_ONLY/);
  assert.throws(() => digest({ v: '\ud800' }), /INVALID_UNICODE/);
});
test('AXJ · demo HTTP trace: strong tags, repeat receipt, one changed field but three refreshed occurrences', () => {
  const { trace: t } = load('http-flow.json');
  const a = t[0].bodyOut,
    b = t[5].bodyOut;
  assert.equal(digest(a), t[0].headersOut['X-Content-SHA256']);
  assert.equal(digest(b), t[1].bodyOut.contentSha256);
  assert.equal(t[1].headers['If-Match'], t[0].headersOut.ETag);
  assert.deepEqual(t[1], t[2]);
  assert.equal(t[3].status, 412);
  assert.equal(t[4].status, 409);
  assert.equal(t[6].status, 422);
  assert.equal(t[7].bodyOut.changed, false);
  const refs = (c) =>
    c.clauses.flatMap((z) => z.variants.ar.runs).filter((r) => r.key === 'seller');
  assert.equal(refs(a).length, 3);
  assert.deepEqual(refs(a), refs(b));
  assert.equal(refs(a)[0].uid, t[1].body.entries[0].occurrenceId);
  assert.equal(semanticCheck(b), true);
  assert.equal(ArabicSellerCount(b), 3);
  function ArabicSellerCount(d) {
    return arabicProjection(d)
      .sections.flatMap((s) => s.runs)
      .filter((r) => r.text === t[1].body.entries[0].value).length;
  }
});
