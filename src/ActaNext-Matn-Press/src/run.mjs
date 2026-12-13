import { zipSync, strToU8 } from 'fflate';
import { sha, assert, equal } from './inputs.mjs';
import { layout } from './pages.mjs';
import { renderPDF, renderer, profile } from './pdf.mjs';
export const bytes = (s) => strToU8(s);
export const asJSON = (value) => JSON.stringify(value, null, 2) + '\n';
export const fileInfo = (name, data) => ({ name, sha256: sha(data), bytes: data.byteLength });
export function prepare(source, key, type) {
  const docs = source.documents(key);
  const plan = type.plans ? type.plans(docs) : layout(docs, type);
  const pdf = renderPDF(docs, plan, type);
  const label = docs.length === 1 ? docs[0].name : `AXF-${source.ref}-s${docs.at(-1).seq}`;
  const pdfName = label + '-2u.pdf';
  const files = { [pdfName]: pdf };
  const trace = {
    schema: 'AXP-TRACE/1',
    renderer,
    profileTarget: profile,
    trainingOnly: true,
    signature: false,
    source: {
      format: source.sourceType,
      sha256: source.sourceSha,
      ref: source.ref,
      financialLast: source.kind === 'finance' ? source.last : null,
    },
    selection: key,
    pdf: { ...fileInfo(pdfName, pdf), pages: plan.sheets.length },
    documents: docs.map((doc, i) => {
      const word = doc.name + '.docx',
        txt = doc.name + '.txt';
      assert(!(word in files), 'FILE_NAME');
      files[word] = doc.word;
      files[txt] = bytes(doc.lines.join('\n\n') + '\n');
      return {
        key: doc.key,
        revision: doc.snap.revision,
        kind: doc.type,
        seq: doc.seq,
        entrySha: doc.snap.entrySha || null,
        word: fileInfo(word, doc.word),
        text: fileInfo(txt, files[txt]),
        paragraphCount: doc.lines.length,
        paragraphsSha256: doc.textSha,
        ...plan.parts[i],
        fieldsSha256: Object.fromEntries(Object.entries(doc.fields).map(([k, v]) => [k, sha(v)])),
      };
    }),
    pages: plan.sheets.map((s, i) => {
      const ops = s.ops.filter((o) => o.kind === 'text');
      return {
        page: i + 1,
        documentIndex: s.doc,
        withinDocument: s.ordinal,
        spans: ops.length,
        spanSha256: sha(JSON.stringify(ops.map((o) => o.line.raw))),
        fields: ops.map((o) => o.field || null),
      };
    }),
  };
  files['trace.json'] = bytes(asJSON(trace));
  files['SHA256SUMS'] = bytes(
    Object.keys(files)
      .sort()
      .map((n) => sha(files[n]) + '  ' + n + '\n')
      .join(''),
  );
  const bundle = () => zipSync(files, { level: 6, mtime: new Date(2026, 11, 12, 12, 0, 0) });
  const recognize = (data) => {
    // Compare only bytes we can generate here. Never expand submitted ZIPs or
    // invoke a viewer on documents offered for comparison.
    const candidates = Object.keys(files).filter((k) => /\.(?:docx|pdf|txt|json)$/.test(k));
    const file = candidates.find((k) => equal(files[k], data));
    if (file) return { file, hash: sha(data) };
    if (data[0] === 0x50 && data[1] === 0x4b && equal(bundle(), data))
      return { file: label + '-AXP.zip', hash: sha(data) };
    return null;
  };
  return { label, docs, plan, files, pdf, trace, bundle, recognize };
}
