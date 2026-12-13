// OPTIONAL ONE-DEVICE SIMULATOR. Never included in the network build. There is no trusted
// identity boundary here. Domain checks are shared with Node; transactions are per-browser.
import { sha256 } from '@noble/hashes/sha2.js';
import { bytesToHex, utf8ToBytes } from '@noble/hashes/utils.js';
import { engine } from '../../domain/engine.mjs';
import { canonical } from '../../domain/canonical.cjs';
import schema from '../../domain/portable-shape.cjs';
import { checkedRoles, validChecks, representatives } from '../../domain/mandates.mjs';
import { advancedRecipe } from '../../domain/studio.mjs';
import { getTemplate, assess, evidenceFor } from '../../domain/document.mjs';
import { clone, key, pin } from '../common';
import { officeDay } from '../../domain/statement.mjs';
import activeRules from '../../fixtures/tariffs.json';
import training from '../../fixtures/training.json';
const hex = (x) => bytesToHex(sha256(typeof x === 'string' ? utf8ToBytes(x) : x)),
  digest = (x) => hex(canonical(x));
const renderer = __AX_RENDERER__;
const { handle } = engine({
  shape: schema,
  hex,
  digest,
  canonical,
  renderer,
  templateHash: __AX_TEMPLATE__,
  encode: (v) => v,
});
const accounts = Object.entries(training.offices).flatMap(([office, officeLabel]) =>
  training.people.map(([id, name, duty]) => ({
    id,
    office,
    officeLabel,
    login: office + '.' + id,
    name: office === 'oran' ? name : training.alias[id],
    duty,
  })),
);
let login = '';
try {
  login = sessionStorage.getItem('ax.local.v04.character') || '';
} catch {}
export const hasToken = () => accounts.some((a) => a.login === login);
export function setToken(v) {
  login = v || '';
  try {
    sessionStorage.setItem('ax.local.v04.character', login);
  } catch {}
}
export class Notice extends Error {
  constructor(message, status = 422, code = 'SIMULATOR') {
    super(message);
    Object.assign(this, { status, code });
  }
}
function require(ok, message = 'المورد غير موجود أو غير متاح لحسابك.', status = 404) {
  if (!ok) throw new Notice(message, status);
}
const time = () => new Date().toISOString();
const safe = (f) => {
  const { history, money, ...view } = f;
  return view;
};
function event(f, actor, action, details = {}, at = time()) {
  const prev = f.events[0]?.sha || null;
  const data = { id: key(), dossier: f.id, actor, action, details, at, previous: prev };
  data.sha = digest(data);
  f.events.unshift(data);
  if (action !== 'WordCreated') f.updated = at;
}
function create(o, actor, form, t = time()) {
  const f = {
    id: 'f.' + key(),
    ref: 'ACT-' + new Date().getFullYear() + '-' + String(++o.count).padStart(4, '0'),
    owner: actor,
    form: handle({ op: 'form', form }).form,
    created: t,
    updated: t,
    generation: 1,
    archived: false,
    proofs: [],
    assigned: ['writer', 'writer2', 'reviewer'],
    events: [],
    act: null,
    document: null,
    history: [],
    money: [],
    versions: [],
    outputs: [],
    comments: [],
    checks: [],
  };
  templateFor(o, f.form);
  o.files.push(f);
  event(f, actor, 'DossierCreated', { type: form.type }, t);
  return f;
}
function record(f, actor, result, summary, from = null, at = time()) {
  const h = f.act;
  if (f.money.some((e) => e.kind === 'post'))
    require(f.form.price === result.form.price &&
      f.form.date === result.form.date, 'الثمن وتاريخ التحرير مثبتان بقيد مالي ولا يمكن تغييرهما.', 409);
  if (h.contentSha256 === result.sha) return { ...h, changed: false };
  h.ordinal++;
  h.revisionId = 'r.' + key();
  h.contentSha256 = result.sha;
  h.etag = '"' + h.revisionId + '.' + result.sha + '"';
  h.author = actor;
  h.stateVersion++;
  f.form = result.form;
  f.document = result.doc;
  f.generation++;
  const meta = {
    id: h.revisionId,
    ordinal: h.ordinal,
    author: actor,
    summary,
    source: from,
    at,
    sha: result.sha,
  };
  f.versions.unshift(meta);
  f.history.unshift({ meta, doc: result.doc });
  event(
    f,
    actor,
    from ? 'Restored' : h.ordinal === 1 ? 'ActCreated' : 'VersionSaved',
    { revision: h.ordinal, sha: result.sha },
    at,
  );
  return { ...h, changed: true };
}
function open(o, f, actor, t = time()) {
  const id = 'act.' + key(),
    r = handle({
      op: 'create',
      form: f.form,
      space: id,
      ref: f.ref,
      office: o.office,
      release: templateFor(o, f.form),
    });
  f.act = { id, dossierId: f.id, ordinal: 0, state: 'draft', stateVersion: 0, reviewNote: null };
  return record(f, actor, r, 'إنشاء العقد من النموذج', null, t);
}
function sample(f, k) {
  return 'ActaNext · شاهد اصطناعي للاختبار فقط\n' + f.ref + ' / ' + k;
}
function attach(f, actor, k, t = time()) {
  const txt = sample(f, k);
  f.proofs = f.proofs.filter((v) => v.key !== k);
  f.proofs.push({
    key: k,
    id: key(),
    actor,
    name: 'عينة تدريبية',
    at: t,
    sha: hex(txt),
    sample: true,
    size: utf8ToBytes(txt).length,
  });
  f.generation++;
  event(f, actor, 'EvidenceAdded', { kind: k }, t);
}
function validate(f) {
  return assess(
    f.document,
    f.proofs.map((p) => p.key),
    checkedRoles(f),
  );
}
function comment(f, actor, body, clause, at = time()) {
  require(body.trim() && body.length <= 1800, 'راجع نص الملاحظة.', 422);
  f.comments.unshift({
    id: key(),
    actor,
    body,
    clause,
    at,
    revision: f.act.revisionId,
    ordinal: f.act.ordinal,
  });
}
function review(f, actor, action, reason = '', at = time()) {
  const h = f.act,
    flow = {
      submit: ['draft', 'review', 'Submitted'],
      approve: ['review', 'approved', 'Approved'],
      return: ['review', 'draft', 'Returned'],
      reopen: ['approved', 'draft', 'Reopened'],
    };
  const [from, to, kind] = flow[action];
  require(h.state === from, 'تغيرت حالة المراجعة.', 409);
  if (['submit', 'approve'].includes(action))
    require(validate(f).ready, 'أكمل البيانات والوثائق قبل الإرسال.', 422);
  else {
    require(reason.trim(), 'اكتب السبب.', 422);
    comment(f, actor, reason, null, at);
  }
  h.reviewNote = reason;
  h.state = to;
  h.stateVersion++;
  event(
    f,
    actor,
    kind,
    { revision: h.ordinal, sha: h.contentSha256, checks: [...validChecks(f).values()].map((c) => c.id) },
    at,
  );
}
// Only the UI reads projections. Keep full, ordered events separately from template snapshots.
function catalogFor(o, user) {
  const reader = user.duty === 'reader',
    map = new Map(),
    releases = [],
    log = [];
  for (const item of o.journal) {
    if (item.releaseId) releases.push(item);
    if (reader) continue;
    if (!map.has(item.id)) map.set(item.id, item);
    if (log.length < 120) {
      const { recipe, ...other } = item;
      log.push({ ...other, name: recipe.name });
    }
  }
  return { items: [...map.values()], releases, log };
}
function templateFor(o, f) {
  if (!f.chosen) return;
  const release = o.journal.find((r) => r.releaseId === f.chosen && r.kind === 'template');
  require(release && release.recipe.type === f.type, 'لم يُنشر هذا النموذج في المكتب لهذا العقار.', 422);
  return release;
}
function projections(o, f) {
  const required = evidenceFor(f.document || f.form, templateFor(o, f.form)?.recipe.plan).filter(
    (e) => e.required,
  );
  return {
    required: required.length,
    proofs: required.filter((e) => f.proofs.some((p) => p.key === e.key)).length,
    pending: representatives(f.document).length - checkedRoles(f).length,
  };
}
function writeStudio(o, actor, itemId, input) {
  const current = itemId ? o.journal.find((r) => r.id === itemId) : null;
  require(!itemId || current);
  const id = itemId || 'st_' + hex(key()).slice(0, 24);
  try {
    const result = handle({
      op: 'studioWrite',
      studio: { space: o.office, current, id, input, actor, at: time(), command: key() },
    });
    if (result.changed) o.journal.unshift(result.entry);
    return { changed: result.changed, ...result.entry };
  } catch (e) {
    throw new Notice(
      e.message,
      e.code === 'DENIED' ? 403 : e.code?.startsWith('STUDIO_') ? 409 : 422,
      e.code,
    );
  }
}
const ledger = (cash) => {
  try {
    return handle({ op: 'finance', cash });
  } catch (e) {
    if (!e.public) throw e;
    throw new Notice(
      e.message,
      e.code === 'DENIED'
        ? 403
        : ['STALE_PIN', 'MONEY_STATE', 'LEDGER_MISMATCH', 'OVERPAY', 'DUPLICATE_INSTRUMENT'].includes(e.code)
          ? 409
          : 422,
      e.code,
    );
  }
};
const { catalog: tariffs } = ledger({ mode: 'catalog', rules: activeRules });
const financeKinds = {
  quote: 'FeesCalculated',
  post: 'FeesPosted',
  pay: 'PaymentLogged',
  settle: 'PaymentSettled',
  reject: 'PaymentRejected',
  reverse: 'PaymentReversed',
};
const ctx = (o, f, user) => ({
  actor: { id: user.id, duty: user.duty },
  office: o.office,
  typeId: 'sale.v1',
  actId: f.act.id,
  ref: f.ref,
  head: f.act,
  entries: f.money,
  catalog: tariffs,
});
const readBook = (o, f, user) => ledger({ ...ctx(o, f, user), mode: 'read' });
function transactMoney(o, f, u, kind, body, requestKey = key(), at = time()) {
  const by = u.id;
  require(u.duty === (kind === 'reverse' ? 'reviewer' : 'writer'), 'لا تتوفر صلاحية لهذه العملية.', 403);
  const command = 'cmd.' + digest([o.office, by, requestKey]).slice(0, 36),
    intent = digest([f.id, kind, body]);
  const prior = o.confirmations.find((r) => r.command === command);
  if (prior) {
    require(prior.intent === intent, 'تغيّر القصد لمفتاح مستخدم.', 409);
    const entry = f.money.find((e) => e.command === command);
    require(entry);
    return { entry };
  }
  require(!f.archived, 'الملف مؤرشف.', 409);
  const { entry } = ledger({
    ...ctx(o, f, u),
    mode: 'write',
    kind,
    body,
    doc: f.document,
    id: 'm.' + key(),
    at,
    command,
  });
  if (kind === 'pay' && entry.data.instrument) {
    const { method, instrument } = entry.data;
    require(!o.files.some((d) =>
      d.money.some((e) => e.kind === 'pay' && e.data.method === method && e.data.instrument === instrument),
    ), 'سبق تسجيل هذه الأداة في المكتب.', 409);
  }
  o.confirmations.push({ command, intent });
  f.money.push(entry);
  event(f, by, financeKinds[kind], { movement: entry.id, seq: entry.seq, sha: entry.sha, command }, at);
  return { entry };
}
function moneyRoute(o, user, f, path, body, options) {
  require(['writer', 'reviewer'].includes(user.duty), 'المالية مخصّصة للكاتب والمراجع.', 403);
  const [, , route, sub, item, kind, format] = path.split('/');
  if (route === 'finance') {
    if (!sub) return readBook(o, f, user);
    if (sub === 'export') return ledger({ ...ctx(o, f, user), mode: 'export' });
    require(sub === 'prints' && ['view', 'docx'].includes(format));
    const output = ledger({ ...ctx(o, f, user), mode: 'print', kind, seq: Number(item), format });
    if (!output.binary) return output;
    require(hex(output.binary.data) === output.binary.sha, 'بصمة غير مطابقة.', 409);
    return new Blob([output.binary.data], { type: output.binary.media });
  }
  let op;
  if (route === 'fees') op = { calculate: 'quote', post: 'post' }[sub];
  else if (!sub) op = 'pay';
  else {
    require(item === 'events' && ['settle', 'reject', 'reverse'].includes(body.action));
    op = body.action;
    body.paymentId = sub;
    delete body.action;
  }
  require(op);
  return transactMoney(o, f, user, op, body, options.requestKey);
}
function sampleMoney(o, f, n, owner, at) {
  const setup = training.money.find((x) => x.file === n);
  if (!setup) return;
  const u = accounts.find((a) => a.office === o.office && a.id === owner);
  let counter = 0;
  function record(kind, data) {
    return transactMoney(
      o,
      f,
      u,
      kind,
      data,
      key(),
      new Date(Date.parse(at) + ++counter * 1000).toISOString(),
    ).entry.data;
  }
  const anchor = pin(f.act),
    q = record('quote', { ...anchor, scheme: 'lab', units: 1 });
  if (!setup.post) return;
  const link = { quoteId: q.quoteId, quoteSha: q.quoteSha };
  record('post', { ...anchor, ...link, confirmTraining: true, expectedSeq: 1 });
  for (const sample of setup.payments) {
    const { days, reject, ...pay } = sample;
    if (pay.amountMinor === 'all') pay.amountMinor = q.calculation.totalMinor;
    if (days !== undefined) pay.due = officeDay(Date.now() + days * 86400000);
    const payment = record('pay', { ...link, ...pay, expectedSeq: f.money.length });
    if (reject)
      record('reject', {
        ...link,
        paymentId: payment.paymentId,
        version: 1,
        reason: 'رفض تدريبي من البنك',
        evidence: 'QA-RET-07',
        expectedSeq: f.money.length,
      });
  }
}

function initial() {
  const state = {};
  for (const [office, title] of Object.entries(training.offices)) {
    const o = (state[office] = { office, count: 0, files: [], journal: [], confirmations: [] });
    let entry;
    for (let action of ['save', 'submit', 'publish']) {
      const actor = accounts.find(
        (a) => a.office === office && a.id === (action === 'publish' ? 'reviewer' : 'writer'),
      );
      entry = writeStudio(o, actor, entry?.id, {
        action,
        expected: entry?.seq || 0,
        eventSha: entry?.eventSha,
        ...(action === 'save' ? { recipe: advancedRecipe() } : {}),
      });
    }
    const data = office === 'oran' ? training.fixtures : training.other;
    data.forEach(([seller, buyer, type, address, area, price, state, num, owner, delay], index) => {
      const clock = Date.now() - delay * 60000;
      const t = new Date(clock).toISOString();
      const form = {
        type,
        address,
        area,
        price,
        sellers: [{ name: seller, kind: 'person', share: '1/1' }],
        buyer: { name: buyer, kind: 'person' },
        date: t.slice(0, 10),
        delivery: new Date(clock + 2592000000).toISOString().slice(0, 10),
        city: title.slice(5),
        titleNo: 'SIM-' + (920 + index) + '/' + t.slice(0, 4),
      };
      if (state === 'joint') {
        form.sellers = [
          { kind: 'person', name: seller, share: '1/3' },
          { kind: 'person', name: seller, share: '2/3' },
        ];
      }
      const f = create(o, owner, form, t);
      for (const kind of ['sellerId', 'buyerId', 'title'].slice(0, num)) attach(f, owner, kind, t);
      if (state === 'intake') return;
      open(o, f, owner, t);
      if (['draft', 'review', 'approved'].includes(state) && num === 3) {
        let r = handle({
          op: 'bind',
          base: f.document,
          form: f.form,
          space: f.act.id,
          entries: [{ key: 'titleNo', value: form.titleNo + '-A' }],
          clear: [],
        });
        record(f, owner, r, 'تحديث مرجع السند', null, t);
      }
      if (!['draft', 'joint'].includes(state)) {
        review(f, owner, 'submit', '', t);
        if (state === 'review') {
          comment(f, owner, 'يرجى مطابقة وصف العقار ومرجع السند مع الوثيقة المرفقة.', 'property', t);
          event(f, owner, 'CommentAdded', { revision: f.act.ordinal }, t);
        } else if (state === 'returned')
          review(f, 'reviewer', 'return', 'يرجى تدقيق حدود القطعة وإضافة تفاصيل الجهة الغربية.', t);
        else review(f, 'reviewer', 'approve', '', t);
      }
      if (office === 'oran') sampleMoney(o, f, index + 1, owner, t);
      if (state === 'archive') {
        f.archived = true;
        f.generation++;
        event(f, owner, 'Archived', {}, t);
      }
    });
  }
  return state;
}
// A single IndexedDB read/write transaction orders writers across tabs of the same origin.
// A restricted preview frame has no origin storage; use RAM only and clearly label the mode.
let memory = null,
  db = null;
const ready = new Promise((resolve) => {
  try {
    const req = indexedDB.open('ActaNext.Matn.training.4', 1);
    req.onupgradeneeded = () => req.result.createObjectStore('data');
    req.onerror = () => resolve();
    req.onsuccess = () => {
      db = req.result;
      resolve();
    };
  } catch {
    resolve();
  }
});
async function transaction(fn) {
  await ready;
  if (!db) {
    let draft = memory ? structuredClone(memory) : initial();
    const result = fn(draft);
    memory = draft;
    return structuredClone(result);
  }
  return new Promise((resolve, reject) => {
    const t = db.transaction('data', 'readwrite');
    const store = t.objectStore('data');
    const request = store.get('office-pilot');
    let out;
    request.onsuccess = () => {
      try {
        const state = request.result || initial();
        out = fn(state);
        store.put(state, 'office-pilot');
      } catch (e) {
        reject(e);
        t.abort();
      }
    };
    t.oncomplete = () => resolve(out);
    t.onabort = t.onerror = () =>
      reject(new Notice('لم يتم الحفظ المحلي. تحقّق من مساحة التخزين وإعدادات المتصفح.', 507));
  });
}
function render(f, item) {
  return handle({
    op: 'render',
    doc: item.doc,
    ordinal: item.meta.ordinal,
    sourceSha: item.meta.sha,
    expectedRenderer: renderer,
  }).data;
}
function route(state, path, body, options) {
  const user = accounts.find((u) => u.login === login);
  require(user, 'اختر حسابًا تجريبيًا.', 401);
  const o = state[user.office],
    actor = user.id,
    writer = user.duty === 'writer',
    reviewer = user.duty === 'reviewer';
  const [group, id, action, last] = path.split('/');
  const allowed = o.files.filter((f) => f.assigned.includes(actor));
  if (group === 'finance') {
    require(writer || reviewer, 'هذه العملية للكاتب والمراجع فقط.', 403);
    if (id === 'register')
      return ledger({
        mode: 'register',
        office: o.office,
        actor: user,
        body,
        entries: allowed.flatMap((f) =>
          f.money.filter((e) => e.data.receiptNo).map((entry) => ({ dossier: f.id, entry })),
        ),
      });
    if (id === 'words') return ledger({ mode: 'words', body });
    return {
      items: allowed
        .filter((x) => x.money.length)
        .map((f) => ({ id: f.id, actId: f.act.id, ...readBook(o, f, user).summary })),
      catalog: tariffs,
    };
  }
  if (group === 'studio') {
    if (!id) return catalogFor(o, user);
    require(id === 'items' && (!action || last === 'changes'));
    return writeStudio(o, user, action, body);
  }
  if (group === 'workspace') {
    const files = allowed
      .map((f) => ({
        id: f.id,
        ref: f.ref,
        form: f.form,
        owner: f.owner,
        act: f.act?.id || null,
        state: f.act?.state || 'intake',
        version: f.act?.ordinal || null,
        created: f.created,
        updated: f.updated,
        archived: f.archived,
        generation: f.generation,
        ...projections(o, f),
      }))
      .sort((a, b) => b.updated.localeCompare(a.updated));
    return {
      files,
      user,
      studio: catalogFor(o, user),
      team: accounts.filter((u) => u.office === user.office),
      reminders: !(writer || reviewer)
        ? []
        : allowed
            .filter((f) => !f.archived && f.money.length)
            .flatMap((f) =>
              readBook(o, f, user)
                .summary.cheques.filter((p) => p.due <= officeDay(Date.now() + 7 * 86400000))
                .map((p) => ({ id: f.id, ref: f.ref, due: p.due })),
            )
            .sort((a, b) => a.due.localeCompare(b.due))
            .slice(0, 10),
      events: allowed
        .flatMap((f) => f.events)
        .sort((a, b) => b.at.localeCompare(a.at))
        .slice(0, 160),
    };
  }
  if (group === 'dossiers' && !id) {
    require(writer);
    const f = create(o, actor, body.form);
    return { id: f.id, ref: f.ref, generation: 1 };
  }
  const f = allowed.find((x) =>
    group === 'dossiers'
      ? x.id === id
      : group === 'acts'
        ? x.act?.id === id
        : group === 'artifacts' && x.outputs.some((r) => r.artifact === id),
  );
  require(f);
  if (group === 'artifacts') {
    let artifact = f.outputs.find((o) => o.artifact === id),
      item = f.history.find((r) => r.meta.ordinal === artifact.ordinal);
    const data = render(f, item);
    require(hex(data) === artifact.sha, 'تغيّر المولّد. احتفظ بالنسخة الأصلية من التجربة.', 409);
    return new Blob([data], {
      type: 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
    });
  }
  const canEdit = () =>
    require(writer &&
      !f.archived &&
      (!f.act || f.act.state === 'draft'), 'التعديل متاح للكاتب في المسودة فقط.', 409);
  if (group === 'dossiers') {
    if (!action)
      return { ...safe(f), moneyLocked: (writer || reviewer) && f.money.some((e) => e.kind === 'post') };
    if (action === 'evidence' && last && last !== 'withdraw') {
      const proof = f.proofs.find((p) => p.id === last);
      require(proof);
      return new Blob([sample(f, proof.key)], { type: 'text/plain' });
    }
    if (action === 'assignments') {
      require(reviewer && body.member !== f.owner && body.member !== 'reviewer');
      f.assigned = f.assigned.filter((x) => x !== body.member);
      if (body.allow) f.assigned.push(body.member);
      event(f, actor, body.allow ? 'MemberGranted' : 'MemberRevoked', { member: body.member });
      return { id };
    }
    require(body.generation === f.generation, 'تغيّرت بيانات الملف. حدّث الملف.', 409);
    if (action === 'archive') {
      require(writer && f.act?.state !== 'review');
      if (body.archived && f.money.length)
        require(readBook(o, f, user).balance.total.outstanding ===
          '0', 'لا يمكن أرشفة الملف وفي البطاقة رصيد مفتوح.', 409);
      f.archived = !!body.archived;
      f.generation++;
      event(f, actor, f.archived ? 'Archived' : 'Unarchived');
      return { id };
    }
    canEdit();
    if (action === 'intake') {
      require(!f.act);
      const next = handle({ op: 'form', form: body.form }).form;
      templateFor(o, next);
      if (digest(f.form) === digest(next)) return { id, generation: f.generation };
      if (digest([f.form.sellers, f.form.buyer]) !== digest([next.sellers, next.buyer])) {
        f.proofs = f.proofs.filter((p) => {
          if (!/^(mandate|register)\./.test(p.key)) return true;
          event(f, actor, 'EvidenceRemoved', { kind: p.key, reason: 'participants' });
          return false;
        });
      }
      f.form = next;
      f.generation++;
      event(f, actor, 'IntakeUpdated');
      return { id, generation: f.generation };
    }
    if (action === 'acts') {
      require(!f.act && body.templateVersionId === (f.form.chosen || getTemplate(f.form.type).template));
      return open(o, f, actor);
    }
    if (action === 'evidence') {
      require(evidenceFor(f.document || f.form).some((e) => e.key === body.key));
      if (last === 'withdraw') {
        require(f.proofs.some((v) => v.id === body.id && v.key === body.key));
        f.proofs = f.proofs.filter((e) => e.id !== body.id);
        f.generation++;
        event(f, actor, 'EvidenceRemoved', { kind: body.key });
      } else attach(f, actor, body.key);
      return { id, generation: f.generation };
    }
  }
  const h = f.act;
  require(h);
  if (['finance', 'fees', 'payments'].includes(action)) return moneyRoute(o, user, f, path, body, options);
  if (action === 'document' && !last) {
    require(h.etag === options.tag, 'لديك إصدار أقدم.', 412);
    canEdit();
    const binding = options.method === 'PATCH';
    const r = handle({
      op: binding ? 'bind' : 'replace',
      base: f.document,
      space: h.id,
      form: f.form,
      ...(binding ? { entries: body.entries, clear: body.clear || [] } : { doc: body }),
    });
    return record(f, actor, r, binding ? 'تعبئة الحقول' : 'تعديل المسودة');
  }
  if (action === 'revisions') {
    const item = f.history.find((t) => t.meta.id === last);
    require(item);
    return { cdm: item.doc };
  }
  if (action === 'renders') {
    require(writer || reviewer);
    const item = f.history.find((t) => t.meta.id === body.revisionId && t.meta.sha === body.contentSha256);
    require(item);
    let r = f.outputs.find((o) => o.ordinal === item.meta.ordinal);
    if (!r) {
      const bytes = render(f, item);
      r = {
        id: key(),
        artifact: key(),
        actor,
        state: 'done',
        at: time(),
        sha: hex(bytes),
        ordinal: item.meta.ordinal,
      };
      f.outputs.unshift(r);
      event(f, actor, 'WordCreated', { revision: r.ordinal, sha: r.sha });
    }
    return { state: 'done', id: r.id, resultId: r.artifact };
  }
  require(h.revisionId === body.revisionId &&
    h.contentSha256 === body.contentSha256, 'تغيّر الإصدار، أعد تحميل الملف.', 409);
  if (action === 'document' && last === 'validate') return { ...validate(f), ...pin(h) };
  require(!f.archived, 'الملف مؤرشف.', 409);
  if (action === 'library-clauses') {
    canEdit();
    const release = o.journal.find((e) => e.releaseId === body.libraryId && e.kind === 'clause');
    const result = handle({
      op: 'insertLibrary',
      space: h.id,
      office: o.office,
      base: f.document,
      form: f.form,
      libraryId: body.libraryId,
      afterUid: body.afterUid ?? null,
      release,
    });
    return { ...record(f, actor, result, 'إدراج بند من المكتبة'), inserted: result.inserted };
  }
  if (action === 'mandates') {
    require(reviewer &&
      h.state === 'draft' &&
      !f.history.some((x) => x.meta.author === actor), 'يلزم مراجع مستقل ومسودة مفتوحة.', 403);
    const { roleId: role, verdict, priorId, generation } = body;
    const rep = representatives(f.document).find((p) => p.representsRoleId === role);
    require(rep && ['verify', 'reject'].includes(verdict));
    require(f.generation === generation &&
      (validChecks(f).get(role)?.id ?? null) === priorId, 'تغيّر الملف أو القرار. حدّث البيانات.', 409);
    const reason = verdict === 'reject' ? body.reason?.trim() : '';
    if (verdict === 'verify')
      require(validate(f).errors.every(
        (x) => x.type === 'verification',
      ), 'أكمل الحقول والوثائق قبل الفحص.', 422);
    else require(reason && reason.length <= 460, 'أدخل السبب حتى 460 حرفًا.', 422);
    const proof = (k) => f.proofs.find((p) => p.key === k + '.' + role)?.id ?? null;
    const c = {
      id: key(),
      role,
      revision: h.revisionId,
      generation,
      verdict,
      reason,
      reviewer: actor,
      at: time(),
      mandate: rep.mandateVersionId,
      proof: proof('mandate'),
      registration: proof('register'),
    };
    f.checks.unshift(c);
    event(f, actor, verdict === 'verify' ? 'MandateChecked' : 'MandateRejected', {
      role,
      check: c.id,
      revision: h.ordinal,
      mandate: c.mandate,
      sha: h.contentSha256,
    });
    return { id: c.id, role, verdict };
  }
  if (action === 'comments') {
    require(reviewer || writer);
    comment(f, actor, body.body, body.clauseId);
    event(f, actor, 'CommentAdded', { revision: h.ordinal });
    return { id };
  }
  if (action === 'reviews') {
    require(body.action === 'submit' ? writer : reviewer, 'القرار يتطلب مراجعًا مستقلًا.', 403);
    require(body.expectedStateVersion === h.stateVersion, 'تغيّرت حالة العقد.', 409);
    review(f, actor, body.action, body.reason);
    return { id };
  }
  if (action === 'restorations') {
    canEdit();
    const item = f.history.find((r) => r.meta.id === body.fromRevisionId);
    require(item && body.reason?.trim());
    const r = handle({ op: 'restore', form: f.form, space: h.id, doc: item.doc, sourceSha: item.meta.sha });
    return record(f, actor, r, 'استعادة الإصدار ' + item.meta.ordinal + ' · ' + body.reason, item.meta.id);
  }
  throw new Notice('العملية غير مدعومة في النسخة المحلية.');
}
export const get = async (path) => {
  if (path === 'session') {
    await ready;
    return { users: accounts, demo: true, persistent: !!db, allowFiles: false };
  }
  return transaction((state) => route(state, path, {}, {}));
};
export const getBlob = get;
export const send = async (path, data, options = {}) => {
  if (path === 'session') {
    if (options.method === 'DELETE') return { ok: true };
    require(accounts.some((x) => x.login === data.login), 'اختر حسابًا من القائمة.', 401);
    return { token: data.login };
  }
  // De-proxy Vue state before it enters the structured-clone boundary.
  const body = clone(data);
  return transaction((state) => route(state, path, body, options));
};
