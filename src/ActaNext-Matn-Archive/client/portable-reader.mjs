import { gunzipSync } from 'fflate';
import { need, engine, fit, limit, sha, from64, sniff, validSetting, byteString } from '../core/base.mjs';
import { checkResult, checkPhotos, errorCode } from '../core/ledger.mjs';
function problem(code) {
  throw Object.assign(new Error(code), { public: true, code });
}
export function part(k) {
  const embedded = document.getElementById('axr-' + k);
  need(embedded, 'أعد تنزيل النسخة المحلية.', 'ARC_MODEL');
  return from64(embedded.textContent, 12000000);
}
const sums = () => JSON.parse(document.getElementById('axr-sums').textContent);
const load = (k) => {
  let v = gunzipSync(part(k));
  need(sha(v) === sums()[k], 'اختلفت أداة القراءة.', 'ARC_MODEL');
  return v;
};
export const library = () => JSON.parse(byteString(load('library')));
export function supported() {
  try {
    return (
      typeof Worker === 'function' &&
      typeof WebAssembly === 'object' &&
      typeof createImageBitmap === 'function' &&
      typeof URL.createObjectURL === 'function' &&
      WebAssembly.validate(
        Uint8Array.of(
          0,
          97,
          115,
          109,
          1,
          0,
          0,
          0,
          1,
          5,
          1,
          96,
          0,
          1,
          123,
          3,
          2,
          1,
          0,
          10,
          10,
          1,
          8,
          0,
          65,
          0,
          253,
          15,
          253,
          98,
          11,
        ),
      )
    );
  } catch {
    return false;
  }
}
function gray(c) {
  const w = c.width,
    h = c.height;
  const pixels = c.getContext('2d').getImageData(0, 0, w, h).data;
  const data = new Uint8Array(w * h);
  for (let i = 0; i < data.length; i++)
    data[i] = (77 * pixels[i * 4] + 150 * pixels[i * 4 + 1] + 29 * pixels[i * 4 + 2] + 128) >> 8;
  c.width = c.height = 1;
  return { w, h, gray: data };
}
function canvas(w, h) {
  const c = document.createElement('canvas');
  c.width = w;
  c.height = h;
  const g = c.getContext('2d', { alpha: false, willReadFrequently: true });
  g.fillStyle = 'white';
  g.fillRect(0, 0, w, h);
  return c;
}
let pdfModule;
export async function read(raw, cfg, onStage = () => {}, signal) {
  const { type } = sniff(raw),
    fingerprint = sha(raw);
  need(validSetting(cfg));
  need(supported(), 'تحتاج القراءة إلى متصفح يدعم عاملًا محليًا وWebAssembly SIMD.', 'ARC_UNSUPPORTED');
  let ocr,
    port,
    docTask,
    pdfWorker,
    pdf = null,
    closed = false,
    timer,
    stage = 'ARC_UNSUPPORTED';
  const urls = [];
  const file = (key) => {
    const u = URL.createObjectURL(new Blob([load(key)], { type: 'text/javascript' }));
    urls.push(u);
    return u;
  };
  const ensure = () => {
    if (closed || signal?.aborted) problem('ARC_INTERRUPTED');
  };
  const command = (data, transfer = []) =>
    new Promise((resolve, reject) => {
      ensure();
      ocr.onmessage = ({ data }) =>
        data.kind === 'error' ? reject({ public: true, code: errorCode(data.code) }) : resolve(data);
      ocr.onerror = (e) => {
        e.preventDefault();
        reject({ public: true, code: 'ARC_UNSUPPORTED' });
      };
      ocr.postMessage(data, transfer);
    });
  let abort;
  const interrupted = new Promise((_, reject) => {
    abort = () => reject({ public: true, code: 'ARC_INTERRUPTED' });
    signal?.addEventListener('abort', abort, { once: true });
    timer = setTimeout(() => reject({ public: true, code: 'ARC_TIMEOUT' }), 95000);
  });
  async function run() {
    ensure();
    let n = 1;
    onStage('load', 0, n);
    if (type === 'pdf') {
      stage = 'ARC_DECODE';
      if (!pdfModule) pdfModule = await import(file('pdf'));
      ensure();
      const api = pdfModule;
      port = new Worker(file('pdf-worker'));
      port.onerror = (e) => {
        e.preventDefault();
        abort();
      };
      pdfWorker = new api.PDFWorker({ port });
      const task = api.getDocument({
        data: new Uint8Array(raw),
        worker: pdfWorker,
        isEvalSupported: false,
        disableAutoFetch: true,
        disableStream: true,
        disableRange: true,
        useWorkerFetch: false,
        isOffscreenCanvasSupported: false,
        isImageDecoderSupported: false,
        stopAtErrors: true,
        useWasm: false,
        enableXfa: false,
        disableFontFace: true,
        useSystemFonts: false,
        maxImageSize: limit.sourcePixels,
        verbosity: 0,
      });
      docTask = task;
      try {
        pdf = await task.promise;
      } catch (err) {
        problem(err?.name === 'PasswordException' ? 'ARC_PROTECTED' : 'ARC_DECODE');
      }
      ensure();
      n = pdf.numPages;
      need(n >= 1 && n <= limit.pages, 'يدعم المختبر حتى خمس صفحات.', 'ARC_PAGES');
      need(
        !(await pdf.getAttachments()) && !(await pdf.hasJSActions()),
        'استخدم ملف PDF مسطحًا دون برمجيات أو مرفقات.',
        'ARC_PROTECTED',
      );
      const md = await pdf.getMetadata();
      need(!md?.info?.EncryptFilterName, 'ملف مشفر.', 'ARC_PROTECTED');
    }
    ensure();
    stage = 'ARC_UNSUPPORTED';
    ocr = new Worker(file('worker'));
    let keys = ['wasm', ...cfg.lang.split('+')];
    const blobs = Object.fromEntries(keys.map((k) => [k, part(k)]));
    let boot = await command(
      { kind: 'init', cfg, sums: sums(), ...blobs },
      keys.map((k) => blobs[k].buffer),
    );
    need(boot.kind === 'ready' && boot.engine === engine);
    ensure();
    const pages = [],
      photos = [];
    for (let i = 0; i < n; i++) {
      stage = 'ARC_DECODE';
      onStage('raster', i + 1, n);
      let frame;
      if (pdf) {
        const p = await pdf.getPage(i + 1);
        const base = p.getViewport({ scale: 1 }),
          [w, h] = fit(base.width, base.height, true);
        const vp = p.getViewport({ scale: Math.min(w / base.width, h / base.height) });
        const c = canvas(w, h);
        await p.render({ canvas: c, viewport: vp, annotationMode: 0, background: 'white' }).promise;
        frame = gray(c);
        p.cleanup();
      } else {
        const image = await createImageBitmap(
          new Blob([raw], { type: type === 'jpg' ? 'image/jpeg' : 'image/png' }),
          { imageOrientation: 'from-image' },
        );
        try {
          const [w, h] = fit(image.width, image.height);
          const c = canvas(w, h),
            g = c.getContext('2d');
          g.imageSmoothingQuality = 'high';
          g.drawImage(image, 0, 0, w, h);
          frame = gray(c);
        } finally {
          image.close();
        }
      }
      ensure();
      stage = 'ARC_ENGINE';
      onStage('recognize', i + 1, n);
      const r = await command({ kind: 'page', index: i, frame, last: i === n - 1 }, [frame.gray.buffer]);
      need(r.kind === 'done');
      pages.push(r.page);
      photos.push(r.photo);
    }
    const result = { pages, engine, sha: fingerprint };
    checkResult(result, { type, sha: fingerprint }, cfg);
    checkPhotos({ result }, photos);
    return { result, photos };
  }
  try {
    return await Promise.race([run(), interrupted]);
  } catch (e) {
    problem(e?.public ? errorCode(e.code) : stage);
  } finally {
    closed = true;
    clearTimeout(timer);
    signal?.removeEventListener('abort', abort);
    ocr?.terminate();
    if (port) {
      docTask?.destroy()?.catch(() => {});
      pdfWorker?.destroy();
      port.terminate();
    }
    for (let u of urls) URL.revokeObjectURL(u);
  }
}
