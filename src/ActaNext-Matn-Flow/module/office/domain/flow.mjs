// AXL/1. Training-only tracking of reference numbers and internal work papers.
// No official filing, deadline, qualified signature, tax form or government call.
// Identical synchronous reducer for the Unix rules service, local simulator and CLI.
import { minor, check } from './amount.mjs';
import { exact, validDay } from './tariffs.mjs';
import { officeDay } from './statement.mjs';
export const channels = ['chahr', 'nrg', 'press'];
export const tracks = ['registration', ...channels, 'fiscal'];
export const limit = 240;
const moneyKeys = ['fee', 'tva', 'stamp', 'registration', 'publication', 'unit'];
export const sumKeys = ['price', ...moneyKeys, 'officeTotal', 'thirdTotal', 'total'];
const isString = (x, re) => typeof x === 'string' && re.test(x);
export const hex64 = (x) => isString(x, /^[a-f0-9]{64}$/);
const code = (x) => isString(x, /^[A-Za-z0-9][A-Za-z0-9_.-]{0,79}$/);
const positive = (x) => Number.isSafeInteger(x) && x > 0;
const nonneg = (n) => Number.isSafeInteger(n) && n >= 0;
export const validDate = (x) => validDay(x) && x >= '2000-01-01' && x < '2100-01-01';
export const adjust = (d, n) => new Date(Date.parse(d) + n * 86400000).toISOString().slice(0, 10);
const stamp = (t) =>
  isString(t, /^20\d\d-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{3}Z|\+00:00)$/) &&
  Number.isFinite(Date.parse(t)) &&
  new Date(t).toISOString() === t.replace('+00:00', '.000Z');
const good = (ok, m = 'راجع حقول المتابعة.') => check(ok, 'FLOW_INPUT', m);
const state = (ok, m = 'تغيّرت مرحلة المتابعة. حدّث الملف قبل الاستمرار.') => check(ok, 'FLOW_STATE', m);
const valid = (ok) => check(ok, 'FLOW_PROOF', 'تعذّرت إعادة قراءة سلسلة المتابعة. أُوقف الإجراء.');
const role = (ok) => check(ok, 'DENIED', 'هذا الإجراء يتطلب دورًا مختلفًا.');
const stale = (ok) => check(ok, 'FLOW_STALE', 'تغيّر الملف أو السجل منذ فتحه. حدّث البيانات ثم راجعها.');
export const safeRef = (v) => isString(v, /^SIM-[A-Z0-9]{2,8}(?:-[A-Z0-9]{1,12}){1,3}$/) && v.length <= 30;
export const validIndex = (v) => isString(v, /^[1-9][0-9]{0,7}(?:\/[1-9][0-9]{0,5})?$/);
export const validReason = (s) =>
  typeof s === 'string' &&
  s === s.trim().normalize('NFC') &&
  s.length >= 6 &&
  s.length <= 180 &&
  /[\p{L}]/u.test(s) &&
  !/[\p{Cc}\p{Cf}\p{Cs}\p{Zl}\p{Zp}<>]/u.test(s);
export const validDest = (v) =>
  typeof v === 'string' &&
  v === v.trim().normalize('NFC') &&
  v.length >= 3 &&
  v.length <= 58 &&
  /^[\p{L}][\p{L}\p{M}\p{N} .،/()'-]+$/u.test(v);
export const actionDuties = {
  open: 'writer',
  file: 'writer',
  record: 'writer',
  returned: 'writer',
  draft: 'writer',
  verify: 'reviewer',
  correct: 'reviewer',
  withdraw: 'reviewer',
};
export const operation = (name) =>
  name === 'registration'
    ? 'axRegister'
    : name === 'fiscal'
      ? 'axWork'
      : channels.includes(name)
        ? 'axPublish'
        : null;
export const who = (by, duty) =>
  (duty === 'writer' && ['writer', 'writer2'].includes(by)) || (duty === 'reviewer' && by === 'reviewer');
// The projection deliberately omits names, instrument references and the source document.
// Detailed ledger verification precedes this function. No client supplies these fields on write.
export function basis(book) {
  const q = book.posted,
    c = q?.calculation,
    t = book.balance.total;
  const projection = {
    seq: book.seq,
    tip: book.last,
    posted: !!q,
    paid: t.paid,
    pending: t.pending,
    outstanding: t.outstanding,
    quote: null,
  };
  if (q) {
    const lines = Object.fromEntries(c.lines.map((x) => [x.code, x.amountMinor]));
    projection.quote = {
      revision: c.revisionId,
      ordinal: c.ordinal,
      content: c.contentSha256,
      hash: q.quoteSha,
      rules: c.reference,
      day: c.effectiveDate,
      units: c.units,
      amounts: {
        price: c.basisMinor,
        ...lines,
        officeTotal: c.officeMinor,
        thirdTotal: c.thirdMinor,
        total: c.totalMinor,
      },
    };
  }
  return projection;
}
export function sourceOf({ office, ref, head, asset, ready, book }) {
  const s = {
    office,
    ref,
    caseId: head.dossierId,
    act: head.id,
    asset,
    revision: head.revisionId,
    ordinal: head.ordinal,
    content: head.contentSha256,
    version: head.stateVersion,
    state: head.state,
    ready,
    ledger: basis(book),
  };
  validateSource(s);
  return s;
}
export function validateSource(s) {
  valid(
    exact(s, [
      'office',
      'ref',
      'caseId',
      'act',
      'asset',
      'revision',
      'ordinal',
      'content',
      'version',
      'state',
      'ready',
      'ledger',
    ]) &&
      ['oran', 'tlemcen'].includes(s.office) &&
      isString(s.ref, /^ACT-\d{4}-\d{4,8}$/) &&
      [s.caseId, s.act, s.revision].every(code) &&
      positive(s.ordinal) &&
      hex64(s.content) &&
      nonneg(s.version) &&
      ['draft', 'review', 'approved', 'sealed', 'cancelled'].includes(s.state) &&
      typeof s.ready === 'boolean' &&
      ['land', 'flat', 'house'].includes(s.asset),
  );
  const l = s.ledger;
  valid(
    exact(l, ['seq', 'tip', 'posted', 'paid', 'pending', 'outstanding', 'quote']) &&
      nonneg(l.seq) &&
      (l.seq === 0 ? l.tip === null : hex64(l.tip)) &&
      typeof l.posted === 'boolean',
  );
  const p = minor(l.paid),
    r = minor(l.outstanding),
    d = minor(l.pending);
  valid(d <= r);
  if (!l.posted) {
    valid(l.quote === null && !p && !r && !d);
    return;
  }
  const q = l.quote;
  valid(
    l.seq >= 2 &&
      exact(q, ['revision', 'ordinal', 'content', 'hash', 'rules', 'day', 'units', 'amounts']) &&
      code(q.revision) &&
      positive(q.ordinal) &&
      q.ordinal <= s.ordinal &&
      hex64(q.content) &&
      hex64(q.hash) &&
      ['LAB-A', 'LAB-B'].includes(q.rules) &&
      validDate(q.day) &&
      positive(q.units) &&
      q.units <= 50 &&
      exact(q.amounts, sumKeys),
  );
  valid(
    q.ordinal < s.ordinal ? q.revision !== s.revision : q.revision === s.revision && q.content === s.content,
  );
  const v = Object.fromEntries(sumKeys.map((k) => [k, minor(q.amounts[k])]));
  valid(
    v.price > 0n &&
      v.total === p + r &&
      v.total > 0n &&
      v.officeTotal === v.fee + v.unit &&
      v.thirdTotal === v.tva + v.stamp + v.registration + v.publication &&
      v.total === v.officeTotal + v.thirdTotal,
  );
}
export function blockers(s, today) {
  const a = [];
  if (s.state !== 'approved') a.push('approval');
  if (!s.ready) a.push('proofs');
  const l = s.ledger;
  if (!l.posted) a.push('posting');
  else {
    if (l.outstanding !== '0') a.push('balance');
    if (l.pending !== '0') a.push('pending');
    if (l.quote.day > today) a.push('future');
  }
  return a;
}
const sameCase = (a, b) => ['office', 'ref', 'caseId', 'act'].every((k) => a[k] === b[k]);
export const snapshot = (data, digest) => ({ ...data, sha: digest(data) });
function cleanTask(track, day, due) {
  return {
    track,
    state: 'todo',
    since: day,
    due,
    deposit: null,
    result: null,
    attempts: 0,
    notice: null,
    by: null,
    verified: null,
  };
}
function recordOf(t) {
  valid(t?.state === 'verified' && t.deposit && t.result && t.verified);
  return {
    channel: t.track,
    desk: t.deposit.desk,
    deposit: t.deposit.ref,
    filed: t.deposit.day,
    reference: t.result.ref,
    index: t.result.index,
    day: t.result.day,
    reviewed: t.verified.day,
    event: t.verified.seq,
  };
}
function paper(c, digest) {
  const { source: s, slots } = c;
  return snapshot(
    {
      schema: 'AXL-WORK/1',
      trainingOnly: true,
      officialForm: false,
      signature: false,
      cycle: c.cycle,
      office: s.office,
      ref: s.ref,
      asset: s.asset,
      revision: s.revision,
      ordinal: s.ordinal,
      content: s.content,
      sourceSha: c.sourceSha,
      tip: s.ledger.tip,
      seq: s.ledger.seq,
      quote: s.ledger.quote,
      currency: 'DZD',
      registration: recordOf(slots.registration),
      publications: c.channels.map((k) => recordOf(slots[k])),
      basis: 'verified-registration-day',
      period: slots.registration.result.day.slice(0, 7),
    },
    digest,
  );
}
export function actions(task, duty) {
  if (!task || task.state === 'verified') return [];
  if (task.state === 'review') return duty === 'reviewer' ? ['verify', 'correct'] : [];
  if (duty !== 'writer') return [];
  if (task.track === 'fiscal') return ['draft'];
  if (task.state === 'filed') return ['record', 'returned'];
  return [task.state === 'correction' ? 'record' : 'file'];
}
function next(c) {
  return c
    ? Object.values(c.slots)
        .filter((t) => t.state !== 'verified')
        .sort((a, b) => a.due.localeCompare(b.due) || tracks.indexOf(a.track) - tracks.indexOf(b.track))
    : [];
}
function status(c) {
  return !c
    ? 'empty'
    : c.slots.registration.state !== 'verified'
      ? 'registration'
      : !c.slots.fiscal
        ? 'publication'
        : c.slots.fiscal.state !== 'verified'
          ? 'worksheet'
          : 'done';
}
function initial() {
  return {
    cycle: 0,
    current: null,
    last: null,
    seq: 0,
    stamp: null,
    ids: new Set(),
    commands: new Set(),
    refs: new Set(),
  };
}
function apply(h, row, identity, digest) {
  const { seq, id, by, duty, command, at, sourceSha, action, track, data, origin, previous, sha } = row;
  valid(
    exact(row, [
      'schema',
      'office',
      'act',
      'id',
      'seq',
      'at',
      'by',
      'duty',
      'command',
      'sourceSha',
      'action',
      'track',
      'data',
      'origin',
      'previous',
      'sha',
    ]) &&
      row.schema === 'AXL-EVENT/1' &&
      row.office === identity.office &&
      row.act === identity.act &&
      code(id) &&
      code(command) &&
      !h.ids.has(id) &&
      !h.commands.has(command) &&
      seq === h.seq + 1 &&
      seq <= limit &&
      previous === h.last &&
      stamp(at) &&
      (!h.stamp || Date.parse(at) >= Date.parse(h.stamp)) &&
      hex64(sourceSha),
  );
  const { sha: omitted, ...plain } = row;
  valid(hex64(sha) && digest(plain) === sha);
  good(Object.hasOwn(actionDuties, action) && typeof action === 'string' && tracks.includes(track));
  role(who(by, duty) && duty === actionDuties[action]);
  const day = officeDay(at);
  valid(validDate(day));
  const fields = (spec) => good(exact(data, spec));
  const due = () =>
    good(
      validDate(data.due) && day <= data.due && data.due <= adjust(day, 366),
      'حدّد موعد متابعة داخليًا من اليوم إلى 366 يومًا.',
    );
  const dayOf = (since) =>
    good(
      validDate(data.day) && data.day >= since && data.day <= day,
      'راجع تاريخ الإجراء؛ لا يسبق المرحلة ولا يتجاوز اليوم.',
    );
  const claim = () => {
    good(safeRef(data.ref), 'أدخل مرجع تمرين مثل SIM-RG-027 دون تكرار.');
    check(!h.refs.has(data.ref), 'FLOW_REF', 'استُعمل مرجع التمرين مسبقًا. اختر مرجعًا جديدًا.');
    h.refs.add(data.ref);
  };
  const reason = () =>
    good(validReason(data.reason), 'اكتب سببًا مفهومًا من 6 إلى 180 حرفًا بلا بيانات حقيقية.');
  const confirm = () => good(data.checked === true, 'يلزم تأكيد المراجعة التدريبية.');
  const c = h.current;
  if (action === 'open') {
    state(!c && track === 'registration');
    validateSource(origin);
    valid(sameCase(origin, identity) && sourceSha === digest(origin));
    state(
      !blockers(origin, day).length,
      'المتابعة تحتاج اعتمادًا داخليًا ووثائق مكتملة وتسديدًا كاملًا دون حجز معلّق.',
    );
    fields(['channels', 'due', 'checked']);
    due();
    confirm();
    const ch = data.channels;
    good(
      Array.isArray(ch) &&
        ch[0] === 'chahr' &&
        ch.length <= 3 &&
        ch.every((x, i) => channels.includes(x) && (!i || channels.indexOf(x) > channels.indexOf(ch[i - 1]))),
      'يلزم اختيار الشهر وقنوات تدريبية غير مكررة.',
    );
    h.current = {
      cycle: ++h.cycle,
      source: origin,
      sourceSha,
      channels: [...ch],
      opened: day,
      slots: { registration: cleanTask('registration', day, data.due) },
      paper: null,
    };
  } else {
    if (action === 'withdraw') {
      validateSource(origin);
      valid(sameCase(origin, identity) && sourceSha === digest(origin));
    } else valid(origin === null);
    state(c);
    if (action === 'withdraw') {
      state(track === 'registration');
      fields(['reason']);
      reason();
      h.current = null;
    } else {
      state(
        sourceSha === c.sourceSha,
        'تغيّر أساس المتابعة. يلزم وقف الدورة بمراجعة مستقلة قبل فتح دورة أخرى.',
      );
      const t = c.slots[track];
      state(t && actions(t, duty).includes(action));
      if (action === 'file') {
        fields(['day', 'ref', 'desk', 'due']);
        dayOf(t.since);
        claim();
        due();
        good(validDest(data.desk), 'الجهة التدريبية من 3 إلى 58 حرفًا.');
        t.deposit = { ref: data.ref, desk: data.desk, day: data.day };
        t.since = data.day;
        t.state = 'filed';
        t.attempts++;
        t.notice = null;
      } else if (action === 'returned') {
        fields(['day', 'reason', 'due']);
        dayOf(t.since);
        due();
        reason();
        t.since = data.day;
        t.state = 'returned';
        t.notice = data.reason;
      } else if (action === 'record') {
        fields(['day', 'ref', 'index', 'due']);
        dayOf(t.since);
        claim();
        due();
        good(validIndex(data.index), 'رقم الفهرس من 1 إلى 8 خانات، مع جزء اختياري بعد /.');
        t.result = { ref: data.ref, index: data.index, day: data.day };
        t.since = data.day;
        t.state = 'review';
        t.notice = null;
      } else if (action === 'draft') {
        fields(['due', 'checked', 'paperSha', 'ref']);
        claim();
        due();
        confirm();
        state(track === 'fiscal');
        const generated = paper(c, digest);
        stale(data.paperSha === generated.sha);
        c.paper = generated;
        t.result = { day, ref: data.ref, index: String(t.attempts + 1) };
        t.attempts++;
        t.since = day;
        t.state = 'review';
        t.notice = null;
      } else if (action === 'correct') {
        fields(['reason', 'due']);
        reason();
        due();
        role(by !== t.by);
        t.state = 'correction';
        t.notice = data.reason;
        if (track === 'fiscal') {
          c.paper = null;
          t.result = null;
        } else {
          t.result = null;
          t.since = t.deposit.day;
        }
      } else if (action === 'verify') {
        const lastPub =
          channels.includes(track) && c.channels.every((k) => k === track || c.slots[k].state === 'verified');
        const assign = track === 'registration' || lastPub;
        fields(assign ? ['checked', 'due'] : ['checked']);
        if (assign) due();
        confirm();
        role(by !== t.by);
        t.verified = { seq, by, day };
        t.state = 'verified';
        t.notice = null;
        if (track === 'registration') for (const k of c.channels) c.slots[k] = cleanTask(k, day, data.due);
        if (lastPub) c.slots.fiscal = cleanTask('fiscal', day, data.due);
      } else state(false);
      t.by = by;
      t.due = t.state === 'verified' ? null : data.due;
    }
  }
  h.last = sha;
  h.seq = seq;
  h.stamp = at;
  h.ids.add(id);
  h.commands.add(command);
}
function hydrate({ source, log }, digest) {
  validateSource(source);
  valid(Array.isArray(log) && log.length <= limit);
  const h = initial();
  for (const row of log) apply(h, row, source, digest);
  return h;
}
function project(loaded, h, digest) {
  const { source, archived, today, log } = loaded;
  valid(!h.stamp || officeDay(h.stamp) <= today);
  valid(validDate(today) && typeof archived === 'boolean');
  const sourceSha = digest(source),
    c = h.current;
  const holds = blockers(source, today),
    drift = !!c && (sourceSha !== c.sourceSha || holds.length > 0);
  const stage = drift ? 'stale' : c ? status(c) : holds.length ? 'blocked' : 'ready';
  const jobs = drift || archived ? [] : next(c);
  const etag = '"fl1.' + digest({ sourceSha, last: h.last, archived }) + '"';
  const paperReady = stage === 'done' || stage === 'worksheet' ? paper(c, digest) : null;
  return {
    schema: 'AXL-FILE/1',
    trainingOnly: true,
    signature: false,
    official: false,
    source,
    sourceSha,
    archived,
    today,
    log,
    stamp: h.stamp,
    last: h.last,
    seq: h.seq,
    etag,
    cycles: h.cycle,
    current: c,
    stage,
    holds,
    drift,
    jobs: jobs.map((t) => t.track),
    paperReady,
  };
}
export function rebuild(loaded, digest) {
  return project(loaded, hydrate(loaded, digest), digest);
}
export function inspect(file, digest) {
  const expected = rebuild(file, digest);
  valid(digest(file) === digest(expected));
  return expected;
}
export function change(v, cmd, digest) {
  const h = hydrate(v, digest);
  const orig = project(v, h, digest);
  const { op, actor, tag, body, at, id, command } = cmd;
  good(
    exact(body, ['action', 'track', 'data']) &&
      operation(body.track) === op &&
      typeof body.action === 'string' &&
      Object.hasOwn(actionDuties, body.action),
  );
  role(who(actor.id, actor.duty) && actor.duty === actionDuties[body.action]);
  check(!!tag, 'FLOW_TAG', 'أعد فتح المتابعة للحصول على وسمها.');
  stale(tag === orig.etag);
  state(!v.archived, 'الملف في الأرشيف.');
  state(h.seq < limit, 'بلغ هذا التمرين الحد الأقصى للحركات.');
  state(!orig.drift || body.action === 'withdraw', 'تغيّر الأساس. أوقف الدورة بمراجعة مستقلة.');
  const event = snapshot(
    {
      schema: 'AXL-EVENT/1',
      office: v.source.office,
      act: v.source.act,
      id,
      seq: h.seq + 1,
      by: actor.id,
      duty: actor.duty,
      at,
      command,
      sourceSha: orig.sourceSha,
      previous: h.last,
      ...body,
      origin: ['open', 'withdraw'].includes(body.action) ? v.source : null,
    },
    digest,
  );
  apply(h, event, v.source, digest);
  const current = project({ ...v, today: officeDay(event.at), log: [...v.log, event] }, h, digest);
  return {
    // A caller may update the live dossier or reuse the request after this call.
    // Its objects must never be aliases of an accepted journal entry.
    event: structuredClone(event),
    receipt: {
      schema: 'AXL-RECEIPT/1',
      trainingOnly: true,
      seq: event.seq,
      eventSha: event.sha,
      stage: current.stage,
      tag: current.etag,
    },
  };
}
export function compact(a) {
  const { log, current, source, paperReady, ...rest } = a;
  return {
    ...rest,
    schema: 'AXL-CARD/1',
    source,
    jobInfo: a.jobs.map((k) => {
      const t = current.slots[k];
      return { track: k, due: t.due, state: t.state };
    }),
    verified: current ? Object.values(current.slots).filter((t) => t.state === 'verified').length : 0,
    trackCount: current ? current.channels.length + 2 : 0,
  };
}
const trackMatch = (kind, k) => (kind === 'publication' ? channels.includes(k) : k === kind);
export function reportOf(office, today, query, items, digest) {
  valid(validDate(today) && ['oran', 'tlemcen'].includes(office));
  good(query && typeof query === 'object');
  const { kind, from, to } = query;
  good(
    exact(query, ['kind', 'from', 'to']) &&
      ['fiscal', 'registration', 'publication', ...channels].includes(kind) &&
      validDate(from) &&
      validDate(to) &&
      from <= to &&
      to <= adjust(from, 365),
    'اختر سجلًا وفترة صحيحة لا تتجاوز 366 يومًا.',
  );
  const rows = [],
    seen = new Set();

  const totals = kind === 'fiscal' ? Object.fromEntries(sumKeys.map((k) => [k, '0'])) : null;
  for (const item of items) {
    const { source: s, current: c, stage } = item;
    valid(item.today === today && s.office === office && !seen.has(s.act));
    seen.add(s.act);
    if (!c || stage === 'stale' || (kind === 'fiscal' && stage !== 'done')) {
      continue;
    }
    const base = {
      act: s.act,
      ref: s.ref,
      asset: s.asset,
      ordinal: s.ordinal,
      seq: item.seq,
      tip: item.last,
      sourceSha: item.sourceSha,
      archived: item.archived,
    };
    for (const t of Object.values(c.slots)) {
      if (!trackMatch(kind, t.track) || t.state !== 'verified') continue;
      const fiscal = t.track === 'fiscal',
        reg = recordOf(fiscal ? c.slots.registration : t);
      if (reg.day < from || reg.day > to) continue;
      const data = { ...base, ...reg };
      if (fiscal) {
        valid(c.paper.sha === item.paperReady.sha);
        Object.assign(data, {
          paperSha: c.paper.sha,
          workRef: t.result.ref,
          confirmation: t.verified.day,
          quoteHash: s.ledger.quote.hash,
          amounts: c.paper.quote.amounts,
        });
        for (const k of sumKeys) totals[k] = (BigInt(totals[k]) + minor(data.amounts[k])).toString();
      }
      rows.push(data);
    }
  }
  rows.sort((a, b) =>
    a.day > b.day
      ? -1
      : a.day < b.day
        ? 1
        : a.ref < b.ref
          ? -1
          : a.ref > b.ref
            ? 1
            : tracks.indexOf(a.channel) - tracks.indexOf(b.channel),
  );
  return snapshot(
    {
      schema: 'AXL-PERIOD/1',
      trainingOnly: true,
      official: false,
      signature: false,
      scope: 'assigned-only',
      office,
      asOf: today,
      kind,
      from,
      to,
      basis: kind === 'fiscal' ? 'verified-registration-day' : 'result-day',
      rows,
      count: rows.length,
      totals,
    },
    digest,
  );
}
export function rules(req, digest) {
  const { mode, office, at, actor } = req;
  role(who(actor?.id, actor?.duty));
  valid(['oran', 'tlemcen'].includes(office) && stamp(at));
  const today = officeDay(at);
  const setup = (x) => {
    const source = sourceOf({ ...x, office });
    return { source, log: x.log, today, archived: x.archived };
  };
  if (mode === 'period') return reportOf(office, today, req.body, req.items, digest);
  if (mode === 'report')
    return reportOf(
      office,
      today,
      req.body,
      req.items.map((x) => rebuild(setup(x), digest)),
      digest,
    );
  const input = setup(req.item);
  if (mode === 'write') return change(input, req, digest);
  const file = rebuild(input, digest);
  if (mode === 'card') return compact(file);
  if (mode === 'paper') {
    state(file.stage === 'done', 'لا تتاح النسخة المُراجعة قبل إتمام دورة سارية.');
    return {
      paper: file.current.paper,
      workRef: file.current.slots.fiscal.result.ref,
      etag: file.etag,
      day: file.today,
      seq: file.seq,
      last: file.last,
    };
  }
  good(mode === 'read');
  return file;
}
