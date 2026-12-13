// Search normal form only. Never replace source words or printed values with it.
export function fold(s) {
  return s
    .normalize('NFD')
    .replace(/[\p{M}ـ]/gu, '')
    .replace(/[٠-٩]/g, (c) => String(c.charCodeAt(0) - 1632))
    .replace(/[۰-۹]/g, (c) => String(c.charCodeAt(0) - 1776))
    .replace(/ى/g, 'ي')
    .replace(/\s+/g, ' ')
    .replace(/(\d) (?=\d{3}(?:\D|$))/g, '$1')
    .toLowerCase();
}
// Preserve the exact snippet and document pointer, even in a multi-document
// collection. The returned offset is a destination document, not a PDF text hit.
export function buildIndex(docs) {
  const rows = [];
  docs.forEach((d, index) => {
    d.lines.forEach((text, para) => {
      for (const line of text.split('\n'))
        if (line.trim()) rows.push({ text: line, term: fold(line), index, para });
    });
    rows.push({ text: d.name, term: fold(d.name), index, para: -1 });
  });
  return rows;
}
export function search(items, query = '', group = 'all') {
  const q = fold(query.trim());
  return items
    .flatMap((entry) => {
      const { meta, rows } = entry;
      if (group !== 'all' && meta.kind !== group) return [];
      const hit = q ? rows.find((x) => x.term.includes(q)) : rows[0];
      if (!hit) return [];
      const offset = q ? Math.max(0, hit.term.indexOf(q) - 38) : 0;
      const sample =
        (offset ? '…' : '') +
        hit.text.slice(offset, offset + 135) +
        (hit.text.length > offset + 135 ? '…' : '');
      return [{ entry, document: hit.index, paragraph: hit.para, sample }];
    })
    .reverse();
}
