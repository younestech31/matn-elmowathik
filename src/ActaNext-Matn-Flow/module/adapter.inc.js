// Portable only: explicit scope, active transaction and checked retry key.
import { rules as flowRules, actionDuties } from '../../domain/flow.mjs';
function flowItem(o, u, f) {
  return {
    head: f.act,
    ref: f.ref,
    asset: f.form.type,
    archived: f.archived,
    ready: validate(f).ready,
    book: readBook(o, f, u),
    log: f.filings,
  };
}
function flowCall(o, u, args) {
  require(['writer', 'reviewer'].includes(u.duty), 'للكاتب والمراجع فقط.', 403);
  try {
    return flowRules({ office: o.office, actor: u, at: time(), ...args }, digest);
  } catch (e) {
    if (!e.public) throw e;
    throw new Notice(
      e.message,
      { DENIED: 403, FLOW_STALE: 412, FLOW_TAG: 428, FLOW_REF: 409, FLOW_STATE: 409, FLOW_PROOF: 409 }[
        e.code
      ] || 422,
      e.code,
    );
  }
}
function flowBoard(o, user, files, id, body) {
  require(user.duty !== 'reader', 'للكاتب والمراجع فقط.', 403);
  const allowed = files.filter((x) => x.act).sort((a, b) => a.ref.localeCompare(b.ref));
  require(allowed.length <= 100, 'هذا المختبر مخصص لمئة ملف مكلّف به كحد أقصى.', 422);
  const at = time();
  const items = allowed.map((f) => flowItem(o, user, f));
  if (id === 'period') return flowCall(o, user, { mode: 'report', at, items, body });
  require(!id);
  return {
    items: items.map((item) => flowCall(o, user, { mode: 'card', at, item })),
    office: o.office,
    asOf: at,
  };
}
function flowOne(o, user, f, action, last, body, options) {
  require(user.duty !== 'reader', 'للكاتب والمراجع فقط.', 403);
  if (action === 'flow') return flowCall(o, user, { mode: 'read', item: flowItem(o, user, f) });
  if (action === 'fiscal') {
    require(last === 'situation-h');
    if (!body.action) return flowCall(o, user, { mode: 'paper', item: flowItem(o, user, f) });
  }
  require(actionDuties[body.action] === user.duty, 'يلزم دور مختلف.', 403);
  const op = { register: 'axRegister', publication: 'axPublish', fiscal: 'axWork' }[action];
  const tag = options.tag,
    k = options.requestKey || key();
  require(tag, 'حدّث قراءة المتابعة.', 428);
  require(/^"[a-zA-Z0-9.:_-]+"$/.test(tag) &&
    /^[A-Za-z0-9][A-Za-z0-9._-]{0,79}$/.test(k), 'وسم أو مفتاح غير صحيح.', 400);
  const command = 'cmd.' + digest([o.office, user.id, k]).slice(0, 36);
  const intent = digest([f.id, op, tag, body]);
  const prior = o.confirmations.find((x) => x.command === command);
  if (prior) {
    require(prior.intent === intent && prior.receipt, 'تغيّر القصد لمفتاح مستخدم.', 409);
    return prior.receipt;
  }
  const { event: row, receipt } = flowCall(o, user, {
    mode: 'write',
    op,
    tag,
    command,
    item: flowItem(o, user, f),
    body,
    id: 'fl.' + key(),
  });
  if (row.data.ref)
    require(!o.files.some((other) =>
      other.filings.some((e) => e.data.ref === row.data.ref),
    ), 'سبق استخدام المرجع التدريبي في المكتب.', 409);
  f.filings.push(row);
  o.confirmations.push({ command, intent, receipt });
  event(
    f,
    user.id,
    'FilingRecorded',
    { seq: row.seq, entrySha: row.sha, track: row.track, kind: row.action, command },
    row.at,
  );
  return receipt;
}
