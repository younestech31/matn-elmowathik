// Entire LSTM runs here. This worker is discarded after one document (including all memory).
import start from 'tesseract.js-core/tesseract-core-simd-lstm.js';
import { gunzipSync } from 'fflate';
import { create } from '../core/recognize.mjs';
import { need, validSetting, limit, engine, sha, pack64, isSha } from '../core/base.mjs';
let session,
  index = 0,
  total = 0;
self.onmessage = async ({ data }) => {
  try {
    if (data.kind === 'init') {
      need(!session && validSetting(data.cfg));
      const extract = (k) => {
        const v = gunzipSync(data[k]);
        need(sha(v) === data.sums[k], 'قاعدة القراءة ناقصة.', 'ARC_MODEL');
        return v;
      };
      const wasmBinary = extract('wasm');
      const core = await start({
        wasmBinary,
        TesseractProgress: () => {},
        printErr: () => {},
        print: () => {},
      });
      session = create(
        core,
        Object.fromEntries(data.cfg.lang.split('+').map((k) => [k, extract(k)])),
        data.cfg,
      );
      self.postMessage({ kind: 'ready', engine });
      return;
    }
    need(data.kind === 'page' && session && data.index === index && ++index <= limit.pages);
    const { page, jpeg } = session.run(data.frame);
    total += jpeg.length;
    need(total <= limit.photos, 'حجم المعاينات كبير.', 'ARC_DENSE');
    self.postMessage({ kind: 'done', page, photo: pack64(jpeg) });
    if (data.last) {
      session.end();
      self.close();
    }
  } catch (e) {
    self.postMessage({ kind: 'error', code: e?.public ? e.code : 'ARC_ENGINE' });
    self.close();
  }
};
