import { reactive, computed, markRaw, nextTick } from 'vue';
import { Client } from 'axr-backend';
import {
  clean,
  validSetting,
  need,
  media,
  config,
  sha,
  same,
  printJson,
  pack64,
  limit,
  sniff,
  key,
  from64,
  errorMessage,
} from '../core/base.mjs';
import { inspect, summary, allowed, checkPhotos, checkOriginal, verifyPair } from '../core/ledger.mjs';
import { request } from '../core/search.mjs';
import { cryptoOK, password } from '../core/box.mjs';
import {
  prettyState,
  origins,
  roles,
  assignment,
  pickup,
  operations,
  choices,
  report,
  download,
  register,
  followList,
  reminder,
  docName,
  errors,
} from './labels.mjs';
import ink from '../samples/ink/index.json' with { type: 'json' };
// All reads are tagged with an interaction sequence; a user change discards the old scope.
const client = new Client();
let reading = null,
  jobTimer = 0,
  queryTimer = 0,
  popTimer = 0,
  jobTicket = 0,
  seq = 0,
  scope = 0,
  afterDiscard,
  refreshTimer = 0;
const plain = (x) => JSON.parse(JSON.stringify(x));
const initial = () => ({
  point: 'documents',
  scanner: false,
  actor: null,
  folders: [],
  cards: [],
  hits: [],
  stats: null,
  now: null,
  selected: '',
  term: '',
  searched: '',
  phrase: false,
  status: '',
  kind: '',
  lang: '',
  folder: '',
  filter: false,
  sorting: 'time',
  page: 0,
  panel: 'read',
  showRaw: false,
  mobileMode: 'scan',
  searchBusy: false,
  detailBusy: false,
  edit: false,
  draft: [],
  verified: false,
  adding: false,
  folderQuery: '',
  incomplete: false,
  task: 'mine',
  dialog: '',
  chosenFolder: null,
  saving: false,
  proof: null,
  step: null,
  notice: null,
  dialogError: '',
  error: '',
  panelError: '',
  reminders: [],
  loading: false,
  timeout: false,
  job: null,
});
export const s = reactive({
  ...initial(),
  ready: false,
  device: client.device,
  canRead: client.canRead,
  persist: false,
  users: [],
  uploads: false,
  crypt: cryptoOK(),
  helpTab: 'read',
  edition: 'AXR • 01',
});
export const folderOf = (id) => s.folders.find((f) => f.id === id);
export const isWork = (c) => !!(c && assignment(c, s.actor?.duty) && !folderOf(c.folder)?.archived);
export const inbox = computed(() => s.cards.filter(isWork));
export const waiting = computed(() => s.cards.filter((c) => c.state === 'queued' && !c.stale));
export const missing = computed(() => s.folders.filter((f) => !f.archived && f.missing.length));
export const gaps = computed(() =>
  s.folders.filter(
    (f) => !f.archived && !s.cards.some((c) => c.folder === f.id && !c.stale && c.state !== 'held'),
  ),
);
export const card = computed(() => s.cards.find((v) => v.id === s.selected));
export const view = computed(() => s.now?.v);
export const dir = computed(() => folderOf(card.value?.folder));
export const activeFilters = computed(
  () => [s.kind, s.lang, s.folder, !!s.phrase, s.sorting !== 'time'].filter(Boolean).length,
);
export const visible = computed(() => {
  const rows = s.hits.filter(
    (c) =>
      (!s.status || (s.status === 'mine' ? isWork(c) : s.status === prettyState(c))) &&
      (!s.kind || s.kind === c.kind) &&
      (!s.lang || s.lang === c.settings.lang) &&
      (!s.folder || s.folder === c.folder),
  );
  if (s.sorting === 'title') rows.sort((a, b) => a.title.localeCompare(b.title, 'ar'));
  if (s.sorting === 'ref') rows.sort((a, b) => a.ref.localeCompare(b.ref));
  if (s.sorting === 'quality') rows.sort((a, b) => (a.stats.quality ?? -1) - (b.stats.quality ?? -1));
  return rows;
});
export const choicesNow = computed(() =>
  s.now && !s.now.stale && !dir.value?.archived ? allowed(view.value, s.actor?.duty) : [],
);
export const unsaved = computed(
  () => s.edit && !!view.value && s.draft.some((t, i) => t !== view.value.texts[i]),
);
export const choicesInk = computed(() =>
  ink
    .filter((c) => c.office === s.actor?.office)
    .map((c) => ({
      ...c,
      folder: s.folders.find((f) => f.ref.endsWith('-' + String(c.slot).padStart(4, '0'))),
    }))
    .filter(
      (c) =>
        c.folder && !c.folder.archived && !s.cards.some((z) => z.folder === c.folder.id && z.sha === c.sha),
    ),
);
export function actorName(id) {
  return id === 'engine'
    ? 'محرّك القراءة'
    : s.users.find((u) => u.office === s.actor?.office && u.id === id)?.name || 'فريق المكتب';
}
export function announce(text, tone = 'success') {
  clearTimeout(popTimer);
  s.notice = { text, tone };
  popTimer = setTimeout(
    () => {
      s.notice = null;
    },
    tone === 'error' ? 7600 : 4400,
  );
}
function clearReading() {
  s.now = null;
  s.selected = '';
  s.edit = false;
  s.draft = [];
  s.verified = false;
  s.panelError = '';
  s.detailBusy = false;
  s.showRaw = false;
  s.page = 0;
  s.panel = 'read';
  s.mobileMode = 'scan';
}
function clearScope() {
  ++scope;
  ++seq;
  ++jobTicket;
  clearTimeout(queryTimer);
  clearTimeout(jobTimer);
  clearTimeout(popTimer);
  clearTimeout(refreshTimer);
  afterDiscard = null;
  reading?.abort();
  reading = null;
  Object.assign(s, initial());
}
function fail(e, local = false) {
  if (e?.status === 401 || (e?.status === 403 && e?.code === 'DENIED')) {
    clearScope();
    s.ready = true;
    s.timeout = true;
    s.error =
      e.status === 401
        ? 'انتهت الجلسة. أُغلقت الوثائق وحقول التصحيح. سجّل الدخول مجدّدًا.'
        : 'حسابك لا يملك صلاحية الأرشيف.';
    return;
  }
  if (e?.status === 404) {
    clearScope();
    s.ready = true;
    s.timeout = true;
    s.error = 'تغيّر التكليف أو المصدر. أُغلقت الوثائق. اختر حسابك لإعادة فحص الصلاحية.';
    return;
  }
  const msg = errorMessage(e, 'تعذّر إتمام العملية. تحقّق من الملف والاتصال ثم أعد المحاولة.');
  if (local && s.dialog) s.dialogError = msg;
  else announce(msg, 'error');
  return msg;
}
export function modal(name, info = null) {
  if (s.saving) return;
  s.dialogError = '';
  s.proof = null;
  s.step = info;
  s.dialog = name;
}
export function dismiss() {
  if (s.saving) return;
  s.dialog = '';
  s.dialogError = '';
  s.step = null;
  s.proof = null;
  afterDiscard = null;
}
export function allowLeave(fn) {
  if (s.saving || s.loading) return;
  if (unsaved.value) {
    afterDiscard = fn;
    modal('discard');
    return;
  }
  if (s.edit) finishEditing();
  return fn();
}
export function discard() {
  const fn = afterDiscard;
  dismiss();
  finishEditing();
  fn?.();
}
export function finishEditing() {
  s.edit = false;
  s.draft = [];
  s.verified = false;
}
export function correct() {
  if (s.detailBusy || s.searchBusy || s.saving || !choicesNow.value.includes('submit')) return;
  s.edit = true;
  s.panel = 'read';
  s.mobileMode = 'text';
  s.showRaw = false;
  s.draft = view.value.texts.slice();
  s.verified = false;
}
export async function start(login = null) {
  if (s.loading || s.saving) return;
  if (login && reading) {
    announce('أتمّ القراءة المحلية أو ألغها قبل تبديل الحساب.', 'warn');
    return;
  }
  clearScope();
  let ticket = scope;
  s.loading = true;
  try {
    const u = login ? await client.login(login) : await client.init();
    if (ticket !== scope) return;
    s.actor = u;
    s.persist = client.persist;
    s.uploads = client.allowFiles;
    if (u.duty === 'reader') {
      s.error = 'الأرشيف متاح لكاتب العقد والمراجع المكلّف فقط.';
      return;
    }
    if (!login && location.hash.startsWith('#folder/')) {
      const k = location.hash.slice(8);
      if (key(k)) s.folder = k;
    }
    await refresh('', true, false);
  } catch (e) {
    if (ticket === scope) {
      let text = fail(e);
      if (!s.error) s.error = text || 'تعذّر فتح الأرشيف.';
    }
  } finally {
    s.users = client.users;
    s.ready = true;
    s.loading = false;
  }
}
export function login(name) {
  allowLeave(() => start(name));
}
function setBoard(board) {
  need(s.actor && board.actor === s.actor.id && board.office === s.actor.office && board.duty === s.actor.duty);
  const ids = new Set(board.folders.map((f) => f.id));
  need(board.items.every((c) => c.office === s.actor.office && ids.has(c.folder)));
  need((board.reminders || []).every((r) => ids.has(r.folder)));
  s.reminders = markRaw(board.reminders || []);
  s.scanner = !!board.scannerConfigured;
  s.folders = markRaw(board.folders);
  s.cards = markRaw(board.items);
  s.stats = board.stats || null;
  if (s.folder && !ids.has(s.folder)) {
    s.folder = '';
    announce('الملف المطلوب ليس في نطاق حسابك.', 'warn');
  }
}
function schedule() {
  clearTimeout(jobTimer);
  clearTimeout(refreshTimer);
  if (!s.actor || s.actor.duty === 'reader') return;
  if (waiting.value.length) {
    if (s.device) {
      if (!reading) jobTimer = setTimeout(work, 80);
    } else jobTimer = setTimeout(() => autoRefresh(true), 1250);
  } else if (!s.device) refreshTimer = setTimeout(() => autoRefresh(false), 42000);
}
async function autoRefresh(job) {
  if (!s.actor) return;
  if (
    s.loading ||
    s.saving ||
    s.dialog ||
    s.edit ||
    s.searchBusy ||
    s.detailBusy ||
    (document.hidden && !job)
  ) {
    schedule();
    return;
  }
  const prev = card.value;
  await refresh(s.selected, false, false, true);
  if (prev?.state === 'queued' && card.value?.id === prev.id && card.value.state !== 'queued')
    jobNotice(card.value);
}
export async function refresh(want = s.selected, first = false, disk = true, quiet = false) {
  if (!s.actor) return;
  const req = ++seq,
    anchor = scope;
  if (!quiet) s.searchBusy = true;
  clearTimeout(queryTimer);
  s.error = '';
  let q = { term: clean(s.term), phrase: s.phrase };
  try {
    if (disk) await client.reload();
    if (req !== seq || scope !== anchor) return;
    const board = await client.board({ term: '', phrase: false });
    if (req !== seq || scope !== anchor) return;
    setBoard(board);
    if (!s.cards.some((c) => c.id === s.selected) && s.selected) clearReading();
    await show(req, q, want, first, quiet);
  } catch (e) {
    if (req === seq && scope === anchor) {
      if (!quiet) {
        s.hits = [];
        s.searched = '';
        clearReading();
      }
      let t = fail(e);
      if (t && !s.error && !quiet) s.error = t;
    }
  } finally {
    if (req === seq) {
      s.searchBusy = false;
      s.detailBusy = false;
      schedule();
    }
  }
}
async function show(req, q, want, first, quiet = false) {
  request(q);
  const result = q.term ? (await client.board(q)).items : s.cards;
  if (req !== seq) return;
  const known = new Map(s.cards.map((c) => [c.id, c]));
  // A queued reading may have finished between the list and keyword requests.
  if (
    result.some((c) => !known.has(c.id) || known.get(c.id).tag !== c.tag || known.get(c.id).stale !== c.stale)
  ) {
    const latest = await client.board({ term: '', phrase: false });
    if (req !== seq) return;
    setBoard(latest);
  }
  const allowed = new Map(s.cards.map((c) => [c.id, c]));
  s.hits = markRaw(
    result.filter((c) => allowed.get(c.id)?.tag === c.tag && allowed.get(c.id)?.stale === c.stale),
  );
  s.searched = q.term;
  const pick = visible.value.find((c) => c.id === want) || (first ? pickup(visible.value) : visible.value[0]);
  if (!pick) {
    clearReading();
    return;
  }
  if (quiet && (s.dialog || s.edit)) return;
  if (quiet && pick.id === s.selected && pick.tag === s.now?.v.tag && pick.stale === s.now?.stale) return;
  await load(pick, req, quiet && pick.id === s.selected);
}
async function load(c, req, keep = false) {
  if (!keep) clearReading();
  s.detailBusy = true;
  s.panelError = '';
  s.selected = c.id;
  try {
    const result = await client.open(c);
    if (req !== seq) return;
    const v = inspect(result.record);
    checkPhotos(v, result.photos);
    need(
      v.meta.id === c.id &&
        v.meta.folder === c.folder &&
        v.meta.office === s.actor.office &&
        v.tag === result.tag &&
        v.meta.sha === c.sha,
      'توقّف العرض لاختلاف البصمة.',
      'ARC_INTEGRITY',
    );
    const newer = { ...summary(v), stale: result.stale };
    if (newer.tag !== c.tag || c.stale !== newer.stale) {
      s.cards = markRaw(s.cards.map((x) => (x.id === c.id ? newer : x)));
      s.hits = markRaw(s.hits.map((x) => (x.id === c.id ? { ...newer, page: 0, snippet: '' } : x)));
      if (s.searched) {
        announce('تغيّر النص أثناء البحث. حُدّثت القائمة.', 'warn');
        setTimeout(() => {
          if (req === seq) refresh(c.id, false, false);
        }, 80);
      }
    } else
      need(
        same(
          summary(v),
          Object.fromEntries(
            Object.keys(newer)
              .filter((k) => k !== 'stale')
              .map((k) => [k, c[k]]),
          ),
        ),
        'لم تتطابق بطاقة الفهرس مع السجل.',
        'ARC_INTEGRITY',
      );
    if (!keep || !s.now || s.now.v.tag !== v.tag) {
      finishEditing();
      s.panel = 'read';
      s.page = Math.max(0, Math.min(v.texts.length - 1, c.page || 0));
      s.showRaw = false;
      s.mobileMode = 'scan';
    }
    s.now = markRaw({ ...result, v });
  } catch (e) {
    if (req === seq) {
      s.now = null;
      s.panelError = fail(e) || '';
    }
  } finally {
    if (req === seq) s.detailBusy = false;
  }
}
export function pick(c, focus = true) {
  allowLeave(async () => {
    clearTimeout(queryTimer);
    const req = ++seq;
    s.searchBusy = false;
    await load(c, req);
    if (req === seq) {
      schedule();
      if (focus && matchMedia('(max-width:840px)').matches)
        document.querySelector('.reader')?.scrollIntoView({ block: 'start' });
    }
  });
}
export function search(delay = 0) {
  clearTimeout(queryTimer);
  let req = ++seq;
  s.searchBusy = true;
  s.detailBusy = false;
  const q = { term: clean(s.term), phrase: s.phrase };
  queryTimer = setTimeout(async () => {
    try {
      request(q);
      if (s.device) await show(req, q, '', false);
      else await refresh('', false, false);
    } catch (e) {
      if (req === seq) {
        s.hits = [];
        clearReading();
        s.error = fail(e) || '';
      }
    } finally {
      if (req === seq) {
        s.searchBusy = false;
        schedule();
      }
    }
  }, delay);
}
export function typeQuery(v) {
  if (s.saving || s.edit) return;
  s.error = '';
  s.term = v;
  search(210);
}
export function status(k) {
  allowLeave(() => {
    s.status = s.status === k ? '' : k;
    search();
  });
}
function cleanFilters() {
  s.term = '';
  s.searched = '';
  s.phrase = false;
  s.status = '';
  s.lang = '';
  s.kind = '';
  s.folder = '';
  s.filter = false;
  s.sorting = 'time';
  s.error = '';
}
export function resetSearch() {
  allowLeave(() => {
    cleanFilters();
    refresh('', true, false);
  });
}
export function filter(data) {
  allowLeave(() => {
    Object.assign(s, data);
    dismiss();
    refresh('', false, true);
  });
}
export function go(point, active = '', target = '') {
  allowLeave(() => {
    if (point === 'office') {
      dismiss();
      try {
        client.leave(active, target);
      } catch (e) {
        fail(e);
      }
      return;
    }
    if (s.dialog) dismiss();
    s.point = point;
    s.folderQuery = '';
    s.incomplete = false;
    if (point === 'tasks') s.task = active || 'mine';
    if (point === 'folders' && active) s.incomplete = true;
    if (point === 'documents' && active) {
      cleanFilters();
      if (folderOf(active)) s.folder = active;
      refresh(s.folder ? '' : active, false, true);
    } else if (point !== 'documents' && !s.device) refresh(s.selected, false, true, true);
    window.scrollTo(0, 0);
  });
}
export function showFolder(id) {
  if (!folderOf(id)) return;
  allowLeave(() => modal('folder', id));
}
export function addDialog(folder = '', source = '') {
  allowLeave(() => {
    if (
      !s.device &&
      !s.uploads &&
      !choicesInk.value.length &&
      !s.folders.some((f) => !f.archived && f.flow?.kinds?.length)
    ) {
      modal('limit');
      return;
    }
    modal('add', { folder, source });
  });
}
function jobNotice(c) {
  if (c.state === 'draft') announce('اكتملت القراءة الآلية. طابق النص بالصورة قبل الإحالة.');
  else if (c.state === 'failed')
    announce(errors[c.problem] || 'تعذّرت القراءة. راجع المصدر أو أعد المحاولة.', 'warn');
}
async function work() {
  if (!s.actor || !s.device || reading || !waiting.value.length) return;
  if (s.saving) {
    schedule();
    return;
  }
  let c = waiting.value.at(-1),
    t = ++jobTicket;
  let abort = new AbortController();
  reading = abort;
  s.job = { id: c.id, k: 'load', n: 0, total: 0 };
  let retry = true;
  try {
    const done = await client.work(
      c,
      (k, n, total) => {
        if (jobTicket === t) s.job = { id: c.id, k, n, total };
      },
      abort.signal,
    );
    if (t !== jobTicket || !done) return;
    const previous = s.selected,
      keep = s.edit && s.selected !== c.id;
    if (keep || s.dialog) {
      const board = await client.board({ term: '', phrase: false });
      if (t !== jobTicket) return;
      setBoard(board);
      s.hits = markRaw((await client.board({ term: s.searched, phrase: s.phrase })).items);
      if (previous === c.id && !s.edit) {
        await load(done, ++seq, true);
      }
    } else await refresh(previous, false, false, true);
    if (!s.saving) jobNotice(done);
  } catch (e) {
    if (t === jobTicket) {
      retry = false;
      fail(e);
    }
  } finally {
    if (t === jobTicket) {
      reading = null;
      s.job = null;
      if (retry) schedule();
    }
  }
}
async function transaction(fn) {
  if (s.saving) return;
  s.saving = true;
  s.dialogError = '';
  try {
    await fn();
  } catch (e) {
    fail(e, true);
  } finally {
    s.saving = false;
  }
}
export function askAction(op) {
  if (op === 'submit') return correct();
  if (!choicesNow.value.includes(op)) return;
  modal('action', op);
}
export function submitDialog() {
  if (s.edit) {
    if (s.draft.some((t) => clean(t).length < 2 || !/[\p{L}\p{N}]/u.test(t))) {
      announce('أدخل نصًا لكل صفحة قبل الإحالة.', 'warn');
      return;
    }
    modal('action', 'submit');
  }
}
export function perform(op, data) {
  return transaction(async () => {
    const c = card.value;
    need(c && choicesNow.value.includes(op));
    if (s.device && reading && (op !== 'cancel' || s.job?.id !== c.id))
      need(false, 'انتظر اكتمال القراءة الجارية قبل الحفظ.');
    if (op === 'submit') data = { checked: data.checked, pages: s.draft.map(clean) };
    const ack = await client.change(c, op, plain(data));
    need(ack.id === c.id);
    if (op === 'cancel' && s.job?.id === c.id) {
      jobTicket++;
      reading?.abort();
      reading = null;
      s.job = null;
    }
    s.dialog = '';
    finishEditing();
    cleanFilters();
    await refresh(c.id, false, false);
    if (s.actor && !s.error) announce('سُجّل الإجراء: ' + operations[op]);
  });
}
export function add(folder, body) {
  return transaction(async () => {
    need(!(s.device && reading), 'انتظر إتمام قراءة الوثيقة الجارية.');
    const ack = await client.add(folder, plain(body));
    s.dialog = '';
    s.point = 'documents';
    cleanFilters();
    await refresh(ack.id, false, false);
    if (card.value?.id === ack.id) {
      announce('حُفظ الأصل. أُضيفت الوثيقة إلى طابور القراءة.');
      if (matchMedia('(max-width:840px)').matches)
        document.querySelector('.reader')?.scrollIntoView({ block: 'start' });
    }
  });
}
export function localFolder(ref, label) {
  return transaction(async () => {
    need(!reading, 'انتظر اكتمال القراءة المحلية أولًا.');
    const id = await client.enter(clean(ref), clean(label));
    s.dialog = '';
    await refresh('', false, false);
    s.point = 'folders';
    s.incomplete = false;
    s.folderQuery = '';
    s.dialog = 'folder';
    s.step = id;
    announce('أُدرج مرجع محلي مستقل.');
  });
}
export async function fileData(file, max = limit.bytes) {
  need(file && file.size >= 40 && file.size <= max, 'اختَر ملفًا ضمن حدود الحجم المسموحة.');
  return new Uint8Array(await file.arrayBuffer());
}
export function original(compare = null) {
  return transaction(async () => {
    const c = card.value;
    need(c && !c.stale && s.now);
    if (!compare) await client.latest();
    const bytes = compare ? await fileData(compare) : await client.original(c);
    checkOriginal(s.now.v.meta, bytes);
    if (compare) {
      s.proof = markRaw({ ok: true, sha: sha(bytes), bytes: bytes.length });
      return;
    }
    download(bytes, media[c.type], docName(c) + '.' + c.type);
    announce('طابقت بايتات الأصل بصمتها قبل التنزيل.');
    s.dialog = '';
  });
}
export function output(kind) {
  return transaction(async () => {
    await client.latest();
    const c = card.value;
    if (['register', 'missing', 'reminder'].includes(kind)) {
      const selected = kind === 'reminder' ? s.step : '';
      let snap = await client.board({ term: '', phrase: false });
      if (kind === 'register')
        download(register(snap.items), 'text/csv;charset=utf-8', 'AXR-' + s.actor.office + '-index.csv');
      else if (kind === 'missing')
        download(
          followList(snap.folders.filter((f) => !f.archived && f.missing.length)),
          'text/csv;charset=utf-8',
          'AXR-' + s.actor.office + '-missing.csv',
        );
      else {
        let f = snap.folders.find((v) => v.id === selected);
        need(f && !f.archived && f.missing.length, 'لم تعد هناك وثائق ناقصة في الملف.');
        download(reminder(f), 'text/plain;charset=utf-8', 'AXR-' + f.ref + '-notice.txt');
      }
    } else {
      need(c && !c.stale && s.now);
      const latest = await client.open(c);
      const v = inspect(latest.record);
      need(
        !latest.stale &&
          v.tag === c.tag &&
          v.meta.id === c.id &&
          v.meta.sha === c.sha &&
          v.meta.office === s.actor.office,
        'تغيّرت الوثيقة. حدّث العرض.',
        'ARC_STALE',
      );
      if (kind === 'text') {
        need(v.result && v.state !== 'held');
        download(report(latest.record, v), 'text/plain;charset=utf-8', docName(c) + '.txt');
      }
      if (kind === 'record') download(printJson(latest.record), 'application/json', docName(c) + '.json');
    }
    s.dialog = '';
    announce('تم إعداد الملف للتنزيل. لا تُنزّل بيانات حقيقية في هذا المختبر.');
  });
}
export function backup(action, phrase, again, file) {
  return transaction(async () => {
    need(s.device && s.crypt && !reading, 'النسخ المشفّر متاح من الملف المحلي بعد إتمام القراءة.');
    await client.latest();
    if (action === 'save') {
      need(password(phrase) === password(again), 'عبارتا المرور غير متطابقتين.');
      const b = await client.protect(phrase);
      s.proof = markRaw({ source: sha(b), length: b.length });
      download(
        b,
        'application/octet-stream',
        'AXR-' + s.actor.office + '-' + s.proof.source.slice(0, 12) + '.axr',
      );
    } else if (action === 'open')
      s.proof = markRaw(await client.examine(await fileData(file, limit.archive + 56), phrase));
    else if (action === 'merge') {
      need(s.proof?.db);
      await client.recover(s.proof);
      s.proof = null;
      s.dialog = '';
      cleanFilters();
      await refresh('', true, false);
      announce('اكتمل الاسترجاع والتحقق. لم تُحذف أي وثيقة.');
    }
  });
}
export function pair(record, scan) {
  return transaction(async () => {
    s.proof = null;
    need(record && scan, 'اختر سجل الوثيقة والأصل معًا.');
    const v = verifyPair(await fileData(record, 10000000), await fileData(scan));
    s.proof = markRaw(v);
  });
}
export function onLeave(e) {
  if (unsaved.value || s.saving || s.job) {
    e.preventDefault();
    e.returnValue = '';
  }
}
export function dispose() {
  clearScope();
}
