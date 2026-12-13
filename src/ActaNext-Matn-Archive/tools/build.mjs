import { build, transform } from 'esbuild';
import * as fs from 'node:fs';
import { fileURLToPath } from 'node:url';
import { join, relative, resolve } from 'node:path';
import { gzipSync, gunzipSync } from 'node:zlib';
import { parse, compileScript } from '@vue/compiler-sfc';
import { sha, printJson } from '../core/base.mjs';
const root = fileURLToPath(new URL('../', import.meta.url));
process.chdir(root);
const get = (f) => fs.readFileSync(f),
  text = (f) => get(f).toString('utf8'),
  read = (f) => JSON.parse(text(f)),
  out = resolve(process.argv[2] || 'build');

const parts = {},
  sums = {},
  packed = (k, v, compression = true) => {
    const compressed = compression ? gzipSync(v, { level: 9 }) : v;
    parts[k] =
      '<script id="axr-' +
      k +
      '" type="application/octet-stream">' +
      compressed.toString('base64') +
      '</script>';
    sums[k] = sha(compression ? v : gunzipSync(v));
  };
const base = {
  target: 'es2022',
  bundle: true,
  legalComments: 'inline',
  platform: 'browser',
  format: 'iife',
  charset: 'utf8',
  minify: true,
  write: false,
  logLevel: 'warning',
  treeShaking: true,
};
const x = await build({
  ...base,
  entryPoints: ['client/worker.mjs'],
  external: ['fs', 'path'],
  define: { 'Buffer.from': 'Uint8Array.from' },
});
packed('worker', x.outputFiles[0].contents);
packed('wasm', get('node_modules/tesseract.js-core/tesseract-core-simd-lstm.wasm'));
for (const l of ['ara', 'fra'])
  packed(l, get('node_modules/@tesseract.js-data/' + l + '/4.0.0_best_int/' + l + '.traineddata.gz'), false);
const pdfPart = (name) =>
  text('node_modules/pdfjs-dist/build/' + name + '.min.mjs').replace(/\/\/# sourceMappingURL=[^\r\n]*/g, '');
packed('pdf', Buffer.from(pdfPart('pdf')));
// Adapt the PDF.js worker module to a classic Blob worker for file: and srcdoc.
packed(
  'pdf-worker',
  Buffer.from(
    (
      await transform(pdfPart('pdf.worker'), {
        format: 'iife',
        target: 'es2022',
        charset: 'utf8',
        minify: true,
        legalComments: 'inline',
        define: { 'import.meta.url': 'self.location.href' },
      })
    ).code,
  ),
);
const ink = read('samples/ink/index.json');
let records = {};
for (const c of ink) {
  const u = get('samples/ink/' + c.file);
  if (sha(u) !== c.sha || u.length !== c.size) throw Error(c.key);
  records[c.key] = u.toString('base64');
}
packed(
  'library',
  Buffer.from(
    JSON.stringify({
      ink,
      records,
      pre: JSON.parse(gunzipSync(get('support/initial.json.gz')).toString('utf8')),
    }),
  ),
);
fs.mkdirSync(out, { recursive: true, mode: 0o700 });
const put = (f, v) => {
  fs.writeFileSync(join(out, f), v, { mode: 0o600 });
  console.log(f, Buffer.byteLength(v), sha(v));
};
let fonts = text('assets/fonts/ibm.css').replace(
  /url\(([^)]+)\)/g,
  (_, s) => 'url(data:font/woff2;base64,' + get('assets/fonts/' + s).toString('base64') + ')',
);
const style = text('client/desk.css');
const header = `<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover"><meta name="referrer" content="no-referrer"><meta name="theme-color" content="#105f55"><title>أرشيف الوثائق · مَتْن — ActaNext</title><link rel="icon" href="data:image/svg+xml;base64,${get('assets/brand.svg').toString('base64')}"><style>${fonts}\n${style}</style></head><body><div id="app"><div class="ax-opening">جارٍ فتح أرشيف التدريب…</div></div>`;
const embedded =
  Object.values(parts).join('') +
  `<script id="axr-sums" type="application/json">${JSON.stringify(sums)}</script>`;
const plugins = [
  {
    name: 'view',
    setup(b) {
      b.onLoad({ filter: /\.vue$/ }, (a) => {
        const filename = relative(root, a.path);
        const { descriptor, errors } = parse(text(a.path), { filename });
        if (errors.length) throw errors[0];
        const run = compileScript(descriptor, {
          id: 'axr-view-' + sha(filename).slice(0, 8),
          inlineTemplate: true,
          isProd: true,
        });
        return { contents: run.content, loader: 'js' };
      });
      b.onResolve({ filter: /^axr-backend$/ }, () => ({
        path: join(
          root,
          'client/' + (b.initialOptions.define.__DEVICE__ === 'true' ? 'device' : 'office') + '.mjs',
        ),
      }));
    },
  },
];
const legal = text('docs/NOTICE.txt').replaceAll('&', '&amp;').replaceAll('<', '&lt;');
const credits = '<template id="third-parties"><pre>' + legal + '</pre></template>';
for (const device of [true, false]) {
  const js = (
    await build({
      ...base,
      define: {
        'process.env.NODE_ENV': '"production"',
        __DEVICE__: device ? 'true' : 'false',
        __VUE_OPTIONS_API__: 'false',
        __VUE_PROD_DEVTOOLS__: 'false',
        __VUE_PROD_HYDRATION_MISMATCH_DETAILS__: 'false',
      },
      plugins,
      loader: { '.svg': 'dataurl' },
      entryPoints: ['client/app.mjs'],
    })
  ).outputFiles[0].text;
  if (device) {
    if (/<\/script/i.test(js)) throw Error('Inline closing tag');
    const policy = `<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline' 'wasm-unsafe-eval' blob:; worker-src blob:; style-src 'unsafe-inline'; img-src data:; font-src data:; connect-src 'none'; frame-src 'none'; object-src 'none'; base-uri 'none'; form-action 'none'">`;
    put(
      'ActaNext-Archive-AR.html',
      header.replace('<head>', '<head>' + policy) +
        embedded +
        credits +
        '<script>' +
        js +
        '</script></body></html>\n',
    );
  } else {
    put('archive.js', js);
    put('archive.html', header + credits + '<script src="/archive.js"></script></body></html>\n');
  }
}
put(
  'components.json',
  printJson(Object.fromEntries(Object.keys(parts).map((k) => [k, { length: parts[k].length, sha: sums[k] }]))),
);
