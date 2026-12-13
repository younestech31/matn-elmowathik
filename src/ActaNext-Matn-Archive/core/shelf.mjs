// Single-device training dataset. Not an identity store or a replica of an active office.
import {
  need,
  shape,
  sha,
  utf8,
  same,
  digest,
  limit,
  config,
  goodText,
  sniff,
  from64,
  key,
  int,
  isSha,
} from './base.mjs';
import { advance, row, inspect, checkPhotos, checkOriginal, summary } from './ledger.mjs';
import { query, request, grams } from './search.mjs';
import { seal, open, jsonStrict } from './box.mjs';
import catalog from '../samples/catalog.json' with { type: 'json' };
import cases from '../samples/ink/index.json' with { type: 'json' };
const schema = 'AXR-SHELF/1';
export const users = Object.values(catalog).flatMap((x) => x.users);
export const findUser = (login) => users.find((x) => x.login === login);
export function makeKey(tag = 'entry') {
  return (
    tag +
    '_' +
    Array.from(crypto.getRandomValues(new Uint8Array(15)), (c) => c.toString(16).padStart(2, '0')).join('')
  );
}
export function action(who, op, data, prior = null) {
  const at = new Date(Math.max(Date.now(), prior ? Date.parse(prior) + 1 : 0)).toISOString();
  return { op, by: who.id, role: who.duty, data, at, command: makeKey() };
}
export function fixture(office, library) {
  need(Object.hasOwn(catalog, office));
  const result = { schema, office, folders: structuredClone(catalog[office].folders), list: [] };
  let n = 0;
  for (const c of cases.filter((c) => c.initial && office === c.office).reverse()) {
    const f = result.folders[c.slot - 1],
      p = library.pre[c.key],
      source = { type: 'sample', pin: c.sha, key: c.key };
    const meta = {
      schema: 'AXR-DOC/1',
      id: 'seed_' + office + '_' + c.key,
      folder: f.id,
      office,
      ref: f.ref,
      title: c.title,
      sha: c.sha,
      bytes: c.size,
      kind: c.kind,
      type: c.file.split('.').at(-1),
      source,
    };
    let record = { meta, events: [] },
      tag = null;
    function seed(op, data, by) {
      const at = new Date(Date.UTC(2026, 11, 12, 8, n++)).toISOString(),
        cmd = {
          op,
          at,
          by,
          role: by === 'engine' ? 'worker' : by,
          command: 'preset_' + office + '_' + n,
          data,
        };
      const next = advance(record, cmd, tag);
      record = next.next;
      tag = next.state.tag;
    }
    seed('add', { settings: config(c.lang) }, 'writer');
    seed('read', p.result, 'engine');
    if (p.submitted) seed('submit', { checked: true, pages: p.submitted }, 'writer');
    if (c.initial === 'approved') seed('approve', { checked: true }, 'reviewer');
    if (c.initial === 'returned')
      seed('return', { reason: 'راجع اسم البلدية وتاريخ التحقق مقابل صورة التسليم.' }, 'reviewer');
    result.list.push({
      record,
      original: library.records[c.key],
      previews: [{ seq: 2, photos: structuredClone(p.photos) }],
    });
  }
  return result;
}
export function makeFolder(id, ref, address) {
  need(typeof id === 'string' && /^local_[a-f0-9]{30}$/.test(id));
  need(
    typeof ref === 'string' &&
      /^ACT-20\d{2}-(?!0000)\d{4}$/.test(ref) &&
      goodText(address, 3, 90) &&
      /[\p{L}\p{N}]/u.test(address) &&
      !/[<>]/.test(address),
    'استعمل مرجعًا من نوع ACT-2026-0015 ووصفًا من 3 إلى 90 حرفًا.',
    'ARC_INPUT',
  );
  return { id, ref, address, archived: false, origin: 'local', required: [], missing: [] };
}
function folderCheck(db) {
  const refset = new Set(),
    byId = new Map(),
    initial = catalog[db.office].folders;
  need(Array.isArray(db.folders) && db.folders.length >= initial.length && db.folders.length <= 100);
  for (const [i, f] of db.folders.entries()) {
    need(f && same(f, i < initial.length ? initial[i] : makeFolder(f.id, f.ref, f.address)));
    need(!refset.has(f.ref) && !byId.has(f.id), 'مرجع الملف موجود من قبل.', 'ARC_DUPLICATE');
    refset.add(f.ref);
    byId.set(f.id, f);
  }
  return byId;
}
export function capacity(db) {
  need(
    db.list.length <= limit.docs && db.list.reduce((n, x) => n + x.record.meta.bytes, 0) <= limit.total,
    'حدّ التجربة 32 وثيقة أو 24 مليون بايت من الأصول في المكتب.',
    'ARC_LIMIT',
  );
  let cost = 0;
  for (const x of db.list)
    cost +=
      x.original.length +
      x.previews.reduce((t, p) => t + p.photos.reduce((a, b) => a + b.length, 0), 0) +
      utf8(JSON.stringify(x.record)).length;
  need(cost <= limit.archive - 1000000, 'سعة سجل التدريب غير كافية. خذ نسخة قبل المتابعة.', 'ARC_LIMIT');
  return cost;
}
// Full revalidation is mandatory at each storage/backup boundary.
export function check(db, office) {
  need(
    shape(db, 'schema office folders list') &&
      db.schema === schema &&
      Object.hasOwn(catalog, db.office) &&
      db.office === office &&
      Array.isArray(db.list) &&
      db.list.length <= limit.docs,
    'النسخة غير متوافقة أو تخص مكتبًا آخر.',
    'ARC_SHELF',
  );
  const folders = folderCheck(db),
    ids = new Set(),
    pairs = new Set(),
    commands = new Set(),
    rows = [];
  let pages = 0,
    originalBytes = 0,
    events = 0,
    approved = 0,
    pending = 0;
  const anchors = [];
  for (const x of db.list) {
    need(shape(x, 'record original previews') && Array.isArray(x.previews));
    const v = inspect(x.record);
    const m = v.meta,
      folder = folders.get(m.folder);
    let pair = m.folder + ':' + m.sha;
    need(m.office === office && folder && m.ref === folder.ref && ['sample', 'scan'].includes(m.source.type));
    if (m.source.type === 'sample')
      need(
        cases.some(
          (k) =>
            k.office === office &&
            k.key === m.source.key &&
            k.sha === m.sha &&
            folder.id === office + '-' + String(k.slot).padStart(4, '0'),
        ),
      );
    need(
      !ids.has(m.id) && !pairs.has(pair),
      'الوثيقة موجودة في الملف. افتح الأصل أو أعد قراءته.',
      'ARC_DUPLICATE',
    );
    ids.add(m.id);
    pairs.add(pair);
    checkOriginal(m, from64(x.original));
    let i = 0;
    for (const e of x.record.events) {
      need(!commands.has(e.command));
      commands.add(e.command);
      if (e.op === 'read') {
        let pre = x.previews[i++];
        need(shape(pre, 'seq photos') && pre.seq === e.seq);
        checkPhotos({ result: e.data }, pre.photos);
        pages += pre.photos.length;
      }
    }
    need(i === x.previews.length);
    events += v.n;
    approved += Number(v.state === 'approved');
    pending += Number(v.state === 'queued');
    originalBytes += m.bytes;
    rows.push(row(v));
    anchors.push(m.id + ':' + v.tip);
  }
  for (const c of cases.filter((c) => c.initial && c.office === office))
    need(ids.has('seed_' + office + '_' + c.key));
  const cost = capacity(db),
    root = digest({ schema, office, folders: db.folders, anchors: anchors.sort() });
  return {
    rows,
    stats: {
      root,
      office,
      documents: ids.size,
      originalBytes,
      events,
      pages,
      approved,
      pending,
      cost,
      folders: folders.size,
    },
  };
}
export function buildIndex(rows) {
  const inv = new Map();
  for (const r of rows) {
    if (r.stale || r.card.state === 'held') continue;
    for (const g of grams(r.index.joined + ' ' + r.index.merged)) {
      if (!inv.has(g)) inv.set(g, new Set());
      inv.get(g).add(r.card.id);
    }
  }
  return (q) => {
    const { grams: keys } = request(q);
    const sorted = keys.map((k) => inv.get(k)).sort((a, b) => (a?.size || 0) - (b?.size || 0));
    return query(keys.length ? rows.filter((r) => sorted.every((set) => set?.has(r.card.id))) : rows, q);
  };
}
export function buildEntry(db, person, folder, fields, command) {
  const f = db.folders.find((s) => s.id === folder);
  need(
    f && person.office === db.office && person.duty === 'writer' && !f.archived,
    'لا يمكن الإضافة إلى هذا الملف.',
    'DENIED',
  );
  const raw = from64(fields.raw),
    { type } = sniff(raw),
    sha256 = sha(raw);
  const meta = {
    schema: 'AXR-DOC/1',
    office: db.office,
    id: makeKey('scan'),
    ref: f.ref,
    folder,
    title: fields.title,
    kind: fields.kind,
    bytes: raw.length,
    sha: sha256,
    type,
    source:
      fields.from === 'sample'
        ? { type: 'sample', key: fields.source, pin: sha256 }
        : { type: 'scan', key: 'device', pin: null },
  };
  need(
    !db.list.some((x) => x.record.meta.folder === folder && x.record.meta.sha === sha256),
    'المحتوى نفسه محفوظ من قبل في هذا الملف.',
    'ARC_DUPLICATE',
  );
  const r = advance({ meta, events: [] }, action(person, 'add', { settings: fields.settings }), null);
  const result = { ...db, list: [...db.list, { record: r.next, original: fields.raw, previews: [] }] };
  capacity(result);
  return { db: result, card: summary(r.state) };
}
export function update(db, person, card, op, data, photos) {
  const i = db.list.findIndex((x) => x.record.meta.id === card.id);
  need(
    i >= 0 && person.office === db.office && db.folders.some((f) => f.id === card.folder && !f.archived),
    'الوثيقة غير متاحة.',
    'DENIED',
  );
  const x = db.list[i];
  need(x.record.meta.folder === card.folder);
  const r = advance(x.record, action(person, op, data, x.record.events.at(-1).at), card.tag);
  let old = x.previews;
  if (op === 'read') {
    checkPhotos(r.state, photos);
    old = [...old, { seq: r.entry.seq, photos }];
  }
  const list = db.list.slice();
  list[i] = { ...x, record: r.next, previews: old };
  const result = { ...db, list };
  capacity(result);
  return { db: result, card: summary(r.state) };
}
// Existing record chains are never replaced by divergent or shorter histories. All-or-nothing union.
export function merge(live, incoming) {
  const office = live.office;
  check(live, office);
  check(incoming, office);
  const clash = () => need(false, 'تعارض بين النسخة والسجل المحلي. لم تُستبدل أي وثيقة.', 'ARC_DIVERGED');
  const folders = live.folders.slice(),
    list = live.list.slice();
  let added = 0,
    updated = 0,
    kept = 0;
  for (const f of incoming.folders) {
    const r = folders.find((u) => u.id === f.id || u.ref === f.ref);
    if (!r) folders.push(f);
    else if (!same(f, r)) clash();
  }
  for (const x of incoming.list) {
    const m = x.record.meta;
    let k = list.findIndex((y) => y.record.meta.id === m.id);
    if (k < 0) {
      list.push(x);
      added++;
      continue;
    }
    const old = list[k].record;
    if (!same(old.meta, m)) clash();
    let strip = Math.min(old.events.length, x.record.events.length);
    if (old.events[strip - 1].sha !== x.record.events[strip - 1].sha) clash();
    if (old.events.length < x.record.events.length) {
      list[k] = x;
      updated++;
    } else kept++;
  }
  const db = { ...live, list, folders };
  check(db, office);
  return { db, summary: { added, updated, kept, folders: folders.length - live.folders.length } };
}
export async function encryptDevice(db, phrase) {
  const { stats } = check(db, db.office);
  need(!stats.pending, 'أتمّ القراءة أو ألغها قبل إنشاء نسخة.', 'ARC_BUSY');
  const data = utf8(
    JSON.stringify({ schema: 'AXR-COPY/1', at: new Date().toISOString(), root: stats.root, shelf: db }),
  );
  try {
    return await seal('device', data, phrase);
  } finally {
    data.fill(0);
  }
}
export async function decryptDevice(cipher, phrase, office) {
  const raw = await open('device', cipher, phrase);
  try {
    const item = jsonStrict(raw);
    need(
      shape(item, 'schema at root shelf') &&
        item.schema === 'AXR-COPY/1' &&
        typeof item.at === 'string' &&
        Number.isFinite(Date.parse(item.at)) &&
        new Date(item.at).toISOString() === item.at &&
        isSha(item.root),
    );
    const { stats } = check(item.shelf, office);
    need(!stats.pending && stats.root === item.root, 'لم تتطابق البصمة بعد إعادة البناء.');
    return { stats, at: item.at, db: item.shelf };
  } finally {
    raw.fill(0);
  }
}
