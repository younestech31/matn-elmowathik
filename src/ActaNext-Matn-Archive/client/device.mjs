import {
  fixture,
  check,
  users,
  findUser,
  buildIndex,
  makeFolder,
  makeKey,
  buildEntry,
  update,
  encryptDevice,
  decryptDevice,
  merge,
} from '../core/shelf.mjs';
import { need, from64, sha } from '../core/base.mjs';
import { checkOriginal, inspect, summary, errorCode } from '../core/ledger.mjs';
import { read, library, supported } from './portable-reader.mjs';
const diskName = 'ActaNext.Matn.Archive.1',
  storageKey = 'acta.archive.identity';
function database() {
  return new Promise((ok, fail) => {
    const r = indexedDB.open(diskName, 1);
    r.onupgradeneeded = () => r.result.createObjectStore('office');
    r.onerror = () => fail(r.error);
    r.onblocked = () => fail(new Error());
    r.onsuccess = () => {
      r.result.onversionchange = () => r.result.close();
      ok(r.result);
    };
  });
}
function access(db, office, old, next) {
  return new Promise((resolve, reject) => {
    let write = next !== undefined,
      tx = db.transaction(['office'], write ? 'readwrite' : 'readonly'),
      store = tx.objectStore('office');
    let result, err;
    const get = store.get(office);
    get.onsuccess = () => {
      try {
        result = get.result || null;
        if (write) {
          need(
            (result?.rev ?? null) === old,
            'حفظ تبويب آخر تغييرًا. حدّث القائمة قبل تكرار الإجراء.',
            'ARC_CONCURRENT',
          );
          store.put(next, office);
          result = next;
        }
      } catch (e) {
        err = e;
        tx.abort();
      }
    };
    tx.onabort = () =>
      reject(
        err ||
          Object.assign(new Error('تعذّر الحفظ على الجهاز. تحقّق من المساحة واحتفظ بنسخة.'), {
            public: true,
            code: 'ARC_STORAGE',
          }),
      );
    tx.oncomplete = () => resolve(result);
  });
}
export class Client {
  device = true;
  users = users;
  canRead = supported();
  allowFiles = true;
  persist = false;
  ready = false;
  mem = new Map();
  async init() {
    let login;
    try {
      this.disk = await database();
      this.persist = true;
    } catch {
      this.disk = null;
    }
    this.library = library();
    try {
      login = sessionStorage.getItem(storageKey);
    } catch {}
    return this.login(findUser(login)?.login || 'oran.writer');
  }
  async login(login) {
    this.user = findUser(login);
    need(this.user);
    this.rev = null;
    try {
      sessionStorage.setItem(storageKey, login);
    } catch {}
    await this.reload();
    return this.user;
  }
  async reload() {
    const o = this.user.office;
    const value = this.disk ? await access(this.disk, o) : this.mem.get(o);
    if (!value) {
      this.rev = null;
      try {
        await this.commit(fixture(o, this.library));
      } catch (e) {
        if (e.code !== 'ARC_CONCURRENT') throw e;
        return this.reload();
      }
    } else this.adopt(value, check(value.db, o));
  }
  adopt(value, c) {
    this.shelf = value.db;
    this.rev = value.rev;
    this.stats = c.stats;
    this.index = buildIndex(c.rows);
    this.rows = c.rows;
  }
  async commit(db) {
    const c = check(db, this.user.office),
      o = this.user.office,
      value = { db, rev: makeKey('save') };
    if (this.disk) await access(this.disk, o, this.rev, value);
    else {
      need((this.mem.get(o)?.rev ?? null) === this.rev);
      this.mem.set(o, value);
    }
    this.adopt(value, c);
  }
  async latest() {
    if (!this.disk) return;
    const o = this.user.office;
    const stored = await access(this.disk, o);
    need(
      stored && stored.rev === this.rev,
      'تغيّر سجل الجهاز في تبويب آخر. حدّث البيانات قبل التصدير.',
      'ARC_CONCURRENT',
    );
  }
  async board(q) {
    return {
      items: structuredClone(this.index(q)),
      folders: structuredClone(this.shelf.folders),
      actor: this.user.id,
      office: this.user.office,
      duty: this.user.duty,
      allowFiles: true,
      stats: this.stats,
    };
  }
  getEntry(card) {
    need(card.office === this.user.office, 'بدّلت المكتب. حدّث الوثائق.', 'DENIED');
    const x = this.shelf.list.find((z) => z.record.meta.folder === card.folder && z.record.meta.id === card.id);
    need(x);
    return x;
  }
  async open(card) {
    const x = this.getEntry(card),
      v = inspect(x.record);
    const photos = x.previews.find((p) => p.seq === v.photoSeq)?.photos || [];
    return { tag: v.tag, record: structuredClone(x.record), photos: photos.slice(), stale: false };
  }
  async original(card) {
    const x = this.getEntry(card);
    const b = from64(x.original);
    checkOriginal(x.record.meta, b);
    return b;
  }
  async add(folder, body) {
    const raw = body.from === 'sample' ? this.library.records[body.source] : body.source;
    const r = buildEntry(this.shelf, this.user, folder, { ...body, raw });
    await this.commit(r.db);
    return r.card;
  }
  async enter(ref, address) {
    need(
      this.user.duty === 'writer' && this.shelf.folders.length < 100,
      'يمكن للكاتب إدراج المراجع حتى 100 ملف.',
    );
    const f = makeFolder(makeKey('local'), ref, address);
    await this.commit({ ...this.shelf, folders: [...this.shelf.folders, f] });
    return f.id;
  }
  async change(card, op, data) {
    const r = update(this.shelf, this.user, card, op, data);
    await this.commit(r.db);
    return r.card;
  }
  async work(card, stage, signal) {
    const actor = { id: 'engine', duty: 'worker', office: this.user.office },
      rev = this.rev;
    const bytes = await this.original(card);
    let output = null,
      failed = '';
    try {
      output = await read(bytes, card.settings, stage, signal);
    } catch (e) {
      failed = errorCode(e.code);
    }
    if (this.rev !== rev || signal.aborted) return;
    if (output) {
      try {
        const r = update(this.shelf, actor, card, 'read', output.result, output.photos);
        await this.commit(r.db);
        return r.card;
      } catch (e) {
        if (!['ARC_LIMIT', 'ARC_STORAGE'].includes(e.code)) throw e;
        failed = 'ARC_MEMORY';
      }
    }
    const r = update(this.shelf, actor, card, 'fail', { code: failed });
    await this.commit(r.db);
    return r.card;
  }
  async protect(phrase) {
    return encryptDevice(this.shelf, phrase);
  }
  async examine(bytes, phrase) {
    const v = await decryptDevice(bytes, phrase, this.user.office);
    const r = merge(this.shelf, v.db);
    return { at: v.at, stats: v.stats, source: sha(bytes), summary: r.summary, rev: this.rev, db: r.db };
  }
  async recover(proof) {
    need(proof.rev === this.rev && this.user.duty === 'writer', 'أعد فتح النسخة قبل الاسترجاع.');
    await this.commit(proof.db);
  }
}
