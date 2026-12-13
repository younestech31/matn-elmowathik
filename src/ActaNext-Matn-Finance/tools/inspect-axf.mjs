// Node CLI and browser checker both replay AXF through this small, read-only bridge.
// The caller supplies the bundled catalogue and SHA-256 implementation, never one
// from the journal being examined. Treat the anchor and publisher as separate concerns.
import { finance } from '../domain/finance.mjs';
import { compileCatalog, exact, validDay } from '../domain/tariffs.mjs';
import { officeDay, range, register } from '../domain/statement.mjs';
import { canonical } from '../domain/canonical.cjs';
const ensure = (ok, problem) => {
  if (!ok) throw new Error(problem);
};
export function decode(text) {
  // Both supported UI exports use JSON.stringify(v,null,2) and a final LF. Only the source
  // format is accepted, to detect duplicate keys, invalid UTF-8/escapes, -0 and numeric loss.
  const x = JSON.parse(text);
  const norm = canonical(x);
  ensure(norm.length <= 10000000, 'Size limit');
  ensure(
    JSON.stringify(x, null, 2) + '\n' === text,
    'Use the original pretty-printed JSON download (UTF-8, LF)',
  );
  return x;
}
const stamp = (v) =>
  typeof v === 'string' &&
  validDay(v.slice(0, 10)) &&
  /^\d{4}-\d{2}-\d{2}T(?:[01]\d|2[0-3]):[0-5]\d:[0-5]\d(?:\.\d{3})?(?:Z|[+-]\d{2}:\d{2})$/.test(v) &&
  Number.isFinite(Date.parse(v));
export function verifier(rules, sha) {
  const digest = (x) => sha(canonical(x));
  const trusted = compileCatalog(rules, digest);
  const engine = (q) => finance(q, { digest, hex: sha, encode: (b) => b });
  const refId = (v) => typeof v === 'string' && /^[A-Za-z0-9][A-Za-z0-9._-]{0,79}$/.test(v);
  const sumId = (v) => typeof v === 'string' && /^[a-f0-9]{64}$/.test(v);
  function reconstruct(value, pin = null) {
    const { office, actId, typeId, ref, entries, ledger, sha: seal, ...other } = value;
    ensure(
      refId(office) && refId(actId) && typeId === 'sale.v1' && /^ACT-\d{4}-\d{4,10}$/.test(ref),
      'Scope',
    );
    ensure(
      Array.isArray(entries) && entries.length > 0 && entries.length <= 833,
      'Expected 1–833 financial entries',
    );
    ensure(
      sumId(seal) && seal === digest({ office, actId, typeId, ref, entries, ledger, ...other }),
      'Snapshot digest',
    );
    if (pin !== null) ensure(sumId(pin) && pin === ledger.last, 'Trusted end of journal differs');
    const ids = new Set(),
      commands = new Set();
    for (const e of entries) {
      ensure(
        exact(e, [
          'office',
          'actId',
          'ref',
          'seq',
          'previous',
          'kind',
          'id',
          'command',
          'by',
          'role',
          'at',
          'data',
          'sha',
        ]),
        'Journal header',
      );
      ensure(
        [e.id, e.command, e.by].every(refId) &&
          sumId(e.sha) &&
          !ids.has(e.id) &&
          !commands.has(e.command) &&
          ['quote', 'post', 'pay', 'settle', 'reject', 'reverse'].includes(e.kind),
        'Duplicate or invalid journal entry',
      );
      ensure(stamp(e.at), 'Entry timestamp');
      if (e.kind === 'quote')
        ensure(
          sumId(e.data.calculation.contentSha256) &&
            refId(e.data.calculation.revisionId) &&
            Number.isSafeInteger(e.data.calculation.ordinal) &&
            e.data.calculation.ordinal > 0,
          'Revision pin',
        );
      ids.add(e.id);
      commands.add(e.command);
    }
    const ctx = { office, actId, ref, typeId, entries, catalog: trusted, actor: { duty: 'reviewer' } };
    // All data in the derived ledger, including the AR/FR reading, is rebuilt. The CDM and
    // actual access decision are outside this export. Server restore verifies those separately.
    const reconstructed = engine({ ...ctx, mode: 'export' });
    ensure(canonical(reconstructed) === canonical(value), 'Projection differs from replay');
    return ctx;
  }
  function compareWord(ctx, type, bytes) {
    const m = /^(card|receipt):([1-9]\d{0,2})$/.exec(type);
    ensure(m, 'Print selection');
    const expected = engine({ ...ctx, mode: 'print', format: 'docx', kind: m[1], seq: Number(m[2]) }).binary;
    ensure(
      expected.data.length === bytes.length &&
        expected.data.every((x, i) => x === bytes[i]) &&
        expected.sha === sha(bytes),
      'DOCX differs at ' + type,
    );
    return expected.sha;
  }
  const signed = (v) => {
    ensure(typeof v === 'string' && /^(?:0|-?[1-9]\d{0,17})$/.test(v), 'Signed amount');
    return BigInt(v);
  };
  function compareRegister(ctx, value) {
    const { sha: seal, ...d } = value;
    ensure(
      exact(d, ['trainingOnly', 'currency', 'office', 'zone', 'from', 'to', 'method', 'rows', 'sums']) &&
        seal === digest(d) &&
        d.office === ctx.office &&
        d.trainingOnly === true &&
        d.zone === 'Africa/Algiers' &&
        d.currency === 'DZD',
      'Period scope or digest',
    );
    const body = range({ from: d.from, to: d.to, method: d.method });
    ensure(Array.isArray(d.rows) && d.rows.length <= 2000, 'Period size');
    const seen = new Set();
    let gross = 0n,
      reversed = 0n,
      o = 0n,
      t = 0n,
      prior = Infinity;
    for (const row of d.rows) {
      ensure(
        exact(row, [
          'dossier',
          'ref',
          'actId',
          'day',
          'at',
          'seq',
          'by',
          'method',
          'receiptNo',
          'against',
          'amount',
          'officeMinor',
          'thirdMinor',
          'sha',
        ]) &&
          [row.dossier, row.actId, row.by].every(refId) &&
          typeof row.ref === 'string' &&
          /^ACT-\d{4}-\d{4,10}$/.test(row.ref) &&
          Number.isInteger(row.seq) &&
          row.seq >= 1 &&
          row.seq <= 833 &&
          stamp(row.at) &&
          ['cash', 'cheque', 'transfer'].includes(row.method) &&
          (body.method === 'all' || row.method === body.method) &&
          row.day === officeDay(row.at) &&
          row.day >= body.from &&
          row.day <= body.to &&
          Date.parse(row.at) <= prior,
        'Period row',
      );
      prior = Date.parse(row.at);
      const a = signed(row.amount),
        left = signed(row.officeMinor),
        right = signed(row.thirdMinor);
      ensure(
        a !== 0n &&
          a === left + right &&
          a * left >= 0n &&
          a * right >= 0n &&
          (a < 0n ? refId(row.against) : row.against === null) &&
          sumId(row.sha) &&
          refId(row.receiptNo) &&
          !seen.has(row.receiptNo),
        'Receipt or allocation',
      );
      seen.add(row.receiptNo);
      if (a < 0n) reversed -= a;
      else gross += a;
      o += left;
      t += right;
    }
    const totals = {
      gross: String(gross),
      reversed: String(reversed),
      net: String(gross - reversed),
      office: String(o),
      third: String(t),
    };
    ensure(canonical(totals) === canonical(d.sums), 'Period totals');
    const scopeRows = d.rows.filter((r) => r.actId === ctx.actId || r.ref === ctx.ref);
    const projected = register(
      {
        office: ctx.office,
        body,
        entries: ctx.entries.map((entry) => ({ dossier: scopeRows[0]?.dossier || '', entry })),
      },
      digest,
    );
    ensure(
      scopeRows.length > 0 && canonical(scopeRows) === canonical(projected.rows),
      'This statement must include exactly the matched receipts for this file and period',
    );
    return { matched: scopeRows.length, statementRows: d.rows.length, matchedNet: projected.sums.net };
  }
  return { reconstruct, compareWord, compareRegister };
}
