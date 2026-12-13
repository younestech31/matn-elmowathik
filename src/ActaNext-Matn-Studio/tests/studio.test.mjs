import test from 'node:test';
import assert from 'node:assert/strict';
import { handle, formData, renderer } from '../domain/authority.mjs';
import { assess, reviewView, evidenceFor, slotCounts, catalog } from '../domain/document.mjs';
import {
  builtins,
  canUse,
  exampleForm,
  materialize,
  lintRecipe,
  recipeDiff,
  advancedRecipe,
  newRecipe,
  recipeData,
  asSection,
  latestReleases,
} from '../domain/studio.mjs';
import { sampleAgent, representatives, checkedRoles, formAgents } from '../domain/mandates.mjs';
const office = 'oran',
  space = 'office.act',
  id = 'st_1234office';
const writer = { id: 'w', duty: 'writer' },
  reviewer = { id: 'v', duty: 'reviewer' };
const change = (c, action, extra = {}, actor = ['publish', 'return'].includes(action) ? reviewer : writer) =>
  handle({
    op: 'studioWrite',
    studio: {
      space: office,
      current: c,
      id,
      at: '2026-12-12T10:35:25Z',
      actor,
      input: { action, expected: c?.seq || 0, eventSha: c?.eventSha, ...extra },
      command: 'cmd.' + (c?.seq || 0),
    },
  });
const save = (c, recipe) => change(c, 'save', { recipe }).entry;
const release = (draft) => change(change(draft, 'submit').entry, 'publish').entry;
const start = (form, release) =>
  handle({
    op: 'create',
    space,
    ref: 'T-1',
    office,
    form: release ? { ...form, chosen: release.releaseId } : form,
    release,
  });
const edit = (r, fn) => {
  const doc = structuredClone(r.doc);
  fn(doc);
  return handle({ op: 'replace', base: r.doc, space, form: r.form, doc });
};
const fill = (r, values) =>
  handle({
    op: 'bind',
    base: r.doc,
    space,
    form: r.form,
    entries: Object.entries(values).map(([key, value]) => ({ key, value })),
  });
const add = (r, libraryId, afterUid = null) =>
  handle({ op: 'insertLibrary', base: r.doc, space, office, form: r.form, libraryId, afterUid });
const evidence = (d) =>
  evidenceFor(d)
    .filter((e) => e.required)
    .map((e) => e.key);
const refs = (c) => c.variants.ar.runs.filter((r) => r.type === 'fieldRef');
const makeWord = ({ doc, sha }) =>
  handle({ op: 'render', doc, sourceSha: sha, ordinal: 1, expectedRenderer: renderer }).data;
const sample = advancedRecipe(),
  pub = release(save(null, sample)),
  plain = exampleForm(),
  company = exampleForm('flat', 'company');
const represented = start(company, pub);
test('3 property classes × 4 capacity scenarios: released templates always expand into distinct typed field references', () => {
  for (const type of catalog.map((t) => t.id))
    for (const scenario of ['single', 'joint', 'represented', 'company']) {
      const r = newRecipe(type),
        form = exampleForm(type, scenario);
      const { doc } = start(form, release(save(null, r)));
      const ids = doc.clauses.flatMap(refs).map((f) => f.uid);
      assert.equal(ids.length, new Set(ids).size);
      assert(
        assess(
          doc,
          evidence(doc),
          formAgents(form).map((x) => x.id),
        ).ready,
      );
      assert(!JSON.stringify(reviewView(doc)).includes('{{'));
      assert.equal(doc.assets[0].shares.length, form.sellers.length);
    }
});
test('Unfinished recipes may be drafts only; no markup, broken braces, unsupported condition, missing required core token or unbalanced bold', () => {
  for (const value of ['{{unknown}}', '{{buyer}', '<a>رابط</a>', '**سطر', '', 'متن بلا رابط']) {
    const r = newRecipe();
    r.clauses[0].text = value;
    const d = save(null, r);
    assert(lintRecipe(r).length);
    assert.throws(() => change(d, 'submit'));
  }
  const r = newRecipe();
  r.clauses[0].when = 'company';
  assert(lintRecipe(r).length);
  r.clauses[0].when = 'eval';
  assert.throws(() => save(null, r));
  for (const v of [
    null,
    {},
    { kind: 'template' },
    { ...sample, fields: [null] },
    { ...sample, name: '\u202e' },
  ])
    assert.throws(() => recipeData(v));
});
test('Extra fields: reserved ids, duplicate labels, duplicate keys and fields used only in conditional sections are rejected', () => {
  let r = advancedRecipe();
  r.fields[0].key = 'price';
  assert.throws(() => save(null, r));
  r = advancedRecipe();
  r.fields[0].key = r.fields[1].key;
  assert.throws(() => save(null, r));
  r = advancedRecipe();
  r.fields[0].label = 'عنوان العقار';
  assert(lintRecipe(r).length);
  r = advancedRecipe();
  r.clauses[5].when = 'joint';
  assert(lintRecipe(r).length);
  r = advancedRecipe();
  r.clauses.push({ ...r.clauses[5] });
  assert.throws(() => save(null, r));
});
test('Independent publishing: author only, compare seq and event digest, no-op does not grow journal; reason mandatory for return', () => {
  const d = save(null, sample);
  assert.equal(change(d, 'save', { recipe: sample }).changed, false);
  for (const actor of [reviewer, { ...writer, id: 'w2' }, { ...writer, duty: 'reader' }])
    assert.throws(() => change(d, 'submit', {}, actor), { code: 'DENIED' });
  for (const extra of [{ expected: 5 }, { eventSha: 'bad' }])
    assert.throws(() => change(d, 'submit', extra), { code: 'STUDIO_STALE' });
  const pending = change(d, 'submit').entry;
  assert.throws(() => change(pending, 'return'));
  assert.throws(() => change(pending, 'publish', { recipe: sample }));
  assert.throws(() => change(pending, 'publish', {}, { ...reviewer, id: writer.id }), { code: 'DENIED' });
  const back = change(pending, 'return', { reason: 'مطابقة حقل التسليم' }).entry;
  assert.equal(back.state, 'draft');
  assert.equal(back.previous, pending.eventSha);
});
test('Immutable V1 execution after V2 publication: old content, role links, SHA-256, conditional text and DOCX bytes unchanged', () => {
  const old = fill(represented, { 'extra.keys': '٣' }),
    revised = change(pub, 'revise').entry;
  assert.throws(() => change(revised, 'submit'));
  const updated = structuredClone(sample);
  updated.clauses[5].text += ' إضافة جديدة.';
  const second = release(save(revised, updated));
  assert.equal(second.version, '1.1.0');
  assert.notEqual(second.sourceSha, pub.sourceSha);
  assert.equal(recipeDiff(sample, updated).length, 1);
  assert.deepEqual(latestReleases({ releases: [pub, second] }, 'template'), [second]);
  const newer = fill(start(company, second), { 'extra.keys': '3' });
  assert.notEqual(old.sha, newer.sha);
  assert.notEqual(makeWord(newer), makeWord(old));
  const again = fill(start(company, pub), { 'extra.keys': '3' });
  assert.deepEqual(again, old);
  assert.equal(makeWord(again), makeWord(old));
});
test('Publication is bound to a single office, exact snapshot and renderer profile', () => {
  const altered = structuredClone(pub);
  altered.recipe.name += ' معدل';
  assert.throws(() => start(company, altered));
  assert.throws(() => handle({ op: 'studioVerify', office: 'tlemcen', release: pub }));
  assert.throws(() => start(exampleForm('land'), pub));
  assert.throws(() => start({ ...plain, chosen: pub.releaseId }));
  assert.throws(() => start({ ...plain, chosen: 'untrusted' }));
});
test('Template overrides: mandatory delivery, mandatory plan, typed integer and conditional representation; fractional value blocked', () => {
  const { doc } = start({ ...plain, delivery: '' }, pub);
  assert(!doc.clauses.some((c) => c.uid === 'part.representation'));
  assert(represented.doc.clauses.some((c) => c.uid === 'part.representation'));
  assert.deepEqual(
    assess(doc)
      .errors.filter((e) => e.type === 'field')
      .map((e) => e.key),
    ['delivery', 'extra.keys'],
  );
  assert.throws(() => fill(represented, { 'extra.keys': '2.2' }));
  const complete = fill(represented, { 'extra.keys': '٤' });
  assert.equal(complete.doc.fields.find((f) => f.id === 'extra.keys').value, '4');
  assert.equal(evidence(complete.doc).length, 6);
  assert(makeWord(complete));
});
test('Protected authority and edition metadata, relations, references and system locks cannot be altered through PUT', () => {
  for (const fn of [
    (d) => delete d.edition,
    (d) => (d.edition.plan = false),
    (d) => (d.roles.at(-1).representsRoleId = 'buyer'),
    (d) => (d.roles.at(-1).mandateVersionId = 'm.x'),
    (d) => (d.roles.at(-1).capacity = 'self'),
    (d) => d.clauses.splice(-2, 1),
    (d) => (d.clauses.at(-2).variants.ar.title = 'محرر'),
    (d) => (d.fields.at(-1).required = true),
  ])
    assert.throws(() => edit(represented, fn));
});
test('Representative has a separate version, principal name is preserved, changed power reference creates new mandate but not a new identity', () => {
  const agent = (d) => representatives(d.doc)[0];
  const r = fill(represented, { 'power.number.seller': 'AX-80' });
  assert.equal(r.form.sellers[0].agent.number, 'AX-80');
  assert.notEqual(agent(represented).mandateVersionId, agent(r).mandateVersionId);
  assert.equal(agent(r).partyVersionId, agent(represented).partyVersionId);
  const r2 = fill(r, { 'agent.seller': 'وكيل جديد' });
  assert.equal(r2.form.sellers[0].name, company.sellers[0].name);
  assert.notEqual(agent(r2).partyVersionId, agent(r).partyVersionId);
  assert.notEqual(agent(r2).mandateVersionId, agent(r).mandateVersionId);
  const r3 = fill(r2, { price: '5200000' });
  assert.equal(agent(r3).mandateVersionId, agent(r2).mandateVersionId);
});
test('Up to five sellers plus a buyer can be represented separately; namesakes are not merged, agent has no ownership share', () => {
  const f = exampleForm();
  f.sellers = Array.from({ length: 5 }, () => ({ ...f.sellers[0], share: '1/5', agent: sampleAgent() }));
  f.buyer.agent = sampleAgent(true);
  const r = start(f, pub);
  const d = r.doc;
  assert.equal(d.roles.length, 12);
  assert.equal(new Set(d.roles.map((p) => p.partyVersionId)).size, 12);
  assert.equal(new Set(representatives(d).map((p) => p.mandateVersionId)).size, 6);
  assert.equal(d.assets[0].shares.length, 5);
  assert.equal(evidence(d).length, 10);
  const next = fill(r, { 'agent.seller3': 'الثالث', 'extra.keys': '٣' });
  assert.equal(next.form.sellers[2].agent.name, 'الثالث');
  assert.equal(next.form.sellers[3].agent.name, sampleAgent().name);
  assert(
    assess(
      next.doc,
      evidence(d),
      formAgents(f).map((x) => x.id),
    ).ready,
  );
});
test('Entity representation cannot be skipped, role-specific scope, withdrawal, pending status and dates block Word even when a check is claimed', () => {
  const f = structuredClone(company);
  delete f.sellers[0].agent;
  assert(formData(f).sellers[0].agent);
  assert(start(f).validation.errors.some((e) => e.key === 'power.registration.seller'));
  for (const change of [
    { issued: '2026-12-13' },
    { issued: '2026-11-01', expires: '2026-10-01' },
    { expires: '2026-12-11' },
    { status: 'مسحوب' },
    { status: 'قيد التحقق' },
    { scope: 'شراء' },
  ]) {
    const f = structuredClone(company);
    Object.assign(f.sellers[0].agent, change);
    const r = start(f);
    assert(assess(r.doc, evidence(r.doc), ['seller']).errors.some((e) => e.type === 'mandate'));
    assert.throws(() => makeWord(r));
  }
  const last = structuredClone(company);
  last.sellers[0].agent.expires = last.date;
  assert(makeWord(start(last)));
  last.sellers[0].agent.expires = '';
  assert(start(last).validation.notes.length);
  const bad = { ...plain, buyer: { ...plain.buyer, agent: sampleAgent() } };
  assert.throws(() => makeWord(start(bad)));
  assert.throws(() => fill(represented, { 'power.status.seller': 'مقبول' }));
});
test('Effective checks use the newest verdict per role, revision and dossier generation', () => {
  const file = { generation: 17, act: { revisionId: 'r' }, checks: [] };
  const c = { revision: 'r', generation: 17, role: 'seller', verdict: 'verify' };
  file.checks = [
    { ...c, verdict: 'reject' },
    c,
    { ...c, role: 'buyer' },
    { ...c, role: 'seller2', revision: 'x' },
    { ...c, role: 'seller3', generation: 16 },
  ];
  assert.deepEqual(checkedRoles(file), ['buyer']);
  file.generation = 18;
  assert.deepEqual(checkedRoles(file), []);
});
test('12 training clauses × 12 form scenarios: eligibility, reasons, slot ownership, duplicate prevention and mandatory protected ending', () => {
  assert.equal(builtins.length, 12);
  for (const t of catalog)
    for (const scenario of ['single', 'joint', 'represented', 'company']) {
      const r = start(exampleForm(t.id, scenario));
      for (const v of builtins) {
        assert.deepEqual(lintRecipe(v.recipe), []);
        if (!canUse(v.recipe, r.form)) {
          assert.throws(() => add(r, v.releaseId));
          continue;
        }
        const res = add(r, v.releaseId);
        assert(res.inserted);
        const c = res.doc.clauses.find((x) => x.uid === res.inserted);
        assert.equal(c.originVersionId, v.releaseId);
        assert(assess(res.doc, evidence(res.doc), ['seller']).ready);
        assert.equal(res.doc.clauses.at(-1).lock, 'protected');
        assert.throws(() => add(res, v.releaseId));
      }
    }
});
test('Inserted library section is editable but its source cannot be forged, and its linked text follows the contract', () => {
  const base = start(plain),
    r = add(base, 'lib.inspection.1', 'parties');
  assert.equal(r.doc.clauses[1].uid, r.inserted);
  assert(slotCounts(r.doc).buyer > slotCounts(base.doc).buyer);
  const changed = fill(r, { buyer: 'مشتر جديد' });
  assert.equal(reviewView(changed.doc).sections[1].runs.find((r) => r.key === 'buyer').text, 'مشتر جديد');
  assert.throws(() => edit(r, (d) => (d.clauses[1].originVersionId = 'lib.keys.1')));
  assert.throws(() => add(base, 'lib.keys.1', 'review'));
  assert.throws(() => add(base, 'not.published'));
  const editable = edit(r, (d) => (d.clauses[1].variants.ar.title = 'عنوان محلي'));
  assert.notEqual(editable.sha, r.sha);
  const recipe = newRecipe();
  recipe.clauses.push(asSection(builtins[2].recipe));
  assert.equal(materialize(recipe, plain).clauses.length, 6);
  assert.equal(materialize(recipe, company).clauses.length, 8);
});
