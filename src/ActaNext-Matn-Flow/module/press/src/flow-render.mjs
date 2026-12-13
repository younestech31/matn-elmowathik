import { sha, paragraphs, sourceFields, assert } from './inputs.mjs';
import { prepare, asJSON, bytes } from './run.mjs';
import { makeSnap, wordOf, mime } from '../../office/domain/flow-paper.mjs';
export function produce(file, selection, seq, digest, type, format = 'pack') {
  const snap = makeSnap(file, selection, seq, digest),
    word = wordOf(snap);
  const name = snap.label.slice(0, -5),
    lines = paragraphs(snap);
  const key = selection + ':' + seq;
  const out = (data, label) => ({ sha: sha(data), data, label, media: mime[format] });
  if (format === 'docx') return out(word, snap.label);
  if (format === 'txt') return out(bytes(lines.join('\n\n') + '\n'), name + '.txt');
  assert(['pack', 'pdf', 'zip'].includes(format) && type, 'TYPE');
  const doc = {
    key,
    seq: file.seq,
    type: selection,
    name,
    snap,
    word,
    wordSha: sha(word),
    lines,
    fields: sourceFields(snap),
    language: 'ar-DZ + fr-FR',
    textSha: sha(JSON.stringify(lines)),
  };
  const pick = {
    sourceType: 'AXL-FILE/1',
    ref: file.source.ref,
    sourceSha: sha(asJSON(file)),
    kind: 'tracking',
    documents: (k) => {
      assert(k === key, 'KEY');
      return [doc];
    },
  };
  const built = prepare(pick, key, type);
  if (format === 'pdf') return out(built.pdf, built.trace.pdf.name);
  if (format === 'zip') return out(built.bundle(), name + '-AXP.zip');
  return built;
}
