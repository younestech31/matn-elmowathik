// Synthetic stress cases. Never load an office database or operate on real dossiers.
import Writer from '../bridge/domain/docx.cjs';
import { canonical } from '../bridge/domain/canonical.cjs';
import { finance } from '../bridge/domain/finance.mjs';
import { asJSON, bytes } from '../src/run.mjs';
import { sha, utf8 } from '../src/inputs.mjs';
import { read, rules } from '../tools/env.mjs';
export const json = (rel) => JSON.parse(utf8(read(rel)));
export const bundle = () => json('examples/finance-bundle.json');
export const draft = 'examples/ActaNext-Sale-AR-r2.docx';
export const agents = 'examples/ActaNext-Representation-AR-r6.docx';
export const axf = 'examples/finance-bundle.json';
export const asSource = (obj) => bytes(asJSON(obj));
export const digest = (v) => sha(canonical(v));
const go = (q) => finance(q, { hex: sha, digest, encode: (x) => x, shape: () => true });
const { catalog } = go({ mode: 'catalog', rules });
const writer = { duty: 'writer', id: 'ex_writer' },
  reviewer = { duty: 'reviewer', id: 'second_reviewer' };
export function prefix(n) {
  const src = bundle();
  return go({ ...src, actor: reviewer, mode: 'export', catalog, entries: src.entries.slice(0, n) });
}
export function book({
  amount = '7500000.85',
  date = '2026-11-30',
  units = 3,
  cash = 0,
  enumCheques = 0,
  all = false,
  scheme = 'lab',
  reason = null,
} = {}) {
  // Fake price/date fields for the deterministic ledger writer only. The suite
  // separately checks complete exports actually downloaded from both v0.4 clients.
  const doc = {
    fields: [
      { id: 'price', kind: 'money', value: amount },
      { id: 'date', kind: 'date', value: date },
    ],
  };
  const pin = { revisionId: 'r.test', contentSha256: digest(doc) };
  const ctx = {
    office: 'tlemcen',
    actId: 'a.772',
    ref: 'ACT-2026-0772',
    typeId: 'sale.v1',
    actor: writer,
    doc,
    catalog,
    entries: [],
    head: { ...pin, ordinal: 3 },
  };
  function record(kind, body, actor = writer) {
    const n = ctx.entries.length + 1;
    const { entry } = go({
      ...ctx,
      actor,
      mode: 'write',
      kind,
      body,
      id: 'cash-' + n,
      command: 'op-' + n,
      at: `2026-12-01T${String(10 + Math.floor(n / 60)).padStart(2, '0')}:${String(n % 60).padStart(2, '0')}:40.000Z`,
    });
    ctx.entries.push(entry);
    return entry.data;
  }
  const quote = record('quote', { ...pin, scheme, units });
  const at = () => ({ quoteId: quote.quoteId, quoteSha: quote.quoteSha, expectedSeq: ctx.entries.length });
  if (scheme === 'lab') {
    record('post', { ...pin, ...at(), confirmTraining: true });
    let p;
    for (let n = 0; n < enumCheques; n++)
      p = record('pay', {
        ...at(),
        method: 'cheque',
        instrument: 'QA-HISTORICAL-12345678901234.' + n,
        due: '2027-01-10',
        amountMinor: '325',
      });
    for (let n = 0; n < cash; n++) p = record('pay', { ...at(), method: 'cash', amountMinor: '101' });
    if (all) p = record('pay', { ...at(), method: 'cash', amountMinor: quote.calculation.totalMinor });
    if (reason)
      record(
        'reverse',
        { ...at(), paymentId: p.paymentId, version: p.version, reason, evidence: 'LAB-TRIAL.101' },
        reviewer,
      );
  }
  return go({ ...ctx, mode: 'export' });
}
export function contract({
  title = 'عقد تجريبي للمراجعة',
  note = 'مسودة تجريبية غير مخصّصة للتوقيع',
  ref = 'ACT-2026-0789',
  body = 'بند تدريب داخلي.',
  sections,
  revision = 3,
} = {}) {
  return Writer.make({
    revision,
    view: {
      title,
      ref,
      notice: note,
      sections: sections || [{ head: 'البند الأول · للمراجعة', align: 'justify', runs: [{ text: body }] }],
    },
  });
}
export function typography() {
  const align = ['left', 'center', 'right', 'justify'];
  return contract({
    title: 'بيع «بالتجربة» & contrôle',
    sections: align.map((x, i) => ({
      head: `اختبار ${i + 1} · Révision ${x}`,
      align: x,
      runs: [
        { bold: true, text: 'الطرف الأوّل: ' },
        { text: `ملف تجريبي & exemple <DZD> «réf. B-${i + 1}/2026»\n\nبلغ الرصيد 1\u202f250,50 دج.\n` },
        { bold: true, text: 'مُلَاحَظَة: ' },
        { text: '\nنصٌّ صريح في المسودة.  Oran • X-789/2026.  \n' },
      ],
    })),
  });
}
export function longDraft() {
  return contract({
    title: 'مسودة طويلة لاختبار ترقيم الصفحات والإحالة',
    sections: Array.from({ length: 9 }, (_, i) => ({
      head: 'الفقرة التجريبية رقم ' + (i + 1) + ' · مراجعة داخلية',
      align: 'justify',
      runs: [
        { bold: !(i % 2), text: 'رقم قياسي: SIM-' + i + '/2026-B. ' },
        {
          text: 'تمّ استلام نسخة للمراجعة، ووثائق التمثيل والمرفقات في القائمة. لا تصلح هذه العبارة للتوقيع. '.repeat(
            i === 1 ? 46 : i === 8 ? 1 : 10,
          ),
        },
        { bold: true, text: `\nالمبلغ التوضيحي: ${100 + i}\u202f200,04 دج. ` },
      ],
    })),
  });
}
export const edgeList = () => [
  ['mixed.docx', typography(), 'contract'],
  ['long.docx', longDraft(), 'contract'],
  ['instruments.json', asSource(book({ enumCheques: 42, cash: 2 })), 'card:46'],
  ['stack.json', asSource(book({ cash: 31 })), 'collection'],
  [
    'large.json',
    asSource(
      book({
        amount: '9999999999999.99',
        units: 50,
        all: true,
        reason: 'قرار مراجعة لعيّنة مختبرية. '.repeat(5),
      }),
    ),
    'receipt:4',
  ],
  [
    'large.json',
    asSource(
      book({
        amount: '9999999999999.99',
        units: 50,
        all: true,
        reason: 'قرار مراجعة لعيّنة مختبرية. '.repeat(5),
      }),
    ),
    'card:4',
  ],
];
