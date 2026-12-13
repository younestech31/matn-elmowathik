// One positioned display list for the PDF writer and the vector preview.
// Units are PDF points, origin at the top left. No browser fonts or DOM widths.
import { assert, limits } from './inputs.mjs';
import { direction } from './typeset.mjs';
export const WIDTH = 595.28,
  HEIGHT = 841.89;
const L = 38,
  R = WIDTH - L,
  W = R - L,
  C = WIDTH / 2,
  END = 779;
const ink = '173238',
  muted = '4D646C',
  teal = '095D54',
  deep = '104948',
  gold = 'D39E4E',
  rust = '95442E',
  rule = 'DCE6E5',
  mint = 'E8F4F0',
  fog = 'F3F6F6',
  white = 'FFFFFF';
const scalar = (v) => Math.round(v * 1000) / 1000;
function page(type) {
  const ops = [];
  function rect(x, y, w, h, color) {
    assert(
      w >= 0 && h >= 0 && x >= 0 && y >= 0 && x + w <= WIDTH + 0.001 && y + h <= HEIGHT + 0.001,
      'PAGE_BOUNDS',
    );
    ops.push({ kind: 'rect', x, y, w, h, color });
  }
  function poly(p, color) {
    ops.push({ kind: 'poly', p, color });
  }
  function put(line, x, y, size, color, align = 'left', field = '', edge = null) {
    const width = (line.width * size) / 1000;
    x = scalar(x - (align === 'right' ? width : align === 'center' ? width / 2 : 0));
    y = scalar(y);
    let xmin = 1e4,
      xmax = -1e4,
      ymin = 1e4,
      ymax = -1e4;
    const q = size / 1000;
    for (const glyph of line.glyphs) {
      const box = type.metrics(glyph.f, glyph.id).box;
      if (!box || !box.width || !box.height) continue;
      const l = x + q * (glyph.x + box.xBearing),
        t = y - q * (glyph.y + box.yBearing);
      xmin = Math.min(xmin, l);
      xmax = Math.max(xmax, l + q * box.width);
      ymin = Math.min(ymin, t);
      ymax = Math.max(ymax, t - q * box.height);
    }
    assert(xmin < xmax && xmin > 22 && xmax < WIDTH - 22 && ymin > 10 && ymax < HEIGHT - 12, 'INK_BOUNDS');
    if (edge) assert(xmin >= edge[0] - 2.4 && xmax <= edge[1] + 2.4, 'COLUMN_BOUNDS');
    const bounds = [xmin, ymin, xmax, ymax].map(scalar);
    // Catch colliding text runs, clipping and accidental overprint even when
    // font bearings are not equal to advance widths.
    for (let i = ops.length - 1; i >= 0; i--) {
      const b = ops[i].bounds;
      if (!b) continue;
      assert(
        Math.min(xmax, b[2]) - Math.max(xmin, b[0]) <= 0.5 ||
          Math.min(ymax, b[3]) - Math.max(ymin, b[1]) <= 0.5,
        'INK_COLLISION',
      );
    }
    ops.push({ kind: 'text', x, y, size, color, line, field, bounds });
  }
  function say(t, x, y, size, face = 'R', color = ink, align = 'left', field = '', dir = direction(t)) {
    put(type.shape(t, face, dir), x, y, size, color, align, field);
  }
  return { rect, poly, put, say, ops };
}
function masthead(p, doc, first) {
  const { rect, poly, say } = p;
  const { fields } = doc;
  // Small geometric pen mark, in paths so it prints without an icon font.
  const pen = (pts) => pts.map(([x, y]) => [L + x, 19 + y]);
  poly(
    pen([
      [0, 17],
      [9, 0],
      [18, 17],
      [13.7, 17],
      [11.5, 12.3],
      [13, 10.3],
      [9, 3.8],
      [5, 10.3],
      [6.5, 12.3],
      [4.3, 17],
    ]),
    teal,
  );
  poly(
    pen([
      [9, 5.5],
      [11.5, 10.4],
      [9, 15.8],
      [6.5, 10.4],
    ]),
    gold,
  );
  rect(L + 8.65, 24, 0.7, 5.5, white);
  say('ActaNext', L + 24, 34.2, 13.6, 'B', deep);
  rect(L + 87, 21, 1, 15, rule);
  say('مَتْن', L + 99, 33.8, 12.5, 'B', teal);
  say(fields.notice, R - 12, 33.5, 9.4, 'B', '845615', 'right', first ? 'notice' : '', 'rtl');
  rect(R - 4, 26, 4, 7, gold);
  rect(L, 45.3, W, 0.8, rule);
}
function foot(p, doc, index, total) {
  p.rect(L, 795, W, 0.8, rule);
  p.rect(R - 34, 795, 34, 1.4, gold);
  p.say('DOCX  /  SHA-256', L, 809.5, 7.45, 'B', teal);
  p.say(doc.wordSha, L, 821, 7.6, 'R', muted);
  p.say(
    doc.snap.view.financial ? 'نسخة تدريبية · غير موقّعة' : 'مسودة للمراجعة فقط',
    R,
    809.5,
    8.3,
    'B',
    deep,
    'right',
  );
  p.say(`${index}  /  ${total}`, R, 821, 8.2, 'B', muted, 'right');
}
function financePages(doc, type) {
  const out = [],
    fields = doc.fields,
    card = doc.type === 'card',
    reversal = doc.type === 'reversal';
  const accent = reversal ? rust : teal,
    tint = reversal ? 'FCF0E9' : mint,
    titleBand = reversal ? '91412E' : '09584F';
  let p, y;
  function start() {
    const first = out.length === 0;
    assert(out.length < limits.pages, 'CAPACITY');
    out.push((p = page(type)));
    masthead(p, doc, first);
    p.say(fields.title, R, 72, 20, 'B', accent, 'right', first ? 'title' : '');
    p.say(fields.subtitle, L, 71, 15.4, 'B', deep, 'left', first ? 'subtitle' : '');
    p.rect(L, 83, W, 26, fog);
    p.rect(R - 3, 83, 3, 26, accent);
    p.say(fields.ref, R - 13, 100, 10.5, 'B', ink, 'right', first ? 'ref' : '');
    p.say(fields.revision, C + 36, 100, 10, 'B', muted, 'center', first ? 'revision' : '');
    const id = fields['s0.head'];
    const line = type.shape(id, 'B');
    const size = Math.min(10.2, 245000 / line.width);
    assert(size >= 7, 'LINE_TOO_LONG');
    p.put(line, L + 10, 100, size, accent, 'left', first ? 's0.head' : '');
    y = card ? 114 : 118;
  }
  const headH = card ? 25.2 : 30;
  function heading(i, repeat) {
    if (i === 0) return;
    const id = `s${i}.head`;
    p.rect(L, y + 3, W, headH - 5, 'E8EFEE');
    p.rect(R - 2.7, y + 3, 2.7, headH - 5, accent);
    p.say(
      fields[id],
      R - 10,
      y + headH / 2 + 4,
      card ? 10.3 : 11,
      'B',
      deep,
      'right',
      repeat ? '' : id,
      'rtl',
    );
    p.say((repeat ? '…   ' : '') + String(i).padStart(2, '0'), L + 8, y + headH / 2 + 3.9, 9.6, 'B', accent);
    y += headH;
  }
  function plan(r, i, j) {
    const value = `s${i}.${j}.value`,
      total = r.style === 'total',
      balance = r.style === 'balance',
      hero = total && !card;
    const hash = r.style === 'hash',
      tool = r.style === 'tool',
      ar = r.style === 'ar',
      fr = r.style === 'fr',
      note = r.style.startsWith('note');
    let height = card ? 19.5 : 22.5;
    let shade = '',
      valueColor = ink,
      labelColor = muted;
    if (total || balance) {
      shade = tint;
      valueColor = accent;
      labelColor = accent;
      height += 4;
    }
    if (hero) {
      shade = titleBand;
      height = 51;
      valueColor = labelColor = white;
    }
    if (hash || note) {
      height = card ? 16 : 18;
      valueColor = muted;
    }
    const cells = [];
    function column(field, size, face, color, left, right, align, dir) {
      if (!fields[field]) return;
      const max = right - left;
      const lines = type.wrap(fields[field], { face, size, dir, max });
      const step = size * 1.55;
      height = Math.max(height, step * lines.length + 3.5);
      cells.push({
        field,
        left,
        right,
        x: align === 'center' ? (left + right) / 2 : align === 'right' ? right : left,
        align,
        size,
        lines,
        step,
        color,
      });
    }
    const labelSize = card ? 9.3 : 10;
    if (hash) {
      column(`s${i}.${j}.fr`, 8.25, 'B', teal, L + 8, L + 100, 'left', 'ltr');
      column(value, 8.5, 'R', muted, L + 105, R - 8, 'right', 'ltr');
    } else if (ar || fr || note) {
      const letterSize = ar ? (card ? 11 : 13) : card ? 9.5 : 11;
      column(
        value,
        note ? 8.5 : letterSize,
        ar ? 'B' : 'R',
        note ? muted : accent,
        L + 8,
        R - 8,
        'center',
        direction(r.value),
      );
      if (!note) {
        height += card ? 0 : 4;
        shade = reversal ? 'FEF7F3' : 'F3F9F7';
      }
    } else {
      const labelFont = total || balance ? 'B' : 'R';
      column(`s${i}.${j}.ar`, labelSize, labelFont, labelColor, R - 122, R - 9, 'right', 'rtl');
      column(
        `s${i}.${j}.fr`,
        tool ? 8.5 : labelSize - 0.45,
        labelFont,
        labelColor,
        L + 9,
        L + 124,
        'left',
        'ltr',
      );
      const size = hero ? 21.6 : total || balance ? 11.7 : tool ? 8.5 : card ? 9.45 : 10.25;
      column(
        value,
        size,
        tool || (r.style === 'pair' && !r.value.endsWith(' DZD')) ? 'R' : 'B',
        valueColor,
        L + 130,
        R - 128,
        'center',
        direction(r.value),
      );
      if (tool) height += 1;
    }
    return { height, shade, cells, note };
  }
  function draw(r) {
    if (r.shade) p.rect(L, y, W, r.height, r.shade);
    else if (!r.note) p.rect(L, y + r.height - 0.35, W, 0.45, rule);
    for (const c of r.cells) {
      let base = y + (r.height - (c.lines.length - 1) * c.step) / 2 + c.size * 0.32;
      for (const line of c.lines) {
        p.put(line, c.x, base, c.size, c.color, c.align, c.field, [c.left, c.right]);
        base += c.step;
      }
    }
    y += r.height;
  }
  start();
  doc.snap.view.sections.forEach((s, i) => {
    const rows = s.rows.map((r, j) => plan(r, i, j));
    const sum = rows.reduce((n, r) => n + r.height, 0);
    if (i > 0) {
      const keep = sum <= 330 ? sum : rows[0].height;
      if (y + headH + keep > END) start();
      heading(i, false);
    }
    rows.forEach((r, j) => {
      const need =
        r.height +
        (s.rows[j].style === 'total' ? rows.slice(j + 1, j + 3).reduce((n, r) => n + r.height, 0) : 0);
      if (y + need > END) {
        assert(j > 0, 'LAYOUT');
        start();
        heading(i, true);
      }
      assert(y + r.height <= END + 0.001, 'LAYOUT');
      draw(r);
    });
  });
  return out;
}
function contractPages(doc, type) {
  const out = [],
    f = doc.fields;
  const size = 15.4,
    leading = 26.3,
    hSize = 12.1,
    hStep = 19;
  let p, y;
  function start() {
    const first = !out.length;
    assert(out.length < limits.pages, 'CAPACITY');
    out.push((p = page(type)));
    masthead(p, doc, first);
    const titleSize = first ? 24 : 15.5,
      lines = type.wrap(f.title, { size: titleSize, face: 'D', dir: 'rtl', max: W - 12 });
    y = first ? 78 : 66;
    for (const line of lines) {
      p.put(line, C, y, titleSize, deep, 'center', first ? 'title' : '');
      y += first ? 35 : 23;
    }
    y -= first ? 20 : 14;
    p.rect(L, y, W, 24, fog);
    p.rect(R - 3, y, 3, 24, teal);
    p.say(f.ref, L + 10, y + 15.5, 10, 'B', deep, 'left', first ? 'ref' : '');
    p.say(first ? 'مسودة عقد · عيّنة تدريبية' : 'متابعة المسودة', C, y + 15.4, 9.6, 'R', muted, 'center');
    p.say(f.revision, R - 10, y + 15.4, 10, 'B', teal, 'right', first ? 'revision' : '');
    y += 34;
  }
  const bodyMax = W - 8;
  const blocks = doc.snap.view.sections.map((s, i) => {
    const h = 's' + i + '.head',
      a = 's' + i + '.body',
      hLines = type.wrap(f[h], { size: hSize, face: 'B', max: W - 20, dir: 'rtl' });
    const styles = s.runs.map((r) => (r.bold ? 'D' : 'A').repeat(r.text.length)).join('');
    const rows = type.wrap(f[a], { size, face: 'A', styles, max: bodyMax, dir: 'rtl' });
    // Reserve vertical space from actual glyph bounds including stacked
    // Arabic diacritics; advance widths alone are not ink boxes.
    const baselines = [];
    const heights = rows.map((l) => {
      let above = 0,
        below = 0;
      for (const g of l.glyphs) {
        const b = type.metrics(g.f, g.id).box;
        if (!b || !b.width || !b.height) continue;
        above = Math.max(above, ((g.y + b.yBearing) * size) / 1000);
        below = Math.max(below, ((-g.y - b.yBearing - b.height) * size) / 1000);
      }
      const base = Math.max(16, above + 0.5);
      baselines.push(base);
      return Math.max(leading, base + below + 1.5) + Math.min(3, l.blank || 0) * 8;
    });
    const heading = hLines.length * hStep + 9;
    const full = heights.reduce((a, v) => a + v, 0) + heading + 7;
    return { s, h, a, hLines, rows, heights, baselines, heading, full };
  });
  function title(b, repeat) {
    p.rect(R - 3, y + 3, 3, b.hLines.length * hStep - 3, gold);
    for (const [i, line] of b.hLines.entries()) {
      p.put(line, R - 11, y + 15.2 + i * hStep, hSize, teal, 'right', repeat ? '' : b.h);
    }
    const lw = W - 25 - (b.hLines[0].width * hSize) / 1000;
    if (lw > 20) p.rect(L, y + 10, lw, 0.57, rule);
    y += b.heading;
  }
  start();
  const all = blocks.reduce((n, b) => n + b.full, 0);
  // Keep two-page exercises visually balanced without stranding a heading.
  let split = -1;
  if (y + all > END && all <= 2 * (END - 125)) {
    let curr = 0,
      score = Infinity;
    for (let i = 0; i < blocks.length - 1; i++) {
      curr += blocks[i].full;
      const gap = Math.abs(curr - (all - curr));
      if (y + curr <= END && all - curr <= END - 125 && gap < score) {
        split = i + 1;
        score = gap;
      }
    }
  }
  for (const [idx, b] of blocks.entries()) {
    const minBody = b.heights.slice(0, 2).reduce((a, v) => a + v, 0);
    if (split === idx || (y + b.full > END && b.full <= END - 138) || y + b.heading + minBody > END) {
      if (p.ops.some((o) => o.field?.endsWith('.body'))) start();
    }
    for (let i = 0; i < b.rows.length; ) {
      title(b, i > 0);
      let n = 0,
        used = 0;
      while (i + n < b.rows.length && y + used + b.heights[i + n] <= END) used += b.heights[i + n++];
      if (n >= 3 && i + n === b.rows.length - 1) n--;
      assert(n > 0, 'LAYOUT');
      for (let k = 0; k < n; k++, i++) {
        let line = b.rows[i];
        const align = b.s.align;
        if (align === 'justify') line = type.justify(line, size, bodyMax);
        p.put(
          line,
          align === 'center' ? C : align === 'left' ? L + 4 : R - 4,
          y + b.baselines[i],
          size,
          ink,
          align === 'justify' ? 'right' : align,
          b.a,
          [L, R],
        );
        y += b.heights[i];
      }
      if (i < b.rows.length) start();
    }
    y += 7;
  }
  return out;
}
function pageAudit(pages, doc) {
  const original = new Map(Object.entries(doc.fields)),
    matched = new Map();
  let glyphs = 0,
    spans = 0;
  for (const p of pages) {
    for (const o of p.ops) {
      if (o.kind !== 'text') continue;
      spans++;
      glyphs += o.line.glyphs.length;
      if (o.field) {
        assert(original.has(o.field), 'FIELD');
        matched.set(o.field, (matched.get(o.field) || '') + o.line.raw);
      }
    }
  }
  assert(matched.size === original.size, 'FIELD');
  for (const [k, v] of original) assert(matched.get(k) === v, 'TEXT_LOSS');
  return { pages: pages.length, glyphs, spans, fields: matched.size };
}
export function layout(docs, type) {
  let sheets = [],
    parts = [];
  assert(docs.length > 0 && docs.length <= limits.items, 'CAPACITY');
  docs.forEach((doc, index) => {
    const pages = doc.snap.view.financial ? financePages(doc, type) : contractPages(doc, type);
    assert(sheets.length + pages.length <= limits.pages, 'CAPACITY');
    pages.forEach((p, i) => foot(p, doc, i + 1, pages.length));
    const proof = pageAudit(pages, doc);
    parts.push({ index, first: sheets.length + 1, ...proof });
    sheets.push(...pages.map((p, n) => ({ ops: p.ops, doc: index, ordinal: n + 1 })));
  });
  return { sheets, parts };
}
