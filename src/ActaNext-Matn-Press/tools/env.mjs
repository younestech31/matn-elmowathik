import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { loadAssets } from '../src/assets.mjs';
import { openSource } from '../src/inputs.mjs';
export const root = fileURLToPath(new URL('../', import.meta.url));
export const read = (rel) => new Uint8Array(readFileSync(root + rel));
export const rules = JSON.parse(readFileSync(root + 'bridge/fixtures/tariffs.json', 'utf8'));
export const assets = () => loadAssets(read);
export const open = (raw, pin) => openSource(raw, rules, pin);
