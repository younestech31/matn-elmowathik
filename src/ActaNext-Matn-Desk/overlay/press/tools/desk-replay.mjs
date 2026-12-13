#!/usr/bin/env node
// Rebuild each test package independently using the Node typesetter. Never
// decompress an uploaded archive. Browser ZIPs are compared as opaque bytes.
import { readFileSync, writeFileSync, lstatSync, mkdirSync } from 'node:fs';
import { join, resolve } from 'node:path';
import { prepare, asJSON } from '../src/run.mjs';
import { sha, equal, assert } from '../src/inputs.mjs';
import { nodeType } from './node-type.mjs';
import { open } from './env.mjs';
const picks = [
  ['card', 'card:4'],
  ['prior', 'card:2'],
  ['receipt', 'receipt:3'],
  ['batch', 'collection'],
  ['origin', 'contract'],
  ['edit', 'contract'],
  ['pending', 'card:5'],
  ['paid', 'receipt:6'],
  ['retained', 'receipt:6'],
  ['void', 'receipt:7'],
  ['all', 'collection'],
  ['second', 'card:2'],
];
function read(path, limit = 24_000_000) {
  const meta = lstatSync(path);
  assert(meta.isFile() && meta.size > 0 && meta.size <= limit, 'SIZE');
  const raw = readFileSync(path);
  assert(meta.size === raw.length, 'CHANGED');
  return new Uint8Array(raw);
}
function write(folder, name, bytes) {
  assert(/^[a-zA-Z0-9_][a-zA-Z0-9_.-]{1,164}$/.test(name), 'FILE_NAME');
  const p = join(folder, name);
  writeFileSync(p, bytes, { flag: 'wx', mode: 0o600 });
  assert(equal(read(p, 36_000_000), bytes), 'WRITE');
}
function main(input, output) {
  assert(process.argv.length === 4 && input && output, 'EXPECTED_SNAPSHOTS_AND_NEW_OUTPUT');
  const parent = resolve(input),
    dest = resolve(output),
    type = nodeType();
  mkdirSync(dest, { mode: 0o700 });
  const replay = [];
  for (const profile of ['server', 'device']) {
    const root = join(parent, profile);
    const rec = JSON.parse(
      new TextDecoder('utf-8', { fatal: true }).decode(read(join(root, 'result.json'), 1500000)),
    );
    assert(rec.profile === profile && rec.printed.length === picks.length, 'PLAN');
    const index = {};
    for (const [i, [label, pick]] of picks.entries()) {
      const r = rec.printed[i],
        part = 'press-' + label;
      assert(
        r.label === label &&
          r.pick === pick &&
          r.source === part + (pick === 'contract' ? '-draft.docx' : '-book.json') &&
          r.zip === part + '.zip',
        'PLAN_RECORD',
      );
      const raw = read(join(root, 'files', r.source)),
        s = open(raw),
        pack = prepare(s, pick, type),
        zip = pack.bundle();
      assert(
        equal(zip, read(join(root, 'files', r.zip), 36_000_000)) && sha(zip) === r.zipSha256,
        'ZIP_DIFFERS',
      );
      const q = pack.trace;
      assert(
        q.pdf.sha256 === r.sha256 &&
          q.pdf.pages === r.pages &&
          q.documents.length === r.documents &&
          q.trainingOnly === true &&
          q.signature === false,
        'PDF_DIFFERS',
      );
      const id = (profile === 'server' ? 'S' : 'D') + String(i + 1).padStart(2, '0'),
        folder = join(dest, id);
      mkdirSync(folder, { mode: 0o700 });
      for (const [k, v] of Object.entries(pack.files)) write(folder, k, v);
      const row = {
        id,
        profile,
        label,
        pick,
        sourceSha256: sha(raw),
        zipSha256: sha(zip),
        members: Object.keys(pack.files).length,
        word: q.documents.map((d) => d.word.sha256),
        ...q.pdf,
      };
      replay.push(row);
      index[label] = row;
    }
    assert(
      index.paid.word[0] === index.retained.word[0] &&
        index.paid.sourceSha256 !== index.retained.sourceSha256 &&
        index.paid.sha256 === index.retained.sha256,
      'HISTORICAL_RECEIPT',
    );
    assert(
      index.all.word[0] === index.paid.word[0] &&
        index.all.word[1] === index.void.word[0] &&
        index.all.word.length === 3 &&
        index.all.word[0] !== index.all.word[1],
      'COLLECTION',
    );
    assert(
      index.origin.word[0] !== index.edit.word[0] && index.prior.word[0] !== index.card.word[0],
      'VERSION',
    );
  }
  writeFileSync(join(dest, 'packs.json'), asJSON(replay), { flag: 'wx', mode: 0o600 });
  console.log(
    'Node replay:',
    replay.length,
    'exact browser ZIPs,',
    new Set(replay.map((x) => x.sha256)).size,
    'distinct PDF hashes',
  );
}
try {
  main(...process.argv.slice(2));
} catch (e) {
  console.error('FAIL', e.press || e.code || 'REPLAY');
  process.exitCode = 1;
}
