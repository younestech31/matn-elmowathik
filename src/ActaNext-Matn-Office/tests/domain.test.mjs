import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { handle, renderer, formData } from '../domain/authority.mjs';
import {
  C,
  blankForm,
  catalog,
  createDoc,
  toPlain,
  fieldValue,
  assess,
  fraction,
  shareError,
  reviewView,
  reportDiff,
  slotCounts,
  fieldRun,
  textRun,
} from '../domain/document.mjs';
import { digest, canonical } from '../domain/digest.cjs';
const baseForm = {
  ...blankForm(),
  sellers: [
    { name: 'اسم مشترك', kind: 'person', share: '١/٣' },
    { name: 'اسم مشترك', kind: 'person', share: '2/3' },
  ],
  buyer: { name: 'طرف ب', kind: 'person' },
  city: 'وهران',
  titleNo: 'SIM TEST',
  address: 'وسط المدينة',
  date: '2026-12-08',
  delivery: '2027-02-11',
  price: '٨ ٥٠٠ ٠٠٠,٠٠',
  area: '١١٥٫٥٠',
};
const newSale = (type = 'flat') =>
  handle({ op: 'create', space: 'act.test', ref: 'TEST-12', form: { ...baseForm, type } });
const { doc, form, sha } = newSale(),
  proof = ['sellerId', 'buyerId', 'title'];
const change = (fn, d = doc) => {
  const next = structuredClone(d);
  fn(next);
  return handle({ op: 'replace', doc: next, base: d, space: 'act.test', form });
};
const bind = (entries, clear = []) =>
  handle({ op: 'bind', base: doc, entries, clear, space: 'act.test', form });
const render = (extra = {}) =>
  handle({ op: 'render', doc, expectedRenderer: renderer, sourceSha: sha, ordinal: 11, ...extra });
const cases = JSON.parse(readFileSync(new URL('../fixtures/cases.json', import.meta.url)));
test('sale templates are distinct, well formed and pin their sources', () => {
  for (const t of catalog) {
    const r = newSale(t.id);
    assert.equal(r.doc.templateVersionId, t.template);
    assert.equal(r.doc.clauses.length, 6);
    assert.equal(assess(r.doc, proof).ready, true);
    assert.ok(toPlain(r.doc)[2].runs.some((v) => v.text.includes(t.special)));
  }
  assert.equal(new Set(handle({ op: 'meta' }).digests).size, 3);
});
test('two people with equal names have distinct roles, versions and shares', () => {
  const [s1, s2] = doc.roles;
  assert.notEqual(s1.partyVersionId, s2.partyVersionId);
  assert.deepEqual(
    doc.assets[0].shares.map((s) => s.numerator),
    [1, 2],
  );
  assert.equal(assess(doc, proof).notes.length, 1);
  assert.equal(assess(doc).errors.length, 3);
});
test('integer fraction algebra and invalid shares', () => {
  assert.equal(shareError([{ share: '1/7' }, { share: '1/7' }, { share: '5/7' }]), '');
  assert.ok(shareError([{ share: '1/7' }]));
  assert.equal(fraction('0/1'), null);
  assert.equal(fraction('3/2'), null);
  assert.equal(fraction('1/0'), null);
  assert.equal(fraction('1.0/1'), null);
  assert.throws(
    () =>
      handle({ op: 'create', form: { ...baseForm, sellers: [{ kind: 'person', name: 'أ', share: '2/3' }] } }),
    { code: 'SHARES' },
  );
});
test('Arabic digits and centimes normalized without floats', () => {
  assert.equal(form.price, '8500000');
  assert.equal(form.area, '115.5');
  assert.equal(C.valueCheck({ kind: 'money', value: '۹۹۹۹۹۹۹۹۹۹۹۹۹,۸۱' }).value, '9999999999999.81');
  assert.ok(C.valueCheck({ kind: 'money', value: '1.0001' }).error);
  assert.ok(fieldValue(doc.fields.find((f) => f.id === 'price')).endsWith(',00 دج'));
});
test('zero, invalid calendar day and reversed delivery fail readiness not draft', () => {
  for (const [id, value] of [
    ['area', '0'],
    ['price', '0.00'],
    ['date', '2026-02-29'],
    ['delivery', '2025-10-01'],
  ]) {
    const x = change((d) => (d.fields.find((f) => f.id === id).value = value));
    assert.ok(x.validation.errors.some((t) => t.key === id));
  }
});
test('A: a single non-empty proposal updates three linked occurrences not its namesake', () => {
  let a = bind([
    { key: 'seller', value: '' },
    { key: 'seller', value: 'مجرب أ' },
  ]);
  assert.equal(a.form.sellers[0].name, 'مجرب أ');
  assert.equal(a.form.sellers[1].name, 'اسم مشترك');
  assert.equal(
    toPlain(a.doc)
      .flatMap((s) => s.runs)
      .filter((x) => x.text === 'مجرب أ').length,
    3,
  );
  assert.equal(a.doc.roles[1].partyVersionId, doc.roles[1].partyVersionId);
  assert.notEqual(a.doc.roles[0].partyVersionId, doc.roles[0].partyVersionId);
});
test('B and C: order-independent conflict; no unrelated value is applied', () => {
  let list = [
    { key: 'seller', value: 'أ' },
    { key: 'titleNo', value: 'NEW' },
    { key: 'seller', value: 'ب' },
  ];
  for (let entries of [list, list.slice().reverse()])
    assert.throws(() => bind(entries), { code: 'CONFLICT' });
  assert.equal(digest(doc), sha);
  assert.equal(form.titleNo, 'SIM TEST');
});
test('matching numerics coalesce; clearing is explicit and atomic', () => {
  assert.equal(
    bind([
      { key: 'area', value: '١١٥,٥٠' },
      { key: 'area', value: '115.5' },
    ]).sha,
    sha,
  );
  assert.equal(bind([], ['seller']).form.sellers[0].name, '');
  assert.throws(() => bind([{ key: 'seller', value: 'س' }], ['seller']), { code: 'CONFLICT' });
  assert.throws(() => bind([{ key: 'area', value: 'abc' }]));
  assert.equal(bind([{ key: 'seller', value: '  ' }]).sha, sha);
});
test('reject wrong key for known slot; stable slot may move, not be reused twice', () => {
  let slot = doc.clauses[0].variants.ar.runs.find((x) => x.key === 'seller');
  assert.throws(() => bind([{ key: 'seller2', value: 'س', occurrenceId: slot.uid }]));
  assert.throws(() => change((d) => d.clauses[2].variants.ar.runs.push(slot)));
  assert.throws(() =>
    change((d) => (d.clauses[0].variants.ar.runs.find((x) => x.uid === slot.uid).key = 'buyer')),
  );
  const moved = change((d) => {
    let a = d.clauses[0].variants.ar.runs;
    a.splice(
      a.findIndex((x) => x.uid === slot.uid),
      1,
    );
    d.clauses[2].variants.ar.runs.push(slot);
  });
  assert.equal(slotCounts(moved.doc).seller, 3);
  assert.equal(moved.doc.clauses[2].variants.ar.runs.at(-1).uid, slot.uid);
});
test('a fresh slot can reference an existing field without changing party data', () => {
  const copy = change((d) => d.clauses[2].variants.ar.runs.push(fieldRun('buyer')));
  assert.equal(slotCounts(copy.doc).buyer, 4);
  assert.deepEqual(copy.doc.roles, doc.roles);
  assert.deepEqual(copy.doc.assets, doc.assets);
});
test('protected clause cannot be moved, removed, retitled or unlocked', () => {
  for (const fn of [
    (d) => d.clauses.reverse(),
    (d) => d.clauses.pop(),
    (d) => (d.clauses.at(-1).variants.ar.title = 'س'),
    (d) => (d.clauses.at(-1).lock = 'open'),
  ])
    assert.throws(() => change(fn), { code: 'LOCKED_CHANGE' });
});
test('server owns model identity, metadata, generators and field definitions', () => {
  for (const fn of [
    (d) => (d.actor = 'someone'),
    (d) => (d.ref = 'xx'),
    (d) => d.roles.reverse(),
    (d) => (d.assets[0].shares[0].numerator = 0),
    (d) => (d.testOnly = false),
    (d) => (d.fields[0].required = false),
    (d) => d.clauses[1].variants.ar.runs.push(fieldRun('unknown')),
    (d) => (d.clauses[1].uid = d.clauses[0].uid),
  ])
    assert.throws(() => change(fn));
});
test('empty text, orphan field and raw braces cannot pass review', () => {
  const x = change((d) => (d.clauses[2].variants.ar.runs = []));
  assert.ok(x.validation.errors.some((e) => e.key === 'area'));
  assert.ok(x.validation.errors.some((e) => e.uid === 'property'));
  assert.ok(
    change((d) => d.clauses[1].variants.ar.runs.push(textRun('{{seller}}'))).validation.errors.some(
      (e) => e.type === 'clause',
    ),
  );
});
test('clause move and field update diff show semantic changes', () => {
  const x = change((d) => {
    d.clauses.unshift(d.clauses.splice(1, 1)[0]);
    d.fields[0].value = 'اختبار';
  });
  assert.deepEqual(
    reportDiff(doc, x.doc).map((x) => x.type),
    ['field', 'order'],
  );
  assert.equal(toPlain(x.doc)[0].head, 'البند الأول · موضوع البيع');
});
test('normalization, key sorting, ordered arrays and integer profile', () => {
  assert.equal(digest({ a: 'e\u0301\r\n', b: 1 }), digest({ b: 1, a: 'é\n' }));
  assert.notEqual(digest([2, 1]), digest([1, 2]));
  for (let x of [-0, 1.2, Number.MAX_SAFE_INTEGER + 1, { مفتاح: 'a' }, '\ud800'])
    assert.throws(() => canonical(x));
  assert.equal(change(() => {}).sha, sha);
});
test('document transport controls and text boundaries', () => {
  assert.throws(() => change((d) => (d.fields[0].value = 'x\nzzz')));
  assert.throws(() => change((d) => (d.title.ar = '\u202eabc')));
  assert.throws(() => change((d) => (d.clauses[0].variants.ar.runs = [textRun('ب'.repeat(30001))])));
  assert.throws(() => formData({ ...baseForm, sellers: new Array(6).fill(form.sellers[0]) }));
});
test('restore rehydrates the old projection and pins under its own digest', () => {
  let a = bind([{ key: 'area', value: '133.75' }]);
  assert.notEqual(a.doc.assets[0].assetVersionId, doc.assets[0].assetVersionId);
  let r = handle({ op: 'restore', base: a.doc, doc, form: a.form, sourceSha: sha, space: 'act.test' });
  assert.equal(r.sha, sha);
  assert.deepEqual(r.form, form);
  assert.throws(() => handle({ op: 'restore', doc, sourceSha: '1', space: 'act.test', form }));
});
test('reject swapped renderer or foreign digest; draft bytes are stable, revision-specific', () => {
  assert.throws(() => render({ sourceSha: '0'.repeat(64) }));
  assert.throws(() => render({ expectedRenderer: '0'.repeat(64) }));
  assert.equal(render().sha, render().sha);
  assert.notEqual(render({ ordinal: 12 }).sha, render().sha);
  assert.ok(Buffer.from(render().data, 'base64').includes(Buffer.from(reviewView(doc).notice)));
});
test('replay recorded input vectors A/B/C on a two-key demonstration', () => {
  for (const t of cases.cases) {
    const entries = t.entered.map((value, i) => ({ value, key: i < 2 ? 'seller' : 'titleNo' }));
    if (t.id === 'A') {
      const d = bind(entries).doc,
        vals = d.fields.find((f) => f.id === 'seller').value,
        ref = d.fields.find((f) => f.id === 'titleNo').value;
      assert.deepEqual([vals, vals, ref, ref], t.rendered);
    } else assert.throws(() => bind(entries), { code: 'CONFLICT' });
  }
});
test('co-owned sale fractions are pinned projections, not arbitrary editable labels', () => {
  assert.equal(doc.fields.find((f) => f.id === 'share.seller2').value, '2/3');
  assert.throws(() => change((d) => (d.fields.find((f) => f.id === 'share.seller2').value = '1/3')), {
    code: 'SHARE_LOCK',
  });
  const bad = change((d) => {
    let v = d.clauses[0].variants.ar;
    v.runs = v.runs.filter((r) => r.key !== 'seller');
  });
  assert.ok(bad.validation.errors.some((e) => e.type === 'share'));
});
