// Real pixels only: no embedded PDF text, user titles or specimen answers enter this engine.
import encode from 'jpeg-js/lib/encoder.js';
import { prepare } from './pixels.mjs';
import { need, clean, limit, sha, engine, validSetting } from './base.mjs';
import { textOf } from './base.mjs';
export function words(tsv, w, h) {
  const lines = [];
  let key = '',
    n = 0;
  for (const row of tsv.split('\n')) {
    const a = row.split('\t');
    if (a[0] !== '5' || a.length < 12) continue;
    const value = clean(a.slice(11).join(' '));
    if (!value) continue;
    const code = a.slice(1, 5).join('-'),
      [x, y, b, d] = a.slice(6, 10).map(Number),
      c = Math.max(0, Math.min(100, Math.round(+a[10])));
    need(
      [x, y, b, d, c].every(Number.isSafeInteger) &&
        x >= 0 &&
        y >= 0 &&
        b > 0 &&
        d > 0 &&
        x + b <= w &&
        y + d <= h &&
        value.length <= 240 &&
        ++n <= limit.words,
      'صفحة كثيفة تتجاوز حدّ التمرين.',
      'ARC_DENSE',
    );
    if (key !== code) {
      lines.push([]);
      key = code;
    }
    lines.at(-1).push([value, x, y, b, d, c]);
  }
  need(textOf({ lines }).length <= limit.text, 'نص الصفحة أطول من حدّ المراجعة.', 'ARC_DENSE');
  return lines;
}
export function photo({ gray, w, h }) {
  let pixels = new Uint8Array(w * h * 4);
  for (let i = 0; i < gray.length; i++) {
    pixels[4 * i] = pixels[4 * i + 1] = pixels[4 * i + 2] = gray[i];
    pixels[4 * i + 3] = 255;
  }
  for (let quality of [81, 65, 46]) {
    const bytes = new Uint8Array(encode({ data: pixels, width: w, height: h }, quality).data);
    if (bytes.length <= limit.photo) return bytes;
  }
  need(false, 'معاينة الصورة أكبر من المسموح.', 'ARC_DENSE');
}
export function create(core, models, cfg) {
  need(validSetting(cfg));
  const api = new core.TessBaseAPI();
  for (const l of cfg.lang.split('+')) core.FS.writeFile('/' + l + '.traineddata', models[l]);
  need(
    api.Version() === '5.1.0-284-g9c08' && api.Init(null, cfg.lang, 1) === 0,
    'تعذّر إعداد لغات القراءة.',
    'ARC_MODEL',
  );
  api.SetPageSegMode(cfg.layout === 'auto' ? 3 : 6);
  api.SetVariable('user_defined_dpi', '220');
  return {
    run(raw) {
      const frame = prepare(raw, cfg);
      const { w, h, angle, data } = frame;
      const slot = core._malloc(data.byteLength);
      need(slot, 'ذاكرة غير كافية.', 'ARC_MEMORY');
      let lines;
      try {
        core.HEAPU8.set(data, slot);
        api.SetImage(slot, w, h, 1, w);
        api.SetSourceResolution(220);
        need(api.Recognize(null) === 0, 'تعذّرت قراءة الصفحة.', 'ARC_ENGINE');
        lines = words(api.GetTSVText(0), w, h);
      } finally {
        api.Clear();
        core._free(slot);
      }
      const jpeg = photo(frame);
      return { page: { w, h, angle, lines, image: sha(jpeg) }, jpeg };
    },
    end() {
      api.End();
      core.destroy(api);
    },
    engine,
  };
}
