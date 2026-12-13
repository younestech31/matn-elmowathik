#!/usr/bin/env node
// AXL/1 x AXF/1. Local offline inspector. Never extracts, executes or renders
// files offered for comparison. No database, network, identities or signing.
import {
  readFileSync,
  realpathSync,
  lstatSync,
  mkdirSync,
  writeFileSync,
  readdirSync,
  rmdirSync,
  unlinkSync,
} from 'node:fs';
import { fileURLToPath } from 'node:url';
import { join, resolve } from 'node:path';
import { createHash } from 'node:crypto';
import { hex64 } from '../domain/flow.mjs';
import { need, same, max, parse, inspector } from '../domain/flow-check.mjs';
import { csv } from '../domain/flow-paper.mjs';
export { need, parse };
import { workbook } from '../../press/src/flow-sheet.mjs';
import { produce } from '../../press/src/flow-render.mjs';
export const hash = (data) => createHash('sha256').update(data).digest('hex');
const usage = `ActaNext / Matn  ·  offline consistency, training only
  node tools/flow-audit.mjs read FILE.json AXF.json [--sheet SHEET.json] [PINS]
  node tools/flow-audit.mjs make FILE.json AXF.json work|refs NEW_DIR PINS
  node tools/flow-audit.mjs check FILE.json AXF.json work|refs DIR PINS [--zip PACK.zip]
  node tools/flow-audit.mjs period REPORT.json FILE.json AXF.json [FILE2.json AXF2.json ...]
       [--period-pin HEX] [--csv PERIOD.csv] [--xlsx PERIOD.xlsx]
PINS = --last HEX --cash HEX --snapshot HEX (AXL tip, AXF tip, SHA-256 of the original FILE bytes).
Only independent pins can detect a coordinated substitution. A pin is not proof
of identity, authority, legal compliance, date, assignment or completeness.
Period rows must all be covered. Supply at most 100 different assigned cases.
Use the original downloads before reformatting. Check PDF/A separately with veraPDF.`;
const catalog = JSON.parse(readFileSync(new URL('../fixtures/tariffs.json', import.meta.url), 'utf8'));
export const { digest, checkSheet, period, replay } = inspector(catalog, hash);
export function raw(name, cap = max) {
  const st = lstatSync(name);
  need(st.isFile() && !st.isSymbolicLink() && st.size > 0 && st.size <= cap, 'File type/size');
  const v = readFileSync(name);
  need(v.length === st.size, 'Input changed');
  return v;
}
const json = (f) => parse(raw(f));
const exactBytes = (a, b) => a.length === b.length && Buffer.from(a).equals(Buffer.from(b));
export function periodFiles(report) {
  return { csv: Buffer.from(csv(report), 'utf8'), xlsx: workbook(report, digest) };
}
export function exactSet(path, files, create) {
  const names = Object.keys(files).sort();
  need(
    names.length === 5 && names.every((k) => /^[A-Za-z0-9][A-Za-z0-9._-]{2,165}$/.test(k)),
    'Unexpected name',
  );
  if (create) {
    mkdirSync(path, { mode: 0o700 });
    const created = [];
    try {
      for (const k of names) {
        const f = join(path, k);
        writeFileSync(f, files[k], { flag: 'wx', mode: 0o600 });
        created.push(f);
      }
    } catch (e) {
      for (const f of created) unlinkSync(f);
      rmdirSync(path);
      throw e;
    }
  }
  const s = lstatSync(path);
  need(
    !s.isSymbolicLink() && s.isDirectory() && same(readdirSync(path).sort(), names),
    'Unexpected output tree',
  );
  for (const k of names) need(exactBytes(raw(join(path, k)), files[k]), 'File differs: ' + k);
}
let type;
export async function printResult(file, kind) {
  need(['refs', 'work'].includes(kind), 'Choose work or refs');
  if (!type) {
    const { nodeType } = await import('../../press/tools/node-type.mjs');
    type = nodeType();
  }
  return produce(file, kind, String(file.seq), digest, type);
}
function options(argv, names) {
  const args = [],
    opts = Object.create(null);
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (!a.startsWith('--')) {
      args.push(a);
      continue;
    }
    const key = a.slice(2);
    need(
      names.includes(key) && !Object.hasOwn(opts, key) && argv[i + 1] && !argv[i + 1].startsWith('--'),
      'Unexpected or repeated option',
    );
    opts[key] = argv[++i];
  }
  return [args, opts];
}
export async function cli(argv) {
  const [cmd, ...rest] = argv;
  if (cmd === '--help' && !rest.length) return usage;
  if (cmd === 'period') {
    const [args, opts] = options(rest, ['period-pin', 'xlsx', 'csv']);
    need(args.length >= 3 && args.length <= 201 && args.length % 2 === 1, 'Report followed by 1–100 pairs');
    const report = json(args.shift()),
      files = [];
    while (args.length) {
      const file = json(args.shift());
      replay(file, json(args.shift()));
      files.push(file);
    }
    const result = period(report, files, opts['period-pin'] ?? null);
    const pairs = periodFiles(report);
    result.matched = [];
    for (const ext of ['csv', 'xlsx'])
      if (opts[ext]) {
        need(exactBytes(pairs[ext], raw(opts[ext])), 'Different ' + ext);
        result.matched.push(ext);
      }
    return result;
  }
  const ro = cmd === 'read';
  need(ro || ['make', 'check'].includes(cmd), 'See --help');
  const [args, opts] = options(rest, [
    'last',
    'cash',
    'snapshot',
    'sheet',
    ...(cmd === 'check' ? ['zip'] : []),
  ]);
  const { last, cash, snapshot } = opts;
  need(args.length === (ro ? 2 : 4), 'Wrong argument count');
  const pins = ro && !last && !cash && !snapshot ? null : { last, cash, snapshot };
  if (pins) need([last, cash, snapshot].every(hex64), 'All three 64-digit pins required');
  const file = json(args[0]),
    axf = json(args[1]);
  const report = replay(file, axf, pins);
  if (opts.sheet) {
    checkSheet(file, json(opts.sheet));
    report.workSheetCompared = true;
  }
  if (!ro) {
    const built = await printResult(file, args[2]);
    exactSet(resolve(args[3]), built.files, cmd === 'make');
    if (opts.zip) {
      need(exactBytes(built.bundle(), raw(opts.zip)), 'Package differs');
      report.zipCompared = true;
    }
    report.copy = {
      kind: args[2],
      pdf: built.trace.pdf.sha256,
      pages: built.trace.pdf.pages,
      word: built.docs[0].wordSha,
      source: built.trace.source.sha256,
      profileChecked: false,
    };
  }
  return report;
}
if (process.argv[1] && realpathSync(process.argv[1]) === fileURLToPath(import.meta.url)) {
  try {
    const result = await cli(process.argv.slice(2));
    console.log(typeof result === 'string' ? result : JSON.stringify(result, null, 2));
  } catch (e) {
    console.error('STOP:', (e.public ? e.code : e.message).slice(0, 240));
    process.exitCode = 1;
  }
}
