// The source for the bilingual working documents. Structured rows produce
// both Word and logical PDF fields. This is not an official series-H form.
import W from './docx.cjs';
import { check, displayMinor } from './amount.mjs';
import { inspect, sumKeys, hex64 } from './flow.mjs';
export const trackNames = {
  registration: ['التسجيل', 'Enregistrement'],
  chahr: ['الشهر العقاري', 'Publicité foncière'],
  nrg: ['النشرة الرسمية', 'Bulletin'],
  press: ['الجريدة', 'Presse'],
  fiscal: ['ورقة العمل', 'Préparation H'],
  publication: ['كل قنوات النشر', 'Toutes publications'],
};
export const amountNames = {
  price: ['ثمن البيع', 'Prix de vente'],
  fee: ['الأتعاب', 'Honoraires'],
  tva: ['القيمة المضافة', 'TVA'],
  stamp: ['الطابع', 'Timbre'],
  registration: ['التسجيل', 'Enregistrement'],
  publication: ['الشهر العقاري', 'Publicité foncière'],
  unit: ['وحدات العمل', 'Unités de travail'],
  officeTotal: ['للمكتب', 'Part étude'],
  thirdTotal: ['لحساب الغير', 'Part tiers'],
  total: ['مجموع البطاقة', 'Total fiche'],
};
const row = (ar, fr, value, style = 'pair') => ({ ar, fr, value: String(value), style });
const note = (x) => row('', '', x, 'note');
const D = (n) => displayMinor(n) + ' DZD';
export function makeSnap(file, kind, seq, digest) {
  const checked = inspect(file, digest);
  check(
    !checked.drift &&
      ['work', 'refs'].includes(kind) &&
      hex64(checked.last) &&
      seq === String(checked.seq) &&
      (checked.stage === 'done' || (kind === 'refs' && checked.stage === 'worksheet')),
    'FLOW_STATE',
    'تتطلب هذه النسخة إتمام المراجع وحالة سارية. حدّث المتابعة.',
  );
  const p = checked.paperReady,
    work = kind === 'work',
    q = p.quote,
    rows = [p.registration, ...p.publications];
  const fr = work ? 'Préparation H' : 'Suivi des références';
  const ar = work ? 'ورقة إعداد جبائية' : 'مراجع المعاملة';
  const code = `AXL-${work ? 'H' : 'R'}-${p.office.toUpperCase()}-${p.ref}-${checked.seq}`;
  const sections = [];
  function add(head, rows, align = 'right') {
    const text = rows
      .map((r) => [r.ar, r.fr].filter(Boolean).join(' / ') + (r.ar || r.fr ? ' : ' : '') + r.value)
      .join('\n');
    sections.push({ head, rows, runs: [{ text }], align });
  }
  add(code, [
    row(
      'المكتب والمبيع',
      'Étude et bien',
      (p.office === 'oran' ? 'وهران / Oran' : 'تلمسان / Tlemcen') +
        '  •  ' +
        { flat: 'شقة / Appartement', house: 'منزل / Maison', land: 'أرض / Terrain' }[p.asset],
    ),
    row('تاريخ التحرير', 'Date de rédaction', q.day),
    ...(work
      ? [
          row('مرجع العمل', 'Réf. de travail', file.current.slots.fiscal.result.ref),
          row('شهر التسجيل', 'Mois de référence', p.period),
        ]
      : []),
  ]);
  if (work) {
    add(
      'المراجع المؤكدة داخليًا / Suivi interne',
      rows.map((q) => row(...trackNames[q.channel], `${q.day}  •  ${q.reference}  •  ${q.index}`, 'tool')),
    );
    add('تفصيل البطاقة التجريبية / Détail de simulation', [
      row('قاعدة التدريب', 'Barème fictif', q.rules + '  /  ' + q.units + ' u.'),
      ...sumKeys.map((k) =>
        row(...amountNames[k], D(q.amounts[k]), ['total', 'price'].includes(k) ? 'balance' : 'pair'),
      ),
    ]);
  } else {
    for (const x of rows)
      add(trackNames[x.channel].join(' / '), [
        row('الجهة التدريبية', 'Destination', x.desk),
        row('الإيداع', 'Dépôt', x.filed + '  •  ' + x.deposit, 'tool'),
        row('الردّ والفهرس', 'Réponse et index', x.day + '  •  ' + x.reference + '  •  ' + x.index, 'tool'),
        row('مراجعة المكتب', 'Revue interne', x.reviewed + '  •  ' + x.event),
      ]);
  }
  add(
    'حدود النسخة / Portée',
    [
      row('', 'AXL/1', file.last, 'hash'),
      row('', 'AXF/1', p.tip, 'hash'),
      ...(work ? [row('', 'AXL-WORK/1', p.sha, 'hash')] : []),
      note(
        work
          ? 'ورقة عمل تدريبية. ليست تصريحًا جبائيًا ولا تحديدًا لضريبة مستحقة.'
          : 'متابعة داخلية لا تثبت التسجيل أو الشهر أو النشر لدى أي جهة.',
      ),
      note(
        work
          ? 'Document de travail fictif. Ni déclaration ni calcul d’impôt dû.'
          : 'Exercice interne. Aucune formalité ni publication réelle.',
      ),
    ],
    'left',
  );
  return {
    entrySha: checked.last,
    revision: p.ordinal,
    label: code + '.docx',
    view: {
      title: ar + ' · ' + fr,
      ref: p.ref,
      notice: 'تدريب فقط · بلا أثر مالي / Simulation sans valeur',
      sections,
      financial: true,
    },
  };
}
export function wordOf(snap) {
  return W.make(snap);
}
export const mime = {
  docx: W.mime,
  pdf: 'application/pdf',
  zip: 'application/zip',
  txt: 'text/plain; charset=UTF-8',
};
export function csv(period) {
  // No free-form names, destinations or reasons. Explicit centime columns;
  // prefix index values so that spreadsheet software will not treat 12/9 as a date.
  const amounts = period.kind === 'fiscal' ? sumKeys : [];
  const rows = [
    [
      'training_only',
      'scope',
      'office',
      'source_period',
      'file',
      'asset',
      'revision',
      'tracking_sequence',
      'track',
      'unit_deposit',
      'filed_day',
      'reference',
      'result_day',
      'index',
      'reviewed_day',
      'archive',
      'work_reference',
      'tracking_tip',
      'basis_sha256',
      ...amounts.map((k) => k + '_centimes'),
    ],
  ];
  for (const x of period.rows)
    rows.push([
      'YES',
      'assigned',
      period.office,
      period.kind,
      x.ref,
      x.asset,
      x.ordinal,
      x.seq,
      x.channel,
      x.deposit,
      x.filed,
      x.reference,
      x.day,
      'N:' + x.index,
      x.reviewed,
      x.archived ? 'YES' : 'NO',
      x.workRef || '',
      x.tip,
      x.sourceSha,
      ...amounts.map((k) => x.amounts[k]),
    ]);
  const quote = (v) => {
    const str = String(v);
    check(!/^[=+@\-\s]|[\x00-\x1f]/u.test(str), 'FLOW_PROOF', 'قيمة غير متوقعة في الجدول.');
    return '"' + str.replaceAll('"', '""') + '"';
  };
  return '\ufeff' + rows.map((r) => r.map(quote).join(';')).join('\r\n') + '\r\n';
}
