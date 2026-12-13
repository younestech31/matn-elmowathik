import { need, int, limit } from './base.mjs';
// Positive angles rotate clockwise on screen. Never change the source file.
export function rectify({ w, h, gray }, turn) {
  need(
    int(w, 64, limit.side) &&
      int(h, 64, limit.side) &&
      gray instanceof Uint8Array &&
      gray.length === w * h &&
      [0, 90, 180, 270].includes(turn),
  );
  if (!turn) return { w, h, gray };
  const out = new Uint8Array(w * h);
  if (turn === 180) {
    out.set(gray);
    out.reverse();
    return { w, h, gray: out };
  }
  for (let y = 0; y < h; y++)
    for (let x = 0; x < w; x++) out[turn === 90 ? x * h + h - 1 - y : (w - 1 - x) * h + y] = gray[y * w + x];
  return { w: h, h: w, gray: out };
}
function range(p) {
  const bins = new Uint32Array(256);
  for (let i = 0; i < p.length; i++) bins[p[i]]++;
  let b = 0,
    e = 255,
    l = 0,
    r = 0;
  while (b < 254 && l + bins[b] < p.length * 0.0025) l += bins[b++];
  while (e > 0 && r + bins[e] < p.length * 0.025) r += bins[e--];
  return e - b < 44 ? [0, 255] : [b, e];
}
// Maximise change in projected row counts on a bounded subsample; keep horizontal by default.
export function slope({ w, h, gray }) {
  const cap = 95000,
    X = new Int16Array(cap),
    Y = new Int16Array(cap),
    [lo, hi] = range(gray),
    t = lo + (hi - lo) * 0.56;
  let n = 0,
    pace = 2;
  do {
    n = 0;
    for (let y = 14; y < h - 14; y += pace) {
      for (let x = 14; x < w - 14; x += pace)
        if (gray[y * w + x] < t) {
          if (n < cap) {
            X[n] = x;
            Y[n] = y;
          }
          n++;
        }
    }
    if (n > cap) pace++;
  } while (n > cap);
  if (n < 145 || n * pace * pace > w * h * 0.4) return 0;
  const v = new Int32Array(h + 400);
  const grade = (c) => {
    const m = Math.tan((c * Math.PI) / 18000);
    v.fill(0);
    for (let i = 0; i < n; i++) v[(Y[i] + 195 + X[i] * m) | 0]++;
    let q = 0;
    for (let y = 0; y < v.length; y++) {
      let k = v[y] + (v[y + 1] || 0) + (v[y + 2] || 0) + (v[y + 3] || 0);
      q += k * k;
    }
    return q;
  };
  let start = grade(0),
    best = start,
    which = 0;
  for (let a = -500; a <= 500; a += 25) {
    let v = grade(a);
    if (v > best) {
      which = a;
      best = v;
    }
  }
  const rough = which;
  for (let a = Math.max(-500, rough - 25); a <= Math.min(500, rough + 25); a += 5) {
    let v = grade(a);
    if (v > best) {
      which = a;
      best = v;
    }
  }
  if (Math.abs(which) < 15 || Math.abs(which) >= 500 || best < start * 1.07) return 0;
  return which;
}
function rotate(src, angle) {
  if (!angle) return src;
  let { w, h, gray } = src;
  const k = (angle * Math.PI) / 18000,
    cs = Math.cos(k),
    sn = Math.sin(k),
    width = Math.ceil(w * cs + h * Math.abs(sn)),
    height = Math.ceil(h * cs + w * Math.abs(sn)),
    out = new Uint8Array(width * height);
  out.fill(255);
  for (let y = 0; y < height; y++) {
    let u = (w - 1) / 2 - (cs * (width - 1)) / 2 + sn * (y - (height - 1) / 2),
      v = (h - 1) / 2 + (sn * (width - 1)) / 2 + cs * (y - (height - 1) / 2);
    for (let x = 0; x < width; x++, u += cs, v -= sn) {
      if (u < 0 || u >= w - 1 || v < 0 || v >= h - 1) continue;
      const xi = u | 0,
        yi = v | 0,
        pos = yi * w + xi,
        a = u - xi,
        b = v - yi;
      out[y * width + x] = Math.round(
        (1 - b) * ((1 - a) * gray[pos] + a * gray[pos + 1]) +
          b * ((1 - a) * gray[pos + w] + a * gray[pos + w + 1]),
      );
    }
  }
  return { w: width, h: height, gray: out };
}
export function prepare(frame, cfg) {
  const aligned = rectify(frame, cfg.turn),
    angle = cfg.deskew ? slope(aligned) : 0,
    page = rotate(aligned, angle);
  const [lo, hi] = range(page.gray);
  const data = new Uint8Array(page.gray.length);
  let factor = 255 / (hi - lo);
  for (let i = 0; i < data.length; i++)
    data[i] = Math.round(Math.max(0, Math.min(255, (page.gray[i] - lo) * factor)));
  return { ...page, data, angle };
}
