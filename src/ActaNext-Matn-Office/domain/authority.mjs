import fs from 'node:fs';
import { createHash } from 'node:crypto';
import Ajv from 'ajv/dist/2020.js';
import { canonical, digest } from './digest.cjs';
import { engine } from './engine.mjs';
const read = (f) => fs.readFileSync(new URL(f, import.meta.url));
const shape = new Ajv({ strict: false, allErrors: false }).compile(JSON.parse(read('cdm-v2.schema.json')));
const hex = (data) => createHash('sha256').update(data).digest('hex');
export const renderer = hex(
  Buffer.concat(
    [
      'core.cjs',
      'docx.cjs',
      'document.mjs',
      'authority.mjs',
      'engine.mjs',
      'digest.cjs',
      'canonical.cjs',
      'cdm-v2.schema.json',
    ].map(read),
  ),
);
export const { handle, formData } = engine({
  shape,
  hex,
  digest,
  canonical,
  renderer,
  templateHash: hex(read('document.mjs')),
  encode: (b) => Buffer.from(b).toString('base64'),
});
