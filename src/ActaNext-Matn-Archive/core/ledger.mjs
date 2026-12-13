// Same append-only document rules in the training device, PostgreSQL worker bridge and CLI.
import {
  need,
  shape,
  key,
  digest,
  int,
  goodText,
  kinds,
  media,
  limit,
  validSetting,
  isSha,
  engine,
  textOf,
  from64,
  sniff,
  sha,
  canonical,
  byteString,
  printJson,
} from './base.mjs';
import { makeIndex, request, grams, query } from './search.mjs';
export const format = 'AXR-DOC/1';
export const duties = Object.freeze({
  add: 'writer',
  retry: 'writer',
  submit: 'writer',
  cancel: 'writer',
  approve: 'reviewer',
  return: 'reviewer',
  hold: 'reviewer',
  restore: 'reviewer',
  reopen: 'reviewer',
  read: 'worker',
  fail: 'worker',
});
export const reasons = ['retry', 'return', 'hold', 'restore', 'reopen', 'cancel'];
const states = {
  queued: ['read', 'fail', 'cancel'],
  failed: ['retry', 'hold'],
  draft: ['submit', 'retry', 'hold'],
  review: ['approve', 'return', 'hold'],
  approved: ['reopen', 'hold'],
  returned: ['submit', 'retry', 'hold'],
  held: ['restore'],
};
const allowedCodes = [
  'ARC_DECODE',
  'ARC_ENGINE',
  'ARC_PAGES',
  'ARC_DENSE',
  'ARC_TYPE',
  'ARC_MEMORY',
  'ARC_TIMEOUT',
  'ARC_PROTECTED',
  'ARC_MODEL',
  'ARC_EMPTY',
  'ARC_DENIED',
  'ARC_FAILED',
  'ARC_PIXELS',
  'ARC_INTEGRITY',
  'ARC_INTERRUPTED',
  'ARC_UNSUPPORTED',
];
export const errorCode = (st) => (allowedCodes.includes(st) ? st : 'ARC_ENGINE');
const input = (q, m = 'راجع الحقول المطلوبة.') => need(q, m, 'ARC_INPUT');
const conflict = (q, m = 'لم تعد هذه الخطوة متاحة. حدّث الوثيقة قبل المتابعة.') => need(q, m, 'ARC_STATE');
const roleOK = (who, duty) =>
  duty === 'writer'
    ? ['writer', 'writer2'].includes(who)
    : duty === 'reviewer'
      ? who === 'reviewer'
      : duty === 'worker' && who === 'engine';
export const etag = (sha) => '"axr1.' + sha + '"';
export function checkMeta(m) {
  input(
    shape(m, 'schema id folder ref office title kind type bytes sha source') &&
      m.schema === format &&
      [m.id, m.folder].every(key) &&
      ['oran', 'tlemcen'].includes(m.office) &&
      typeof m.ref === 'string' &&
      /^ACT-\d{4}-\d{4,10}$/.test(m.ref),
  );
  input(
    goodText(m.title, 3, 90) && /[\p{L}\p{N}]/u.test(m.title) && !/[<>]/.test(m.title),
    'أدخل عنوانًا من 3 إلى 90 حرفًا دون بيانات شخصية.',
  );
  input(
    kinds.includes(m.kind) &&
      Object.hasOwn(media, m.type) &&
      typeof m.type === 'string' &&
      int(m.bytes, 40, limit.bytes) &&
      isSha(m.sha),
  );
  let s = m.source;
  input(
    shape(s, 'type key pin') && ['scan', 'sample', 'evidence', 'work', 'refs'].includes(s.type) && key(s.key),
  );
  input(
    s.type === 'scan'
      ? s.key === 'device' && s.pin === null
      : ['work', 'refs'].includes(s.type)
        ? m.type === 'pdf' && isSha(s.pin)
        : s.pin === m.sha,
  );
  return m;
}
export function readStats(pages) {
  let low = 0,
    sum = 0,
    count = 0,
    empty = 0;
  for (const p of pages) {
    if (!p.lines.length) empty++;
    for (const l of p.lines)
      for (const w of l) {
        sum += w[5];
        count++;
        if (w[5] < 75) low++;
      }
  }
  return { words: count, low, empty, quality: count ? Math.round(sum / count) : null };
}
export function checkResult(y, m, cfg) {
  need(
    shape(y, 'engine pages sha') &&
      y.sha === m.sha &&
      y.engine === engine &&
      Array.isArray(y.pages) &&
      int(y.pages.length, 1, m.type === 'pdf' ? limit.pages : 1),
  );
  for (let p of y.pages) {
    need(
      shape(p, 'w h angle lines image') &&
        isSha(p.image) &&
        int(p.w, 64, 1970) &&
        int(p.h, 64, 1970) &&
        int(p.angle, -500, 500) &&
        (!p.angle || cfg.deskew) &&
        Array.isArray(p.lines) &&
        p.lines.length <= limit.words,
    );
    let n = 0;
    for (const l of p.lines) {
      need(Array.isArray(l) && l.length);
      for (const word of l) {
        need(Array.isArray(word) && word.length === 6 && ++n <= limit.words);
        let [s, x, k, w, h, c] = word;
        need(
          goodText(s, 1, 240) &&
            int(x, 0, p.w - 1) &&
            int(w, 1, p.w - x) &&
            int(k, 0, p.h - 1) &&
            int(h, 1, p.h - k) &&
            int(c, 0, 100),
        );
      }
    }
    need(textOf(p).length <= limit.text);
  }
  return true;
}
export function allowed(v, role) {
  return !v || v.stale || v.n >= limit.events
    ? []
    : (states[v.state] || []).filter(
        (op) =>
          duties[op] === role &&
          (op !== 'retry' || v.tries < limit.tries) &&
          (v.n < limit.events - 1 || !['retry', 'submit', 'return', 'restore', 'reopen'].includes(op)),
      );
}
const stamp = (s) =>
  typeof s === 'string' &&
  /^20\d\d-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z$/.test(s) &&
  Number.isFinite(Date.parse(s)) &&
  new Date(s).toISOString() === s;
function apply(c, e) {
  const { op, at, by, role, data, prev, seq, command, sha, ...extra } = e;
  need(
    shape(e, 'op at by role data prev seq command sha meta') &&
      extra.meta === c.seal &&
      seq === c.n + 1 &&
      int(seq, 1, limit.events) &&
      prev === c.tip &&
      key(command) &&
      !c.keys.has(command) &&
      stamp(at) &&
      (!c.at || at >= c.at),
    'انقطع تسلسل قيود الوثيقة أو تغيّر ترتيبها.',
    'ARC_SEQUENCE',
  );
  need(
    Object.hasOwn(duties, op) && typeof op === 'string' && role === duties[op] && roleOK(by, role),
    'هذا الإجراء لحساب مختلف.',
    'DENIED',
  );
  const { sha: omit, ...plain } = e;
  need(isSha(sha) && digest(plain) === sha, 'تغيّرت بصمة أحد القيود.', 'ARC_INTEGRITY');
  if (c.n === 0) conflict(op === 'add');
  else conflict(allowed(c, role).includes(op));
  if (reasons.includes(op))
    input(
      goodText(data?.reason, 6, 180) && /\p{L}/u.test(data.reason) && !/[<>]/.test(data.reason),
      'اكتب سببًا واضحًا من 6 إلى 180 حرفًا.',
    );
  if (reasons.includes(op) && op !== 'retry') input(shape(data, 'reason'));
  switch (op) {
    case 'add':
    case 'retry':
      input(
        shape(data, op === 'add' ? 'settings' : 'settings reason') && validSetting(data.settings),
        'إعدادات القراءة غير صالحة.',
      );
      c.state = 'queued';
      c.cfg = data.settings;
      c.tries++;
      c.owner = by;
      c.texts = [];
      c.raw = [];
      c.result = null;
      c.photoSeq = null;
      c.submittedBy = null;
      c.approvedBy = null;
      c.problem = null;
      c.reason = null;
      break;
    case 'read':
      checkResult(data, c.meta, c.cfg);
      c.state = 'draft';
      c.result = data;
      c.raw = data.pages.map(textOf);
      c.texts = c.raw.slice();
      c.photoSeq = seq;
      break;
    case 'fail':
      input(shape(data, 'code') && allowedCodes.includes(data.code));
      c.state = 'failed';
      c.problem = data.code;
      break;
    case 'cancel':
      c.state = 'failed';
      c.problem = 'ARC_INTERRUPTED';
      c.reason = data.reason;
      break;
    case 'submit':
      input(
        shape(data, 'pages checked') &&
          data.checked === true &&
          Array.isArray(data.pages) &&
          data.pages.length === c.raw.length &&
          data.pages.every((x) => goodText(x, 2, limit.text, true) && /[\p{L}\p{N}]/u.test(x)),
        'راجع كل الصفحات. لا تُحِل نصًا فارغًا أو طويلًا أو بلا تأكيد.',
      );
      c.state = 'review';
      c.texts = data.pages;
      c.submittedBy = by;
      c.reason = null;
      c.approvedBy = null;
      break;
    case 'approve':
      input(shape(data, 'checked') && data.checked === true, 'أكّد المقارنة المستقلة.');
      conflict(c.submittedBy && c.submittedBy !== by);
      c.state = 'approved';
      c.approvedBy = by;
      break;
    case 'return':
    case 'reopen':
      conflict(c.submittedBy && c.submittedBy !== by);
      c.state = 'returned';
      c.approvedBy = null;
      c.reason = data.reason;
      break;
    case 'hold':
      c.state = 'held';
      c.approvedBy = null;
      c.reason = data.reason;
      break;
    case 'restore':
      c.state = c.result ? 'returned' : 'failed';
      c.approvedBy = null;
      c.reason = data.reason;
      break;
  }
  c.n = seq;
  c.at = at;
  c.tip = sha;
  c.keys.add(command);
}
function start(meta) {
  return { meta, seal: digest(checkMeta(meta)), tip: null, n: 0, tries: 0, state: 'empty', keys: new Set() };
}
function hydrate(record) {
  need(shape(record, 'meta events') && Array.isArray(record.events) && record.events.length <= limit.events);
  const c = start(record.meta);
  for (const e of record.events) apply(c, e);
  return c;
}
function snapshot(c) {
  const { keys, ...s } = c;
  need(c.n > 0);
  const stats = readStats(c.result?.pages || []);
  return { ...s, stats, tag: etag(c.tip), corrected: c.texts.some((t, i) => t !== c.raw[i]) };
}
export const inspect = (r) => snapshot(hydrate(r));
export function advance(record, action, cond) {
  const { op, at, by, role, command, data } = action;
  const c = hydrate(record);
  if (c.n) {
    need(cond, 'أعد قراءة الوثيقة قبل الحفظ.', 'ARC_TAG');
    need(cond === etag(c.tip), 'تغيّرت الوثيقة. احتفظ بنصك محليًا ثم أعد القراءة.', 'ARC_STALE');
  } else need(!cond);
  const bare = {
    meta: c.seal,
    seq: c.n + 1,
    prev: c.tip,
    op,
    at,
    by,
    role,
    command,
    data: structuredClone(data),
  };
  const entry = { ...bare, sha: digest(bare) };
  apply(c, entry);
  const next = { meta: structuredClone(record.meta), events: [...structuredClone(record.events), entry] };
  need(canonical(next).length <= 2500000, 'بلغ سجل هذه الوثيقة سعة المختبر.', 'ARC_LIMIT');
  return { next, entry, state: snapshot(c) };
}
export function summary(v) {
  const { meta: m } = v;
  return {
    id: m.id,
    office: m.office,
    folder: m.folder,
    ref: m.ref,
    title: m.title,
    kind: m.kind,
    type: m.type,
    sha: m.sha,
    bytes: m.bytes,
    source: m.source,
    n: v.n,
    tag: v.tag,
    at: v.at,
    state: v.state,
    settings: v.cfg,
    count: v.texts.length,
    tries: v.tries,
    problem: v.problem,
    stats: v.stats,
    corrected: v.corrected,
  };
}
export function row(v, stale = false) {
  const card = summary(v),
    texts = v.state === 'held' || stale ? [] : v.texts;
  const index = makeIndex(v.meta, texts);
  return { card, stale, texts, index };
}
export function checkOriginal(meta, raw) {
  need(
    raw.length === meta.bytes && sha(raw) === meta.sha && sniff(raw).type === meta.type,
    'لا تطابق بايتات الأصل بصمته.',
    'ARC_INTEGRITY',
  );
}
export function checkPhotos(v, photos) {
  need(Array.isArray(photos) && photos.length === (v.result?.pages.length || 0), 'عدد الصور لا يطابق السجل.');
  let total = 0;
  return photos.map((src, i) => {
    const data = from64(src, limit.photo),
      p = v.result.pages[i];
    total += data.length;
    need(total <= limit.photos && sha(data) === p.image, 'بصمة المعاينة مختلفة.', 'ARC_INTEGRITY');
    let { type, w, h } = sniff(data);
    need(type === 'jpg' && w === p.w && h === p.h);
    return data;
  });
}
export function verifyPair(json, original) {
  need(
    json instanceof Uint8Array && json.length >= 200 && json.length <= 10000000,
    'راجع حجم ملف السجل.',
    'ARC_LENGTH',
  );
  let record;
  try {
    const text = byteString(json);
    record = JSON.parse(text);
    need(printJson(record) === text);
  } catch {
    need(false, 'اختر سجل AXR-DOC/1 كما نُزّل من الأرشيف دون إعادة حفظه.', 'ARC_FORMAT');
  }
  const v = inspect(record);
  checkOriginal(v.meta, original);
  return {
    type: format,
    office: v.meta.office,
    ref: v.meta.ref,
    sha: v.meta.sha,
    tip: v.tip,
    n: v.n,
    state: v.state,
    pages: v.texts.length,
    recordSha: sha(json),
    identityVerified: false,
  };
}
export function service(x) {
  if (x.mode === 'query') return request(x.q);
  if (x.mode === 'matches')
    return query(
      x.rows.map((item) => ({
        card: item.card,
        stale: item.stale,
        texts: item.texts,
        index: makeIndex(item.card, item.texts),
      })),
      x.q,
    );
  let s,
    entry = null;
  if (x.mode === 'change') {
    let r = advance(x.record, x.action, x.condition);
    entry = r.entry;
    s = r.state;
  } else {
    need(x.mode === 'check');
    s = inspect(x.record);
  }
  const r = row(s);
  const tris = s.state === 'held' ? [] : grams(r.index.joined + ' ' + r.index.merged);
  return {
    entry,
    card: r.card,
    texts: r.texts,
    grams: tris,
    preview: s.photoSeq,
    images: s.result?.pages.map((p) => p.image) || [],
  };
}
