import { unzlibSync } from 'fflate';
import * as hb from 'harfbuzzjs';
import { loadAssets } from '../src/assets.mjs';
import { assert, openSource, utf8 } from '../src/inputs.mjs';
import { typesetter } from '../src/typeset.mjs';
import { prepare } from '../src/run.mjs';
const embedded = JSON.parse(document.getElementById('assets').textContent);
const inflate = (data) => unzlibSync(Uint8Array.from(atob(data), (ch) => ch.charCodeAt(0)));
const assets = loadAssets((p) => inflate(embedded.assets[p]));
for (const key of ['R', 'B']) {
  const face = new FontFace('Plex', assets.fonts[key].ttf, { weight: key === 'R' ? '400' : '600' });
  document.fonts.add(face);
  face.load().catch(() => {});
}
export const names = {
  finance: 'finance-bundle.json',
  sale: 'ActaNext-Sale-AR-r2.docx',
  agents: 'ActaNext-Representation-AR-r6.docx',
};
function frozen() {
  const { docs: cache, glyphs } = JSON.parse(utf8(inflate(embedded.cache)));
  return {
    assets,
    metrics: (f, id) => ({ w: glyphs[f + id][0] }),
    path: (f, id) => glyphs[f + id][1],
    plans(docs) {
      let sheets = [],
        parts = [];
      for (const [idx, d] of docs.entries()) {
        const plan = cache[d.wordSha];
        assert(plan && plan.sheets.length, 'FROZEN');
        parts.push({ ...plan.parts[0], index: idx, first: sheets.length + 1 });
        sheets = sheets.concat(plan.sheets.map((p) => ({ ...p, doc: idx })));
      }
      return { sheets, parts };
    },
  };
}
export async function start() {
  let type;
  try {
    if (typeof WebAssembly === 'undefined') throw Error();
    await hb.initializeLocal(inflate(embedded.wasm));
    type = typesetter(assets, hb);
  } catch {
    type = frozen();
  }
  const sourceBytes = new WeakMap();
  const open = (raw, pin = null) => {
    const source = openSource(raw, embedded.rules, pin);
    sourceBytes.set(source, raw);
    return source;
  };
  const demo = (key) => open(inflate(embedded.samples[names[key]]));
  const render = (s, code) => {
    const build = prepare(s, code, type);
    const found = embedded.report.results.find(
      (x) => x.sha256 === build.trace.pdf.sha256 && x.compliant === true && x.failedChecks === 0,
    );
    if (type.plans) assert(found, 'FROZEN');
    return { ...build, proof: found, version: embedded.report.version };
  };
  const samplePlan = {
    office: embedded.plan.office,
    records: embedded.plan.records.map((row) => ({
      ...row,
      id: Object.keys(names).find((id) => names[id] === row.source),
    })),
  };
  return {
    open,
    demo,
    render,
    samplePlan,
    bytes: (source) => sourceBytes.get(source),
    path: type.path,
    limited: !!type.plans,
  };
}
