import { join, resolve } from 'node:path';
import { mkdirSync, writeFileSync } from 'node:fs';
import { nodeType } from './node-type.mjs';
import { open, read } from './env.mjs';
import { asJSON, prepare } from '../src/run.mjs';
const finance = 'finance-bundle.json',
  sale = 'ActaNext-Sale-AR-r2.docx',
  both = 'ActaNext-Representation-AR-r6.docx';
const items = [
  ...['card:11', 'receipt:6', 'receipt:10', 'receipt:11', 'collection'].map((x) => [finance, x]),
  [sale, 'contract'],
  [both, 'contract'],
  ...Array.from({ length: 6 }, (_, j) => [finance, 'card:' + (5 + j)]),
];
const path = process.argv[2];
if (!path || process.argv.length !== 3) throw Error('Provide a new output directory for the examples.');
const dest = resolve(path);
mkdirSync(dest, { mode: 0o700 });
const type = nodeType();
const index = items.map(([source, choice], k) => {
  const dir = 'AX' + String(k + 1).padStart(2, '0');
  mkdirSync(join(dest, dir), { mode: 0o700 });
  const data = prepare(open(read('examples/' + source)), choice, type);
  for (const [name, bytes] of Object.entries(data.files))
    writeFileSync(join(dest, dir, name), bytes, { flag: 'wx', mode: 0o600 });
  console.log(dir, choice, data.pdf.byteLength, data.trace.pdf.pages);
  return {
    dir,
    source,
    choice,
    file: data.trace.pdf.name,
    pages: data.trace.pdf.pages,
    sha256: data.trace.pdf.sha256,
  };
});
writeFileSync(join(dest, 'index.json'), asJSON(index), { flag: 'wx', mode: 0o600 });
