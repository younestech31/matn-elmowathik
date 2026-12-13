// Rebuild every valid selection offered by the original downloads, with
// separate expected bytes for each client. The output directory must be new.
import { writeFileSync, mkdirSync, readdirSync } from 'node:fs';
import { join, resolve } from 'node:path';
import { root, open, read } from '../tools/env.mjs';
import { nodeType } from '../tools/node-type.mjs';
import { sha, assert, equal } from '../src/inputs.mjs';
import { prepare, asJSON } from '../src/run.mjs';
import { edgeList, json, asSource, prefix, contract, book } from './factory.mjs';
const dir = resolve(process.argv[2] || 'qa/render');
mkdirSync(dir, { mode: 0o700 });
const write = (file, value) => writeFileSync(join(dir, file), value, { flag: 'wx', mode: 0o600 });
const index = [],
  type = nodeType(),
  catalog = json('samples/index.json');
const elapsed = (start) => Math.round((performance.now() - start) * 10) / 10;
const sources = new Map();
function record(name, bytes, subset, group) {
  const t = performance.now();
  const s = open(bytes);
  const ms = elapsed(t);
  const first = !sources.has(name);
  if (first) {
    sources.set(name, sha(bytes));
    write(name, bytes);
  } else assert(sources.get(name) === sha(bytes), 'Test duplicate');
  for (const key of subset || s.choices.map((x) => x.key)) {
    const id = 'QA' + String(index.length + 1).padStart(3, '0');
    const start = performance.now();
    const a = prepare(s, key, type);
    const renderMs = elapsed(start);
    const bundle = a.bundle();
    mkdirSync(join(dir, id), { mode: 0o700 });
    for (const [n, raw] of Object.entries(a.files)) write(join(id, n), raw);
    write(id + '.zip', bundle);
    if (group === 'demo') {
      const sample = catalog.find((r) => r.source === name && r.choice === key);
      assert(sample && sample.sha256 === a.trace.pdf.sha256, 'Reference hash');
      for (const [file, b] of Object.entries(a.files))
        assert(equal(b, read(`samples/${sample.dir}/${file}`)), 'Reference bytes');
    }
    if (/^(device|server)-\d+.json$/.test(name) && key === s.defaultKey) {
      const wd = read('tests/data/office/' + name.replace('.json', '.docx'));
      assert(equal(a.docs[0].word, wd), 'Download byte parity');
    }
    index.push({
      id,
      group,
      name,
      source: s.sourceSha,
      pin: s.last,
      selection: key,
      initial: key === s.defaultKey,
      ref: s.ref,
      pdf: a.trace.pdf.name,
      pages: a.trace.pdf.pages,
      bytes: a.pdf.length,
      sha256: a.trace.pdf.sha256,
      words: a.docs.length,
      zip: sha(bundle),
      parseMs: ms,
      renderMs,
    });
  }
}
for (const r of catalog) record(r.source, read('examples/' + r.source), [r.choice], 'demo');
for (const name of readdirSync(root + 'tests/data/office').sort()) {
  if (name.endsWith('.docx') && /^(device|server|finance)/.test(name)) continue;
  record(name, read('tests/data/office/' + name), null, name.endsWith('.docx') ? 'drafts' : 'downloads');
}
for (const [name, raw, key] of edgeList()) record(name, raw, [key], 'stress');
// Additional blocked fixtures for browser checks. No fields are redacted into production data.
write('prepost.json', asSource(prefix(4)));
write('study.json', asSource(book({ scheme: 'study', units: 1 })));
write('control.docx', contract({ body: 'محرف تحكم غير صالح: \u202eز' }));
write('unsupported.docx', contract({ body: 'غير مدعوم ⋅' }));
write('index.json', asJSON(index));
const times = index.map((r) => r.renderMs).sort((x, y) => x - y);
console.log(
  'Rendered',
  index.length,
  'choices of',
  sources.size,
  'distinct inputs;',
  index.reduce((a, x) => a + x.pages, 0),
  'pages; render ms (single sequential run, incl. in-memory trace):',
  times[0],
  times[Math.floor(times.length / 2)],
  times.at(-1),
);
