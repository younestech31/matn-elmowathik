// Cross-check original browser/API captures in a new local directory. No document,
// archive or spreadsheet under examination is executed or extracted. Only bytes
// independently rebuilt by this lab go to veraPDF, Writer, Calc or openpyxl.
import {
  lstatSync,
  mkdirSync,
  readdirSync,
  readFileSync,
  writeFileSync,
  unlinkSync,
  symlinkSync,
  copyFileSync,
} from 'node:fs';
import path from 'node:path';
import assert from 'node:assert/strict';
import {
  hash,
  need,
  raw,
  parse,
  cli,
  periodFiles,
  replay,
  period,
  digest,
  checkSheet,
  exactSet,
} from '../tools/flow-audit.mjs';
import { rebuild, snapshot, sumKeys } from '../domain/flow.mjs';
const capture = path.resolve(process.argv[2]),
  out = path.resolve(process.argv[3]);
const anchors = parse(raw(path.join(capture, 'anchors.json')));
need(anchors.schema === 'AXL-PINS/1' && anchors.trainingOnly && !anchors.signature, 'Test anchors');
const put = (f, buf) => writeFileSync(f, buf, { mode: 0o600, flag: 'wx' });
const mkdir = (p) => {
  mkdirSync(p, { mode: 0o700 });
  return p;
};
mkdir(out);
const papers = mkdir(path.join(out, 'papers')),
  tables = mkdir(path.join(out, 'tables')),
  scratch = mkdir(path.join(out, 'trial'));
const pretty = (x) => JSON.stringify(x, null, 2) + '\n';
const tests = [],
  outputs = [],
  periods = [],
  sources = [];
const take = (id, name, ext = 'json') =>
  path.join(capture, id, ...(id === 'api' ? [] : ['files']), name + '.' + ext);
const read = (p) => parse(raw(p));
const tags = ['registration', 'publication', 'chahr', 'press', 'nrg', 'fiscal'];
const ok = (name) => {
  need(!tests.includes(name), 'Repeated group');
  tests.push(name);
  console.log('audit PASS', tests.length, name);
};
const proof = (f, args) => [
  ...args,
  '--last',
  anchors.files[f].last,
  '--cash',
  anchors.files[f].cash,
  '--snapshot',
  anchors.files[f].snapshot,
];
const pair = (id, name) => [take(id, name), take(id, name + '-axf')];
const byteEq = (p, x) => assert.deepEqual(raw(p), Buffer.from(x), path.basename(p));
const writeSheets = (report, label) => {
  const d = mkdir(path.join(tables, label));
  const table = periodFiles(report);
  put(path.join(d, 'source.json'), pretty(report));
  put(path.join(d, 'period.csv'), table.csv);
  put(path.join(d, 'period.xlsx'), table.xlsx);
  return { csv: hash(table.csv), xlsx: hash(table.xlsx) };
};
for (const id of ['device', 'server', 'api', 'limited']) {
  const shots =
    id === 'api'
      ? ['multi', 'new-sale', 'drift', 'reopened']
      : id === 'limited'
        ? ['case']
        : ['case', 'drift'];
  for (const name of shots) {
    const f = id + '-' + name,
      done = !['drift', 'reopened'].includes(name),
      args = pair(id, name),
      sheet = done ? ['--sheet', take(id, name + '-sheet')] : [];
    const audit = await cli(['read', ...proof(f, args), ...sheet]);
    need(
      audit.pinsCompared === true &&
        !audit.signature &&
        audit.drift !== done &&
        audit.reviewed === done &&
        audit.stage === (done ? 'done' : 'stale') &&
        !!audit.workSheetCompared === done &&
        audit.pins.snapshot === hash(raw(args[0])),
      'Audit ' + f,
    );
    const unanchored = await cli(['read', ...args]);
    assert.equal(unanchored.pinsCompared, false);
    assert.deepEqual(unanchored.pins, audit.pins);
    if (!done) need(audit.financialPrefixes >= 2, 'Expected a financial change');
    if (name === 'reopened') need(audit.cycles === 2, 'Two cycles');
    if (name === 'new-sale') need(audit.archived && audit.seq === 9, 'Archive');
    sources.push({ label: f, ...audit, axf: hash(raw(args[1])) });
    ok('Rebuild AXL plus all referenced AXF prefixes: ' + f);
    if (!done) continue;
    for (const k of ['refs', 'work']) {
      const label = f + '-' + k,
        d = path.join(papers, label),
        flags = proof(f, [...args, k, d]).concat(sheet);
      const zip = id === 'limited' ? null : take(id, id === 'api' ? name + '-' + k : k, 'zip');
      const made = await cli(['make', ...flags]),
        verified = await cli(['check', ...flags, ...(zip ? ['--zip', zip] : [])]);
      const a = made.copy;
      assert.deepEqual(a, verified.copy);
      need(
        !!verified.zipCompared === !!zip &&
          a.profileChecked === false &&
          a.kind === k &&
          a.pages > 0 &&
          a.source === audit.pins.snapshot,
        'Print ' + label,
      );
      const list = readdirSync(d).sort(),
        file = (ext) =>
          path.join(
            d,
            list.find((x) => x.endsWith('.' + ext)),
          );
      const meta = read(file('json')),
        item = meta.documents[0];
      need(
        list.length === 5 &&
          meta.documents.length === 1 &&
          meta.source.format === 'AXL-FILE/1' &&
          meta.selection === k + ':' + audit.seq &&
          item.entrySha === audit.pins.last &&
          item.word.sha256 === a.word &&
          meta.pdf.sha256 === a.pdf &&
          hash(raw(file('pdf'))) === a.pdf,
        'Copy metadata',
      );
      const matches = [];
      if (id !== 'api')
        for (const ext of id === 'limited' ? ['txt', 'docx'] : ['txt', 'docx', 'pdf']) {
          byteEq(take(id, k, ext), raw(file(ext)));
          matches.push(ext);
        }
      if (id === 'limited' && k === 'work') {
        byteEq(take(id, 'limited-copy', 'docx'), raw(file('docx')));
        matches.push('duplicate');
      }
      outputs.push({
        label,
        zip: zip ? hash(raw(zip)) : null,
        individual: matches,
        members: Object.fromEntries(list.map((n) => [n, hash(raw(path.join(d, n)))])),
        ...a,
      });
      ok('Reissue all five members and compare ' + (zip ? 'original ZIP: ' : 'fallback: ') + label);
    }
  }
  if (id === 'limited') continue;
  for (const k of [...tags, ...(id === 'api' ? ['two', 'after'] : [])]) {
    const main = id === 'api' ? 'multi' : 'case';
    const group = k === 'two' ? [main, 'new-sale'] : k === 'after' ? ['drift', 'new-sale'] : [main];
    const label = id + '-' + k;
    const report = take(
      id,
      id === 'api' && k === 'fiscal' ? 'multi-period' : group.length > 1 ? k + '-period' : 'period-' + k,
    );
    const check = id !== 'api' && ['registration', 'publication', 'fiscal'].includes(k);
    const r = read(report),
      args = ['period', report, ...group.flatMap((g) => pair(id, g)), '--period-pin', anchors.periods[label]];
    if (check) for (const ext of ['csv', 'xlsx']) args.push('--' + ext, take(id, 'period-' + k, ext));
    const stat = await cli(args);
    need(
      stat.scope === 'supplied-only' &&
        stat.rows === (k === 'publication' ? 3 : k === 'two' ? 2 : 1) &&
        stat.periodPinCompared === true &&
        stat.matched.length === (check ? 2 : 0),
      'Register ' + label,
    );
    periods.push({ label, ...stat, ...writeSheets(r, label) });
  }
  ok('All dated register kinds, reconstruction and exact tabular outputs: ' + id);
}
need(sources.length === 9 && outputs.length === 10 && periods.length === 20, 'Coverage');
// Synthetic size/format fixtures exercise the writer only; these are NOT ledger test cases.
const single = read(take('device', 'period-fiscal'));
const { sha: _, ...fiscal } = single,
  { sha: __, ...pub } = read(take('device', 'period-publication'));
const fake = (v, n) => ({
  ...structuredClone(v),
  ref: 'ACT-2026-' + String(n + 1).padStart(4, '0'),
  act: 'a.' + n,
  deposit: 'SIM-LABORATO-102030405060-X11',
  reference: 'SIM-TEST-123456789012-Z001-X99',
  index: '12345678/123456',
  archived: n % 2 === 1,
});
const typeStress = structuredClone(fiscal);
typeStress.count = 100;
typeStress.rows = Array.from({ length: 100 }, (_, n) => {
  let y = fake(fiscal.rows[0], n);
  y.amounts.price = String(999999999999999997n - BigInt(n));
  y.workRef = 'SIM-WORK-123456789012-4444';
  return y;
});
for (const k of sumKeys)
  typeStress.totals[k] = String(typeStress.rows.reduce((a, x) => a + BigInt(x.amounts[k]), 0n));
assert.equal(typeStress.totals.price, '99999999999999994750');
const pStress = {
  ...pub,
  count: 300,
  rows: Array.from({ length: 100 }, (_, n) => pub.rows.map((r) => fake(r, n))).flat(),
};
const blank = { ...fiscal, count: 0, rows: [], totals: Object.fromEntries(sumKeys.map((k) => [k, '0'])) };
const layoutCases = Object.fromEntries(
  Object.entries({ 'stress-100': typeStress, 'stress-300': pStress, empty: blank }).map(([label, v]) => [
    label,
    writeSheets(snapshot(v, digest), label),
  ]),
);
ok('Writer-only fixtures: empty, 100 very large prices and 300 parallel rows');
// Challenged comparisons: independent pins, mixed journals, projection and file handling.
const base = pair('device', 'case'),
  f = 'device-case',
  file = read(base[0]),
  axf = read(base[1]),
  sheet = read(take('device', 'case-sheet'));
const corrupt = (s) => (s[0] === 'a' ? 'b' + s.slice(1) : 'a' + s.slice(1));
const bad = async (args, regex) => assert.rejects(() => cli(args), regex);
const pin = anchors.files[f];
for (const k of ['last', 'cash', 'snapshot'])
  assert.throws(() => replay(file, axf, { ...pin, [k]: corrupt(pin[k]) }));
for (const args of [
  ['read', ...base, '--cash', pin.cash],
  ['read', ...base, '--last', pin.last, '--last', pin.last],
  ['read', ...base, '--extra', 'xx'],
  ['check', ...base, 'refs', scratch],
  ['make', ...base, 'work', scratch],
])
  await bad(args, /required|Unexpected/);
ok('Three independent anchors, all-or-none and no repeated or unsupported flag');
const real = raw(base[0]);
const st = real.toString();
for (const b of [
  Buffer.from(st.trim()),
  Buffer.from(st.replaceAll('\n', '\r\n')),
  Buffer.from(st.replace('  "signature": false,', '  "signature": true,\n  "signature": false,')),
  Buffer.concat([Buffer.from([0xef, 0xbb, 0xbf]), real]),
  Buffer.concat([Buffer.from([0xff]), real]),
  Buffer.from('{\n  "n": 9007199254740993\n}\n'),
  Buffer.from('{\n  "n": -0\n}\n'),
  Buffer.from('{"__proto__":true}'),
  Buffer.alloc(0),
])
  assert.throws(() => parse(b));
ok('UTF-8, original LF, duplicate keys, unsafe numbers, negative zero, BOM and empty input');
const sample = (s) => read(take('api', s));
for (const other of [sample('new-sale-axf'), sample('multi-axf'), read(take('device', 'drift-axf'))])
  assert.throws(() => replay(file, other));
const broken = structuredClone(axf);
broken.ledger.balance.total.outstanding = '1';
assert.throws(() => replay(file, broken));
const changed = structuredClone(file);
changed.current.paper.quote.amounts.fee = '12400';
assert.throws(() => replay(changed, axf));
ok('Wrong file, same visible reference in another world, a later ledger and mutated projections');
const drift = read(take('device', 'drift'));
const later = read(take('device', 'drift-axf'));
const current = structuredClone(drift);
current.source.ledger.tip = corrupt(current.source.ledger.tip);
assert.throws(() => replay(rebuild(current, digest), later), /Historical basis/);
const older = structuredClone(drift);
older.source.version = 1;
assert.throws(() => replay(rebuild(older, digest), later), /Chronology/);
assert.throws(() => replay(drift, later, pin));
const unhistorical = structuredClone(drift);
unhistorical.source.ledger.seq += 1;
assert.throws(() => replay(rebuild(unhistorical, digest), later), /scope/);
ok('Reset version or cash head, old pin and inconsistent journal length rejected after reprojection');
assert.throws(() => checkSheet(drift, sheet));
assert.throws(() => checkSheet(file, sample('multi-sheet')));
for (const patch of [
  { last: corrupt(sheet.last) },
  { seq: 2 },
  { workRef: 'SIM-HH-2' },
  { day: '2001-04-05' },
  { signature: true },
])
  assert.throws(() => checkSheet(file, { ...sheet, ...patch }));
await bad(
  ['make', ...proof('device-drift', [...pair('device', 'drift'), 'work', path.join(scratch, 'stale')])],
  (e) => e.code === 'FLOW_STATE',
);
await bad(['make', ...proof(f, [...base, 'arbitrary', path.join(scratch, 'format')])], /Choose/);
ok('Stale sheet, altered reference and unsupported print choice do not produce a document');
const report = take('device', 'period-fiscal');
const opts = ['period', report, ...base];
await bad([...opts, '--period-pin', corrupt(single.sha)], /Period anchor/);
await bad([...opts, '--csv', take('device', 'period-publication', 'csv')], /Different csv/);
await bad([...opts, '--xlsx', take('device', 'period-registration', 'xlsx')], /Different xlsx/);
assert.throws(() => period({ ...single, asOf: '2028-01-01' }, [file]));
assert.throws(() => period(single, [file, file]));
assert.throws(() => period(sample('two-period'), [sample('multi')]));
assert.throws(() => period(snapshot({ ...fiscal, count: 0 }, digest), [file]));
assert.throws(() => period(single, [drift]));
assert.throws(() => period(single, []));
assert.throws(() =>
  periodFiles(snapshot({ ...pStress, rows: [...pStress.rows, pStress.rows[0]], count: 301 }, digest)),
);
assert.throws(() => periodFiles(snapshot({ ...fiscal, totals: blank.totals }, digest)));
ok(
  'Wrong scope, duplicate or missing case, withdrawn row, pin mismatch, altered totals and spreadsheet substitutions',
);
const work = path.join(papers, f + '-work'),
  vals = Object.fromEntries(readdirSync(work).map((n) => [n, raw(path.join(work, n))]));
const target = path.join(scratch, 'copy');
exactSet(target, vals, true);
assert.throws(() => exactSet(target, vals, true), /EEXIST/);
for (const n of Object.keys(vals)) {
  const t = path.join(target, n),
    b = Buffer.from(vals[n]);
  b[Math.floor(b.length / 2)] ^= 1;
  unlinkSync(t);
  put(t, b);
  assert.throws(() => exactSet(target, vals, false), /File differs/);
  unlinkSync(t);
  assert.throws(() => exactSet(target, vals, false), /Unexpected/);
  put(t, vals[n]);
}
put(path.join(target, 'extra.txt'), 'demo');
assert.throws(() => exactSet(target, vals, false), /Unexpected/);
const link = path.join(scratch, 'symlink');
symlinkSync(base[0], link);
assert.throws(() => raw(link), /type/);
unlinkSync(link);
symlinkSync(work, link, 'dir');
assert.throws(() => exactSet(link, vals, false), /tree/);
unlinkSync(link);
assert.throws(() => raw(base[0], 100));
assert.throws(() => raw(work));
ok('Folder must be new; reject missing, extra or altered members, symlinks, wrong kind and oversize inputs');
await bad(
  ['check', ...proof(f, [...base, 'work', work]), '--zip', take('device', 'refs', 'zip')],
  /Package differs/,
);
const alpha = raw(take('device', 'work', 'zip'));
alpha[44] ^= 1;
const z = path.join(scratch, 'changed.zip');
put(z, alpha);
await bad(['check', ...proof(f, [...base, 'work', work]), '--zip', z], /Package differs/);
ok('No extraction: wrong selection and one changed byte reject even an intact comparison directory');
const info = {
  schema: 'AXL-REPLAY/1',
  trainingOnly: true,
  tests,
  passed: tests.length,
  sources,
  outputs,
  periods,
  layoutCases,
};
put(path.join(out, 'replay.json'), pretty(info));
console.log('Done:', tests.length, 'groups,', outputs.length, 'print sets,', periods.length, 'registers');
