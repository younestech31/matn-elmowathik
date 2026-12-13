import { fileURLToPath } from 'node:url';
import { readFileSync, writeFileSync, rmSync } from 'node:fs';
import path from 'node:path';
import { build } from 'vite';
import vue from '@vitejs/plugin-vue';
import Ajv from 'ajv/dist/2020.js';
import standalone from 'ajv/dist/standalone/index.js';
import { renderer, templateHash } from '../domain/authority.mjs';
const root = fileURLToPath(new URL('..', import.meta.url));
process.chdir(root);
const temp = 'domain/portable-shape.cjs';
const ajv = new Ajv({ strict: false, code: { source: true } });
const validate = ajv.compile(JSON.parse(readFileSync('domain/cdm-v2.schema.json')));
writeFileSync(temp, standalone(ajv, validate));
try {
  const result = await build({
    configFile: false,
    root: 'web',
    base: './',
    plugins: [vue()],
    publicDir: false,
    mode: 'portable',
    logLevel: 'warn',
    resolve: { alias: [{ find: /^\.{1,2}\/api$/, replacement: path.join(root, 'web/portable/adapter.js') }] },
    define: {
      __AX_RENDERER__: JSON.stringify(renderer),
      __AX_TEMPLATE__: JSON.stringify(templateHash),
    },
    build: {
      write: false,
      cssCodeSplit: false,
      assetsInlineLimit: 2500000,
      target: 'es2022',
      commonjsOptions: { include: [/node_modules/, /domain/] },
      chunkSizeWarningLimit: 1250,
      rollupOptions: {
        input: path.join(root, 'web/main.js'),
        output: { inlineDynamicImports: true, format: 'iife', name: 'ActaNextLocal' },
      },
    },
  });
  const js = result.output.find((x) => x.type === 'chunk').code.replace(/<\/script/gi, '<\\/script'),
    css = result.output.find((x) => x.fileName.endsWith('.css')).source;
  if (
    js.includes('/api/v1/') ||
    result.output.some((x) => x.type === 'asset' && !x.fileName.endsWith('.css'))
  )
    throw Error('Not self-contained');
  const original = readFileSync('web/index.html', 'utf8').split('<link rel="icon"')[0];
  const notices = JSON.stringify(readFileSync('docs/THIRD_PARTY_NOTICES.txt', 'utf8')).replaceAll(
    '<',
    '\\u003c',
  );
  const tools = JSON.stringify(
    Object.fromEntries(
      ['press', 'check'].map((t) => [
        t,
        {
          srcdoc: readFileSync(`public/desk-tools/${t}.html`, 'utf8'),
        },
      ]),
    ),
  ).replaceAll('<', '\\u003c');
  const html =
    original +
    `<meta http-equiv="Content-Security-Policy" content="default-src 'none';img-src data: blob:;script-src 'unsafe-inline' 'wasm-unsafe-eval';frame-src 'self';connect-src 'none';object-src 'none';style-src 'unsafe-inline';font-src data:;base-uri 'none';form-action 'none'"><title>ActaNext · المكتب المتكامل · تجربة محلية</title><style>${css}</style></head><body><div id="app"></div><script type="application/json" id="licenses">${notices}</script><script type="application/json" id="desk-tools-embedded">${tools}</script><script>${js}</script></body></html>`;
  let f = process.argv[2] || 'ActaNext-Finance-AR.html';
  writeFileSync(f, html);
  console.log('Portable simulator:', f, Buffer.byteLength(html), 'bytes');
} finally {
  rmSync(temp, { force: true });
}
