// Independent exercises of the reducer. Only artificial projections are used here;
// end-to-end HTTP/restore and cross-journal tests separately use real lab ledgers.
import test from 'node:test';
import assert from 'node:assert/strict';
import { digest } from '../domain/digest.cjs';
import * as flow from '../domain/flow.mjs';
import { makeSnap, wordOf, csv } from '../domain/flow-paper.mjs';
import { officeDay } from '../domain/statement.mjs';
const first = '2026-12-12',
  reg = 'registration',
  fis = 'fiscal',
  d0 = first + 'T11:00:00+00:00';
const money = {
  price: '850000000',
  fee: '13250000',
  tva: '1325000',
  stamp: '20000',
  registration: '8500000',
  publication: '8500000',
  unit: '35000',
  officeTotal: '13285000',
  thirdTotal: '18345000',
  total: '31630000',
};
const writer = { duty: 'writer', id: 'writer' },
  reviewer = { duty: 'reviewer', id: 'reviewer' };
const ready = (suffix = 2) => ({
  office: 'oran',
  ref: 'ACT-2026-' + String(suffix).padStart(4, '0'),
  caseId: 'case.' + suffix,
  act: 'act.' + suffix,
  asset: 'flat',
  revision: 'r1',
  ordinal: 1,
  content: digest('CDM'),
  version: 3,
  state: 'approved',
  ready: true,
  ledger: {
    seq: 3,
    tip: digest('cash'),
    posted: true,
    paid: money.total,
    pending: '0',
    outstanding: '0',
    quote: {
      revision: 'r1',
      ordinal: 1,
      content: digest('CDM'),
      hash: digest('quote'),
      rules: 'LAB-B',
      day: '2026-07-01',
      units: 1,
      amounts: { ...money },
    },
  },
});
const sourceKey = (suffix = 2, source = ready(suffix)) =>
  flow.rebuild({ source, today: first, archived: false, log: [] }, digest);
function make(s, action, track, data, patch = {}) {
  const n = s.seq + 1;
  return {
    tag: s.etag,
    op: flow.operation(track),
    actor: flow.actionDuties[action] === 'reviewer' ? reviewer : writer,
    id: `row.${n}`,
    command: `cmd.${n}`,
    at: d0,
    body: { action, track, data },
    ...patch,
  };
}
function apply(s, c) {
  const original = digest(s);
  const { event, receipt } = flow.change(s, c, digest);
  assert.equal(digest(s), original, 'Mutation');
  const result = flow.rebuild({ ...s, log: [...s.log, event], today: officeDay(c.at) }, digest);
  assert.deepEqual(receipt, {
    schema: 'AXL-RECEIPT/1',
    trainingOnly: true,
    seq: s.seq + 1,
    eventSha: result.last,
    stage: result.stage,
    tag: result.etag,
  });
  return result;
}
const go = (f, action, track, data, patch) => apply(f, make(f, action, track, data, patch));
const bad = (fn, code) => assert.throws(fn, (e) => e.public && (code === undefined || code === e.code));
const init = (q = sourceKey(), channels = ['chahr']) =>
  go(q, 'open', reg, { checked: true, due: first, channels });
const fields = (q, mark, extra = {}) => ({
  day: first,
  due: first,
  ref: `SIM-${mark}-${q.source.ref.slice(-4)}-${q.seq}`,
  ...extra,
});
const deposit = (q, t = reg, extra = {}) =>
  go(q, 'file', t, fields(q, 'FL', { desk: 'المكتب التدريبي', ...extra }));
const result = (q, t = reg) => go(q, 'record', t, fields(q, 'RG', { index: '10/2' }));
const yes = (q, t = reg, at = d0) =>
  go(
    q,
    'verify',
    t,
    { checked: true, ...(t === reg || (t !== fis && q.jobs.length === 1) ? { due: officeDay(at) } : {}) },
    { at },
  );
const draft = (q) =>
  go(q, 'draft', fis, { ref: `SIM-HH-${q.seq}`, due: first, checked: true, paperSha: q.paperReady.sha });
const openPub = (c = ['chahr'], s = sourceKey()) => yes(result(deposit(init(s, c))));
const sheet = () => yes(result(deposit(openPub(), 'chahr'), 'chahr'), 'chahr');
const done = () => yes(draft(sheet()), fis);
const report = (kind, items, from = first, to = first, office = 'oran') =>
  flow.reportOf(office, items[0]?.today || first, { kind, from, to }, items, digest);
const renew = (s, edit) => {
  const a = structuredClone(s);
  edit(a);
  return flow.rebuild(a, digest);
};
const seal = ({ sha, ...v }) => flow.snapshot(v, digest);
const fakeBook = () => ({
  seq: 3,
  last: digest('cash'),
  balance: { total: { paid: money.total, pending: '0', outstanding: '0' } },
  posted: {
    quoteSha: digest('quote'),
    calculation: {
      lines: ['fee', 'tva', 'stamp', 'registration', 'publication', 'unit'].map((code) => ({
        code,
        amountMinor: money[code],
      })),
      basisMinor: money.price,
      officeMinor: money.officeTotal,
      thirdMinor: money.thirdTotal,
      totalMinor: money.total,
      revisionId: 'r1',
      ordinal: 1,
      contentSha256: digest('CDM'),
      effectiveDate: '2026-07-01',
      reference: 'LAB-B',
      units: 1,
    },
  },
});
const fixture = () => ({
  ref: ready().ref,
  head: {
    id: 'act.2',
    dossierId: 'case.2',
    revisionId: 'r1',
    ordinal: 1,
    contentSha256: digest('CDM'),
    stateVersion: 3,
    state: 'approved',
  },
  asset: 'flat',
  ready: true,
  archived: false,
  book: fakeBook(),
  log: [],
});
const trial = (mode, extra = {}) =>
  flow.rules(
    {
      mode,
      office: 'oran',
      actor: writer,
      at: d0,
      item: fixture(),
      ...extra,
    },
    digest,
  );

test('Translation of a verified AXF projection omits identities, narratives and instrument details', () => {
  const book = fakeBook();
  book.payments = ['hidden'];
  assert.deepEqual(flow.basis(book), ready().ledger);
  assert.deepEqual(trial('read'), sourceKey());
  assert.equal(JSON.stringify(trial('card')).includes('hidden'), false);
});
test('Only the two writers and the reviewer can read; duty is not inferred from the name', () => {
  for (const actor of [
    undefined,
    { id: 'reader', duty: 'reader' },
    { id: 'writer', duty: 'reviewer' },
    { id: 'guest', duty: 'writer' },
  ])
    bad(() => trial('read', { actor }), 'DENIED');
  for (const actor of [reviewer, writer, { id: 'writer2', duty: 'writer' }])
    assert.equal(trial('card', { actor }).stage, 'ready');
  bad(() => trial('read', { office: 'office-unknown' }), 'FLOW_PROOF');
  bad(() => trial('unknown'), 'FLOW_INPUT');
});
test('Civil Gregorian boundaries, leap day and the Algiers midnight transition', () => {
  for (const s of ['2000-02-29', '2024-02-29', '2099-12-31']) assert.ok(flow.validDate(s));
  for (const s of [undefined, '1999-12-31', '2100-01-01', '2026-02-29', '2026-2-1', '2026-04-31'])
    assert.ok(!flow.validDate(s));
  assert.equal(flow.adjust('2024-02-28', 1), '2024-02-29');
  assert.equal(trial('card', { at: '2026-12-12T22:59:59.999Z' }).today, first);
  assert.equal(trial('card', { at: '2026-12-12T23:00:00+00:00' }).today, '2026-12-13');
  for (const at of ['2026-02-29T00:00:00+00:00', '2026-12-12T25:00:00+00:00', '12/12/2026'])
    bad(() => trial('card', { at }), 'FLOW_PROOF');
});
test('Projection shape, fixed office, identifier, revision order and content consistency', () => {
  const changes = [
    (s) => (s.office = 'test'),
    (s) => (s.revision = 2),
    (s) => (s.version = -1),
    (s) => (s.ref = 'ACT-2026-1'),
    (s) => (s.ledger.tip = null),
    (s) => (s.ledger.quote.ordinal = 2),
    (s) => (s.ledger.quote.content = 'b'.repeat(64)),
    (s) => (s.ledger.quote.rules = 'STUDY-3.5'),
    (s) => (s.ledger.quote.units = 51),
    (s) => (s.freeField = false),
  ];
  for (const patch of changes) {
    const s = ready();
    patch(s);
    bad(() => flow.validateSource(s));
  }
  const s = ready();
  s.ordinal = 2;
  s.revision = 'r2';
  flow.validateSource(s);
  s.revision = 'r1';
  bad(() => flow.validateSource(s));
});
test('Every fee component and the three totals are checked in centimes', () => {
  for (const k of flow.sumKeys.filter((x) => x !== 'price')) {
    const s = ready();
    s.ledger.quote.amounts[k] = String(BigInt(money[k]) + 1n);
    bad(() => flow.validateSource(s), 'FLOW_PROOF');
  }
  for (const x of ['0', '0001', '-1', '55.00', '0.6', 100]) {
    const s = ready();
    s.ledger.quote.amounts.price = x;
    bad(() => flow.validateSource(s));
  }
});
test('Incomplete file, earlier or future approval, balance, pending and quote-only blockers are cumulative', () => {
  const s = ready();
  s.state = 'draft';
  s.ready = false;
  s.ledger.paid = '0';
  s.ledger.outstanding = s.ledger.pending = money.total;
  s.ledger.quote.day = '2026-12-13';
  const q = sourceKey(2, s);
  assert.deepEqual(q.holds, ['approval', 'proofs', 'balance', 'pending', 'future']);
  bad(() => init(q), 'FLOW_STATE');
  const empty = ready();
  empty.ledger = { seq: 0, tip: null, posted: false, quote: null, paid: '0', outstanding: '0', pending: '0' };
  const blocked = sourceKey(2, empty);
  assert.deepEqual(blocked.holds, ['posting']);
  bad(() => init(blocked), 'FLOW_STATE');
});
test('A tag changes on revision, cash, archive or new filing; changing day alone preserves the head', () => {
  const s = sourceKey();
  const tags = [
    s,
    renew(s, (f) => (f.archived = true)),
    renew(s, (f) => (f.source.ledger.tip = digest('payment2'))),
    renew(s, (f) => f.source.version++),
    init(s),
  ].map((f) => f.etag);
  assert.equal(new Set(tags).size, 5);
  assert.equal(renew(s, (f) => (f.today = '2026-12-13')).etag, s.etag);
  const c = make(s, 'open', reg, { due: first, checked: true, channels: ['chahr'] });
  bad(() => apply(s, { ...c, tag: null }), 'FLOW_TAG');
  bad(() => apply(s, { ...c, tag: tags[3] }), 'FLOW_STALE');
  bad(() => apply(s, { ...c, actor: reviewer }), 'DENIED');
  bad(() => apply(s, { ...c, op: 'axPublish' }), 'FLOW_INPUT');
  bad(() => init(renew(s, (f) => (f.archived = true))), 'FLOW_STATE');
});
test('Commands accept an exact envelope; excess caller projections and unknown operations rejected', () => {
  const s = sourceKey(),
    c = make(s, 'open', reg, { due: first, checked: true, channels: ['chahr'] });
  for (const x of [
    { ...c.body, office: 'oran' },
    { ...c.body, data: { ...c.body.data, amountMinor: '100' } },
    { ...c.body, track: 'other' },
    { ...c.body, action: 'constructor' },
    { ...c.body, action: 'make' },
    null,
  ])
    bad(() => apply(s, { ...c, body: x }), 'FLOW_INPUT');
  const r = trial('write', c);
  assert.equal(r.event.sha, init(s).last);
  assert.deepEqual(r.event.origin, s.source);
});
test('Choice of channels, training acknowledgement and manual reminder bounds', () => {
  const q = sourceKey();
  for (const ch of [
    [],
    ['nrg'],
    ['chahr', 'chahr'],
    ['chahr', 'press', 'nrg'],
    ['chahr', 7],
    ['chahr', 'press', 'other'],
  ])
    bad(() => init(q, ch), 'FLOW_INPUT');
  for (const data of [
    { due: '2026-12-11' },
    { due: flow.adjust(first, 367) },
    { checked: 1 },
    { checked: false },
  ])
    bad(() => go(q, 'open', reg, { due: first, checked: true, channels: ['chahr'], ...data }), 'FLOW_INPUT');
  assert.equal(
    go(q, 'open', reg, { checked: true, channels: ['chahr'], due: flow.adjust(first, 366) }).current.slots[
      reg
    ].due,
    flow.adjust(first, 366),
  );
});
test('Strict simulation references, one index grammar and normalized human reasons', () => {
  for (const r of ['SIM-AB-1', 'SIM-AA9-XA-09-B']) assert.ok(flow.safeRef(r));
  for (const r of [
    'SIM-AA',
    'SIM-1-X',
    'sim-RG-1',
    'REAL-AB-XY',
    'SIM-XX-1-2-3-4',
    'SIM-AR-٥',
    'SIM-RG-00000000000000',
    'SIM-AABBCCDD-112233445566-1234567890',
    'SIM-AB-1\n',
  ])
    assert.equal(flow.safeRef(r), false);
  assert.ok(flow.validIndex('12345678/654321'));
  for (const n of ['012', '1/00', '1/-1', '1/1/1', '123456789', '-2', 1, '1/1234567'])
    assert.equal(flow.validIndex(n), false);
  for (const t of ['1234567', 'مرتجع\nالمرجع', 'رفض\u202eالمكتب', 'إضافة<>', 'ت'.repeat(181), ' ecole'])
    assert.equal(flow.validReason(t), false);
  assert.ok(flow.validReason('تصحيح المحاولة'));
  assert.ok(flow.validDest('Bureau 58 / التدريب'));
  for (const v of ['=sum', '    ', '<script>', '123', 'مدينة\u202a', 'A'.repeat(59), 'E\u0301cole'])
    assert.equal(flow.validDest(v), false);
});
test('Ready → registration → publication → preparation → done needs nine events minimum', () => {
  const f = done();
  assert.deepEqual(
    f.log.map((x) => x.action),
    ['open', 'file', 'record', 'verify', 'file', 'record', 'verify', 'draft', 'verify'],
  );
  assert.equal(f.stage, 'done');
  assert.deepEqual(f.jobs, []);
  assert.equal(f.paperReady.sha, f.current.paper.sha);
  assert.deepEqual(flow.inspect(f, digest), f);
  assert.equal(flow.compact(f).verified, 3);
  assert.equal(flow.compact(f).trackCount, 3);
  assert.ok(!('log' in flow.compact(f)));
});
test('Premature, out-of-role and cross-channel transitions fail at the authoritative reducer', () => {
  const a = init();
  bad(() => init(a), 'FLOW_STATE');
  bad(() => result(a), 'FLOW_STATE');
  bad(() => deposit(a, 'chahr'), 'FLOW_STATE');
  bad(() => yes(a), 'FLOW_STATE');
  bad(() => trial('paper'), 'FLOW_STATE');
  assert.deepEqual(flow.actions(null, 'writer'), []);
  assert.deepEqual(flow.actions(deposit(a).current.slots[reg], 'reader'), []);
  const b = result(deposit(a));
  assert.deepEqual(flow.actions(b.current.slots[reg], 'reviewer'), ['verify', 'correct']);
  assert.deepEqual(flow.actions(b.current.slots[reg], 'writer'), []);
  bad(() => go(b, 'verify', reg, { checked: true, due: first }, { actor: writer }), 'DENIED');
});
test('External return leaves previous claim intact; retries cannot backdate or reuse a prior number', () => {
  const a = deposit(init());
  bad(() => go(a, 'returned', reg, { day: first, due: first, reason: '' }));
  const b = go(a, 'returned', reg, { day: first, due: first, reason: 'إرجاع المحاولة' });
  assert.equal(b.current.slots[reg].state, 'returned');
  bad(() => deposit(b, reg, { ref: a.log.at(-1).data.ref }), 'FLOW_REF');
  bad(() => deposit(b, reg, { day: '2026-12-11' }));
  bad(() => deposit(b, reg, { day: '2026-12-13' }));
  const c = deposit(b);
  assert.equal(c.current.slots[reg].attempts, 2);
  assert.equal(c.log[1].sha, a.last);
});
test('Correction keeps the deposit but retires the old result, including on the work sheet', () => {
  let a = result(deposit(init()));
  const old = a.current.slots.registration;
  a = go(a, 'correct', reg, { reason: 'تصحيح الفهرس', due: first });
  assert.deepEqual(a.current.slots.registration.deposit, old.deposit);
  assert.equal(a.current.slots.registration.result, null);
  bad(() => go(a, 'record', reg, { ...old.result, due: first }), 'FLOW_REF');
  assert.equal(yes(result(a)).stage, 'publication');
  const x = go(draft(sheet()), 'correct', fis, { due: first, reason: 'تغيير مرجع العمل' });
  assert.equal(x.current.paper, null);
  assert.equal(x.current.slots.fiscal.result, null);
  assert.equal(yes(draft(x), fis).stage, 'done');
});
test('All four permitted channel combinations and all publication completion orders converge', () => {
  function perms(list) {
    return list.length ? list.flatMap((k) => perms(list.filter((x) => x !== k)).map((p) => [k, ...p])) : [[]];
  }
  let orders = 0;
  for (const c of [['chahr'], ['chahr', 'press'], ['chahr', 'nrg'], flow.channels])
    for (const order of perms(c)) {
      let f = openPub(c);
      for (const k of order) f = deposit(f, k);
      for (const k of [...order].reverse()) f = result(f, k);
      for (const [j, k] of order.entries()) {
        f = yes(f, k);
        assert.equal(report('publication', [f]).count, j + 1);
        assert.equal(!!f.paperReady, j === c.length - 1);
      }
      assert.deepEqual(
        f.paperReady.publications.map((x) => x.channel),
        c,
      );
      assert.equal(yes(draft(f), fis).seq, 6 + c.length * 3);
      orders++;
    }
  assert.equal(orders, 11);
});
test('Publication tasks ordered by next due then channel; only final confirmation assigns the fiscal date', () => {
  let f = openPub(flow.channels);
  f = deposit(f, 'chahr', { due: flow.adjust(first, 22) });
  assert.deepEqual(f.jobs, ['nrg', 'press', 'chahr']);
  const b = flow.compact(f);
  assert.equal(b.jobInfo[0].track, 'nrg');
  assert.equal(b.jobInfo[2].state, 'filed');
  f = result(f, 'chahr');
  bad(() => go(f, 'verify', 'chahr', { checked: true, due: first }), 'FLOW_INPUT');
  f = yes(f, 'chahr');
  assert.equal(f.current.slots.chahr.verified.seq, 7);
  assert.equal(f.paperReady, null);
});
test('The day is compared to the previous business step, including across calendar years', () => {
  const a = init(),
    next = '2027-01-01',
    at = next + 'T00:00:00+00:00';
  const b = go(a, 'file', reg, { day: next, due: next, ref: 'SIM-AB-9', desk: 'المكتب الجديد' }, { at });
  bad(
    () => go(b, 'record', reg, { day: first, due: next, ref: 'SIM-RG-9', index: '2' }, { at }),
    'FLOW_INPUT',
  );
  const now = go(b, 'record', reg, { day: next, due: next, ref: 'SIM-RG-9', index: '2' }, { at });
  assert.equal(yes(now, reg, at).current.slots.chahr.since, next);
});
test('A result just before midnight belongs to its result day, not the next review month', () => {
  const s = sourceKey();
  const data = { due: first, checked: true, channels: ['chahr'] };
  let f = go(s, 'open', reg, data);
  const d = '2026-12-31',
    time = d + 'T22:59:59.999Z';
  f = go(f, 'file', reg, fields(f, 'AA', { desk: 'مكتب تجريبي', due: d, day: d }), { at: time });
  f = go(f, 'record', reg, fields(f, 'BB', { index: '1', due: d, day: d }), { at: time });
  f = yes(f, reg, '2026-12-31T23:00:00.000Z');
  assert.equal(f.today, '2027-01-01');
  assert.equal(report(reg, [f], d, d).count, 1);
  assert.equal(report(reg, [f], f.today, f.today).count, 0);
  assert.equal(f.current.slots.chahr.due, f.today);
});
test('No monetary or work-paper overrides, no unapproved work row, no early review export', () => {
  const s = sheet();
  assert.equal(report(fis, [s]).count, 0);
  assert.equal(report(reg, [s]).count, 1);
  const d = { due: first, ref: 'SIM-JJ-01', checked: true, paperSha: s.paperReady.sha };
  bad(() => go(s, 'draft', fis, { ...d, paid: '1' }), 'FLOW_INPUT');
  bad(() => go(s, 'draft', fis, { ...d, paperSha: digest('other') }), 'FLOW_STALE');
  assert.equal(report(fis, [draft(s)]).count, 0);
  bad(() => makeSnap(s, 'work', String(s.seq), digest), 'FLOW_STATE');
  assert.ok(makeSnap(s, 'refs', String(s.seq), digest).view.financial);
});
test('Drift triggered even if the same revision is approved again; no entries in period or printouts', () => {
  const before = done();
  for (const edit of [
    (s) => s.source.version++,
    (s) => (s.source.ready = false),
    (s) => (s.source.state = 'review'),
    (s) => (s.source.ledger.tip = digest('new cash')),
  ]) {
    const f = renew(before, edit);
    assert.equal(f.stage, 'stale');
    assert.ok(f.drift);
    assert.deepEqual(f.jobs, []);
    assert.equal(f.current.paper.sha, before.paperReady.sha);
    assert.equal(f.paperReady, null);
    for (const k of [reg, 'publication', fis]) assert.equal(report(k, [f]).count, 0);
    bad(() => makeSnap(f, 'refs', String(f.seq), digest), 'FLOW_STATE');
    bad(() => deposit(f), 'FLOW_STATE');
  }
});
test('Withdrawal is reasoned and role-bound; new cycles preserve claims and hash ancestry', () => {
  const f = done();
  bad(() => go(f, 'withdraw', reg, { reason: 'إعادة العمل' }, { actor: writer }), 'DENIED');
  bad(() => go(f, 'withdraw', 'press', { reason: 'إعادة العمل' }), 'FLOW_STATE');
  bad(() => go(f, 'withdraw', reg, { reason: 'خطأ' }), 'FLOW_INPUT');
  const s = go(f, 'withdraw', reg, { reason: 'إعادة العمل' });
  assert.equal(s.current, null);
  assert.equal(s.stage, 'ready');
  assert.equal(report(fis, [s]).count, 0);
  const a = init(s);
  assert.equal(a.cycles, 2);
  assert.equal(a.log.at(-1).previous, s.last);
  bad(() => deposit(a, reg, { ref: f.log[1].data.ref }), 'FLOW_REF');
});
test('Closing a finished file is read-only and does not erase reporting or printing', () => {
  const s = renew(done(), (a) => (a.archived = true));
  bad(() => go(s, 'withdraw', reg, { reason: 'إعادة العمل' }), 'FLOW_STATE');
  assert.equal(report(fis, [s]).rows[0].archived, true);
  assert.ok(makeSnap(s, 'work', String(s.seq), digest).view.financial);
});
test('Original period shape, date windows, office isolation and duplicates', () => {
  const s = done();
  for (const args of [
    ['unknown', [s]],
    ['fiscal', [s], first, '2026-12-11'],
    [reg, [s], first, flow.adjust(first, 366)],
  ])
    bad(() => report(...args), 'FLOW_INPUT');
  bad(() => report(fis, [s, s]), 'FLOW_PROOF');
  bad(() => report(fis, [s], first, first, 'tlemcen'), 'FLOW_PROOF');
  const r = report(fis, [s], first, flow.adjust(first, 365));
  assert.equal(r.count, 1);
  assert.deepEqual(r.totals, money);
  assert.equal(r.sha, seal(r).sha);
  assert.deepEqual(report('publication', []).rows, []);
});
test('BigInt consolidation can exceed the 18-digit per-item limit without floating point loss', () => {
  const rows = [];
  for (let i = 1; i <= 8; i++) {
    const x = ready(i);
    x.ledger.quote.amounts.price = '999999999999999997';
    const pub = openPub(['chahr'], sourceKey(i, x));
    rows.push(yes(draft(yes(result(deposit(pub, 'chahr'), 'chahr'), 'chahr')), fis));
  }
  const r = report(fis, rows.reverse());
  assert.equal(r.totals.price, '7999999999999999976');
  assert.equal(r.totals.total, '253040000');
  assert.equal(r.rows[0].ref, 'ACT-2026-0001');
  assert.equal(r.rows[7].ref, 'ACT-2026-0008');
});
test('CSV keeps the index textual, never adds desks or reasons and rejects spreadsheet formula prefixes', () => {
  const r = report(fis, [done()]),
    v = csv(r);
  assert.ok(v.startsWith('\ufeff"training_only";'));
  assert.ok(v.includes('"N:10/2"'));
  assert.ok(v.includes('"31630000"'));
  assert.ok(!v.includes('المكتب التدريبي'));
  assert.ok(!csv(report(reg, [done()])).includes('centimes'));
  for (const k of ['=cmd', '-42', '+12', '@SUM', ' A', 'A\tB'])
    bad(() => csv({ ...r, rows: [{ ...r.rows[0], workRef: k }] }), 'FLOW_PROOF');
});
test('Both bilingual Word files depend on the filing tip and the chosen review; no unsupported name or stale ordinal', () => {
  const s = done();
  const header = (x) => Array.from(x.slice(0, 4));
  for (const k of ['work', 'refs']) {
    const snap = makeSnap(s, k, '9', digest);
    assert.equal(snap.entrySha, s.last);
    assert.deepEqual(header(wordOf(snap)), [80, 75, 3, 4]);
    assert.ok(snap.view.notice.includes('بلا أثر مالي'));
    assert.deepEqual(wordOf(snap), wordOf(snap));
  }
  const different = renew(s, (v) => v.source.version++);
  bad(() => makeSnap(different, 'work', '9', digest));
  bad(() => makeSnap(s, 'refs', '8', digest));
  bad(() => makeSnap(s, 'other', '9', digest));
});
test('Corrupted hashes, missing entries, unknown fields, replay mixups and derived-state edits fail closed', () => {
  const s = done();
  for (const patch of [
    (f) => (f.log[1].data.desk = 'مكتب آخر'),
    (f) => f.log.splice(2, 1),
    (f) => f.log.reverse(),
    (f) => (f.log[0].term = 'unrecognized'),
    (f) => (f.log[0].id = ''),
    (f) => (f.log[3].command = f.log[2].command),
    (f) => (f.log[7].id = f.log[1].id),
    (f) => (f.log[0].origin.ref = 'ACT-2026-0044'),
    (f) => (f.log[5].previous = null),
    (f) => (f.stage = 'publication'),
    (f) => (f.current.slots.fiscal.verified.by = 'writer'),
    (f) => (f.signature = true),
    (f) => (f.official = true),
    (f) => (f.trainingOnly = false),
    (f) => (f.additional = 0),
    (f) => (f.last = digest('lie')),
    (f) => (f.etag = '"old"'),
  ]) {
    const fake = structuredClone(s);
    patch(fake);
    bad(() => flow.inspect(fake, digest));
  }
});
test('Even resealed chains cannot bypass chronology, role rules, single claims or the source binding', () => {
  const s = done();
  for (const patch of [
    (f) => (f.log[3].by = 'writer'),
    (f) => (f.log[3].at = '2026-12-11T22:00:00+00:00'),
    (f) => (f.log[6].action = 'draft'),
    (f) => (f.log[1].origin = f.source),
    (f) => (f.log[4].sourceSha = digest('new source')),
    (f) => (f.log[0].origin.state = 'draft'),
    (f) => (f.log[7].data.ref = f.log[1].data.ref),
    (f) => (f.log[0].act = 'new.other'),
    (f) => (f.log[0].data.channels = ['press']),
  ]) {
    const f = structuredClone(s);
    patch(f);
    for (const [n, e] of f.log.entries()) f.log[n] = seal({ ...e, previous: n ? f.log[n - 1].sha : null });
    bad(() => flow.rebuild(f, digest));
  }
});
test('Valid carry-forward to 240 movements, strict cap regardless of otherwise valid actor', () => {
  let f = sourceKey();
  const entries = [];
  for (let n = 1; n <= flow.limit; n++) {
    const action = n % 2 ? 'open' : 'withdraw',
      data = n % 2 ? { due: first, checked: true, channels: ['chahr'] } : { reason: 'دورة لاختبار السعة' };
    entries.push(
      flow.snapshot(
        {
          schema: 'AXL-EVENT/1',
          office: 'oran',
          act: f.source.act,
          id: `r.${n}`,
          seq: n,
          at: d0,
          by: n % 2 ? 'writer' : 'reviewer',
          duty: flow.actionDuties[action],
          command: `c.${n}`,
          sourceSha: f.sourceSha,
          previous: entries.at(-1)?.sha ?? null,
          action,
          track: reg,
          data,
          origin: f.source,
        },
        digest,
      ),
    );
  }
  f = flow.rebuild({ ...f, log: entries }, digest);
  assert.equal(f.seq, 240);
  assert.equal(f.cycles, 120);
  bad(() => init(f), 'FLOW_STATE');
  bad(() => flow.rebuild({ ...f, log: [...entries, entries.at(-1)] }, digest), 'FLOW_PROOF');
});

test('Caller-owned form and live source are detached; no future history or mixed-day reporting', () => {
  const s = sourceKey();
  const c = make(s, 'open', reg, { due: first, checked: true, channels: ['chahr', 'press'] });
  const { event } = flow.change(s, c, digest),
    token = digest(event);
  c.body.data.channels.pop();
  s.source.ledger.quote.amounts.total = '0';
  s.source.state = 'draft';
  assert.equal(digest(event), token);
  assert.equal(event.data.channels.length, 2);
  const q = done();
  bad(() => renew(q, (f) => (f.today = '2026-12-11')), 'FLOW_PROOF');
  bad(
    () => flow.reportOf('oran', '2026-12-13', { from: first, to: first, kind: fis }, [q], digest),
    'FLOW_PROOF',
  );
});

test('All six dated registers are identical on the two read models (portable full / server reduced)', () => {
  const f = done(),
    item = { ...fixture(), log: f.log };
  const { log, ...shorter } = f;
  assert.deepEqual(trial('read', { item }), f);
  for (const kind of ['registration', 'publication', 'chahr', 'nrg', 'press', 'fiscal']) {
    const body = { kind, from: first, to: first };
    const full = trial('report', { items: [item], body });
    assert.deepEqual(full, trial('period', { items: [shorter], body }));
    assert.deepEqual(full, report(kind, [f]));
  }
});

test('The reviewed paper endpoint is read only and binds the final work reference, sequence, tag and day', () => {
  const f = done(),
    item = { ...fixture(), log: f.log };
  const old = digest(item),
    x = trial('paper', { item, actor: reviewer });
  assert.deepEqual(x, {
    paper: f.paperReady,
    workRef: 'SIM-HH-7',
    etag: f.etag,
    day: first,
    seq: 9,
    last: f.last,
  });
  assert.deepEqual(x, trial('paper', { item, actor: writer }));
  assert.equal(digest(item), old);
  item.head.stateVersion++;
  bad(() => trial('paper', { item }), 'FLOW_STATE');
});
