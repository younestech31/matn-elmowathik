import { displayMinor, moneyWords, check } from './amount.mjs';
const methods = { cash: ['نقدًا', 'Espèces'], cheque: ['صك', 'Chèque'], transfer: ['تحويل', 'Virement'] };
const statuses = {
  cleared: ['مسوّى', 'Réglé'],
  pending: ['معلّق', 'En attente'],
  rejected: ['مرفوض', 'Rejeté'],
  reversed: ['معكوس', 'Contrepassé'],
};
const sum = (n) => displayMinor(n) + ' DZD';
const asOf = (at) => new Date(at).toISOString().slice(0, 19).replace('T', ' · ') + ' UTC';
// Print a single immutable prefix. Both print views and OOXML are projections of
// these same bilingual rows. A later reversal never rewrites a prior receipt.
export function paper(ctx, book) {
  const q = book.posted,
    receipt = ctx.kind === 'receipt',
    last = ctx.entries.at(-1),
    p = last.data;
  check(
    q && (!receipt || p.receiptNo),
    'NO_RECEIPT',
    'يتطلب الإخراج قيدًا مرحّلًا، والوصل حركة تسوية أو عكس.',
  );
  const reversal = receipt && p.state === 'reversed',
    c = q.calculation,
    b = book.balance,
    sections = [];
  const row = (ar, fr, value, style = 'pair') => ({ ar, fr, value, style });
  const section = (head, items, align = 'right') => {
    const rows = items.filter(Boolean);
    const text = rows
      .map((r) => [r.ar, r.fr].filter(Boolean).join(' / ') + (r.ar || r.fr ? ' : ' : '') + r.value)
      .join('\n');
    sections.push({ head, align, rows, runs: [{ text }] });
  };
  const title = receipt
    ? reversal
      ? 'إشعار عكس · Contrepassation'
      : 'وصل تجريبي · Reçu fictif'
    : 'بطاقة دفع · Fiche de paiement';
  const id = receipt ? p.receiptNo : `FP-${ctx.office.toUpperCase()}-${ctx.ref}-${book.seq}`;
  const amount = receipt ? p.amountMinor : c.totalMinor,
    words = moneyWords(amount);
  const lettering = [
    row('', '', (reversal ? 'ناقص ' : '') + words.ar, 'ar'),
    row('', '', (reversal ? 'moins ' : '') + words.fr, 'fr'),
  ];
  const effect = (value) => (reversal && value !== '0' ? '− ' : '') + sum(value);
  section(id, [
    row('تاريخ العقد', 'Date de l’acte', `${c.effectiveDate}   ·   ${c.reference}`),
    row('تاريخ الحركة', 'Écriture n° ' + last.seq, asOf(last.at)),
    row('المكتب والمنفّذ', 'Étude et opérateur', ctx.office.toUpperCase() + ' / ' + last.by),
  ]);
  if (receipt) {
    section(reversal ? 'قيد مقابل / Écriture inverse' : 'المبلغ المسوّى / Montant réglé', [
      row('المبلغ', 'Montant', effect(amount), 'total'),
      ...lettering,
      row(...methods[p.method], p.instrument || '—'),
      row('للمكتب', 'Étude', effect(p.officeMinor)),
      row('لحساب الغير', 'Tiers', effect(p.thirdMinor)),
      p.against && row('عكس الوصل', 'Annule le reçu', p.against),
      p.reason && row('السبب', 'Motif', p.reason),
      p.evidence && row('مرجع الإثبات', 'Justificatif', p.evidence),
    ]);
  } else {
    section('تفصيل التقدير / Décompte', [
      row('ثمن البيع', 'Prix', sum(c.basisMinor)),
      ...c.lines.map((l) =>
        row(l.label.ar, l.label.fr + (l.units ? ' × ' + l.units : ''), sum(l.amountMinor)),
      ),
      row('للمكتب', 'Étude', sum(c.officeMinor)),
      row('لحساب الغير', 'Tiers', sum(c.thirdMinor)),
      row('المجموع', 'Total', sum(amount), 'total'),
      ...lettering,
    ]);
    if (book.payments.length)
      section(
        'حالة الأدوات / Moyens de paiement',
        book.payments
          .slice()
          .reverse()
          .map((x) =>
            row(
              methods[x.method][0] + ' · ' + statuses[x.state][0],
              methods[x.method][1] + ' · ' + statuses[x.state][1],
              [sum(x.amountMinor), x.instrument, x.receiptNo || x.due].filter(Boolean).join('  ·  '),
              'tool',
            ),
          ),
      );
  }
  section('الرصيد بعد الحركة / Solde après écriture', [
    row('المسدّد', 'Réglé', sum(b.total.paid)),
    row('المتبقّي', 'Reste', sum(b.total.outstanding), 'balance'),
    row('معلّق ضمن المتبقّي', 'Dont en attente', sum(b.total.pending)),
    row('باقي المكتب', 'Solde étude', sum(b.office.outstanding)),
    row('باقي الغير', 'Solde tiers', sum(b.third.outstanding)),
  ]);
  section(
    'تتبّع / Traçabilité',
    [
      row('', 'AXF/1', q.quoteSha, 'hash'),
      row('', 'SHA-256', book.last, 'hash'),
      row('', '', 'لقطة تاريخية لا تثبت الرصيد اللاحق.', 'note'),
      row('', '', 'Situation à cette écriture uniquement.', 'note-fr'),
    ],
    'left',
  );
  return {
    entrySha: book.last,
    revision: c.ordinal,
    label: id + '.docx',
    view: {
      title,
      ref: ctx.ref,
      notice: 'تدريب فقط · بلا أثر مالي / Simulation sans valeur',
      sections,
      financial: true,
    },
  };
}
