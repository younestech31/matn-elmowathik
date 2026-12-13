import makeBidi from 'bidi-js';
import { assert, checkText } from './inputs.mjs';
const bidi = makeBidi();
const arabic = /[\u0600-\u06ff\u0750-\u077f\u08a0-\u08ff]/u;
const mark = /\p{M}/u;
export const direction = (s) => (arabic.test(s) ? 'rtl' : 'ltr');
const uni = (c) => 'U+' + c.codePointAt(0).toString(16).toUpperCase().padStart(4, '0');
function partition(t, levels, face, styles) {
  const spans = [];
  // Split an already wrapped line on direction level and font. Apply L2 to
  // the runs, and let the font shaper reverse and mirror within each run.
  for (let i = 0; i < t.length; ) {
    const from = i,
      level = levels[i],
      key = styles?.[i] || face;
    i++;
    while (i < t.length && levels[i] === level && (styles?.[i] || face) === key) i++;
    spans.push({ from, level, key, text: t.slice(from, i) });
  }
  let high = 0;
  for (const r of spans) high = Math.max(high, r.level);
  for (let n = high; n >= 1; n--) {
    for (let i = 0; i < spans.length; ) {
      if (spans[i].level < n) {
        i++;
        continue;
      }
      let j = i;
      while (j < spans.length && spans[j].level >= n) j++;
      for (let l = i, r = j - 1; l < r; l++, r--) [spans[l], spans[r]] = [spans[r], spans[l]];
      i = j;
    }
  }
  return spans;
}
// Glyph clusters can be ligatures, decomposed base/mark pairs, or glyph
// substitutions. ToUnicode follows the visual sequence of glyphs inside each
// run. For an extra connector with no independent source letter use a joiner,
// not a second copy of the preceding letter. Alt holds the exact logical text;
// the separate UTF-8 export has the original, unwrapped Word paragraphs.
function mapGroup(s, n, rtl) {
  if (n === 1) return [rtl ? Array.from(s).reverse().join('') : s];
  let a = Array.from(s);
  if (a.length < n) a = Array.from(s.normalize('NFD'));
  if (a.length < n) return [...Array(n - a.length).fill('\u200d'), ...(rtl ? a.reverse() : a)];
  a = [...a.slice(0, n - 1), a.slice(n - 1).join('')];
  return rtl ? a.reverse() : a;
}
export function typesetter(assets, hb) {
  assert(hb.versionString() === '15.0.0', 'ENGINE');
  const faces = {};
  for (const [name, info] of Object.entries(assets.fonts)) {
    const data = info.ttf;
    const blob = new hb.Blob(data.buffer.slice(data.byteOffset, data.byteOffset + data.byteLength));
    const face = new hb.Face(blob, 0);
    assert(face.upem === 1000, 'FONT');
    const font = new hb.Font(face);
    font.setScale(1000, 1000);
    faces[name] = { blob, face, font, paths: new Map(), metrics: new Map(), supported: new Set() };
  }
  const buffer = new hb.Buffer();
  function metrics(k, id) {
    const f = faces[k];
    if (!f.metrics.has(id)) f.metrics.set(id, { w: f.font.glyphHAdvance(id), box: f.font.glyphExtents(id) });
    return f.metrics.get(id);
  }
  function path(k, id) {
    const f = faces[k];
    if (!f.paths.has(id)) f.paths.set(id, f.font.glyphToPath(id));
    return f.paths.get(id);
  }
  function run(str, key, rtl, pen, out, from) {
    const f = faces[key];
    // Plex lacks narrow NBSP. Use its normal space for this separator only;
    // never break there. Original code points remain in both Unicode maps.
    const raw = key === 'B' || key === 'R' ? str.replaceAll('\u202f', ' ') : str;
    for (const c of raw) {
      if (f.supported.has(c)) continue;
      const code = c.codePointAt(0);
      assert(code < 0x10000 && f.font.glyph(code) > 0, 'GLYPH:' + uni(c));
      f.supported.add(c);
    }
    const ar = arabic.test(raw);
    buffer.reset();
    buffer.addText(raw);
    buffer.setDirection(rtl ? hb.Direction.RTL : hb.Direction.LTR);
    buffer.setClusterLevel(hb.ClusterLevel.MONOTONE_CHARACTERS);
    buffer.setScript(ar ? 'Arab' : 'Latn');
    buffer.setLanguage(ar ? 'ar' : 'fr');
    hb.shape(f.font, buffer);
    const glyphs = buffer.getGlyphInfosAndPositions();
    assert(glyphs.length > 0, 'SHAPE');
    for (let i = 0; i < glyphs.length; ) {
      const start = glyphs[i].cluster;
      let j = i + 1;
      while (j < glyphs.length && glyphs[j].cluster === start) j++;
      const end = (rtl ? glyphs[i - 1]?.cluster : glyphs[j]?.cluster) ?? str.length;
      const segment = str.slice(start, end);
      assert(segment.length && segment.length <= 48, 'SHAPE');
      const values = mapGroup(segment, j - i, rtl);
      for (let n = i; n < j; n++) {
        const g = glyphs[n];
        assert(g.codepoint > 0 && g.yAdvance === 0, 'SHAPE');
        out.push({ from, f: key, id: g.codepoint, x: pen + g.xOffset, y: g.yOffset, u: values[n - i] });
        pen += g.xAdvance;
      }
      i = j;
    }
    return pen;
  }
  function shape(text, key, dir = direction(text), styles = '') {
    assert(text.length > 0 && !text.includes('\n') && (!styles || styles.length === text.length), 'SHAPE');
    checkText(text);
    const { levels } = bidi.getEmbeddingLevels(text, dir);
    let width = 0;
    const glyphs = [];
    for (const s of partition(text, levels, key, styles))
      width = run(s.text, s.key, s.level % 2 === 1, width, glyphs, s.from);
    return { text, raw: text, dir, width, glyphs };
  }
  function wrap(text, { face = 'R', size, max, dir = direction(text), styles = '' }) {
    assert(max > 0 && size > 0 && text.length > 0, 'LAYOUT');
    checkText(text);
    const goal = (max * 1000) / size,
      rows = [];
    let prefix = '',
      pos = 0;
    const blocks = text.split('\n');
    // A bounded search avoids quadratic rescans of very long tokens.
    blocks.forEach((part, index) => {
      let at = 0;
      if (!part.trim()) {
        const raw = part + (index === blocks.length - 1 ? '' : '\n');
        if (rows.length) {
          rows.at(-1).raw += raw;
          rows.at(-1).blank = (rows.at(-1).blank || 0) + 1;
        } else prefix += raw;
      } else
        while (at < part.length) {
          const slice = (end) => {
            const seg = part.slice(at, end).replace(/^ +| +$/g, '');
            if (!seg) return null;
            const begin = pos + part.indexOf(seg, at);
            return shape(seg, face, dir, styles.slice(begin, begin + seg.length));
          };
          while (at < part.length && part[at] === ' ') {
            prefix += ' ';
            at++;
          }
          // All-blank paragraphs are handled above. A previous fragment has
          // already consumed the separating spaces, including trailing ones.
          assert(at < part.length, 'TEXT_LOSS');
          let a = at + 1,
            b = Math.min(part.length, at + 350);
          let n = b,
            line = slice(n);
          if (line.width > goal) {
            let best = at;
            while (a <= b) {
              const mid = (a + b) >> 1;
              const w = slice(mid).width;
              if (w > goal) b = mid - 1;
              else {
                best = mid;
                a = mid + 1;
              }
            }
            n = best;
          }
          if (n < part.length) {
            let space = part.lastIndexOf(' ', n);
            if (space > at) {
              // Avoid leaving a date's year or a short last word isolated.
              const tail = part.slice(space + 1);
              if (max >= 310 && tail.trim() && !tail.trim().includes(' ') && tail.length < 22) {
                const prior = part.lastIndexOf(' ', space - 1);
                if (prior > at + 5 && part.length - prior < 70) {
                  let proposed = prior;
                  const earlier = part.lastIndexOf(' ', prior - 1);
                  if (earlier > at + 5 && /^\d{1,2} [^ ]+ \d{4}[.،]?$/.test(part.slice(earlier + 1)))
                    proposed = earlier;
                  if (
                    shape(
                      part.slice(proposed + 1),
                      face,
                      dir,
                      styles.slice(pos + proposed + 1, pos + part.length),
                    ).width <= goal
                  )
                    space = proposed;
                }
              }
              n = space;
            }
            while (n > at && mark.test(part[n])) n--;
            while (n < part.length && part[n] === ' ') n++;
            assert(n > at, 'LINE_TOO_LONG');
            line = slice(n);
          }
          assert(n > at && line && line.width <= goal + 0.001, 'LINE_TOO_LONG');
          line.raw =
            prefix + part.slice(at, n) + (n === part.length && index < blocks.length - 1 ? '\n' : '');
          prefix = '';
          line.after = n === part.length;
          rows.push(line);
          at = n;
        }
      pos += part.length + 1;
    });
    assert(rows.length > 0 && rows.map((r) => r.raw).join('') === text, 'TEXT_LOSS');
    return rows;
  }
  function justify(line, size, max) {
    if (line.after) return line;
    const count = line.glyphs.filter((g) => g.u === ' ').length;
    const add = Math.floor(((max * 1000) / size - line.width) / count);
    if (!count || add < 1 || add > 225) return line;
    let pen = 0;
    const glyphs = line.glyphs.map((g) => {
      const x = g.x + pen;
      if (g.u === ' ') pen += add;
      return { ...g, x };
    });
    return { ...line, width: line.width + pen, glyphs };
  }
  return { shape, wrap, metrics, path, justify, assets };
}
