import test from 'node:test';
import { decode, reconstruct, compareWord, compareRegister } from '../tools/check-finance.mjs';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import { handle } from '../domain/authority.mjs';
import { digest } from '../domain/digest.cjs';
import { choose, compileCatalog, calculate } from '../domain/tariffs.mjs';
import { moneyWords, fromDzd, minor, decimal, bounded } from '../domain/amount.mjs';
const read = (name) => JSON.parse(fs.readFileSync(new URL('../fixtures/' + name + '.json', import.meta.url)));
const rules = read('tariffs'),
  cases = read('finance-checks');
const run = (cash) => handle({ op: 'finance', cash });
const { catalog } = run({ mode: 'catalog', rules });
const writer = { id: 'sam', duty: 'writer' },
  reviewer = { id: 'noor', duty: 'reviewer' };
const err = (fn, code) => assert.throws(fn, (e) => e.code === code, code);
function context(price = '225000', date = '2026-07-01') {
  const actId = 'a.0008',
    ref = 'ACT-2026-0008';
  const { doc, sha } = handle({
    op: 'create',
    space: actId,
    ref,
    form: {
      type: 'house',
      price,
      date,
      sellers: [{ name: 'س', kind: 'person', share: '1/1' }],
      buyer: { kind: 'person', name: 'ص' },
    },
  });
  return {
    actor: writer,
    office: 'lab',
    actId,
    ref,
    typeId: 'sale.v1',
    head: { revisionId: 'r.1', contentSha256: sha, ordinal: 1 },
    doc,
    catalog,
    entries: [],
  };
}
function quote(c, scheme = 'lab', units = 1) {
  return { scheme, units, revisionId: c.head.revisionId, contentSha256: c.head.contentSha256 };
}
function write(c, kind, body, actor = writer) {
  let n = c.entries.length + 1;
  const { entry } = run({
    ...c,
    actor,
    mode: 'write',
    kind,
    body,
    at: '2026-07-01T12:00:00Z',
    id: 'm' + n,
    command: 'cmd.' + n,
  });
  c.entries.push(entry);
  return entry.data;
}
const pin = (c) => ({
  quoteId: c.entries[0].data.quoteId,
  quoteSha: c.entries[0].data.quoteSha,
  expectedSeq: c.entries.length,
});
const postBody = (c) => ({
  ...pin(c),
  revisionId: c.head.revisionId,
  contentSha256: c.head.contentSha256,
  confirmTraining: true,
});
const pay = (c, method = 'cash', amountMinor = '400000', instrument = 'CHQ-90') =>
  write(c, 'pay', {
    ...pin(c),
    method,
    amountMinor,
    ...(method === 'cash' ? {} : { instrument }),
    ...(method === 'cheque' ? { due: '2026-10-01' } : {}),
  });
const posted = () => {
  const c = context();
  write(c, 'quote', quote(c));
  write(c, 'post', postBody(c));
  return c;
};
const book = (c) => run({ ...c, mode: 'read' });
function change(c, p, kind, reason = 'قرار موثّق', actor = kind === 'reverse' ? reviewer : writer) {
  return write(
    c,
    kind,
    {
      ...pin(c),
      paymentId: p.paymentId,
      version: p.version,
      evidence: 'QA-003',
      ...(kind === 'settle' ? {} : { reason }),
    },
    actor,
  );
}
const ticket = (c, seq, kind = 'receipt') => run({ ...c, mode: 'print', seq, kind }).binary;
for (const t of cases)
  test('Synthetic ' + t.id + ' · ' + t.label, () => {
    const c = context(t.price, t.date),
      body = quote(c, t.scheme, t.units);
    if (t.id === 'G13' || t.id === 'G14') body.exemption = t.id === 'G13' ? 'SYN-REF' : null; // unsupported, even if a reference is asserted
    if (t.error) {
      err(() => write(c, 'quote', body), t.error);
      if (t.id === 'G20')
        err(
          () =>
            compileCatalog(
              [
                ...rules,
                {
                  ...rules[2],
                  id: 'dup',
                  reference: 'XYZ',
                  lines: rules[2].lines.map((l) => ({ ...l, ref: 'XYZ#' + l.code })),
                },
              ],
              digest,
            ),
          'RULE_OVERLAP',
        );
      return;
    }
    const { calculation: x, quoteSha } = write(c, 'quote', body);
    assert.equal(x.reference, t.reference);
    assert.deepEqual(
      x.lines.map((l) => l.amountMinor),
      t.amounts,
    );
    assert.equal(x.totalMinor, t.total);
    assert.equal(x.subtotalMinor, t.subtotal);
    assert.equal(quoteSha, digest(x));
    if (t.id === 'G17') {
      assert.deepEqual(x.missing, ['unit.price']);
      assert.equal(BigInt(x.subtotalMinor) - 31275000n, 917500n);
      assert.equal(x.words, null);
      err(() => write(c, 'post', postBody(c)), 'INCOMPLETE');
    }
    if (t.id === 'G08') assert.equal(x.lines[0].steps[1].sliceMinor, '1');
    if (t.id === 'G12') assert.equal(x.lines[0].roundedMinor, '500001');
    if (t.id === 'G11') assert.equal(x.lines[1].basisMinor, x.lines[0].amountMinor);
  });
test('Centimes: decimal grammar, full domain, round-trip beyond Number.MAX_SAFE_INTEGER', () => {
  for (const s of ['0', '1', '90', '101', '999999999999999999', '9007199254740993'])
    assert.equal(fromDzd(decimal(s)), s);
  for (const v of [1, -1, '+1', '99.', null, '1e3', ' 3', '001', '1,00', '9.999', '-0', '01.01'])
    err(() => fromDzd(v), 'DECIMAL');
  for (const v of [1, true, '2.0', '-1', '00', '9999999999999999999']) err(() => minor(v), 'BAD_MONEY');
  err(() => bounded(10n ** 18n), 'MONEY_RANGE');
  err(() => bounded(-1n), 'MONEY_RANGE');
});
test('Exact DZD, AR dual/plural/centimes and FR plurals, conjunctions, million de', () => {
  const samples = [
    ['0', 'صفر دينار', 'zéro dinar'],
    ['1.01', 'دينار واحد وسنتيم واحد', 'un dinar et un centime'],
    ['2.02', 'ديناران اثنان وسنتيمان اثنان', 'deux dinars et deux centimes'],
    ['10.11', 'عشرة دنانير وأحد عشر سنتيمًا', 'dix dinars et onze centimes'],
    ['71.8', 'واحد وسبعون دينارًا وثمانون سنتيمًا', 'soixante et onze dinars et quatre-vingts centimes'],
    ['200', 'مائتا دينار', 'deux cents dinars'],
    ['2000', 'ألفا دينار', 'deux mille dinars'],
    ['10000000', 'عشرة ملايين دينار', 'dix millions de dinars'],
    [
      '321925',
      'ثلاثمائة وواحد وعشرون ألفًا وتسعمائة وخمسة وعشرون دينارًا',
      'trois cent vingt et un mille neuf cent vingt-cinq dinars',
    ],
  ];
  for (const [s, ar, fr] of samples) assert.deepEqual(moneyWords(fromDzd(s)), { ar, fr });
  for (const [s, expected] of [
    ['81000', 'quatre-vingt-un mille dinars'],
    ['91000', 'quatre-vingt-onze mille dinars'],
    ['200000', 'deux cent mille dinars'],
    ['200000000', 'deux cents millions de dinars'],
    ['80000000', 'quatre-vingts millions de dinars'],
  ])
    assert.equal(moneyWords(fromDzd(s)).fr, expected);
  const top = moneyWords('999999999999999999');
  assert.match(top.ar, /كوادريليون/);
  assert.match(top.fr, /billiards/);
});
test('Effective date is calendar-checked and intervals are half-open; no fallback', () => {
  for (const s of ['2026-02-29', '2026-13-01', '2026-02-1', '0000-01-01'])
    err(() => choose(catalog, 'sale.v1', 'lab', s), 'BASIS_DATE');
  err(() => choose(catalog, 'sale.v1', 'lab', '2036-01-01'), 'NO_RULE');
  err(() => choose(catalog, 'gift', 'lab', '2026-01-01'), 'NO_RULE');
  err(() => choose([...catalog, catalog[2]], 'sale.v1', 'lab', '2026-12-12'), 'RULE_OVERLAP');
});
test('Closed schema: reject free code, cycles, bogus tiers, untrusted ref, wrong authority and bucket', () => {
  for (const alter of [
    (r) => (r.scope = 'certified'),
    (r) => (r.validTo = r.validFrom),
    (r) => (r.lines[0].basis = 'tva'),
    (r) => (r.lines[3].code = 'price'),
    (r) => (r.lines[0].formula = '100*200'),
    (r) => (r.lines[1].bps = 1.5),
    (r) => (r.lines[0].tiers[0].to = '0'),
    (r) => (r.lines[0].tiers[1].to = '23'),
    (r) => (r.lines[2].ref = ''),
    (r) => (r.lines[2].bucket = 'office'),
    (r) => (r.lines[2].label.fr = '\n'),
    (r) => (r.lines[4].cap = '5'),
  ]) {
    const r = structuredClone(rules[2]);
    alter(r);
    err(() => compileCatalog([r], digest), 'BAD_TARIFF');
  }
});
test('Missing lab unit price also fails closed; zero price not substituted', () => {
  const r = structuredClone(rules[2]);
  r.lines[5].price = null;
  const c = context();
  c.catalog = compileCatalog([r], digest);
  const q = write(c, 'quote', quote(c));
  assert.equal(q.calculation.totalMinor, null);
  err(() => write(c, 'post', postBody(c)), 'INCOMPLETE');
  r.lines[5].price = '0';
  err(() => compileCatalog([r], digest), 'BAD_TARIFF');
});
test('No UI price override, date override, fake digest, 51 units, bad type or role', () => {
  const c = context();
  for (const extra of [
    { price: '4' },
    { basisMinor: '101' },
    { effectiveDate: '2026-06-30' },
    { unitPrice: '0' },
    { calculation: {} },
    { totalMinor: '1' },
  ])
    err(() => write(c, 'quote', { ...quote(c), ...extra }), 'FINANCE_INPUT');
  for (const units of [51, 1.1, 0, '2']) err(() => write(c, 'quote', quote(c, 'lab', units)), 'BAD_UNITS');
  err(() => write(c, 'quote', quote(c), reviewer), 'DENIED');
  err(() => write(c, 'quote', { ...quote(c), revisionId: 'other' }), 'STALE_PIN');
  c.doc.fields.find((f) => f.id === 'price').value = '300';
  err(() => write(c, 'quote', quote(c)), 'LEDGER_MISMATCH');
});
test('Pinned post requires explicit confirmation and current quote+head; unique per act', () => {
  const c = context();
  write(c, 'quote', quote(c));
  const b = postBody(c);
  err(() => write(c, 'post', { ...b, confirmTraining: false }), 'FINANCE_INPUT');
  err(() => write(c, 'post', { ...b, quoteSha: 'a' }), 'MONEY_STATE');
  c.head.revisionId = 'new';
  err(() => write(c, 'post', postBody(c)), 'STALE_PIN');
  c.head.revisionId = b.revisionId;
  write(c, 'post', b);
  err(() => write(c, 'post', postBody(c)), 'MONEY_STATE');
  err(() => write(c, 'quote', quote(c)), 'MONEY_STATE');
});
test('Cash 4,000 → pending 6,000 → rejected → replacement transfer → cleared → independent reversal', () => {
  const c = posted();
  const cash = pay(c);
  assert.equal(cash.delta, '400000');
  assert.equal(cash.officeMinor, '400000');
  const chk = pay(c, 'cheque', '600000');
  assert.equal(chk.delta, '0');
  assert.equal(chk.officeMinor, '85000');
  assert.equal(chk.thirdMinor, '515000');
  assert.deepEqual(book(c).balance.total, {
    total: '1000000',
    paid: '400000',
    pending: '600000',
    outstanding: '600000',
    available: '0',
  });
  err(() => pay(c, 'cash', '1'), 'OVERPAY');
  err(() => ticket(c, 4), 'NO_RECEIPT');
  const refused = change(c, chk, 'reject');
  assert.equal(refused.delta, '0');
  assert.equal(book(c).balance.total.available, '600000');
  err(() => change(c, refused, 'settle'), 'MONEY_STATE');
  err(() => pay(c, 'cheque', '1', 'chq-90'), 'DUPLICATE_INSTRUMENT');
  const tr = pay(c, 'transfer', '600000', 'TR-002');
  assert.equal(book(c).balance.total.outstanding, '600000');
  const paid = change(c, tr, 'settle');
  assert.equal(book(c).balance.total.paid, '1000000');
  const origin = ticket(c, 7);
  err(() => change(c, paid, 'reverse', '', 'x'), 'DENIED');
  err(() => change(c, paid, 'reverse', ''), 'REASON');
  err(() => change(c, paid, 'reverse', 'اختبار', { ...reviewer, id: 'sam' }), 'DENIED');
  const rev = change(c, paid, 'reverse');
  assert.equal(rev.delta, '-600000');
  assert.equal(rev.against, paid.receiptNo);
  assert.equal(book(c).balance.total.outstanding, '600000');
  assert.deepEqual(origin, ticket(c, 7));
  assert.notEqual(ticket(c, 8).sha, origin.sha);
  assert.equal(book(c).payments[0].history.length, 3);
  assert.equal(
    run({ ...c, mode: 'verify', snapshots: [{ ...c.head, doc: c.doc }] }).last,
    c.entries.at(-1).sha,
  );
});
test('Hashed journal replay rejects prior byte changes, truncation in the middle, and rehashed bogus splits', () => {
  const c = posted();
  pay(c);
  const bad = structuredClone(c);
  bad.entries[0].by = 'changed';
  err(() => book(bad), 'LEDGER_MISMATCH');
  const x = structuredClone(c);
  x.entries.splice(1, 1);
  err(() => book(x), 'LEDGER_MISMATCH');
  const y = structuredClone(c);
  const e = y.entries[2];
  e.data.thirdMinor = '2';
  delete e.sha;
  e.sha = digest(e);
  err(() => book(y), 'LEDGER_MISMATCH');
});
test('Pending can settle after cash reversal, retains original allocation, reservations stay separate', () => {
  const c = posted();
  const first = pay(c);
  const p = pay(c, 'cheque', '600000');
  change(c, first, 'reverse');
  change(c, p, 'settle');
  const totals = book(c).balance;
  assert.equal(totals.third.outstanding, '0');
  assert.equal(totals.office.available, '400000');
  assert.equal(totals.total.pending, '0');
  err(() => change(c, first, 'reverse'), 'MONEY_STATE');
  err(() => pay(c, 'transfer', '400001'), 'OVERPAY');
});
test('No ambiguous cash ref, pending without due, floating amount, premature settlement or stale duplicate', () => {
  const c = posted();
  const b = { ...pin(c), method: 'cash', amountMinor: '100' };
  err(() => write(c, 'pay', { ...b, instrument: 'SYN' }), 'FINANCE_INPUT');
  err(() => pay(c, 'cash', 100), 'BAD_MONEY');
  err(() => pay(c, 'cash', '0'), 'BAD_MONEY');
  err(() => pay(c, 'transfer', '100', 'a\n'), 'BAD_REFERENCE');
  err(() => write(c, 'pay', { ...b, method: 'cheque', instrument: 'AX1', due: '2026-02-29' }), 'BAD_DUE');
  const p = pay(c);
  err(() => write(c, 'pay', b), 'MONEY_STATE');
  err(() => change(c, p, 'settle'), 'MONEY_STATE');
});
test('250 deterministic incremental amounts: sums equal buckets; no decreasing totals and no floating point', () => {
  let prev = 0n;
  for (let i = 0n; i < 250n; i++) {
    const x = calculate({
      catalog,
      typeId: 'sale.v1',
      date: '2026-07-01',
      price: decimal(bounded(i * 400000001n + 1n)),
      scheme: 'lab',
      units: 3,
    });
    const total = minor(x.totalMinor);
    assert.ok(total >= prev);
    assert.equal(total, minor(x.thirdMinor) + minor(x.officeMinor));
    assert.equal(
      total,
      x.lines.reduce((a, l) => a + minor(l.amountMinor), 0n),
    );
    prev = total;
  }
});
test('Signed statement: Algiers local midnight, period selection, reversal on another day, omitted pending', () => {
  const c = posted();
  const cash = pay(c);
  pay(c, 'cheque', '50000');
  change(c, cash, 'reverse');
  const entries = c.entries.slice(2).map((e, i) => {
    const { sha, ...entry } = e;
    entry.at = ['2026-06-30T22:59:59Z', '2026-06-30T23:00:01Z', '2026-06-30T23:00:02Z'][i];
    return { dossier: 'f1', entry: { ...entry, sha: digest(entry) } };
  });
  const report = (from, to, method = 'all') =>
    run({ mode: 'register', office: c.office, actor: reviewer, entries, body: { from, to, method } });
  const a = '2026-06-30',
    b = '2026-07-01';
  assert.equal(report(a, a).sums.net, '400000');
  assert.equal(report(b, b).sums.net, '-400000');
  assert.equal(report(a, b).rows.length, 2);
  assert.equal(report(a, b).sums.net, '0');
  assert.equal(report(a, b, 'cheque').rows.length, 0);
  err(() => report(b, a), 'PERIOD');
  err(() => report(a, '2029-01-01'), 'PERIOD');
  entries[0].entry.by = 'tampered';
  err(() => report(a, b), 'LEDGER_MISMATCH');
});
test('Payment card and words projection use the same amounts as the sealed event prefix', () => {
  const c = posted();
  pay(c);
  const prior = ticket(c, 3, 'card');
  pay(c, 'transfer', '150000', 'REF-700');
  assert.deepEqual(ticket(c, 3, 'card'), prior);
  const card = run({ ...c, mode: 'print', kind: 'card', format: 'view', seq: 4 });
  const text = card.view.sections.map((x) => x.runs[0].text).join('\n');
  assert.match(text, /REF-700/);
  assert.match(text, /dix mille dinars/);
  assert.match(text, /En attente/);
  assert.equal(run({ mode: 'words', body: { amountMinor: '1000000' } }).words.ar, 'عشرة آلاف دينار');
  err(() => run({ ...c, mode: 'read', actor: { id: 'p', duty: 'reader' } }), 'DENIED');
});

// A downloaded financial bundle carries the exact immutable events and their projection,
// not a client-supplied calculator. Replay from the frozen catalogue without loading a CDM.
test('Audit bundle without names or source CDM reproduces historical receipt and current card offline', () => {
  const c = posted(),
    p = pay(c);
  const receipt = ticket(c, 3);
  change(c, p, 'reverse');
  const sealed = run({ ...c, mode: 'export' });
  const parsed = decode(JSON.stringify(sealed, null, 2) + '\n');
  assert.equal(sealed.entries.length, 4);
  assert.ok(!('head' in sealed.ledger) && !('doc' in sealed) && !('catalog' in sealed));
  const ctx = reconstruct(parsed, sealed.ledger.last);
  assert.equal(compareWord(ctx, 'receipt:3', Buffer.from(receipt.data, 'base64')), receipt.sha);
  const card = ticket(c, 4, 'card');
  assert.equal(compareWord(ctx, 'card:4', Buffer.from(card.data, 'base64')), card.sha);
  assert.throws(() => compareWord(ctx, 'receipt:4', Buffer.from(receipt.data, 'base64')));
  assert.throws(() => compareWord(ctx, 'card:4', Buffer.from('changed')));
  err(() => run({ ...c, mode: 'export', actor: { id: 'r', duty: 'reader' } }), 'DENIED');
});
test('Audit verifier rejects a modified ledger, rehashed projection, duplicate key and truncated suffix against a held pin', () => {
  const c = posted();
  const before = structuredClone(run({ ...c, mode: 'export' }));
  pay(c);
  const sealed = run({ ...c, mode: 'export' });
  assert.throws(() => reconstruct(before, sealed.ledger.last));
  const copy = structuredClone(sealed);
  copy.ledger.balance.total.paid = '0';
  assert.throws(() => reconstruct(copy));
  function reseal(obj) {
    const { sha, ...v } = obj;
    obj.sha = digest(v);
    return obj;
  }
  assert.throws(() => reconstruct(reseal(copy)));
  const wrong = structuredClone(sealed);
  wrong.entries[2].data.delta = '399999';
  reseal(wrong.entries[2]);
  assert.throws(() => reconstruct(reseal(wrong)));
  const text = JSON.stringify(sealed, null, 2) + '\n';
  assert.throws(() => decode(text.replace('{', '{"entries":[],')));
});
test('Offline cross-check of the matching statement rows, counterentry, sums and end-of-ledger proof', () => {
  const c = posted(),
    p = pay(c);
  change(c, p, 'reverse');
  const report = run({
    mode: 'register',
    office: c.office,
    actor: reviewer,
    body: { from: '2026-07-01', to: '2026-07-01', method: 'all' },
    entries: c.entries.map((entry) => ({ entry, dossier: 'f1' })),
  });
  const ctx = reconstruct(run({ ...c, mode: 'export' }));
  assert.deepEqual(compareRegister(ctx, report), { matched: 2, statementRows: 2, matchedNet: '0' });
  const update = () => {
    const { sha, ...r } = report;
    report.sha = digest(r);
    assert.throws(() => compareRegister(ctx, report));
  };
  // A mixed register is not a claim about completeness for the other dossiers.
  const reset = structuredClone(report);
  const other = {
    ...report.rows[1],
    actId: 'a.12',
    ref: 'ACT-2026-0012',
    dossier: 'file12',
    receiptNo: 'RC-LAB-2026-0012-003',
    sha: '7'.repeat(64),
  };
  report.rows.unshift(other);
  report.sums.gross = '800000';
  report.sums.office = '400000';
  report.sums.net = '400000';
  const { sha: oldSha, ...mixed } = report;
  report.sha = digest(mixed);
  assert.deepEqual(compareRegister(ctx, report), { matched: 2, statementRows: 3, matchedNet: '0' });
  for (const [key, bad] of [
    ['seq', 1.5],
    ['seq', 834],
    ['at', '2026-02-31T12:01:00Z'],
    ['amount', '-400000'],
    ['officeMinor', '399999'],
    ['extra', 'ignored'],
  ]) {
    const before = report.rows[0];
    report.rows[0] = { ...before, [key]: bad };
    if (bad === 1.5) assert.throws(() => digest(report), /INTEGER_ONLY/);
    else update();
    report.rows[0] = before;
  }
  Object.assign(report, reset);
  report.sums.gross = '111';
  update();
  report.sums.gross = '400000';
  report.rows[0].sha = '1'.repeat(64);
  update();
});
test('Arabic disambiguates 101 or 202 groups of thousands and millions; malformed tariff records rejected', () => {
  for (const [num, words] of [
    ['101000', 'مائة ألف وألف دينار'],
    ['202000', 'مائتا ألف وألفا دينار'],
    ['101000100', 'مائة مليون ومليون ومائة دينار'],
  ])
    assert.equal(moneyWords(fromDzd(num)).ar, words);
  for (const part of ['line', 'tier', 'code']) {
    const law = structuredClone(rules[2]);
    if (part === 'line') law.lines[0] = null;
    else if (part === 'code') law.lines[0].code = ['fee'];
    else law.lines[0].tiers[0] = null;
    err(() => compileCatalog([law], digest), 'BAD_TARIFF');
  }
});
