// Package an independent file inspector. Only these five controlled examples are embedded.
import { fileURLToPath } from 'node:url';
import { readFileSync, writeFileSync } from 'node:fs';
import path from 'node:path';
import { build } from 'vite';
import vue from '@vitejs/plugin-vue';
const root = fileURLToPath(new URL('..', import.meta.url));
process.chdir(root);
const result = await build({
  configFile: false,
  root: 'web',
  base: './',
  plugins: [vue()],
  publicDir: false,
  logLevel: 'warn',
  build: {
    write: false,
    cssCodeSplit: false,
    assetsInlineLimit: 1500000,
    target: 'es2022',
    commonjsOptions: { include: [/node_modules/, /domain/] },
    rollupOptions: {
      input: path.join(root, 'web/check/main.js'),
      output: { inlineDynamicImports: true, format: 'iife', name: 'ActaNextOfflineCheck' },
    },
  },
});
const js = result.output.find((item) => item.type === 'chunk').code.replace(/<\/script/gi, '<\\/script');
const css = result.output.find((item) => item.fileName.endsWith('.css')).source;
if (js.includes('/api/v1/') || result.output.length !== 2)
  throw Error('Expected only one self-contained CSS and JS asset');
const htmlData = (obj) => JSON.stringify(obj).replaceAll('<', '\\u003c');
const demo = [
  'finance-bundle.json',
  'transfer-register.json',
  'ActaNext-Receipt-AR-FR.docx',
  'ActaNext-Reversal-AR-FR.docx',
  'ActaNext-Payment-Card-AR-FR.docx',
].map((name) => ({ name, source: readFileSync('examples/' + name).toString('base64') }));
const licenses = readFileSync('docs/THIRD_PARTY_NOTICES.txt', 'utf8');
const html = `<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><meta http-equiv="Content-Security-Policy" content="default-src 'none';img-src data:;script-src 'unsafe-inline';style-src 'unsafe-inline';font-src data:;base-uri 'none';form-action 'none'"><title>ActaNext · مطابقة السجل المالي</title><style>${css}</style></head><body><div id="app"></div><script type="application/json" id="sample">${htmlData(demo)}</script><script type="application/json" id="licenses">${htmlData(licenses)}</script><script>${js}</script></body></html>`;
const file = process.argv[2] || 'ActaNext-Check-AR.html';
writeFileSync(file, html);
console.log('Local verifier:', file, Buffer.byteLength(html), 'bytes');
