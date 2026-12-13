// Bundle a single, offline, auditable page; do not require a file server or a
// network path to load fonts, catalogue, HarfBuzz WASM, examples or notices.
import { readFileSync, writeFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { build } from 'vite';
import vue from '@vitejs/plugin-vue';
import { zlibSync, strToU8 } from 'fflate';
import { open, read, root, rules } from './env.mjs';
import { nodeType } from './node-type.mjs';
import { assert, sha } from '../src/inputs.mjs';
import { prepare } from '../src/run.mjs';
import { fonts } from '../src/assets.mjs';
process.chdir(root);
const inline = (v) => Buffer.from(zlibSync(v, { level: 8 })).toString('base64');
const json = (path) => JSON.parse(readFileSync(path, 'utf8'));
const report = json('reports/archive/validation.json');
const index = json('samples/index.json');
assert(
  report.version === '1.30.4' && index.length === 13 && report.results.length === index.length,
  'VERIFICATION',
);
// A pre-computed display-list fallback is scoped exclusively to the original
// examples. A restricted viewer can still inspect / reproduce every example
// without WebAssembly. Foreign inputs require real shaping, never this cache.
const computer = nodeType();
const samples = {},
  fallback = { docs: {}, glyphs: {} };
for (const x of index) {
  const raw = read('examples/' + x.source);
  samples[x.source] = inline(raw);
  const built = prepare(open(raw), x.choice, computer);
  const rec = report.results.find((r) => r.folder === x.dir);
  assert(
    rec?.compliant &&
      rec.failedChecks === 0 &&
      rec.file === x.file &&
      rec.sha256 === x.sha256 &&
      x.sha256 === sha(read(`samples/${x.dir}/${x.file}`)) &&
      built.trace.pdf.sha256 === x.sha256,
    'SAMPLE_BYTES',
  );
  if (built.docs.length === 1) {
    const doc = built.docs[0];
    fallback.docs[doc.wordSha] = built.plan;
    for (const pg of built.plan.sheets)
      for (const o of pg.ops)
        for (const g of o.line?.glyphs || []) {
          const key = g.f + g.id;
          if (!(key in fallback.glyphs))
            fallback.glyphs[key] = [computer.metrics(g.f, g.id).w, computer.path(g.f, g.id)];
        }
  }
}
const assets = {};
for (const f of [...Object.values(fonts).map((f) => 'assets/fonts/' + f.name + '.ttf'), 'assets/srgb.icc'])
  assets[f] = inline(read(f));
const wasm = inline(read('node_modules/harfbuzzjs/dist/harfbuzz.wasm'));
const embedded = {
  assets,
  samples,
  report,
  rules,
  wasm,
  plan: json('examples/plan.json'),
  cache: inline(strToU8(JSON.stringify(fallback))),
};
// Keep the public API and all shaping code untouched. In the browser only,
// make module initialization explicit and supply its binary directly.
const hb = {
  name: 'local-hb',
  enforce: 'pre',
  transform(code, id) {
    if (id.endsWith('/harfbuzzjs/dist/index.mjs')) {
      const here = 'init(await createHarfBuzz());';
      assert(code.includes(here), 'HARFBUZZ_BUILD');
      return {
        code: code.replace(
          here,
          `export async function initializeLocal(bytes){
     init(await createHarfBuzz({wasmBinary:bytes,locateFile:()=>"embedded:hb",printErr:()=>{}}));
   }`,
        ),
        map: null,
      };
    }
    if (id.endsWith('/harfbuzzjs/dist/harfbuzz.js')) {
      const result = code
        .replace(
          /var ENVIRONMENT_IS_NODE=.*?;if\(ENVIRONMENT_IS_NODE\)\{const\{createRequire\}.*?\)\}/,
          'var ENVIRONMENT_IS_NODE=false;',
        )
        .replaceAll('import.meta.url', '"embedded:hb"');
      assert(!result.includes('import(') && result.includes('ENVIRONMENT_IS_NODE=false'), 'HARFBUZZ_LOADER');
      return { code: result, map: null };
    }
  },
};
const bundle = await build({
  root,
  publicDir: false,
  configFile: false,
  logLevel: 'warn',
  plugins: [hb, vue()],
  build: {
    target: 'es2022',
    write: false,
    assetsInlineLimit: 1000000,
    cssCodeSplit: false,
    commonjsOptions: { include: [/node_modules/, /bridge\/domain/] },
    rollupOptions: {
      input: resolve(root, 'web/main.js'),
      output: { inlineDynamicImports: true, format: 'iife', name: 'ActaNextPress' },
    },
  },
});
const js = bundle.output.find((i) => i.type === 'chunk').code.replace(/<\/script/gi, '<\\/script');
const css = bundle.output.find((i) => i.fileName.endsWith('.css')).source;
assert(bundle.output.length === 2 && !js.includes('/api/v1/') && !js.includes('import('), 'SINGLE_FILE');
const safe = (v) => JSON.stringify(v).replaceAll('<', '\\u003c');
const page = `<!doctype html><html lang="ar-DZ" dir="rtl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover"><meta name="theme-color" content="#09594e">
<meta http-equiv="Content-Security-Policy" content="default-src 'none';script-src 'unsafe-inline' 'wasm-unsafe-eval';style-src 'unsafe-inline';img-src data:;font-src data:;connect-src 'none';object-src 'none';form-action 'none';base-uri 'none'">
<title>مركز الطباعة · ActaNext × مَتْن</title><style>${css}</style></head><body><div id="app"><p style="text-align:center;padding:12vh 1rem">يجري تجهيز العيّنات محليًا…</p></div>
<script type="application/json" id="assets">${safe(embedded)}</script><script type="application/json" id="licenses">${safe(readFileSync('docs/THIRD_PARTY.txt', 'utf8'))}</script><script>${js}</script></body></html>\n`;
const name = process.argv[2] || 'ActaNext-Press-AR.html';
writeFileSync(name, page);
console.log(name, Buffer.byteLength(page), 'bytes', sha(page));
