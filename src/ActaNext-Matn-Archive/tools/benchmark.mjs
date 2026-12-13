// Compare raw OCR to the labels only *after* computing all readings. This cannot repair OCR results.
import { readFileSync, writeFileSync, mkdirSync, existsSync, lstatSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { resolve, join } from 'node:path';
import { gzipSync } from 'node:zlib';
import { recognize } from './recognize.mjs';
import { fold } from '../core/search.mjs';
import { need, config, sha, printJson, engine, textOf, digest } from '../core/base.mjs';
import { checkPhotos, checkResult, readStats } from '../core/ledger.mjs';
const root = fileURLToPath(new URL('../', import.meta.url)),
  ink = join(root, 'samples/ink');
const reader = (f) => JSON.parse(readFileSync(f, 'utf8'));
const cases = reader(join(ink, 'index.json'));
export function distance(a, b) {
  let last = Array.from({ length: b.length + 1 }, (_, j) => j);
  for (let i = 1; i <= a.length; i++) {
    let row = [i];
    for (let j = 1; j <= b.length; j++)
      row.push(Math.min(1 + last[j], 1 + row[j - 1], last[j - 1] + Number(a[i - 1] !== b[j - 1])));
    last = row;
  }
  return last.at(-1);
}
function metric(a, b) {
  const p = a.split(' '),
    q = b.split(' ');
  return {
    characters: Array.from(a).length,
    errors: distance(Array.from(a), Array.from(b)),
    words: p.length,
    wrong: distance(p, q),
  };
}
const norm = (s) => s.trim().replace(/\s+/gu, ' ').normalize('NFC');
export function evaluate(map) {
  const labels = reader(join(ink, 'truth.json'));
  const results = [],
    initial = {},
    sum = {};
  for (const c of cases) {
    const out = map[c.key];
    const { result, photos } = out;
    need(result.pages.length === c.n);
    let settings = config(c.lang);
    checkResult(result, { type: c.file.split('.').at(-1), sha: c.sha }, settings);
    checkPhotos({ result }, photos);
    let docs = [];
    for (let i = 0; i < c.n; i++) {
      const page = result.pages[i];
      const wanted = labels[c.key].pages[i],
        actual = textOf(page);
      const test = {
        id: c.key,
        page: i + 1,
        fileSha: c.sha,
        textSha: sha(actual),
        refSha: sha(wanted),
        photo: page.image,
        pageSha: digest(page),
        score: readStats([page]).quality,
        originalCCW: Math.round(labels[c.key].angle * 100),
        correctionCW: page.angle,
        strict: metric(norm(wanted), norm(actual)),
        folded: metric(fold(wanted), fold(actual)),
        raw: actual,
      };
      for (const field of ['strict', 'folded']) {
        const z = (sum[field] ||= {});
        for (let [k, v] of Object.entries(test[field])) z[k] = (z[k] || 0) + v;
      }
      docs.push(test);
      results.push(test);
    }
    if (c.initial)
      initial[c.key] = {
        result,
        photos,
        submitted: ['approved', 'review', 'returned'].includes(c.initial) ? labels[c.key].pages : null,
      };
  }
  for (const z of Object.values(sum)) {
    z.cerPercent = +((z.errors * 100) / z.characters).toFixed(2);
    z.werPercent = +((z.wrong * 100) / z.words).toFixed(2);
  }
  const report = {
    schema: 'AXR-READINGS/1',
    trainingOnly: true,
    engine,
    scans: cases.length,
    pages: results.length,
    tiltUnit: '0.01 degree',
    skewed: results.filter((x) => x.originalCCW !== 0).length,
    totals: sum,
    results,
  };
  return { report, initial };
}
async function run() {
  const args = process.argv.slice(2);
  need(args[0] && !existsSync(args[0]), 'Choose a new output directory');
  const dir = resolve(args[0]);
  mkdirSync(dir, { mode: 0o700 });
  const map = {};
  for (const c of cases) {
    const p = join(ink, c.file);
    need(sha(readFileSync(p)) === c.sha && lstatSync(p).size === c.size);
    map[c.key] = await recognize(p, config(c.lang));
    console.log('Raw reading', c.key, c.n, 'page(s)');
    writeFileSync(join(dir, c.key + '.json'), printJson(map[c.key]), { flag: 'wx', mode: 0o600 });
  }
  const { report, initial } = evaluate(map);
  const packed = gzipSync(printJson(initial), { level: 9 });
  writeFileSync(join(dir, 'ocr.json'), printJson(report));
  writeFileSync(join(dir, 'initial.json.gz'), packed);
  console.log(report.scans, report.pages, report.totals, packed.length);
  if (args.includes('--compare')) {
    need(
      sha(packed) === sha(readFileSync(join(root, 'support/initial.json.gz'))) &&
        sha(printJson(report)) === sha(readFileSync(join(root, 'reports/ocr.json'))),
      'A model, rasterizer or test result changed',
    );
    console.log('PASS original raster set, all raw text, regions, initial states and previews');
  }
}
if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url))
  run().catch((e) => {
    console.error(e.message);
    process.exitCode = 1;
  });
