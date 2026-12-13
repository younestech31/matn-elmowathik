#!/usr/bin/env node
// AXV/1 training backup. The passphrase is one line on standard input, not
// a command-line option, environment variable, URL or part of the archive.
import { readSync, readFileSync, writeFileSync, existsSync, lstatSync, mkdirSync, rmSync } from 'node:fs';
import { resolve, dirname, join, extname } from 'node:path';
import { nodeType } from './node-type.mjs';
import { open } from './env.mjs';
import { prepare, asJSON } from '../src/run.mjs';
import { sha, utf8, assert, equal } from '../src/inputs.mjs';
import { caps, append, totals, encryptVault, restoreVault, reopen } from '../src/vault.mjs';
import { search } from '../src/search.mjs';
const usage = `AXV/1 · offline encrypted training shelf · passphrase on stdin only
  node tools/vault.mjs create TRUSTED_PLAN.json --out NEW.axv
  node tools/vault.mjs check BACKUP.axv [--pin SEAL] [--find TERM]
  node tools/vault.mjs restore BACKUP.axv --out NEW_DIR [--pin SEAL]
The plan is local and trusted: see examples/plan.json. Use only original files
in the same directory. The check replays every source against the shipped code,
then compares the resulting .zip bytes. A pin is the external last entry seal.
Restoration creates UNENCRYPTED training files. Do not use live data. This is
not a signature, a legal archive, or a veraPDF run. For external validation:
  python tools/validate.py NEW_DIR/S??
Read the passphrase with a local non-echoing prompt and pass it through a pipe.
Use 12–128 characters. If lost, it cannot be reset.`;
function line() {
  assert(!process.stdin.isTTY, 'PIPE_SECRET');
  const b = new Uint8Array(1025);
  let len = 0;
  try {
    while (len < b.length) {
      const n = readSync(0, b, len, b.length - len, null);
      if (!n) break;
      len += n;
    }
    assert(len < b.length, 'VAULT_PASSWORD');
    return utf8(b.subarray(0, len)).replace(/\r?\n$/, '');
  } finally {
    b.fill(0);
  }
}
function raw(p, max) {
  const stat = lstatSync(p);
  assert(stat.isFile() && stat.size > 0 && stat.size <= max, 'FILE');
  const data = new Uint8Array(readFileSync(p));
  assert(data.length === stat.size, 'FILE');
  return data;
}
const pathCheck = (target) =>
  assert(!existsSync(target) && lstatSync(dirname(target)).isDirectory(), 'NEW_PATH_REQUIRED');
function write(p, v) {
  writeFileSync(p, v, { mode: 0o600, flag: 'wx' });
}
function makeList(path, render) {
  const plan = JSON.parse(utf8(raw(path, 40000)));
  assert(
    Object.keys(plan).sort().join() === 'office,records' &&
      Array.isArray(plan.records) &&
      plan.records.length > 0 &&
      plan.records.length <= caps.count,
    'PLAN',
  );
  let items = [];
  for (const record of plan.records) {
    const { source, selection, pin } = record;
    assert(
      Object.keys(record).sort().join() === 'pin,selection,source' &&
        typeof source === 'string' &&
        /^[A-Za-z0-9][A-Za-z0-9._-]{0,130}\.(docx|json)$/i.test(source) &&
        typeof pin === 'string' &&
        /^[a-f0-9]{64}$/.test(pin),
      'PLAN',
    );
    const data = raw(join(dirname(path), source), caps.source);
    const s = open(data, pin);
    assert((s.kind === 'finance') === (extname(source).toLowerCase() === '.json'), 'PLAN');
    items = append(items, plan.office, data, s, render(s, selection));
  }
  return items;
}
function restoreDirectory(items, engine, target) {
  pathCheck(target);
  mkdirSync(target, { mode: 0o700 });
  const paths = [];
  const save = (name, v) => {
    write(join(target, name), v);
    const got = raw(join(target, name), caps.bytes);
    const wanted = typeof v === 'string' ? new TextEncoder().encode(v) : v;
    assert(equal(got, wanted), 'WRITE_FAILED');
    paths.push(sha(got) + '  ' + name + '\n');
  };
  try {
    mkdirSync(join(target, 'originals'), { mode: 0o700 });
    mkdirSync(join(target, 'zips'), { mode: 0o700 });
    const index = [];
    for (const e of items) {
      const id = 'S' + String(e.meta.no).padStart(2, '0');
      const { out } = reopen(e, engine);
      const source = 'originals/' + id + (e.meta.kind === 'finance' ? '.json' : '.docx');
      save(source, e.raw);
      save('zips/' + id + '.zip', e.zip);
      mkdirSync(join(target, id), { mode: 0o700 });
      for (const [name, v] of Object.entries(out.files)) save(id + '/' + name, v);
      index.push({ dir: id, original: source, ...e.meta });
    }
    save(
      'index.json',
      asJSON({
        schema: 'AXV-INDEX/1',
        trainingOnly: true,
        externallyTestedByThisCommand: false,
        ...totals(items),
        records: index,
      }),
    );
    write(join(target, 'SHA256SUMS'), paths.sort().join(''));
  } catch (e) {
    rmSync(target, { recursive: true, force: true });
    throw e;
  }
}
async function main(args) {
  if (args.length === 1 && args[0] === '--help') {
    console.log(usage);
    return;
  }
  const [op, src, ...rest] = args;
  assert(['create', 'check', 'restore'].includes(op) && src && rest.length % 2 === 0, 'ARGUMENTS');
  const opts = {};
  while (rest.length) {
    const k = rest.shift(),
      v = rest.shift();
    assert(['--pin', '--out', '--find'].includes(k) && v && !Object.hasOwn(opts, k), 'ARGUMENTS');
    opts[k] = v;
  }
  const pin = opts['--pin'] || null,
    term = opts['--find'],
    out = opts['--out'] && resolve(opts['--out']);
  assert(
    (op === 'check' ? !out : !!out) &&
      (!term || (op === 'check' && term.trim() && term.length <= 125)) &&
      (op !== 'create' || (!pin && out.endsWith('.axv'))),
    'ARGUMENTS',
  );
  if (out) pathCheck(out);
  const password = line();
  const t = nodeType();
  const engine = { open, render: (s, k) => prepare(s, k, t) };
  let items, blob;
  const path = resolve(src);
  if (op === 'create') {
    const list = makeList(path, engine.render);
    blob = await encryptVault(list, password);
    items = await restoreVault(blob, password, engine, { pin: totals(list).seal });
    write(out, blob);
    assert(equal(raw(out, caps.bytes), blob), 'WRITE_FAILED');
  } else {
    blob = raw(path, caps.bytes);
    items = await restoreVault(blob, password, engine, { pin });
    if (op === 'restore') restoreDirectory(items, engine, out);
  }
  let selected = items;
  if (term) selected = search(items, term).map((q) => q.entry);
  process.stdout.write(
    asJSON({
      trainingOnly: true,
      schema: 'AXV-CHECK/1',
      verified: true,
      signature: false,
      externallyTestedByThisCommand: false,
      pinMatched: !!pin,
      encryptedSha256: sha(blob),
      ...totals(items),
      matches: selected.map((i) => ({
        no: i.meta.no,
        ref: i.meta.ref,
        identity: i.meta.identity,
        pdf: i.meta.pdf,
      })),
    }),
  );
}
main(process.argv.slice(2)).catch((e) => {
  console.error('FAIL', e.press || 'LOCAL_IO_OR_INPUT');
  process.exitCode = 1;
});
