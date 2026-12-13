// Read-only AXL/AXF reconstruction for the Node and isolated browser inspectors.
// The output is limited to the supplied sources. It does not establish identity,
// completeness, authorization, creation date, authenticity or filing.
import { inspect, reportOf, hex64, validDate, basis } from './flow.mjs';
import { finance } from './finance.mjs';
import { canonical } from './canonical.cjs';
import { officeDay } from './statement.mjs';
import { decode, verifier } from '../tools/inspect-axf.mjs';
export const need = (ok, why) => {
  if (!ok) throw Error(why);
};
export const same = (a, b) => canonical(a) === canonical(b);
export const max = 24_000_000;
export function parse(bytes) {
  need(bytes.length > 0 && bytes.length <= max, 'Input size');
  return decode(new TextDecoder('utf-8', { fatal: true, ignoreBOM: true }).decode(bytes));
}
export function inspector(catalog, hash) {
  const digest = (x) => hash(canonical(x));
  const { reconstruct } = verifier(catalog, hash);
  function checkSheet(file, sheet) {
    need(
      file.stage === 'done' &&
        !file.drift &&
        same(sheet, {
          paper: file.paperReady,
          workRef: file.current.slots.fiscal.result.ref,
          etag: file.etag,
          day: file.today,
          seq: file.seq,
          last: file.last,
        }),
      'Reviewed work sheet differs or no longer current',
    );
  }
  function replay(file, axf, pins = null) {
    const x = inspect(file, digest);
    const ctx = reconstruct(axf, pins?.cash ?? null);
    const s = x.source;
    need(x.seq > 0 && officeDay(x.stamp) <= file.today, 'No filing or inconsistent day');
    need(
      s.office === ctx.office &&
        s.ref === ctx.ref &&
        s.act === ctx.actId &&
        s.ledger.seq === ctx.entries.length,
      'Journal scope',
    );
    if (pins !== null)
      need(
        hex64(pins.last) &&
          pins.last === x.last &&
          hex64(pins.cash) &&
          pins.cash === s.ledger.tip &&
          hex64(pins.snapshot) &&
          pins.snapshot === hash(JSON.stringify(file, null, 2) + '\n'),
        'Independent anchors differ',
      );
    const checkpoints = [...x.log.filter((e) => e.origin).map((e) => e.origin), s];
    const labels = new Map(),
      versions = new Map();
    let n = 0,
      version = 0,
      ordinal = 0;
    const books = new Map([[ctx.entries.length, axf.ledger]]);
    for (const a of checkpoints) {
      const seq = a.ledger.seq;
      need(
        seq >= n &&
          seq <= ctx.entries.length &&
          a.version >= version &&
          a.ordinal >= ordinal &&
          a.asset === s.asset,
        'Chronology',
      );
      const mark = digest([a.revision, a.content]);
      if (labels.has(a.ordinal)) need(labels.get(a.ordinal) === mark, 'Different revision at same ordinal');
      if (versions.has(a.revision))
        need(versions.get(a.revision) === a.ordinal, 'Reused revision at new ordinal');
      labels.set(a.ordinal, mark);
      versions.set(a.revision, a.ordinal);
      n = seq;
      version = a.version;
      ordinal = a.ordinal;
      if (!books.has(seq))
        books.set(
          seq,
          finance(
            { ...ctx, entries: ctx.entries.slice(0, seq), mode: 'read' },
            { digest, hex: hash, encode: (x) => x },
          ),
        );
      const verified = books.get(seq);
      need(
        verified.posted && same(a.ledger, basis(verified)),
        'Historical basis differs from rebuilt AXF prefix',
      );
    }
    return {
      stage: x.stage,
      trainingOnly: true,
      archived: x.archived,
      office: s.office,
      ref: s.ref,
      act: s.act,
      seq: x.seq,
      cycles: x.cycles,
      ledgerSeq: n,
      financialPrefixes: books.size,
      checkpoints: checkpoints.length,
      drift: x.drift,
      reviewed: x.stage === 'done',
      pins: { last: x.last, cash: s.ledger.tip, snapshot: hash(JSON.stringify(file, null, 2) + '\n') },
      pinsCompared: pins !== null,
      signature: false,
    };
  }
  function period(report, files, pin = null) {
    need(files.length >= 1 && files.length <= 100 && validDate(report.asOf), 'Period input');
    const { kind, office, from, to, asOf, sha } = report;
    if (pin !== null) need(hex64(pin) && pin === sha, 'Period anchor differs');
    const refs = new Set(),
      cmds = new Set(),
      ids = new Set(),
      names = new Set(),
      dossiers = new Set();
    for (const file of files) {
      inspect(file, digest);
      need(
        file.source.office === office &&
          file.today === asOf &&
          !dossiers.has(file.source.caseId) &&
          !names.has(file.source.ref),
        'Same-day assigned period inputs required',
      );
      names.add(file.source.ref);
      dossiers.add(file.source.caseId);
      for (const x of file.log) {
        need(!ids.has(x.id) && !cmds.has(x.command), 'Event or command reused');
        ids.add(x.id);
        cmds.add(x.command);
        if (x.data.ref) {
          need(!refs.has(x.data.ref), 'Reference reused across files');
          refs.add(x.data.ref);
        }
      }
    }
    const check = reportOf(office, asOf, { kind, from, to }, files, digest);
    need(same(check, report), 'Period report differs from the supplied sources');
    return {
      trainingOnly: true,
      kind,
      office,
      files: files.length,
      rows: check.count,
      sha,
      periodPinCompared: pin !== null,
      scope: 'supplied-only',
    };
  }
  return { replay, checkSheet, period, digest };
}
