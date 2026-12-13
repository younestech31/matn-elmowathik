// No answer enters the device or worker. Grade after extraction from its isolated test profile.
import { readFileSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { evaluate } from '../tools/benchmark.mjs';
import { printJson, need, sha } from '../core/base.mjs';
import server from '../reports/ocr.json' with { type: 'json' };
const dir = process.argv[2],
  raw = JSON.parse(readFileSync(join(dir, 'readings.json'), 'utf8'));
const { report } = evaluate(raw);
const ref = server.results,
  b = report.results;
const matches = (field) => b.filter((x, i) => ref[i][field] === x[field]).length;
const summary = {
  against: 'reports/ocr.json',
  sameRawText: matches('textSha'),
  sameRasterPreview: matches('photo'),
  samePageRecord: matches('pageSha'),
  sameDeskew: matches('correctionCW'),
  n: b.length,
  changed: b.filter((x, i) => x.textSha !== ref[i].textSha).map((x) => x.id + ':' + x.page),
};
const result = { ...report, renderer: 'Chromium · Canvas / PDF.js', serverComparison: summary };
writeFileSync(join(dir, 'device-ocr.json'), printJson(result), { flag: 'wx' });
console.log(JSON.stringify({ totals: report.totals, ...summary }));
if (process.argv.includes('--compare'))
  need(
    sha(printJson(result)) === sha(readFileSync(new URL('../reports/device-ocr.json', import.meta.url))),
    'Different browser reading',
  );
