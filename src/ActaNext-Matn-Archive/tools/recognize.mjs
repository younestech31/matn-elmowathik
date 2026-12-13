// Command-line bridge. Paths are supplied only by the local launcher, never by a browser request.
import { createRequire } from 'node:module';
import { readFileSync, writeFileSync, mkdtempSync, rmSync, lstatSync } from 'node:fs';
import { join, resolve } from 'node:path';
import { tmpdir } from 'node:os';
import { fileURLToPath } from 'node:url';
import { spawnSync } from 'node:child_process';
import { gunzipSync } from 'node:zlib';
import { create } from '../core/recognize.mjs';
import { need, engine, sniff, sha, pack64, validSetting, limit } from '../core/base.mjs';
const here = fileURLToPath(new URL('.', import.meta.url));
const req = createRequire(import.meta.url);
export async function recognize(path, cfg) {
  need(validSetting(cfg));
  const st = lstatSync(path);
  need(st.isFile() && st.size <= limit.bytes);
  const raw = readFileSync(path);
  sniff(raw);
  const fingerprint = sha(raw);
  const dir = mkdtempSync(join(tmpdir(), 'axr-'));
  const p = join(dir, 'sheets');
  try {
    const file = join(dir, 'source');
    writeFileSync(file, raw, { flag: 'wx', mode: 0o600 });
    const r = spawnSync(process.env.AXR_PYTHON || 'python3', ['-B', join(here, 'raster.py'), file, p], {
      timeout: 24000,
      killSignal: 'SIGKILL',
      maxBuffer: 4000,
      encoding: 'utf8',
    });
    if (r.status !== 0) {
      const msg = (r.stderr || '').trim();
      need(
        false,
        'تعذّرت معالجة المصدر.',
        msg === 'STOP: pages' ? 'ARC_PAGES' : msg === 'STOP: protected' ? 'ARC_PROTECTED' : 'ARC_DECODE',
      );
    }
    const sizes = JSON.parse(readFileSync(join(p, 'sizes.json'), 'utf8'));
    const core = await req('tesseract.js-core/tesseract-core-simd-lstm.js')({
      TesseractProgress: () => {},
      printErr: () => {},
      print: () => {},
    });
    const models = Object.fromEntries(
      cfg.lang
        .split('+')
        .map((l) => [
          l,
          gunzipSync(readFileSync(req.resolve(`@tesseract.js-data/${l}/4.0.0_best_int/${l}.traineddata.gz`))),
        ]),
    );
    const api = create(core, models, cfg),
      photos = [],
      pages = [];
    let total = 0;
    try {
      for (let i = 0; i < sizes.length; i++) {
        const [w, h] = sizes[i];
        const { page, jpeg } = api.run({ w, h, gray: new Uint8Array(readFileSync(join(p, i + '.gray'))) });
        total += jpeg.length;
        need(total <= limit.photos, 'صفحات كثيرة التفاصيل.', 'ARC_DENSE');
        pages.push(page);
        photos.push(pack64(jpeg));
      }
    } finally {
      api.end();
    }
    return { result: { engine, pages, sha: fingerprint }, photos };
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
}
if (process.argv[1] && fileURLToPath(import.meta.url) === resolve(process.argv[1])) {
  try {
    const [path, setting, out] = process.argv.slice(2);
    const ans = await recognize(path, JSON.parse(setting));
    writeFileSync(out, JSON.stringify(ans) + '\n', { flag: 'wx', mode: 0o600 });
  } catch (e) {
    console.error('STOP:', e.public ? e.code : 'ARC_ENGINE');
    process.exitCode = 1;
  }
}
