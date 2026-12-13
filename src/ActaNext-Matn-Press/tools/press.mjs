#!/usr/bin/env node
// --out is a new directory. Never modify the original, an existing output
// directory, the office database, or a previously prepared record.
import {
  readFileSync,
  writeFileSync,
  existsSync,
  mkdirSync,
  readdirSync,
  lstatSync,
  unlinkSync,
  rmdirSync,
} from 'node:fs';
import { join, resolve, dirname, extname } from 'node:path';
import { nodeType } from './node-type.mjs';
import { open } from './env.mjs';
import { assert, limits, equal, sha } from '../src/inputs.mjs';
import { asJSON, prepare } from '../src/run.mjs';
const usage = `ActaNext × Matn · offline press · training data only
  node tools/press.mjs list SOURCE [--pin HASH]
  node tools/press.mjs make SOURCE --out NEW_DIR [--select KEY] [--pin HASH]
  node tools/press.mjs check SOURCE --out DIR [--select KEY] [--pin HASH]
SOURCE: AXF-BUNDLE/1 JSON (finance), or original Matn draft DOCX (contract)
KEY: use list; e.g. card:11, receipt:10, collection, contract. Defaults to the
latest card or contract. Pin is the end of the AXF journal or SHA-256 of DOCX.
make: one PDF/A-2u candidate, original Word(s), UTF-8 text, trace and digests.
check: exact reconstruction, not external conformance testing or authentication.
External check with local veraPDF: python tools/validate.py DIR`;
function parse(args) {
  const [op, file, ...rest] = args;
  assert(['list', 'make', 'check'].includes(op) && file && rest.length % 2 === 0, 'ARGUMENTS');
  const opts = {};
  while (rest.length) {
    const k = rest.shift(),
      v = rest.shift();
    assert(['--out', '--select', '--pin'].includes(k) && v && !Object.hasOwn(opts, k), 'ARGUMENTS');
    opts[k] = v;
  }
  assert(op === 'list' ? !opts['--out'] && !opts['--select'] : !!opts['--out'], 'ARGUMENTS');
  return { op, file, folder: opts['--out'], key: opts['--select'], pin: opts['--pin'] };
}
function contents(f, max) {
  const stat = lstatSync(f);
  assert(stat.isFile() && stat.size > 0 && stat.size <= max, 'SIZE');
  const data = readFileSync(f);
  assert(data.length === stat.size, 'CHANGED');
  return data;
}
function main(args) {
  if (args.length === 1 && args[0] === '--help') {
    console.log(usage);
    return;
  }
  const { op, file, key, folder, pin } = parse(args);
  const kind = extname(file).slice(1).toLowerCase();
  assert(['docx', 'json'].includes(kind), 'FORMAT');
  const source = open(contents(file, limits[kind]), pin);
  assert((kind === 'docx') === (source.kind === 'contract'), 'FORMAT');
  if (op === 'list') {
    process.stdout.write(
      asJSON({
        source: source.ref,
        sha256: source.sourceSha,
        pinMatched: source.pinned,
        kind: source.kind,
        default: source.defaultKey,
        choices: source.choices.map(({ key, type, seq, count }) => ({ key, type, seq, count })),
      }),
    );
    return;
  }
  const target = resolve(folder);
  if (op === 'make')
    assert(!existsSync(target) && lstatSync(dirname(target)).isDirectory(), 'NEW_DIRECTORY_REQUIRED');
  else assert(lstatSync(target).isDirectory(), 'OUTPUT');
  const result = prepare(source, key || source.defaultKey, nodeType());
  if (op === 'make') {
    mkdirSync(target, { mode: 0o700 });
    let paths = [];
    try {
      for (const [name, data] of Object.entries(result.files)) {
        const path = join(target, name);
        writeFileSync(path, data, { mode: 0o600, flag: 'wx' });
        paths.push(path);
      }
    } catch (e) {
      for (const path of paths) unlinkSync(path);
      rmdirSync(target);
      throw e;
    }
  }
  const actual = readdirSync(target).sort(),
    expected = Object.keys(result.files).sort();
  assert(JSON.stringify(actual) === JSON.stringify(expected), 'OUTPUT_SET');
  for (const name of expected) {
    const wanted = result.files[name],
      b = contents(join(target, name), wanted.length);
    assert(sha(b) === sha(wanted) && equal(b, wanted), 'OUTPUT_CHANGED');
  }
  process.stdout.write(
    asJSON({
      reproduced: true,
      files: actual.length,
      selection: result.trace.selection,
      sourcePinMatched: source.pinned,
      profileTarget: result.trace.profileTarget,
      externallyTestedByThisCommand: false,
      digitalSignature: false,
      pdf: result.trace.pdf,
    }),
  );
}
try {
  main(process.argv.slice(2));
} catch (e) {
  console.error('FAIL', e.press || 'LOCAL_IO_OR_INPUT');
  process.exitCode = 1;
}
