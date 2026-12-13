import test from 'node:test';
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { readdirSync } from 'node:fs';
import { unzipSync } from 'fflate';
import { open, read, root, rules } from '../tools/env.mjs';
import { nodeType } from '../tools/node-type.mjs';
import { utf8, checkText, limits, equal, sourceFields } from '../src/inputs.mjs';
import { prepare, bytes } from '../src/run.mjs';
import { layout, WIDTH, HEIGHT } from '../src/pages.mjs';
import { loadAssets } from '../src/assets.mjs';
import {
  draft,
  agents,
  axf,
  json,
  digest,
  asSource,
  prefix,
  bundle,
  contract,
  typography,
  longDraft,
  book,
} from './factory.mjs';
const type = nodeType();
const src = open(read(axf));
const choose = (s, k = s.defaultKey) => prepare(s, k, type);
const financeTrace = json('examples/finance-trace.json');
const pin = financeTrace.lastObserved;
const error = (f, code) => assert.throws(f, (err) => err.press === code, 'expected ' + code);
const corrupted = (a, i = 0) => {
  const b = a.slice();
  b[i] ^= 1;
  return b;
};
const hash = (x) => createHash('sha256').update(x).digest('hex');
const unseal = (x) => {
  const { sha, ...o } = x;
  return { ...o, sha: digest(o) };
};
function audit(out) {
  const t = out.trace;
  assert.equal(t.profileTarget, 'PDF/A-2u');
  assert.equal(t.trainingOnly, true);
  assert.equal(t.signature, false);
  assert.equal(t.pdf.sha256, hash(out.pdf));
  assert.equal(t.pdf.bytes, out.pdf.length);
  assert.equal(t.pdf.pages, out.plan.sheets.length);
  assert.equal(t.pages.length, t.pdf.pages);
  assert.equal(utf8(out.pdf.slice(0, 8)), '%PDF-1.7');
  assert.ok(out.pdf.length < limits.pdf);
  assert.equal(utf8(out.pdf.slice(-6)), '%%EOF\n');
  assert.equal(t.documents.length, out.docs.length);
  for (const [i, d] of out.docs.entries()) {
    const proof = t.documents[i];
    const pairs = new Map();
    let n = 0,
      glyphs = 0;
    const sheets = out.plan.sheets.filter((p) => p.doc === i);
    assert.equal(proof.first, out.plan.sheets.indexOf(sheets[0]) + 1);
    assert.equal(proof.pages, sheets.length);
    for (const [ord, sheet] of sheets.entries()) {
      assert.equal(sheet.ordinal, ord + 1);
      const ops = sheet.ops.filter((o) => o.kind === 'text');
      assert.ok(ops.some((o) => o.line.raw === d.wordSha));
      assert.ok(ops.some((o) => o.line.raw === d.fields.notice));
      for (const [j, o] of ops.entries()) {
        const [a, b, c, e] = o.bounds;
        assert.ok(a > 22 && b > 10 && c < WIDTH - 22 && e < HEIGHT - 12 && c > a && e > b);
        for (const prev of ops.slice(0, j)) {
          const [x, y, right, bottom] = prev.bounds;
          assert.ok(
            Math.min(right, c) - Math.max(x, a) <= 0.501 || Math.min(bottom, e) - Math.max(y, b) <= 0.501,
          );
        }
        assert.ok(
          o.line.glyphs.every((g) => g.u && g.id > 0 && Number.isFinite(g.x) && Number.isFinite(g.y)),
        );
        n++;
        glyphs += o.line.glyphs.length;
        if (o.field) pairs.set(o.field, (pairs.get(o.field) || '') + o.line.raw);
      }
    }
    assert.deepEqual(Object.fromEntries(pairs), d.fields);
    assert.equal(n, proof.spans);
    assert.equal(glyphs, proof.glyphs);
    assert.equal(proof.word.sha256, hash(d.word));
    assert.equal(proof.paragraphCount, d.lines.length);
    assert.equal(utf8(out.files[proof.text.name]), d.lines.join('\n\n') + '\n');
    assert.deepEqual(
      proof.fieldsSha256,
      Object.fromEntries(Object.entries(d.fields).map(([k, v]) => [k, hash(v)])),
    );
  }
  assert.deepEqual(JSON.parse(utf8(out.files['trace.json'])), t);
  const sums = utf8(out.files.SHA256SUMS);
  const names = Object.keys(out.files)
    .filter((k) => k !== 'SHA256SUMS')
    .sort();
  assert.equal(sums, names.map((n) => hash(out.files[n]) + '  ' + n + '\n').join(''));
}
const index = json('samples/index.json');
for (const r of index)
  test(`Reference ${r.dir} ${r.choice}: regenerate all files and reconcile display list`, () => {
    const out = choose(open(read('examples/' + r.source)), r.choice);
    audit(out);
    assert.equal(out.trace.pdf.sha256, r.sha256);
    assert.equal(out.trace.pdf.name, r.file);
    const dir = 'samples/' + r.dir + '/';
    assert.deepEqual(readdirSync(root + dir).sort(), Object.keys(out.files).sort());
    for (const [k, raw] of Object.entries(out.files)) assert.ok(equal(raw, read(dir + k)), k);
  });
test('v0.4 exact Word binaries and trace paragraphs, including receipt before its reversal', () => {
  for (const row of Object.values(financeTrace.prints)) {
    const [doc] = src.documents(row.type);
    assert.equal(doc.wordSha, row.docx.sha256);
    assert.equal(doc.word.length, row.docx.bytes);
    assert.ok(equal(doc.word, read('examples/' + row.name + '.docx')));
    assert.deepEqual(doc.lines, row.docx.paragraphs);
  }
  assert.equal(src.last, pin);
  assert.equal(src.kind, 'finance');
  assert.equal(src.pinned, false);
});
test('Matn original drafts r2 and r6 reproduce original paragraph order', () => {
  for (const [file, record, count] of [
    [draft, 'word', 14],
    [agents, 'representation', 22],
  ]) {
    const raw = read(file);
    const r = json('examples/' + record + '-paragraphs.json');
    const a = open(raw, hash(raw));
    const d = a.documents('contract')[0];
    assert.equal(d.lines.length, count);
    assert.deepEqual(d.lines, r.paragraphs);
    assert.equal(a.revision, r.version);
    assert.equal(a.ref, r.reference);
    assert.equal(a.pinned, true);
    assert.ok(equal(raw, d.word));
  }
});
test('Historical card and receipt are stable across the extra event; package traces keep different source pins', () => {
  const earlier = prefix(10);
  const before = open(asSource(earlier), earlier.ledger.last);
  assert.notEqual(before.last, pin);
  for (const key of ['card:10', 'receipt:10']) {
    const p = choose(before, key),
      q = choose(src, key);
    assert.equal(p.trace.pdf.sha256, q.trace.pdf.sha256);
    assert.ok(equal(p.docs[0].word, q.docs[0].word));
    assert.notEqual(p.trace.source.sha256, q.trace.source.sha256);
    assert.equal(p.trace.documents[0].entrySha, before.last);
  }
  assert.match(src.documents('card:10')[0].lines.join('\n'), /Reste : 0,00 DZD/);
  assert.match(src.documents('card:11')[0].lines.join('\n'), /Reste : 6\u202f000,00 DZD/);
  const rv = src.documents('receipt:11')[0];
  assert.equal(rv.type, 'reversal');
  assert.match(rv.lines.join(' '), /− 6\u202f000,00 DZD/);
  assert.match(rv.lines.join(' '), /Annule le reçu : RC-ORAN-2026-0014-010/);
});
test('Post required; no pending or rejected receipt, no pre-post card or future prefix', () => {
  assert.equal(src.choices.length, 11);
  assert.equal(src.defaultKey, 'card:11');
  assert.deepEqual(
    src.documents('collection').map((x) => x.key),
    ['receipt:6', 'receipt:10', 'receipt:11', 'card:11'],
  );
  for (const k of [
    'receipt:7',
    'receipt:8',
    'receipt:9',
    'card:4',
    'card:12',
    'receipt:011',
    '',
    null,
    'contract',
  ])
    error(() => src.documents(k), 'SELECTION');
  error(() => open(read(draft)).documents('card:11'), 'SELECTION');
  error(() => open(asSource(prefix(4))), 'NOT_POSTED');
  error(() => open(asSource(book({ scheme: 'study', units: 1 }))), 'NOT_POSTED');
  const p = open(asSource(prefix(5)));
  assert.equal(p.defaultKey, 'card:5');
  assert.equal(p.choices.length, 1);
  error(() => p.documents('collection'), 'SELECTION');
});
test('Pin is an external comparison only, source SHA is not the journal tip. Supplying it does not rewrite bytes', () => {
  const raw = read(axf);
  const p = open(raw, pin);
  assert.equal(p.pinned, true);
  assert.equal(p.sourceSha, hash(raw));
  assert.notEqual(hash(raw), pin);
  for (const wrong of ['a'.repeat(64), '', hash(raw), pin.slice(0, 63), pin.toUpperCase()])
    error(() => open(raw, wrong), 'PIN');
  error(() => open(read(draft), pin), 'PIN');
  assert.ok(equal(choose(src).bundle(), choose(p).bundle()));
});
test('Reject stray bytes, wrong top-level schema, unsupported length, corrupt UTF-8, duplicate key and reformatted JSON', () => {
  error(() => open(null), 'FILE');
  error(() => open(new Uint8Array()), 'FILE');
  error(() => open(new Uint8Array(limits.json + 1)), 'SIZE');
  const raw = new Uint8Array(limits.docx + 1);
  raw.set([80, 75]);
  error(() => open(raw), 'SIZE');
  for (const x of ['%PDF-1.7', '\ufeff{}', '[]', '{}\n', '{"schema": "AXP-TRACE/1"}\n'])
    assert.throws(() => open(bytes(x)));
  for (const x of [
    JSON.stringify(bundle()),
    '{"x":1,"x":2}',
    utf8(read(axf)).trimEnd(),
    '{"k":1.5}',
    utf8(read(axf)).replaceAll('\n', '\r\n'),
    '{"k":-0}',
    '{"k":',
  ])
    error(() => open(bytes(x)), 'JSON');
  error(() => open(Uint8Array.from([123, 0x80, 0x80, 125])), 'JSON');
});
test('Recompute the complete AXF projection; a new outer checksum alone is insufficient', () => {
  for (const mutate of [
    (a) => (a.ledger.balance.total.paid = '401000'),
    (a) => (a.entries[7].data.delta = '1'),
    (a) => a.entries.splice(1, 1),
    (a) => (a.ledger.summary = null),
    (a) => (a.entries[8].role = 'reviewer'),
    (a) => (a.ref = 'ACT-2026-0000'),
    (a) => a.entries.push(a.entries[1]),
    (a) => (a.office = 'another'),
    (a) => (a.entries[0].at = '2026-02-30T17:15:12Z'),
    (a) => (a.ledger.posted.calculation.lines[0].amountMinor = '0'),
  ]) {
    const x = bundle();
    mutate(x);
    error(() => open(asSource(unseal(x))), 'REPLAY');
  }
  const a = bundle();
  a.ledger.last = 'b'.repeat(64);
  error(() => open(asSource(a)), 'REPLAY');
  const x = bundle();
  x.entries.at(-1).data.amountMinor = '400';
  x.entries[x.entries.length - 1] = unseal(x.entries.at(-1));
  x.ledger.last = x.entries.at(-1).sha;
  error(() => open(asSource(unseal(x))), 'REPLAY');
});
test('The original journal cannot supply its own tariff list', () => {
  const x = bundle();
  x.rules = rules;
  error(() => open(asSource(unseal(x))), 'REPLAY');
});
test('Strict DOCX envelope and re-serialization see changed bytes in headers, XML, CRC and directory', () => {
  const raw = read(draft);
  for (const i of [2, 4, 6, 8, 14, 18, 22, 26, 28, 30, 74, 1118, 4057, raw.length - 1])
    assert.throws(() => open(corrupted(raw, i)), String(i));
  for (const x of [
    new Uint8Array([80, 75]),
    raw.slice(0, 1100),
    raw.slice(0, -1),
    new Uint8Array([...raw, 0]),
  ])
    assert.throws(() => open(x));
  const malformed = raw.slice();
  malformed[30] = 0xff;
  error(() => open(malformed), 'WORD_PROFILE');
  error(() => open(contract({ note: 'مرجع غير مدعوم' })), 'WORD_PROFILE');
  error(() => open(contract({ ref: '../x' })), 'WORD_PROFILE');
  for (const f of ['Receipt', 'Payment-Card', 'Reversal'])
    error(() => open(read('examples/ActaNext-' + f + '-AR-FR.docx')), 'MONEY_NEEDS_JSON');
});
test('Controls, invisible formatting, too many stacked marks and missing glyphs do not emit a degraded candidate', () => {
  for (const c of [
    '\t',
    '\r',
    '\u200f',
    '\u200c',
    '\ufeff',
    '\u202e',
    '\u2066',
    '\ufffd',
    '\u2028',
    '\u2029',
    '\u0651'.repeat(6),
    '\ufe0f',
    '\u0001',
    '\ud800',
  ])
    error(() => checkText('س' + c + 'ب'), 'CHARACTER');
  error(() => open(contract({ body: 'س\u200fص' })), 'CHARACTER');
  error(() => open(contract({ body: '    ' })), 'EMPTY');
  for (const [c, u] of [
    ['⋅', '22C5'],
    ['🌐', '1F310'],
  ]) {
    const s = open(contract({ body: 'بيان ' + c }));
    error(() => choose(s), 'GLYPH:U+' + u);
  }
});
test('Profile ceilings: no truncation, no orphan continuation, no duplicate section', () => {
  error(() => open(contract({ body: 'ف'.repeat(60000) })), 'CAPACITY');
  error(() => open(contract({ title: 'ل'.repeat(181) })), 'WORD_PROFILE');
  error(
    () => open(contract({ sections: Array(101).fill({ head: 'عنوان', runs: [{ text: 'نص' }] }) })),
    'WORD_PROFILE',
  );
  error(
    () => open(contract({ sections: [{ head: 'ح', runs: Array(6001).fill({ text: 'أ' }) }] })),
    'CAPACITY',
  );
  error(() => layout([], type), 'CAPACITY');
  error(() => layout(Array(33).fill(null), type), 'CAPACITY');
  error(() => choose(open(contract({ body: 'س\n'.repeat(2100) }))), 'CAPACITY');
  error(() => choose(open(contract({ body: ' '.repeat(16500) + 'عقد' }))), 'CAPACITY');
});
test('Material resources pinned independently; ICC and font changes stop rendering', () => {
  for (const [path, code] of [
    ['IBMPlexSansArabic-SemiBold.ttf', 'FONT'],
    ['Amiri-Regular.ttf', 'FONT'],
    ['srgb.icc', 'ICC'],
  ])
    error(() => loadAssets((p) => (p.endsWith(path) ? corrupted(read(p), 55) : read(p))), code);
  assert.equal(Object.keys(type.assets.fonts).length, 4);
  for (const a of Object.values(type.assets.fonts)) assert.equal(hash(a.ttf), a.hash);
});
test('Round-trip a multi-line escaped text including literal angle brackets, bold runs, blank lines, mixed scripts and alignments', () => {
  const out = choose(open(typography()));
  audit(out);
  const d = out.docs[0];
  assert.deepEqual(
    d.snap.view.sections.map((x) => x.align),
    ['left', 'center', 'right', 'justify'],
  );
  assert.equal(d.snap.view.sections[0].runs[0].bold, true);
  assert.ok(d.lines[3].includes('<DZD>'));
  assert.match(d.lines[3], /\n\n/);
  assert.match(d.lines[1], /& contrôle/);
  const q = choose(
    open(contract({ title: 'A & B <C> "D"', body: `\n\nلفظ <وِرْدٌ> حرفي &amp; 'مراجعة'\n\n` })),
  );
  audit(q);
  assert.match(q.docs[0].lines[3], /&amp;/);
  assert.ok(Buffer.from(q.pdf).includes('A &amp; B &lt;C&gt; &quot;D&quot;'));
});
test('Multi-page Arabic: heading repeated, body starts on each page and long clauses keep their order', () => {
  const out = choose(open(longDraft()));
  audit(out);
  assert.ok(out.trace.pdf.pages >= 5);
  for (const s of out.plan.sheets) {
    const p = s.ops.filter((o) => o.field?.endsWith('.body'));
    assert.ok(p.length > 0);
    assert.ok(p.at(-1).bounds[3] < 779.01);
  }
  assert.ok(
    out.plan.sheets.some((p) =>
      p.ops.some((o) => o.kind === 'text' && !o.field && o.line.raw.startsWith('الفقرة التجريبية')),
    ),
  );
});
test('Glyph mapping covers diacritics, price groups, Arabic numerals and technical references', () => {
  const v = type.shape('سند SIM-933/2026-A للدفع 12\u202f500\u202f000,00 دج: مَتْن ١٢٣.', 'B', 'rtl');
  assert.ok(v.width > 1);
  const visual = v.glyphs.map((g) => g.u).join('');
  assert.ok(visual.includes('SIM-933/2026-A'));
  assert.ok(visual.includes('12\u202f500\u202f000,00'));
  assert.ok(visual.includes('١٢٣'));
  for (const g of v.glyphs) {
    const path = type.path(g.f, g.id);
    if (!/\s/u.test(g.u)) assert.match(path, /^[ML]/);
  }
  const value = 'Q'.repeat(601) + ' عربية عربية عَرَبِيَّة <A> في 2 جانفي 2027.\n\n   \n';
  const lines = type.wrap(value, { size: 15.4, face: 'A', max: 200 });
  assert.equal(lines.map((q) => q.raw).join(''), value);
  assert.ok(lines.every((q) => q.width * 15.4 <= 200000));
  const just = type.justify(lines.at(-1), 15.4, 200);
  assert.equal(just, lines.at(-1));
});
test('Detect lost fields and mismatched financial rows before a PDF is generated', () => {
  const [d] = src.documents('card:5');
  d.snap.view.sections[0].rows[0].value = 'changed';
  error(() => sourceFields(d.snap), 'ROWS');
  const [b] = src.documents('receipt:6');
  b.fields.extra = 'name';
  error(() => layout([b], type), 'FIELD');
});
test('Receipt limits: 31 cash entries plus the closing card; larger sets never silently truncate', () => {
  const x = open(asSource(book({ cash: 31 })));
  const v = choose(x, 'collection');
  audit(v);
  assert.equal(v.docs.length, 32);
  assert.equal(Object.keys(v.files).length, 67);
  assert.ok(v.trace.pdf.pages >= 32);
  const y = open(asSource(book({ cash: 32 })));
  assert.equal(y.choices.filter((c) => c.type === 'receipt').length, 32);
  error(() => y.documents('collection'), 'SELECTION');
  assert.equal(y.documents('receipt:34')[0].seq, 34);
});
test('Long payment card and large bilingual reversal remain legible within columns', () => {
  const a = choose(open(asSource(book({ enumCheques: 42, cash: 2 }))));
  audit(a);
  assert.ok(a.trace.pdf.pages >= 3);
  const input = open(
    asSource(
      book({ amount: '9999999999999.99', units: 50, all: true, reason: 'مراجعة للفحص فقط. '.repeat(8) }),
    ),
  );
  for (const k of ['receipt:3', 'receipt:4', 'card:4']) audit(choose(input, k));
});
test('Compare by byte equality, including the complete ZIP; changing one byte fails', () => {
  const a = choose(src, 'collection');
  const zipped = a.bundle();
  const b = unzipSync(zipped);
  assert.deepEqual(Object.keys(a.files).sort(), Object.keys(b).sort());
  for (const [name, data] of Object.entries(a.files)) {
    assert.ok(equal(b[name], data));
    if (name === 'SHA256SUMS') continue;
    assert.deepEqual(a.recognize(data), { file: name, hash: hash(data) });
    assert.equal(a.recognize(corrupted(data, Math.floor(data.length / 2))), null);
  }
  assert.deepEqual(a.recognize(zipped), { file: a.label + '-AXP.zip', hash: hash(zipped) });
  assert.equal(a.recognize(corrupted(zipped, 41)), null);
  assert.equal(a.recognize(read(axf)), null);
  assert.equal(a.recognize(new Uint8Array()), null);
  assert.equal(a.recognize(choose(src, 'card:6').pdf), null);
});
for (const k of ['0002', '0005', '0006', '0007', '0009', '0010'])
  test(
    'v0.4 paired downloads ' +
      k +
      ': real simulator and server exports resolve to identical financial facts, respective exact Word cards',
    () => {
      const list = ['server', 'device'].map((d) => {
        const f = 'tests/data/office/' + d + '-' + k;
        const raw = read(f + '.json');
        const info = JSON.parse(utf8(raw));
        const q = open(raw, info.ledger.last);
        const pack = choose(q);
        audit(pack);
        assert.ok(equal(pack.docs[0].word, read(f + '.docx')));
        assert.equal(q.ref, 'ACT-2026-' + k);
        return {
          balance: info.ledger.balance,
          types: q.choices.map(({ key, type }) => key + '/' + type),
          lines: info.ledger.posted.calculation.lines,
        };
      });
      assert.deepEqual(...list);
    },
  );
test('Local replay: original payment, reversal and card DOCX match all three exports', () => {
  const q = open(read('tests/data/office/finance-local-bundle.json'));
  for (const [k, f] of [
    ['receipt:10', 'receipt'],
    ['receipt:11', 'reversal'],
    ['card:11', 'card'],
  ])
    assert.ok(equal(q.documents(k)[0].word, read('tests/data/office/finance-local-' + f + '.docx')));
});
test('Contract profiles: v0.4 download, Studio, old pinned revision, browser editor head', () => {
  for (const [file, rev] of [
    ['download-r2', 2],
    ['studio-sale-r4', 4],
    ['verified-r7', 7],
    ['browser-verified', 8],
  ]) {
    const raw = read('tests/data/office/' + file + '.docx');
    const s = open(raw, hash(raw));
    assert.equal(s.revision, rev);
    const v = choose(s);
    audit(v);
    assert.ok(equal(raw, v.docs[0].word));
  }
});
