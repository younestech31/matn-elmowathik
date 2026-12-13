import { fieldRun, textRun, keygen, fieldValue } from '../domain/document.mjs';
let clip = null;
const marks = (bold) => (bold ? [{ type: 'bold' }] : []);
export function toInline(runs) {
  const nodes = [];
  for (const r of runs) {
    if (r.type === 'fieldRef') {
      nodes.push({ type: 'fieldRef', attrs: { key: r.key, uid: r.uid }, marks: marks(r.bold) });
      continue;
    }
    r.text.split('\n').forEach((t, i) => {
      if (i) nodes.push({ type: 'hardBreak', marks: marks(r.bold) });
      if (t) nodes.push({ type: 'text', text: t, marks: marks(r.bold) });
    });
  }
  return nodes;
}
export function toRuns(nodes = []) {
  let runs = [];
  for (const n of nodes) {
    let b = n.marks?.some((m) => m.type === 'bold') || false;
    if (n.type === 'fieldRef') {
      runs.push(fieldRun(n.attrs.key, n.attrs.uid, b));
      continue;
    }
    let t = n.type === 'hardBreak' ? '\n' : n.text || '';
    const last = runs.at(-1);
    if (last && last.type === 'text' && last.bold === b) last.text += t;
    else if (t) runs.push(textRun(t, b));
  }
  return runs;
}
// A native caret move (for example Ctrl+End) can precede ProseMirror's selectionchange.
// Resolve the range inside this one-paragraph editor only; never use another clause's range.
export function clipboardRange(view) {
  const known = view.state.selection;
  const sel = view.dom.ownerDocument.getSelection();
  if (view.composing || !view.hasFocus() || sel?.rangeCount !== 1) return known;
  const span = sel.getRangeAt(0);
  if (!view.dom.contains(span.commonAncestorContainer)) return known;
  try {
    const from = view.posAtDOM(span.startContainer, span.startOffset, 1);
    const to = span.collapsed ? from : view.posAtDOM(span.endContainer, span.endOffset, -1);
    const end = view.state.doc.firstChild.content.size + 1;
    if (from >= 1 && from <= to && to <= end) return { from, to };
  } catch {} // The browser can unmount a composing node before the event is consumed.
  return known;
}
export function copyWithin(view, e, cut, store) {
  const { from, to } = clipboardRange(view);
  if (!e.clipboardData || from === to) return false;
  const arr = [];
  view.state.doc.slice(from, to).content.descendants((n) => {
    if (n.isInline) arr.push(n.toJSON());
  });
  const runs = toRuns(arr);
  if (!runs.length) return false;
  let txt = runs
    .map((r) => (r.type === 'text' ? r.text : fieldValue(store.doc.fields.find((f) => f.id === r.key))))
    .join('');
  const token = keygen('clip');
  clip = { token, source: store.act.id, office: store.user.office, login: store.user.login, runs, cut };
  e.preventDefault();
  e.clipboardData.setData('text/plain', txt);
  try {
    e.clipboardData.setData('application/x-matn-cut', token);
  } catch {}
  if (cut && store.editable && !store.conflict)
    view.dispatch(view.state.tr.delete(from, to).scrollIntoView());
  return true;
}
export function pasteWithin(e, store) {
  const c = e.clipboardData;
  const text = (c?.getData('text/plain') || '')
    .replace(/\r\n?/g, '\n')
    .replace(/[\x00-\x08\x0b-\x1f\x7f\u202a-\u202e\u2066-\u2069]/gu, '');
  let runs = [textRun(text)];
  if (text.length > 30000) throw Error('النص المنسوخ أطول من حدّ البند.');
  // Only an opaque, locally minted clipboard token can preserve links in this tab and act.
  if (
    clip &&
    clip.token === c?.getData('application/x-matn-cut') &&
    clip.source === store.act.id &&
    clip.office === store.user.office &&
    clip.login === store.user.login
  ) {
    let seen = new Set(store.doc.clauses.flatMap((x) => x.variants.ar.runs.map((r) => r.uid)));
    runs = clip.runs.map((r) =>
      r.type !== 'fieldRef' ? r : fieldRun(r.key, clip.cut && !seen.has(r.uid) ? r.uid : keygen('o'), r.bold),
    );
    clip.cut = false;
  }
  return toInline(runs);
}
