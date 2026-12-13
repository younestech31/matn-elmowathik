// AXF/1 — deterministic training ledger. Identical transition and replay in the
// trusted engine, the restore checker and the explicitly untrusted standalone app.
import { minor, bounded, decimal, check, moneyWords, fromDzd } from './amount.mjs';
import { validDay, calculate, exact, compileCatalog, verified } from './tariffs.mjs';
import { range, register } from './statement.mjs';
import { paper } from './paper.mjs';
import W from './docx.cjs';
const verify = (ok) => check(ok, 'LEDGER_MISMATCH', 'لا تتطابق بصمات السجل المالي. أوقفت العملية.');
const input = (ok) =>
  check(ok, 'FINANCE_INPUT', 'راجع حقول الطلب، ولا ترسل تعريفة أو مبلغًا محسوبًا من خارج العقد.');
const state = (ok, msg = 'تغيّرت حالة الحركة. حدّث البطاقة أولًا.') => check(ok, 'MONEY_STATE', msg);
const denied = (ok) => check(ok, 'DENIED', 'هذه العملية خارج صلاحية الحساب. العكس يتطلب مراجعًا مستقلًا.');
const allowed = (kind, actor) => denied(actor?.duty === (kind === 'reverse' ? 'reviewer' : 'writer'));
const readRole = (actor) => denied(['writer', 'reviewer'].includes(actor?.duty));
const atHead = (data, head) =>
  check(
    data.revisionId === head.revisionId && data.contentSha256 === head.contentSha256,
    'STALE_PIN',
    'تغيّرت مراجعة العقد. حدّث الملف واحسب من النسخة الجديدة.',
  );
const matches = (p, x) => p.quoteId === x.quoteId && p.quoteSha === x.quoteSha;
const splitKeys = ['officeMinor', 'thirdMinor'];
const keys = ['quoteId', 'quoteSha', 'expectedSeq'];
const codeRef = (v) => {
  check(
    typeof v === 'string' && /^[A-Za-z0-9][A-Za-z0-9.\/-]{1,38}[A-Za-z0-9]$/.test(v),
    'BAD_REFERENCE',
    'اكتب مرجعًا من 3 إلى 40 حرفًا لاتينيًا أو رقمًا. يمكن الفصل بشرطة أو نقطة أو /.',
  );
  return v.toUpperCase();
};
function explanation(v) {
  check(
    typeof v === 'string' && v.trim().length >= 4 && v.length <= 180 && !/[\p{C}\u2028\u2029]/u.test(v),
    'REASON',
    'اكتب سببًا واضحًا بين 4 و180 محرفًا.',
  );
  return v.trim().normalize('NFC');
}
function basis(doc, head, shape, digest) {
  verify(shape(doc) && digest(doc) === head.contentSha256);
  const field = (id, kind) => {
    const fields = doc.fields.filter((f) => f.id === id && f.kind === kind);
    verify(fields.length === 1);
    return fields[0].value;
  };
  return {
    price: field('price', 'money'),
    date: field('date', 'date'),
    ordinal: head.ordinal,
    revisionId: head.revisionId,
    contentSha256: head.contentSha256,
  };
}
function balance(posted, payments) {
  const sums = {};
  for (const key of ['totalMinor', ...splitKeys]) {
    const total = minor(posted?.calculation[key] || '0');
    let paid = 0n,
      pending = 0n;
    for (const p of payments) {
      const amt = minor(key === 'totalMinor' ? p.amountMinor : p[key]);
      if (p.state === 'cleared') paid += amt;
      if (p.state === 'pending') pending += amt;
    }
    verify(paid + pending <= total);
    sums[key.replace('Minor', '')] = {
      total: bounded(total),
      paid: bounded(paid),
      pending: bounded(pending),
      outstanding: bounded(total - paid),
      available: bounded(total - paid - pending),
    };
  }
  return sums;
}
function newMovement(inputData, book, meta) {
  const { method, amountMinor } = inputData;
  input(
    ['cash', 'cheque', 'transfer'].includes(method) &&
      exact(inputData, [
        ...keys,
        'method',
        'amountMinor',
        ...(method === 'cash' ? [] : ['instrument']),
        ...(method === 'cheque' ? ['due'] : []),
      ]),
  );
  const amount = minor(amountMinor);
  check(amount > 0n, 'BAD_MONEY', 'يلزم مبلغ أكبر من صفر.');
  const b = balance(book.posted, book.payments);
  check(amount <= minor(b.total.available), 'OVERPAY', 'يفوق المبلغ المتاح بعد حجز الأدوات المعلّقة.');
  const instrument = method === 'cash' ? null : codeRef(inputData.instrument);
  const due = method === 'cheque' ? inputData.due : null;
  if (method === 'cheque')
    check(
      validDay(due) && due >= '2000-01-01' && due < '2100-01-01',
      'BAD_DUE',
      'أدخل تاريخ استحقاق صالحًا للصك.',
    );
  check(
    !instrument || !book.payments.some((p) => p.method === method && p.instrument === instrument),
    'DUPLICATE_INSTRUMENT',
    'سبق تسجيل هذه الأداة بنفس المرجع.',
  );
  const office = minor(b.office.available) < amount ? minor(b.office.available) : amount;
  return {
    paymentId: meta.id,
    quoteId: inputData.quoteId,
    method,
    amountMinor,
    instrument,
    due,
    origin: meta.by,
    officeMinor: bounded(office),
    thirdMinor: bounded(amount - office),
    state: method === 'cash' ? 'cleared' : 'pending',
    version: 1,
    delta: method === 'cash' ? amountMinor : '0',
    reason: null,
    evidence: null,
    against: null,
  };
}
function movement(kind, body, book, meta) {
  let data;
  if (kind === 'pay') data = newMovement(body, book, meta);
  else {
    input(
      ['settle', 'reject', 'reverse'].includes(kind) &&
        exact(body, [...keys, 'paymentId', 'version', 'evidence', ...(kind === 'settle' ? [] : ['reason'])]),
    );
    const p = book.payments.find((x) => x.paymentId === body.paymentId);
    state(p && p.version === body.version && p.state === (kind === 'reverse' ? 'cleared' : 'pending'));
    if (kind === 'reverse') denied(p.origin !== meta.by && p.by !== meta.by);
    const { seq, by, at, receiptNo, history, ...base } = p;
    data = {
      ...base,
      state: { settle: 'cleared', reject: 'rejected', reverse: 'reversed' }[kind],
      version: p.version + 1,
      delta: kind === 'settle' ? p.amountMinor : kind === 'reverse' ? '-' + p.amountMinor : '0',
      evidence: codeRef(body.evidence),
      reason: kind === 'settle' ? null : explanation(body.reason),
      against: kind === 'reverse' ? receiptNo : null,
    };
  }
  const prefix = data.state === 'cleared' ? 'RC' : data.state === 'reversed' ? 'RV' : null;
  data.receiptNo = prefix
    ? [
        prefix,
        meta.office.toUpperCase(),
        meta.ref.replace(/^ACT-/, ''),
        String(meta.seq).padStart(3, '0'),
      ].join('-')
    : null;
  return data;
}
// Writes are calculated from the locked head; no amount, date or formula may override it.
function transition(ctx, book, meta, body, current, digest) {
  const { kind } = meta;
  allowed(kind, { duty: meta.role });
  if (kind === 'quote') {
    input(exact(body, ['revisionId', 'contentSha256', 'scheme', 'units']));
    atHead(body, current);
    state(!book.posted, 'لا يمكن إضافة تقدير إلى عقد رُحّلت مصاريفه.');
    state(book.quotes.length < 64, 'بلغت الحد التجريبي: 64 تقديرًا للعقد.');
    const calculation = calculate({
      ...current,
      actId: ctx.actId,
      typeId: ctx.typeId,
      catalog: ctx.catalog,
      scheme: body.scheme,
      units: body.units,
    });
    return { quoteId: meta.id, quoteSha: digest(calculation), calculation };
  }
  if (kind === 'post') {
    input(
      exact(body, [...keys, 'revisionId', 'contentSha256', 'confirmTraining']) &&
        body.confirmTraining === true,
    );
    atHead(body, current);
    state(!book.posted, 'لهذا العقد قيد مثبت بالفعل. لا يمكن مضاعفة الاستحقاق.');
    const q = book.quotes.find((x) => matches(x, body));
    state(q, 'اختر تقديرًا محفوظًا ببصمته.');
    atHead(q.calculation, current);
    check(
      q.calculation.totalMinor !== null &&
        q.calculation.scheme === 'lab' &&
        minor(q.calculation.totalMinor) > 0n,
      'INCOMPLETE',
      'لا يمكن ترحيل هذا التقدير. سعر الوحدة غائب أو النطاق غير قابل للترحيل.',
    );
    verify(
      q.calculation.effectiveDate === current.date &&
        q.calculation.basisMinor === fromDzd(current.price) &&
        q.calculation.ordinal === current.ordinal,
    );
    state(body.expectedSeq === book.seq);
    return { quoteId: q.quoteId, quoteSha: q.quoteSha, totalMinor: q.calculation.totalMinor };
  }
  state(book.posted && matches(book.posted, body), 'يلزم قيد مطابق قبل تسجيل دفعة.');
  state(body.expectedSeq === book.seq);
  if (kind === 'pay') state(book.payments.length < 256, 'بلغت الحد التجريبي: 256 حركة أصلية.');
  return movement(kind, body, book, meta);
}
function apply(book, e) {
  const { seq, by, at, kind, data } = e;
  book.seq = seq;
  book.last = e.sha;
  const header = { seq, by, at };
  if (kind === 'quote') book.quotes.unshift({ ...data, ...header });
  else if (kind === 'post')
    book.posted = {
      ...book.quotes.find((q) => q.quoteId === data.quoteId),
      postedBy: by,
      postedAt: at,
      postedSeq: seq,
    };
  else {
    const old = book.payments.find((p) => p.paymentId === data.paymentId);
    const history = [...(old?.history || []), { ...data, ...header, kind, sha: e.sha }];
    const row = { ...data, ...header, history };
    if (old) Object.assign(old, row);
    else book.payments.unshift(row);
  }
}
function replayBody(e, book) {
  const { data: d, kind } = e;
  const c = d.calculation;
  if (kind === 'quote')
    return { revisionId: c.revisionId, contentSha256: c.contentSha256, scheme: c.scheme, units: c.units };
  if (kind === 'post') {
    const q = book.quotes.find((x) => matches(x, d));
    verify(q);
    return {
      quoteId: d.quoteId,
      quoteSha: d.quoteSha,
      revisionId: q.calculation.revisionId,
      contentSha256: q.calculation.contentSha256,
      expectedSeq: book.seq,
      confirmTraining: true,
    };
  }
  const common = { quoteId: d.quoteId, quoteSha: book.posted.quoteSha, expectedSeq: book.seq };
  if (kind === 'pay')
    return {
      ...common,
      method: d.method,
      amountMinor: d.amountMinor,
      ...(d.method !== 'cash' ? { instrument: d.instrument } : {}),
      ...(d.method === 'cheque' ? { due: d.due } : {}),
    };
  return {
    ...common,
    paymentId: d.paymentId,
    version: d.version - 1,
    evidence: d.evidence,
    ...(kind === 'settle' ? {} : { reason: d.reason }),
  };
}
function replay(ctx, digest, shape) {
  const book = { seq: 0, last: null, quotes: [], posted: null, payments: [] };
  for (const e of ctx.entries) {
    const { sha, ...unsigned } = e;
    verify(
      e.office === ctx.office &&
        e.actId === ctx.actId &&
        e.ref === ctx.ref &&
        e.seq === book.seq + 1 &&
        e.previous === book.last &&
        digest(unsigned) === sha,
    );
    const body = replayBody(e, book);
    let base = null;
    if (e.kind === 'quote' || e.kind === 'post') {
      const c =
        e.kind === 'quote' ? e.data.calculation : book.quotes.find((q) => matches(q, e.data)).calculation;
      if (ctx.snapshots) {
        const rev = ctx.snapshots.find((r) => r.revisionId === c.revisionId);
        verify(rev);
        base = basis(rev.doc, rev, shape, digest);
      } else
        base = {
          price: decimal(c.basisMinor),
          date: c.effectiveDate,
          ordinal: c.ordinal,
          revisionId: c.revisionId,
          contentSha256: c.contentSha256,
        };
    }
    const expected = transition(ctx, book, e, body, base, digest);
    verify(digest(expected) === digest(e.data));
    apply(book, e);
  }
  book.balance = balance(book.posted, book.payments);
  return book;
}
export function overview(book) {
  const pending = book.payments.filter((p) => p.state === 'pending');
  return {
    seq: book.seq,
    quotes: book.quotes.length,
    posted: !!book.posted,
    amounts: book.balance.total,
    office: book.balance.office,
    third: book.balance.third,
    pending: pending.length,
    cheques: pending
      .filter((p) => p.method === 'cheque')
      .map((p) => ({ due: p.due, amountMinor: p.amountMinor, instrument: p.instrument })),
    rejected: book.payments.filter((p) => p.state === 'rejected').length,
  };
}
export function finance(req, { shape, digest, hex, encode }) {
  const { mode, actor, body } = req;
  if (mode === 'catalog') return { catalog: compileCatalog(req.rules, digest) };
  if (mode === 'period') return range(body);
  if (mode === 'register') {
    readRole(actor);
    return register(req, digest);
  }
  if (mode === 'words') {
    input(exact(body, ['amountMinor']));
    return { currency: 'DZD', amountMinor: body.amountMinor, words: moneyWords(body.amountMinor) };
  }
  if (mode !== 'verify') readRole(actor);
  const ctx = { ...req, catalog: verified(req.catalog, digest) };
  if (mode === 'print') {
    input(
      ['receipt', 'card'].includes(req.kind) &&
        Number.isInteger(req.seq) &&
        req.seq > 0 &&
        req.seq <= ctx.entries.length,
    );
    ctx.entries = ctx.entries.slice(0, req.seq);
  }
  const book = replay(ctx, digest, shape);
  if (mode === 'verify') return { last: book.last, summary: overview(book) };
  if (mode === 'export') {
    // Project a sealed, recalculable journal, deliberately omitting the source CDM, authorizations,
    // client names and sessions. Unlike a cached UI download, this is a new authorized read.
    const { office, actId, ref, typeId, entries } = ctx;
    const snapshot = {
      schema: 'AXF-BUNDLE/1',
      trainingOnly: true,
      currency: 'DZD',
      office,
      ref,
      actId,
      typeId,
      entries,
      ledger: { ...book, summary: overview(book) },
    };
    return { ...snapshot, sha: digest(snapshot) };
  }
  if (mode === 'read')
    return {
      ...book,
      summary: overview(book),
      catalog: ctx.catalog.map(({ spec, sha }) => ({
        id: spec.id,
        scheme: spec.scheme,
        from: spec.validFrom,
        to: spec.validTo,
        reference: spec.reference,
        unitPrice: spec.lines.find((l) => l.op === 'units').price,
        sha,
      })),
      head: req.head,
    };
  if (mode === 'print') {
    const result = paper(ctx, book);
    if (req.format === 'view') return result;
    const bytes = W.make(result);
    return { binary: { sha: hex(bytes), media: W.mime, label: result.label, data: encode(bytes) } };
  }
  input(mode === 'write');
  const { kind } = req;
  const current = ['quote', 'post'].includes(kind) ? basis(req.doc, req.head, shape, digest) : null;
  const meta = {
    id: req.id,
    office: req.office,
    actId: req.actId,
    ref: req.ref,
    seq: book.seq + 1,
    previous: book.last,
    kind,
    command: req.command,
    by: actor.id,
    role: actor.duty,
    at: req.at,
  };
  const data = transition(ctx, book, meta, body, current, digest);
  const entry = { ...meta, data };
  entry.sha = digest(entry);
  return { entry };
}
