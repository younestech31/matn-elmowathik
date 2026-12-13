// Derived search key, never a replacement for the original or the editor text.
import { need, goodText, shape, clean } from './base.mjs';
const digits = '٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹';
const letters = Object.freeze({ ى: 'ي', ة: 'ه', ٱ: 'ا', ک: 'ك', ی: 'ي', œ: 'oe', æ: 'ae', ß: 'ss' });
const significant = /[\p{L}\p{N}]/u;
function normalize(s, trace) {
  let out = '',
    from = [],
    to = [],
    gap = false,
    at = 0,
    last = -1;
  for (const c of s) {
    const pos = at;
    at += c.length;
    for (const ch of c.toLowerCase().normalize('NFKD')) {
      if (/[\p{M}\p{Cf}ـ]/u.test(ch)) {
        if (trace && out && !gap) to[to.length - 1] = at;
        continue;
      }
      if (!significant.test(ch)) {
        gap = out.length > 0;
        continue;
      }
      const idx = digits.indexOf(ch),
        rep = idx >= 0 ? String(idx % 10) : letters[ch] || ch;
      if (gap) {
        out += ' ';
        if (trace) {
          from.push(last);
          to.push(pos);
        }
        gap = false;
      }
      out += rep;
      last = at;
      if (trace)
        for (let i = 0; i < rep.length; i++) {
          from.push(pos);
          to.push(at);
        }
    }
  }
  return { s: out, from, to };
}
export const fold = (s) => normalize(s, false).s;
// Treat normal, non-breaking and narrow spaces in a grouped amount equivalently.
export const compact = (s) => s.replace(/(\d) (?=\d{3}(?:\s|$))/g, '$1');
export function makeIndex(meta, texts) {
  const sections = [meta.title, meta.ref, ...texts].map(fold);
  const joined = sections.join('\n');
  return { sections, joined, merged: compact(joined) };
}
export function grams(s) {
  const set = new Set();
  for (const t of s.split(/[\s]+/u)) {
    const u = Array.from(t);
    for (let i = 2; i < u.length; i++) set.add(u[i - 2] + u[i - 1] + u[i]);
  }
  return [...set].sort();
}
export function request(params) {
  need(
    shape(params, 'term phrase') && goodText(params.term, 0, 110) && typeof params.phrase === 'boolean',
    'استعمل كلمات قصيرة في سطر واحد.',
  );
  const q = fold(params.term);
  need(!params.term || q.length > 0, 'أدخل كلمة أو رقمًا للبحث.');
  const terms = [...new Set(q.split(' ').filter(Boolean))];
  need(terms.length <= 12, 'استخدم حتى 12 كلمة.');
  return { term: q, phrase: params.phrase, terms, grams: grams(q) };
}
export function segments(text, term) {
  const norm = normalize(text, true),
    tokens = [...new Set(fold(term).split(' ').filter(Boolean))];
  let ranges = [];
  function find(s, q, positions) {
    let i = 0;
    while ((i = s.indexOf(q, i)) >= 0) {
      let end = i + q.length - 1;
      ranges.push([norm.from[positions ? positions[i] : i], norm.to[positions ? positions[end] : end]]);
      i = end + 1;
    }
  }
  for (let t of tokens) {
    find(norm.s, t);
    if (/^\d{4,}$/.test(t)) {
      const pos = [];
      let compressed = '';
      for (let i = 0; i < norm.s.length; i++) {
        if (norm.s[i] === ' ' && /\d/.test(norm.s[i - 1]) && /^\d{3}(?: |$)/.test(norm.s.slice(i + 1, i + 5)))
          continue;
        pos.push(i);
        compressed += norm.s[i];
      }
      find(compressed, t, pos);
    }
  }
  ranges.sort((a, b) => a[0] - b[0]);
  const merged = [];
  for (const [a, b] of ranges) {
    if (merged.length && merged.at(-1)[1] >= a) merged.at(-1)[1] = Math.max(merged.at(-1)[1], b);
    else merged.push([a, b]);
  }
  let result = [],
    i = 0;
  for (let [a, b] of merged) {
    if (a > i) result.push([false, text.slice(i, a)]);
    result.push([true, text.slice(a, b)]);
    i = b;
  }
  if (text.length > i) result.push([false, text.slice(i)]);
  return result;
}
const score = (s, q) => q.terms.reduce((n, t) => n + Number(s.includes(t)), 0);
export function match(row, q) {
  const { sections, joined, merged } = row.index;
  if (!q.term) return { rank: 0, snippet: '', page: 0 };
  let terms = q.terms;
  if (q.phrase) {
    if (!sections.some((s) => s.includes(q.term) || compact(s).includes(compact(q.term)))) return null;
  } else if (terms.some((t) => !joined.includes(t) && !merged.includes(t))) return null;
  const title = sections[0],
    ref = sections[1];
  let page = 0,
    high = 0,
    snippet = '';
  for (let i = 0; i < row.texts.length; i++) {
    for (const ln of row.texts[i].split('\n')) {
      const n = fold(ln),
        k =
          score(n, q) +
          score(compact(n), q) +
          6 * Number(n.includes(q.term) || compact(n).includes(compact(q.term)));
      if (k > high) {
        high = k;
        page = i;
        const a = segments(ln, q.term),
          hit = a.findIndex((t) => t[0]);
        let j = Math.max(0, (hit > 0 ? a[0][1].length : 0) - 32);
        snippet = (j ? '…' : '') + ln.slice(j, j + 132) + (ln.length > j + 132 ? '…' : '');
      }
    }
  }
  return {
    rank:
      high +
      Number(title === q.term) * 60 +
      Number(title.includes(q.term)) * 30 +
      Number(ref.includes(q.term)) * 23 +
      score(title, q) * 2 +
      Number(row.card.state === 'approved'),
    snippet,
    page,
  };
}
export function query(rows, params) {
  const q = request(params);
  const hits = [];
  for (const row of rows) {
    // Excluded and superseded contents never supply a hit or a snippet.
    if ((row.card.state === 'held' || row.stale) && q.term) continue;
    const result = match(row, q);
    if (result) hits.push({ ...row.card, stale: !!row.stale, ...result });
  }
  return hits.sort((a, b) => b.rank - a.rank || b.at.localeCompare(a.at) || a.id.localeCompare(b.id));
}
export function extract(pages) {
  const found = [];
  let count = 0;
  for (const [i, p] of pages.entries())
    for (const line of p.split('\n')) {
      if (count >= 40) return found;
      if (!/\p{Nd}/u.test(line)) continue;
      const f = fold(line);
      const kind = /(?:رقم|سند|مرجع|reference|numero|titre|dossier)/.test(f)
        ? 'reference'
        : /(?:المساح|متر|superficie|surface|metres)/.test(f)
          ? 'area'
          : /(?:السعر|المبلغ|تسوي|ثمن|حصه|دج|montant|total|prix|solde|\bda\b)/.test(f)
            ? 'money'
            : /(?:تاريخ|date|[0-3]?\d [01]?\d 20\d\d)/.test(f)
              ? 'date'
              : 'other';
      const s = clean(line);
      if (!s) continue;
      found.push({ kind, page: i, text: s.slice(0, 240) });
      count++;
    }
  return found;
}
