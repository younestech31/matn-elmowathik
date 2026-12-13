// Read only the two training export profiles. This code is deliberately not a
// general ZIP/OOXML reader. Parsed text is data; input never supplies a font,
// an asset, executable code, a formula, an XML entity or an output path.
import { sha256 } from '@noble/hashes/sha2.js';
import { bytesToHex, utf8ToBytes } from '@noble/hashes/utils.js';
import { canonical } from '../bridge/domain/canonical.cjs';
import { finance } from '../bridge/domain/finance.mjs';
import { decode, verifier } from '../bridge/tools/inspect-axf.mjs';
import W from '../bridge/domain/docx.cjs';
export const sha = (x) => bytesToHex(sha256(typeof x === 'string' ? utf8ToBytes(x) : x));
export const utf8 = (x) => new TextDecoder('utf-8', { fatal: true, ignoreBOM: true }).decode(x);
export const equal = (a, b) => a.length === b.length && a.every((n, i) => n === b[i]);
export const assert = (v, k) => {
  if (!v) throw Object.assign(new Error(k), { press: k });
};
export const limits = Object.freeze({
  docx: 2000000,
  json: 24000000,
  pdf: 36000000,
  items: 32,
  pages: 80,
  chars: 60000,
});
export function checkText(s) {
  assert(
    typeof s === 'string' && !/[\p{C}\u2028\u2029\uFFFC\uFFFD]/u.test(s.replaceAll('\n', '')),
    'CHARACTER',
  );
  // No directional override/control characters, unsupported variation sequences,
  // or pathological mark-stacking. Missing font glyphs fail in the shaper as well.
  assert(!/[\uFE00-\uFE0F]|\p{M}{6}/u.test(s), 'CHARACTER');
  return s;
}
const titleRow = (s) => [s.view.notice, s.view.ref, 'مراجعة ' + s.revision].join('   •   ');
export function paragraphs(s) {
  return [
    titleRow(s),
    s.view.title,
    ...s.view.sections.flatMap((k) => [k.head, k.runs.map((a) => a.text).join('')]),
  ];
}
export function sourceFields(s) {
  const v = s.view;
  const fields = { notice: v.notice, ref: v.ref, revision: 'مراجعة ' + s.revision };
  if (v.financial) {
    const parts = v.title.split(' · ');
    assert(parts.length === 2, 'FORMAT');
    fields.title = parts[0];
    fields.subtitle = parts[1];
  } else fields.title = v.title;
  v.sections.forEach((section, i) => {
    fields[`s${i}.head`] = section.head;
    if (v.financial) {
      const composed = section.rows
        .map((r) => [r.ar, r.fr].filter(Boolean).join(' / ') + (r.ar || r.fr ? ' : ' : '') + r.value)
        .join('\n');
      assert(composed === section.runs.map((r) => r.text).join(''), 'ROWS');
      section.rows.forEach((row, j) => {
        for (const prop of ['ar', 'fr', 'value']) if (row[prop]) fields[`s${i}.${j}.${prop}`] = row[prop];
      });
    } else fields[`s${i}.body`] = section.runs.map((a) => a.text).join('');
  });
  for (const t of Object.values(fields)) assert(checkText(t).trim(), 'EMPTY');
  return fields;
}
function article(bytes) {
  // Trust neither declared CRC nor directory offsets. Select six literal,
  // ordered, uncompressed entries via bounded forward steps. Then require the
  // renderer to reproduce every byte including headers, CRC and directory.
  const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
  let off = 0,
    xml = '';
  for (const path of [
    '[Content_Types].xml',
    '_rels/.rels',
    'word/_rels/document.xml.rels',
    'word/styles.xml',
    'word/footer1.xml',
    'word/document.xml',
  ]) {
    assert(
      off + 30 + path.length <= bytes.byteLength &&
        view.getUint32(off, true) === 0x04034b50 &&
        view.getUint16(off + 6, true) === 0x800 &&
        view.getUint16(off + 8, true) === 0 &&
        view.getUint16(off + 26, true) === path.length &&
        view.getUint16(off + 28, true) === 0,
      'WORD_PROFILE',
    );
    const length = view.getUint32(off + 18, true);
    assert(length === view.getUint32(off + 22, true), 'WORD_PROFILE');
    off += 30;
    assert(utf8(bytes.subarray(off, off + path.length)) === path, 'WORD_PROFILE');
    off += path.length;
    assert(off + length <= bytes.byteLength, 'WORD_PROFILE');
    if (path === 'word/document.xml') xml = utf8(bytes.subarray(off, off + length));
    off += length;
  }
  assert(off < bytes.byteLength && !xml.includes('<!'), 'WORD_PROFILE');
  const blocks = xml
    .split('<w:p>')
    .slice(1)
    .map((t) => t.split('</w:p>', 1)[0]);
  assert(blocks.length >= 4 && blocks.length <= 202 && blocks.length % 2 === 0, 'WORD_PROFILE');
  const unescape = (s) =>
    s.replace(
      /&(amp|lt|gt|quot|apos);/g,
      (_, name) => ({ amp: '&', lt: '<', gt: '>', quot: '"', apos: "'" })[name],
    );
  let units = 0;
  function parse(block) {
    const runs = [];
    let br = false;
    for (const raw of block.split('<w:r>').slice(1)) {
      assert(++units <= 6000, 'CAPACITY');
      const r = raw.split('</w:r>', 1)[0];
      if (r === '<w:br/>') {
        assert(runs.length > 0 && !br, 'WORD_PROFILE');
        br = true;
        continue;
      }
      const m = /<w:t xml:space="preserve">([^<]*)<\/w:t>/.exec(r);
      assert(m, 'WORD_PROFILE');
      const bold = r.includes('<w:b/>'),
        text = checkText(unescape(m[1]));
      if (br) {
        const last = runs.at(-1);
        assert(last.bold === bold, 'WORD_PROFILE');
        last.text += '\n' + text;
        br = false;
      } else runs.push({ text, bold });
    }
    assert(runs.length && !br, 'WORD_PROFILE');
    const value = runs.map((r) => r.text).join('');
    const align = block.match(/<w:jc w:val="(right|left|center|both)"\/>/)?.[1];
    assert(align, 'WORD_PROFILE');
    return { runs, value, align: align === 'both' ? 'justify' : align };
  }
  const line = parse(blocks[0]).value;
  assert(!line.startsWith('تدريب فقط · بلا أثر مالي'), 'MONEY_NEEDS_JSON');
  const h =
    /^(مسودة تجريبية غير مخصّصة للتوقيع(?: · نموذج \d{1,6}\.\d{1,6}\.\d{1,6})?)   •   (ACT-\d{4}-\d{4,10})   •   مراجعة ([1-9]\d{0,8})$/.exec(
      line,
    );
  assert(h, 'WORD_PROFILE');
  const title = parse(blocks[1]).value;
  assert(title.length <= 180 && !title.includes('\n'), 'WORD_PROFILE');
  const sections = [];
  for (let i = 2; i < blocks.length; i += 2) {
    const p = parse(blocks[i + 1]),
      head = parse(blocks[i]).value;
    assert(head.length <= 225 && !head.includes('\n'), 'WORD_PROFILE');
    sections.push({ head, runs: p.runs, align: p.align });
  }
  const snap = { revision: Number(h[3]), view: { title, notice: h[1], ref: h[2], sections } };
  assert(paragraphs(snap).join('\n').length <= limits.chars, 'CAPACITY');
  assert(equal(W.make(snap), bytes), 'WORD_MISMATCH');
  return snap;
}
function result(snap, key, type, seq, word) {
  const wordSha = sha(word),
    lines = paragraphs(snap),
    fields = sourceFields(snap);
  const name = snap.label?.replace(/\.docx$/, '') || snap.view.ref + '-r' + snap.revision;
  assert(/^[A-Z0-9][a-zA-Z0-9._-]{2,144}$/.test(name), 'FORMAT');
  return {
    key,
    type,
    seq,
    name,
    snap,
    word,
    wordSha,
    lines,
    fields,
    language: snap.view.financial ? 'ar-DZ + fr-FR' : 'ar-DZ',
    textSha: sha(JSON.stringify(lines)),
  };
}
const digest = (v) => sha(canonical(v));
const engine = (q) => finance(q, { digest, hex: sha, encode: (v) => v });
export function openSource(bytes, rules, pin = null) {
  assert(bytes instanceof Uint8Array && bytes.length > 0, 'FILE');
  assert(pin === null || /^[a-f0-9]{64}$/.test(pin), 'PIN');
  const word = bytes[0] === 0x50 && bytes[1] === 0x4b;
  assert(bytes.length <= (word ? limits.docx : limits.json), 'SIZE');
  const sourceSha = sha(bytes);
  if (word) {
    let snap;
    try {
      snap = article(bytes);
    } catch (e) {
      if (e.press) throw e;
      assert(false, 'WORD_PROFILE');
    }
    assert(!pin || pin === sourceSha, 'PIN');
    const main = result(snap, 'contract', 'contract', null, bytes);
    const choice = { key: 'contract', type: 'contract', title: snap.view.title, seq: null };
    return {
      ref: snap.view.ref,
      kind: 'contract',
      sourceSha,
      last: sourceSha,
      revision: snap.revision,
      sourceType: 'AX-DOCX/0.4',
      pinned: !!pin,
      choices: [choice],
      defaultKey: choice.key,
      documents(key) {
        assert(key === 'contract', 'SELECTION');
        return [main];
      },
    };
  }
  assert(bytes[0] === 123, 'FORMAT');
  let x;
  try {
    x = decode(utf8(bytes));
  } catch {
    assert(false, 'JSON');
  }
  assert(x?.schema === 'AXF-BUNDLE/1', 'FORMAT');
  let ctx;
  try {
    ctx = verifier(rules, sha).reconstruct(x);
  } catch {
    assert(false, 'REPLAY');
  }
  assert(!pin || pin === x.ledger.last, 'PIN');
  assert(!!x.ledger.posted, 'NOT_POSTED');
  const post = ctx.entries.find((e) => e.kind === 'post'),
    last = ctx.entries.at(-1);
  const slips = ctx.entries
    .filter((e) => e.data.receiptNo)
    .map((e) => ({
      key: 'receipt:' + e.seq,
      seq: e.seq,
      type: e.kind === 'reverse' ? 'reversal' : 'receipt',
      method: e.data.method,
      delta: e.data.delta,
      receiptNo: e.data.receiptNo,
      when: e.at,
    }));
  const cards = ctx.entries
    .slice(post.seq - 1)
    .reverse()
    .map((e) => ({ key: 'card:' + e.seq, seq: e.seq, type: 'card', event: e.kind, when: e.at }));
  const group =
    slips.length && slips.length < limits.items
      ? [{ key: 'collection', type: 'collection', count: slips.length + 1 }]
      : [];
  const choices = [cards[0], ...slips.slice().reverse(), ...group, ...cards.slice(1)];
  function select(c) {
    assert(c && c.type !== 'collection', 'SELECTION');
    const q = { ...ctx, mode: 'print', seq: c.seq, kind: c.type === 'card' ? 'card' : 'receipt' };
    const snap = engine({ ...q, format: 'view' });
    const freshlyMade = W.make(snap);
    const binary = engine({ ...q, format: 'docx' }).binary;
    assert(
      equal(freshlyMade, binary.data) &&
        sha(freshlyMade) === binary.sha &&
        snap.entrySha === ctx.entries[c.seq - 1].sha,
      'WORD_MISMATCH',
    );
    return result(snap, c.key, c.type, c.seq, freshlyMade);
  }
  return {
    ref: x.ref,
    kind: 'finance',
    office: ctx.office,
    journal: ctx.entries.map((entry) => entry.sha),
    sourceSha,
    last: last.sha,
    revision: x.ledger.posted.calculation.ordinal,
    sourceType: x.schema,
    pinned: !!pin,
    choices,
    defaultKey: cards[0].key,
    documents(key) {
      const c = choices.find((x) => x.key === key);
      assert(c, 'SELECTION');
      return c.type === 'collection' ? [...slips, cards[0]].map(select) : [select(c)];
    },
  };
}
