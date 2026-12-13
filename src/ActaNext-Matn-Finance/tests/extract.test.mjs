import test from 'node:test';
import assert from 'node:assert/strict';
import { createDoc, textRun, fieldRun, toPlain } from '../domain/document.mjs';
import { advancedRecipe, materialize, exampleForm, builtins, placeClause } from '../domain/studio.mjs';
import { outlineClause } from '../web/extract.mjs';
const fixture = (scenario = 'company') => createDoc(exampleForm('flat', scenario), 'ACT-2026-0015');
const make = (doc, uid) => outlineClause(doc, uid, 'flat');
const pick = (doc, id) => doc.clauses.find((c) => c.uid === id).variants.ar;
const denied = (result) => {
  assert.deepEqual(Object.keys(result), ['issue']);
  assert.ok(result.issue);
};

test('Portable proposal uses structural placeholders, not file values or identities; it can bind to a new property', () => {
  const doc = fixture();
  const unchanged = JSON.stringify(doc);
  for (const uid of ['parties', 'purpose', 'property', 'payment', 'delivery']) {
    const { recipe } = make(doc, uid);
    assert.ok(recipe);
    assert.deepEqual(Object.keys(recipe).sort(), ['category', 'kind', 'name', 'text', 'type', 'when']);
    assert.doesNotMatch(JSON.stringify(recipe), /هند|مؤسسة|بلال|3104|وهران|2026|9500000|النسيم|ACT-|\.v1/);
    const form = exampleForm();
    form.buyer.name = 'اسم ثان';
    form.sellers[0].name = 'اسم آخر';
    form.address = 'حي آخر';
    const out = toPlain(materialize(recipe, form))[0];
    const expected = toPlain(createDoc(form, 'T')).find((c) => c.uid === uid);
    assert.deepEqual(out.runs, expected.runs);
  }
  assert.equal(JSON.stringify(doc), unchanged);
});
test('Co-owner references are abstracted only for complete ordered name and share groups, independent of namesakes', () => {
  const d = fixture('joint');
  d.fields[1].value = d.fields[0].value;
  const a = make(d, 'parties').recipe,
    b = make(d, 'purpose').recipe;
  assert.match(a.text, /\{\{owners\}\}/);
  assert.match(b.text, /\{\{sellers\}\}/);
  assert.equal(a.when, 'joint');
  assert.doesNotMatch(a.text, /1\/3|2\/3|سمير|رشيد/);
  const arr = pick(d, 'parties').runs;
  arr.find((r) => r.key === 'share.seller2').key = 'share.seller';
  denied(make(d, 'parties'));
  pick(d, 'purpose').runs = [fieldRun('seller2')];
  denied(make(d, 'purpose'));
  pick(d, 'purpose').runs = [fieldRun('seller')];
  denied(make(d, 'purpose'));
});
test('Reject protected sections, edition-only and mandate-only keys, and typed pseudo-tokens instead of leaking a literal', () => {
  const d = materialize(advancedRecipe(), exampleForm('flat', 'company'), 'T');
  for (const id of ['review', 'authority', 'part.keys', 'missing']) denied(make(d, id));
  for (const run of [
    fieldRun('agent.seller'),
    fieldRun('power.number.seller'),
    textRun('{{buyer}}'),
    textRun('**2027**'),
  ]) {
    pick(d, 'purpose').runs = [run];
    denied(make(d, 'purpose'));
  }
});
test('Known values in free title or text block proposals, including split bold runs, folded Arabic and localised digits', () => {
  for (const raw of [
    'ACT-2026-0015',
    'هِنْـد مـرابط',
    'جهة تدريبية بوهران',
    'sim-ENT-٩٠٨',
    '١٠٧.٥',
    'SIM-RC-3102',
    'مؤسسة المثال للتدريب',
  ]) {
    const d = fixture();
    const p = pick(d, 'delivery');
    p.runs = [textRun('نص: ' + raw.slice(0, 3), true), textRun(raw.slice(3))];
    denied(make(d, 'delivery'));
    p.runs = [textRun('نص عام')];
    p.title = raw;
    denied(make(d, 'delivery'));
  }
});
test('Re-proposing a linked snippet keeps bold bindings and the original condition without the release or occurrence IDs', () => {
  for (const lib of builtins) {
    const form = exampleForm(
      lib.recipe.type === 'all' ? 'flat' : lib.recipe.type,
      { company: 'company', joint: 'joint', represented: 'represented' }[lib.recipe.when] || 'single',
    );
    const { doc, uid } = placeClause(createDoc(form, 'T-99'), lib, form, null);
    const res = outlineClause(doc, uid, form.type);
    assert.deepEqual(res.recipe, { ...lib.recipe, type: form.type });
  }
});
