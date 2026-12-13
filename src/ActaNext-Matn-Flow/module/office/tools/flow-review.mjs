// Standalone Arabic AXL/AXF inspector. No database or live kit over the network.
// Fixture files and the pinned Press page are embedded as non-executable data.
import { fileURLToPath } from 'node:url';
import { readFileSync, writeFileSync } from 'node:fs';
import { createHash } from 'node:crypto';
import { resolve, join } from 'node:path';
import { build } from 'vite';
import vue from '@vitejs/plugin-vue';
import hb from './hb-plugin.mjs';
const root = fileURLToPath(new URL('..', import.meta.url));
const cap = resolve(process.argv[2]),
  target = resolve(process.argv[3]);
process.chdir(root);
const srcdoc = readFileSync('public/desk-tools/press.html', 'utf8');
const sha = (x) => createHash('sha256').update(x).digest('hex');
if (sha(srcdoc) !== '5353e932052d4532ad62c35c892b0c4b74aeb00a38d5d9ce4758c8d46f635e46')
  throw Error('Press asset digest');
const device = join(cap, 'device', 'files'),
  api = join(cap, 'api');
const group = (base, names) =>
  names.map((name) => {
    const data = readFileSync(join(base, name));
    return { name, data: data.toString('base64'), sha: sha(data) };
  });
const samples = {
  done: group(device, [
    'case.json',
    'case-axf.json',
    'case-sheet.json',
    'period-fiscal.json',
    'period-fiscal.xlsx',
    'work.docx',
    'refs.txt',
  ]),
  stale: group(device, ['drift.json', 'drift-axf.json']),
  two: group(api, ['multi.json', 'multi-axf.json', 'new-sale.json', 'new-sale-axf.json', 'two-period.json']),
};
const bundle = await build({
  configFile: false,
  root: 'web',
  publicDir: false,
  base: './',
  mode: 'standalone',
  plugins: [vue(), hb],
  logLevel: 'warn',
  build: {
    write: false,
    cssCodeSplit: false,
    assetsInlineLimit: 1500000,
    target: 'es2022',
    commonjsOptions: { include: [/node_modules/, /domain/] },
    rollupOptions: {
      input: join(root, 'web/review/main.js'),
      output: { inlineDynamicImports: true, format: 'iife', name: 'ActaNextFlowCheck' },
    },
  },
});
const js = bundle.output.find((x) => x.type === 'chunk').code.replace(/<\/script/gi, '<\\/script'),
  css = bundle.output.find((x) => x.fileName.endsWith('.css')).source;
if (
  bundle.output.length !== 2 ||
  ['/api/v1/', 'import(', '/desk-tools/', 'ActaNext.Matn.Flow.1'].some((x) => js.includes(x))
)
  throw Error('Self-contained check');
const tag = (id, data) =>
  `<script type="application/json" id="${id}">${JSON.stringify(data).replaceAll('<', '\\u003c')}</script>`;
const page = `<!doctype html><html lang="ar-DZ" dir="rtl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover"><meta name="theme-color" content="#103e43"><meta http-equiv="Content-Security-Policy" content="default-src 'none';connect-src 'none';img-src data:;script-src 'unsafe-inline' 'wasm-unsafe-eval';style-src 'unsafe-inline';font-src data:;object-src 'none';base-uri 'none';form-action 'none'"><title>مطابقة المتابعة والتحصيل · ActaNext × مَتْن</title><style>${css}</style></head><body><div id="app"><p style="text-align:center;padding:14vh 1rem">تحضير أداة المطابقة…</p></div>${tag('licenses', readFileSync('docs/THIRD_PARTY_NOTICES.txt', 'utf8'))}${tag('desk-tools-embedded', { press: { srcdoc } })}${tag('examples', samples)}<script>${js}</script></body></html>`;
writeFileSync(target, page, { flag: 'wx' });
console.log('Independent reviewer', Buffer.byteLength(page), sha(page));
