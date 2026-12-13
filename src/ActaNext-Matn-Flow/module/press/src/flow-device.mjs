// Device-only lazy typesetting. Assets already present in the immutable Press
// shell are parsed as inert data; no scripts, requests or fonts are loaded from URLs.
import { unzlibSync } from 'fflate';
import * as hb from 'harfbuzzjs';
import { loadAssets } from './assets.mjs';
import { typesetter } from './typeset.mjs';
import { sha, assert } from './inputs.mjs';
import { produce } from './flow-render.mjs';
let work;
async function fonts() {
  const src = JSON.parse(document.getElementById('desk-tools-embedded').textContent).press.srcdoc;
  assert(sha(src) === '5353e932052d4532ad62c35c892b0c4b74aeb00a38d5d9ce4758c8d46f635e46', 'PRESS_SOURCE');
  const m = src.match(/<script type="application\/json" id="assets">([^<]+)</);
  assert(m, 'ASSETS');
  const packed = JSON.parse(m[1]);
  const inflate = (text) => unzlibSync(Uint8Array.from(atob(text), (a) => a.charCodeAt(0)));
  const assets = loadAssets((p) => inflate(packed.assets[p]));
  await hb.initializeLocal(inflate(packed.wasm));
  return typesetter(assets, hb);
}
export async function devicePrint(file, kind, seq, format, digest) {
  const type = ['pdf', 'zip'].includes(format) ? await (work ||= fonts()) : null;
  const value = produce(file, kind, seq, digest, type, format);
  return new Blob([value.data], { type: value.media });
}
