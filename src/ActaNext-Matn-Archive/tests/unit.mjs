// Standalone deterministic contract checks. No requests, real people, production records, or live approvals.
import assert from 'node:assert/strict';
import { readFileSync, writeFileSync } from 'node:fs';
import { createHash, pbkdf2Sync, createDecipheriv, randomBytes } from 'node:crypto';
import { gunzipSync } from 'node:zlib';
import {
  canonical,
  digest,
  sha,
  fit,
  sniff,
  clean,
  utf8,
  byteString,
  from64,
  pack64,
  config,
  validSetting,
  printJson,
  engine,
  limit,
  textOf,
} from '../core/base.mjs';
import { query, grams, request, fold, segments, compact, extract, makeIndex } from '../core/search.mjs';
import { words } from '../core/recognize.mjs';
import { prepare, rectify, slope } from '../core/pixels.mjs';
import {
  checkResult,
  verifyPair,
  checkPhotos,
  inspect,
  advance,
  allowed,
  summary,
  row,
  service,
  errorCode,
} from '../core/ledger.mjs';
import { seal, open, password, validEnvelope, jsonStrict } from '../core/box.mjs';
import {
  fixture,
  check,
  buildIndex,
  makeKey,
  makeFolder,
  buildEntry,
  findUser,
  update,
  merge,
  encryptDevice,
  decryptDevice,
  capacity,
} from '../core/shelf.mjs';
import { describe, splitDelta, report, register, slotName, reminder } from '../client/labels.mjs';
import cases from '../samples/ink/index.json' with { type: 'json' };
import results from '../reports/ocr.json' with { type: 'json' };
import portable from '../reports/device-ocr.json' with { type: 'json' };
import truth from '../samples/ink/truth.json' with { type: 'json' };
const ok = [],
  suite = [];
function test(title, fn) {
  suite.push([title, fn]);
}
const eq = assert.deepEqual,
  th = assert.throws,
  ng = assert.rejects;
const e = (code) => (x) => x.public === true && x.code === code;
const read = (p) => readFileSync(new URL('../' + p, import.meta.url));
const hash = (b) => createHash('sha256').update(b).digest('hex');
const parsed = (b) => JSON.parse(byteString(b)),
  clone = structuredClone;
const files = Object.fromEntries(cases.map((c) => [c.key, read('samples/ink/' + c.file)]));
const library = {
  pre: parsed(gunzipSync(read('support/initial.json.gz'))),
  records: Object.fromEntries(cases.map((c) => [c.key, pack64(files[c.key])])),
};
const db = fixture('oran', library),
  tlem = fixture('tlemcen', library);
const audit = check(db, 'oran');
const lookup = (k) => db.list.find((i) => i.record.meta.source.key === k);
const initial = (k) => inspect(lookup(k).record);
const w = findUser('oran.writer'),
  alt = findUser('oran.writer2'),
  rev = findUser('oran.reviewer');
const extra = makeFolder(makeKey('local'), 'ACT-2026-0099', 'ملف إدراج مصطنع');
const field = {
  from: 'sample',
  source: 'receipt',
  raw: library.records.receipt,
  kind: 'notice',
  title: 'إشعار اختبار',
  settings: config('ara'),
};
const add = (who = w, folder = 'oran-0002', patch = {}) => buildEntry(db, who, folder, { ...field, ...patch });
const sg = (k, person, op, data) => update(db, person, summary(initial(k)), op, data);
const good = { checked: true, pages: ['تحرير مصطنع لمطابقة النص'] },
  reason = { reason: 'سبب تدريبي لإعادة الفحص' };
const fake = (record, patch) => {
  const r = clone(record);
  patch(r);
  return r;
};
const q = (term, phrase = false) => ({ term, phrase });
const list = buildIndex(audit.rows);
const contains = (k, s, f) => list(q(s, f)).some((c) => c.source.key === k);
const secret = randomBytes(19).toString('hex') + ' e\u0301';
test('AXJ/1: NFC, LF and key order; independent SHA-256 oracle', () => {
  const v = { z: 'e\u0301\r\n1', a: ['س', true, 0, null] };
  eq(canonical(v), '{"a":["س",true,0,null],"z":"é\\n1"}');
  eq(digest(v), hash(canonical(v)));
  eq(sha(''), hash(''));
  for (const a of [3.5, -0, undefined, NaN, Infinity, 2 ** 53, { constructor: 3 }, { مفتاح: true }])
    th(() => canonical(a));
  let x = [];
  for (let i = 0; i < 34; i++) x = [x];
  th(() => canonical(x));
});
test('Strict UTF-8, base64, scalar cleaning, canonical JSON and invisible controls', () => {
  eq(clean(' عـق\u200fد\t\u202e١\r\n ت\x01 '), 'عـقد ١\n ت');
  th(() => byteString(Uint8Array.of(255)));
  th(() => from64('Zh=='));
  th(() => from64('YWJj', 2));
  th(() => jsonStrict(utf8('{"a":1,"a":2}')));
  th(() => jsonStrict(utf8('{ "x": 4 }')));
  eq(byteString(from64(pack64(utf8('عقد')))), 'عقد');
});
test('Media signatures and sizes, SHA-256 pinned for all eleven fixtures', () => {
  let bytes = 0;
  for (const c of cases) {
    const b = files[c.key];
    eq(sniff(b).type, c.file.split('.').at(-1));
    eq(b.length, c.size);
    bytes += b.length;
    eq(sha(b), hash(b));
    eq(sha(b), c.sha);
    eq(hash(from64(pack64(b))), c.sha);
  }
  eq(bytes, 638999);
});
test('Media admission rejects animation, impossible dimensions, truncated images, type guessing and malformed PDF tail', () => {
  let a = Buffer.from(files.jasmine);
  a.writeUInt32BE(6001, 16);
  th(() => sniff(a), e('ARC_PIXELS'));
  a.writeUInt32BE(5000, 16);
  a.writeUInt32BE(5000, 20);
  th(() => sniff(a), e('ARC_PIXELS'));
  a = Buffer.from(files.jasmine);
  a.write('acTL', 37);
  th(() => sniff(a));
  for (const b of [
    files.jasmine.subarray(0, -2),
    files.avis.subarray(0, -24),
    files.duo.subarray(0, -5),
    new Uint8Array(0),
    new Uint8Array(limit.bytes + 1),
    utf8('bad'.repeat(20)),
  ])
    th(() => sniff(b));
});
test('Raster limits and exact settings: orientation, language, layout, deskew', () => {
  eq(fit(590, 760, true), [1180, 1520]);
  eq(fit(4000, 3000), [1800, 1350]);
  th(() => fit(5900, 40));
  assert(validSetting(config()));
  for (const data of [{ turn: '90' }, { layout: 'other' }, { engine: 1 }, { lang: 'ara+eng' }, { deskew: 1 }])
    assert(!validSetting({ ...config(), ...data }));
});
test('Pixel operations: reversible right angles, no input writes or fictitious tilt on blank sheets', () => {
  const gray = Uint8Array.from({ length: 120 * 80 }, (_, i) => i % 233),
    r = { w: 120, h: 80, gray };
  const k = hash(gray);
  eq(rectify(rectify(r, 90), 270), r);
  eq(rectify(rectify(r, 180), 180), r);
  eq(rectify(r, 90).w, 80);
  eq(hash(gray), k);
  for (const v of [0, 222, 255]) {
    const a = { ...r, gray: new Uint8Array(120 * 80).fill(v) };
    eq(slope(a), 0);
    const out = prepare(a, config());
    eq(out.angle, 0);
    eq(out.data, a.gray);
  }
  th(() => rectify(r, 45));
});
test('Projection measurement on independent slanted rows at −2 and +3 degrees', () => {
  for (const a of [-2, 3]) {
    let w = 840,
      h = 1100,
      gray = new Uint8Array(w * h).fill(253);
    for (let y = 90; y < 980; y += 50)
      for (let x = 60; x < 750; x++)
        if (x % 39 < 30)
          for (let j = 0; j < 7; j++)
            gray[w * (y + j + Math.round(x * Math.tan((Math.PI * a) / 180))) + x] = 14;
    const raw = { w, h, gray };
    assert(Math.abs(slope(raw) + a * 100) <= 10);
    eq(prepare(raw, { ...config(), deskew: false }).angle, 0);
    const out = prepare(raw, config());
    assert(out.w > w && out.h > h && out.data.length === out.w * out.h);
  }
});
test('TSV boxes, NFC, control trimming and bounded per-word confidence', () => {
  const t = '5\t1\t2\t3\t4\t1\t10\t20\t20\t30\t74.8\t  دار \u200f\n';
  const u = t.replace('دار', 'Ville').replace('74.8', '120');
  eq(words('4\t1\n' + t + u, 100, 100), [
    [
      ['دار', 10, 20, 20, 30, 75],
      ['Ville', 10, 20, 20, 30, 100],
    ],
  ]);
  th(() => words(t, 26, 70), e('ARC_DENSE'));
  th(() => words(t.repeat(1601), 120, 80), e('ARC_DENSE'));
});
test('Known corpus: labels are hashed separately; initial records point to machine-only regions and previews', () => {
  eq(results.pages, 13);
  eq(portable.results.length, results.results.length);
  for (let r of results.results) {
    eq(r.textSha, hash(r.raw));
    eq(r.refSha, hash(truth[r.id].pages[r.page - 1]));
    let p = library.pre[r.id];
    if (p) {
      const page = p.result.pages[r.page - 1];
      eq(page.image, r.photo);
      eq(digest(page), r.pageSha);
      eq(textOf(page), r.raw);
      eq(sha(from64(p.photos[r.page - 1])), r.photo);
    }
  }
});
test('Search normalization: Arabic and Latin marks, variants, ligatures and both digit families', () => {
  eq(fold('إِيدَاع، شِـقَّة، على يَدٍ'), 'ايداع شقه علي يد');
  eq(fold('DÉPÔT · Œuvre ۱۲۳/٤٥٦'), 'depot oeuvre 123 456');
  eq(fold('أُسْــــــــتَاذ'), 'استاذ');
  eq(compact('9 350 000 33'), '9350000 33');
  eq(compact('9 350 000\nمرجع'), '9350000\nمرجع');
});
test('Highlight tracing preserves the complete source, including combining marks and emoji', () => {
  for (let [src, term] of [
    ['prix : 9\u202f350 000 DA', '٩٣٥٠٠٠٠'],
    ['بِطاقَة شَقَّة بالتقسيط', 'شقه'],
    ['🌿 Œuvre de dépôt', 'oeuvre depot'],
    ['إِشعار ص ٢١', 'اشعار'],
  ]) {
    let z = segments(src, term);
    eq(z.map((v) => v[1]).join(''), src);
    assert(z.some((v) => v[0]));
  }
});
test('Nonblank meaningful terms, short-word fallback, distinct trigrams and query complexity cap', () => {
  eq(grams('سلسلة بحث بحث'), ['بحث', 'سلس', 'لسل', 'سلة'].sort());
  eq(request(q('١٢')).grams, []);
  for (let bad of ['-*', 'س\nب', 'x'.repeat(111), Array.from({ length: 13 }, (_, i) => 'k' + i).join(' ')])
    th(() => request(q(bad)));
  th(() => request({ ...q('abc'), office: 'oran' }));
  assert(list(q('ال')).length > 1);
});
test('Search compares the current transcription, not a previously misread 27', () => {
  assert(contains('jasmine', 'عمارة ١٧', true));
  assert(!contains('jasmine', 'عمارة ۲۷', true));
  assert(contains('reglement', 'reglement'));
  eq(list(q('9 350 000', true)).length, 2);
  eq(list(q('تسوية')).length, 1);
  eq(list(q('copropriete'))[0].page, 1);
});
test('Conjunction can cross pages, phrases cannot; amount ending page 1 remains searchable', () => {
  const x = clone(audit.rows[0]);
  x.texts = ['الصفحة 9 350 000', 'étude AXR'];
  x.index = makeIndex(x.card, x.texts);
  eq(query([x], q('9350000')).length, 1);
  eq(query([x], q('000 etude')).length, 1);
  eq(query([x], q('000 etude', true)), []);
  eq(query([x], q('etude axr', true))[0].page, 1);
});
test('Device postings lists and direct scan agree over every token and sliding trigram of the Oran seed', () => {
  let terms = new Set();
  for (let r of audit.rows)
    for (let sect of r.index.sections)
      for (let k of sect.split(' '))
        if (k.length) {
          terms.add(k);
          for (let i = 0; i < k.length; i++) terms.add(k.slice(i, i + 3));
        }
  for (let term of terms) {
    let t = q(term);
    eq(list(t), query(audit.rows, t));
  }
  assert(terms.size > 180);
});
test('Held and stale text do not create hits or snippets, but remain visible in the unfiltered log', () => {
  const a = sg('jasmine', rev, 'hold', reason);
  let f = buildIndex(check(a.db, 'oran').rows);
  eq(f(q('عمارة 17')), []);
  eq(f(q('وصف الشقة بحي الياسمين')), []);
  assert(f(q('')).find((r) => r.state === 'held' && !r.snippet));
  const v = row(initial('jasmine'), true);
  eq(query([v], q('الياسمين')), []);
  eq(query([v], q(''))[0].stale, true);
});
test('Extracted number lines are suggestions, bounded and categorized without mutating the record', () => {
  const p = ['رقم المرجع 03\nالمساحة 83 متر\nتاريخ 12/12/2026\nPrix : 3 DA\nبدون رقم'];
  const source = clone(p);
  eq(
    extract(p).map((x) => x.kind),
    ['reference', 'area', 'date', 'money'],
  );
  eq(extract(['1\n'.repeat(100)]).length, 40);
  eq(p, source);
});
test('Initial inventory, separate offices and deterministic preset commitments', () => {
  const a = audit.stats;
  eq([a.documents, a.folders, a.approved, a.originalBytes, a.events, a.pages], [5, 14, 2, 290252, 17, 6]);
  eq(check(fixture('oran', library), 'oran').stats.root, a.root);
  eq(check(tlem, 'tlemcen').stats.events, 4);
  th(() => check(db, 'tlemcen'), e('ARC_SHELF'));
});
test('Original and preview SHA-256: a changed byte, reused photo or missing companion fails closed', () => {
  for (const mut of [
    (x) => {
      x.list[0].original = library.records.jasmine;
    },
    (x) => {
      x.list[0].previews = lookup('jasmine').previews;
    },
    (x) => {
      x.list[0].previews = [];
    },
    (x) => {
      x.list[0].previews[0].seq = 3;
    },
  ])
    th(() => check(fake(db, mut), 'oran'));
  th(() => checkPhotos(initial('jasmine'), library.pre.lot.photos));
});
test('Event hash, order, timestamp, actor and predecessor are independently checked', () => {
  const r = lookup('jasmine').record;
  for (const mut of [
    (x) => x.events.reverse(),
    (x) => x.events.splice(2, 1),
    (x) => {
      x.events.at(-1).prev = null;
    },
    (x) => {
      x.events[1].by = 'reviewer';
    },
    (x) => {
      x.events[1].sha = 'f'.repeat(64);
    },
    (x) => {
      x.events[2].at = '2025-12-12T14:22:03.000Z';
    },
    (x) => {
      x.meta.title = 'وصف جديد';
    },
  ])
    th(() => inspect(fake(r, mut)));
});
test('Even rehashed fabricated approvals fail for a writer, reused command, or absent acknowledgement', () => {
  for (let p of [
    { by: 'writer', role: 'writer' },
    { by: 'writer' },
    { data: { checked: false } },
    { command: lookup('jasmine').record.events[0].command },
  ]) {
    const r = clone(lookup('jasmine').record),
      event = r.events.at(-1);
    Object.assign(event, p);
    delete event.sha;
    event.sha = digest(event);
    th(() => inspect(r));
  }
});
test('Recognition structure refuses an engine mismatch, excess pages, impossible boxes, confidences and images', () => {
  let v = initial('jasmine');
  const input = (data) => checkResult(data, v.meta, v.cfg);
  assert(input(v.result));
  for (const mut of [
    (z) => {
      z.engine = engine + '?';
    },
    (z) => z.pages.push(z.pages[0]),
    (z) => {
      z.pages[0].w = 1;
    },
    (z) => {
      z.pages[0].lines[0][0][1] = 1800;
    },
    (z) => {
      z.pages[0].lines[0][0][5] = 101;
    },
    (z) => {
      z.pages[0].angle = 501;
    },
    (z) => {
      z.pages[0].image = 'A';
    },
  ])
    th(() => input(fake(v.result, mut)));
});
test('Device admission: identity, office, duplicate bytes, closed file, title and strict settings', () => {
  for (let who of [rev, findUser('tlemcen.writer')]) th(() => add(who), e('DENIED'));
  th(() => add(w, 'oran-0001'), e('DENIED'));
  th(() => add(w, undefined, { raw: library.records.jasmine }), e('ARC_DUPLICATE'));
  for (let x of [
    { title: '=' },
    { title: '<صورة>' },
    { kind: 'letter' },
    { title: 'ي'.repeat(91) },
    { settings: { ...config(), turn: 100 } },
  ])
    th(() => add(w, undefined, x));
  eq(add().card.state, 'queued');
});
test('A job can only be completed by the worker; cancellation, failure code, bounded retries and unchanged original', () => {
  let r = add();
  const engineUser = { id: 'engine', office: 'oran', duty: 'worker' };
  for (let i = 1; i <= 4; i++) {
    th(() => update(r.db, w, r.card, 'fail', { code: 'ARC_FAILED' }), e('DENIED'));
    r =
      i === 1
        ? update(r.db, w, r.card, 'cancel', reason)
        : update(r.db, engineUser, r.card, 'fail', { code: 'ARC_PROTECTED' });
    eq(r.card.state, 'failed');
    eq(r.card.tries, i);
    eq(r.card.sha, hash(files.receipt));
    if (i < 4) r = update(r.db, w, r.card, 'retry', { settings: config('ara'), ...reason });
  }
  th(() => update(r.db, w, r.card, 'retry', { settings: config(), ...reason }), e('ARC_STATE'));
  eq(check(r.db, 'oran').stats.pending, 0);
  eq(errorCode('unrecognized'), 'ARC_ENGINE');
});
test('Old tag conflicts, target relinking and stale review do not mutate a committed record', () => {
  let r = sg('lot', alt, 'submit', good);
  let live = summary(initial('lot'));
  th(() => update(r.db, w, live, 'submit', good), e('ARC_STALE'));
  th(() => update(r.db, rev, { ...r.card, folder: 'oran-0002' }, 'approve', { checked: true }));
  th(() => advance(lookup('lot').record, { op: 'submit' }, ''), e('ARC_TAG'));
  assert(initial('lot').state === 'draft');
});
test('All pages must be nonempty, bounded and confirmed before submission', () => {
  for (let patch of [
    { checked: false },
    { extra: true },
    { pages: [] },
    { pages: ['  '] },
    { pages: ['ok', 'ok'] },
    { pages: ['##'] },
    { pages: ['v'.repeat(14001)] },
  ])
    th(() => sg('lot', w, 'submit', { ...good, ...patch }));
});
test('Writer and reviewer have different transitions; reapproval required after reopening or hold/restore', () => {
  let x = sg('lot', w, 'submit', good);
  th(() => update(x.db, w, x.card, 'approve', { checked: true }), e('DENIED'));
  x = update(x.db, rev, x.card, 'return', reason);
  eq(x.card.state, 'returned');
  x = update(x.db, alt, x.card, 'submit', good);
  x = update(x.db, rev, x.card, 'approve', { checked: true });
  eq(x.card.state, 'approved');
  let held = update(x.db, rev, x.card, 'hold', reason);
  let restored = update(held.db, rev, held.card, 'restore', reason);
  eq(restored.card.state, 'returned');
  eq(update(x.db, rev, x.card, 'reopen', reason).card.state, 'returned');
  th(() => update(restored.db, rev, restored.card, 'approve', { checked: true }));
  eq(allowed(initial('lot'), 'reader'), []);
});
test('Worker bridge replays receipt, emits no raw text on hold and recovers the prior text after restore', () => {
  const r = lookup('jasmine').record,
    tag = initial('jasmine').tag;
  let x = service({ mode: 'check', record: r });
  eq(x.card.tag, tag);
  eq(x.preview, 2);
  assert(x.grams.length > 60);
  x = service({
    mode: 'change',
    record: r,
    action: {
      op: 'hold',
      by: 'reviewer',
      role: 'reviewer',
      data: reason,
      at: '2026-12-15T09:10:01.899Z',
      command: 'ok9',
    },
    condition: tag,
  });
  eq(x.texts, []);
  eq(x.grams, []);
  eq(x.entry.prev, r.events.at(-1).sha);
  assert(x.images.length === 1);
  let rec = { ...r, events: [...r.events, x.entry] };
  let back = service({
    mode: 'change',
    record: rec,
    action: {
      op: 'restore',
      by: 'reviewer',
      role: 'reviewer',
      data: reason,
      at: '2026-12-15T09:11:00.000Z',
      command: 'ok10',
    },
    condition: x.card.tag,
  });
  eq(back.texts, initial('jasmine').texts);
  eq(back.card.state, 'returned');
});
test('Two uploaded records can extend different branches without overwriting the local branch', () => {
  const left = sg('lot', alt, 'submit', good);
  const right = sg('delivery', w, 'submit', { ...good, pages: ['Témoin français'] });
  const union = merge(left.db, right.db);
  eq(union.summary.updated, 1);
  eq(check(union.db, 'oran').stats.events, 19);
  eq(merge(union.db, db).summary.updated, 0);
  eq(check(merge(union.db, db).db, 'oran').stats, check(union.db, 'oran').stats);
});
test('Restore refuses a fork even at equal length and a separate seed omission', () => {
  let x = sg('delivery', w, 'submit', good),
    y = sg('delivery', alt, 'submit', good);
  th(() => merge(x.db, y.db), e('ARC_DIVERGED'));
  th(() =>
    check(
      fake(db, (z) => z.list.shift()),
      'oran',
    ),
  );
  th(() => merge(db, tlem));
});
test('Independent local references: immutable anchors, duplicate references, and conflicting IDs', () => {
  const withFolder = (v) => ({ ...db, folders: [...db.folders, v] });
  let a = withFolder(extra);
  eq(merge(db, a).summary.folders, 1);
  eq(merge(a, db).db.folders.length, 15);
  th(() => merge(a, withFolder({ ...extra, id: makeKey('local') })), e('ARC_DIVERGED'));
  th(() => check(withFolder({ ...extra, ref: 'ACT-2026-0001' }), 'oran'), e('ARC_DUPLICATE'));
  th(() => makeFolder(makeKey('local'), 'ACT-2026-0000', 'وهران'));
});
test('Conservative capacity checks precede storage', () => {
  th(() => capacity({ list: Array.from({ length: 33 }, () => db.list[0]) }), e('ARC_LIMIT'));
  th(() => capacity({ list: [{ record: { meta: { bytes: limit.total + 1 } } }] }), e('ARC_LIMIT'));
  th(
    () =>
      capacity({
        list: [{ record: { meta: { bytes: 101 } }, original: { length: limit.archive }, previews: [] }],
      }),
    e('ARC_LIMIT'),
  );
});
test('Exported JSON must be exact, not a duplicate-key or shortened representation. It does not prove identity', () => {
  const r = lookup('jasmine').record,
    json = printJson(r);
  const o = verifyPair(utf8(json), files.jasmine);
  eq(o.tip, initial('jasmine').tip);
  eq(o.identityVerified, false);
  eq(o.recordSha, hash(json));
  for (const bad of [
    json.trim(),
    JSON.stringify(r),
    json.replace('{', '{"meta":1,'),
    json.replace('عمارة 17', 'عمارة ١٧'),
  ])
    th(() => verifyPair(utf8(bad), files.jasmine));
  th(() => verifyPair(utf8(json), files.lot));
});
test('Plain exports: formula prefix, embedded quotes, current and original transcription, missing proof notice', () => {
  let v = initial('jasmine');
  let csv = register([{ ...summary(v), title: '   +42;"X"' }]);
  assert(csv.startsWith('\ufeff'));
  assert(csv.includes('"\'   +42;""X"""'));
  const text = report(lookup('jasmine').record, v);
  assert(text.includes('27') && text.includes('17') && text.includes(v.tip));
  eq(slotName('title'), 'سند الملكية');
  let f = db.folders[3];
  assert(reminder(f).includes('هوية المشتري') && !reminder(f).includes('هوية البائع'));
});
test('Difference markers retain the complete 17 vs 27 word and handle added lines', () => {
  const d = describe(initial('jasmine')).find((v) => v.i === 3);
  eq([d.prev, d.next], ['27', '17']);
  eq(splitDelta('A', 'A'), null);
  eq(splitDelta('', 'نص').next, 'نص');
});
test('Password policy checks NFC code points, lengths and invisible characters', () => {
  eq(password(secret), secret.normalize('NFC'));
  for (const p of [
    'a'.repeat(11),
    'a'.repeat(129),
    secret + '\u200b',
    ' ' + secret,
    secret + ' ',
    secret + '\u2028',
  ])
    th(() => password(p), e('ARC_PASSWORD'));
});
test('Authenticated encryption: fresh salt/IV, independent Node AES-GCM and PBKDF2 oracle', async () => {
  let src = utf8('تدريب / aucun secret réel'),
    a = await seal('device', src, secret),
    b = await seal('device', src, secret);
  assert(validEnvelope('device', a));
  assert(!validEnvelope('postgres', a));
  assert(a.length === src.length + 56);
  assert(hash(a) !== hash(b));
  let key = pbkdf2Sync(secret.normalize('NFC'), a.subarray(0, 24), 600000, 32, 'sha256');
  const cipher = createDecipheriv('aes-256-gcm', key, a.subarray(24, 36));
  cipher.setAAD(a.subarray(0, 40));
  cipher.setAuthTag(a.subarray(-16));
  const raw = Buffer.concat([cipher.update(a.subarray(40, -16)), cipher.final()]);
  eq(hash(raw), hash(src));
  eq(await open('device', a, secret), src);
});
test('Envelope separation and fail-closed behavior for changed key, length, salt, IV, payload, tag or purpose', async () => {
  let a = await seal('postgres', utf8('PGDMP mock'), secret);
  await ng(open('device', a, secret), e('ARC_ENVELOPE'));
  await ng(open('postgres', a.subarray(0, -1), secret), e('ARC_ENVELOPE'));
  await ng(open('postgres', a, secret + '.'), e('ARC_DECRYPT'));
  for (let i of [8, 24, 40, a.length - 1]) {
    const b = a.slice();
    b[i] ^= 1;
    await ng(open('postgres', b, secret), e('ARC_DECRYPT'));
  }
});
test('Device backup round trip replays all hashes, avoids pending jobs, and rejects an office mismatch', async () => {
  await ng(encryptDevice(add().db, secret), e('ARC_BUSY'));
  let buf = await encryptDevice(db, secret);
  assert(!Buffer.from(buf).includes('jasmine'));
  let f = await decryptDevice(buf, secret, 'oran');
  eq(f.stats, audit.stats);
  eq(f.db, db);
  await ng(decryptDevice(buf, secret, 'tlemcen'), e('ARC_SHELF'));
});
test('AEAD alone does not vouch for a supplied dataset: semantic invalidity is rejected after decrypt', async () => {
  let v = { schema: 'AXR-COPY/1', at: new Date().toISOString(), root: audit.stats.root, shelf: clone(db) };
  v.shelf.list[0].record.events[1].data.pages[0].lines.pop();
  let encrypted = await seal('device', utf8(JSON.stringify(v)), secret);
  await ng(decryptDevice(encrypted, secret, 'oran'), e('ARC_INTEGRITY'));
});
for (const [title, fn] of suite) {
  try {
    await fn();
    ok.push(title);
    console.log('PASS', ok.length, title);
  } catch (err) {
    console.error('FAIL', title);
    throw err;
  }
}
const out = { suite: 'unit', ok, count: ok.length, baseline: audit.stats };
if (process.argv[2]) writeFileSync(process.argv[2], printJson(out), { flag: 'wx', mode: 0o600 });
console.log('DONE unit', ok.length);
