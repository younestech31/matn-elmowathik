// Small deterministic OOXML spreadsheet for AXL-PERIOD/1. Text is always
// inline; no formulas, macros, external links, rates or workbook recalculation.
import { zipSync, strToU8 } from 'fflate';
import { sumKeys, hex64 } from '../../office/domain/flow.mjs';
import { amountNames, trackNames } from '../../office/domain/flow-paper.mjs';
const header = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>';
const X = 'http://schemas.openxmlformats.org/spreadsheetml/2006/main',
  R = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships',
  P = 'http://schemas.openxmlformats.org/package/2006/relationships';
export const xlsxType = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet';
const text = (v) =>
  String(v)
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;');
const rel = (id, kind, path) => `<Relationship Id="rId${id}" Type="${R}/${kind}" Target="${path}"/>`;
const font = (sz, c, b) =>
  `<font><name val="Arial"/><family val="2"/>${b ? '<b/>' : ''}<color rgb="FF${c}"/><sz val="${sz}"/></font>`;
const fill = (c) =>
  `<fill><patternFill patternType="solid"><fgColor rgb="FF${c}"/><bgColor indexed="64"/></patternFill></fill>`;
const cellStyle = (font, fill, alignment = 'right', ro = 2) =>
  `<xf numFmtId="0" fontId="${font}" fillId="${fill}" borderId="0" xfId="0" applyAlignment="1" applyFill="1" applyFont="1"><alignment horizontal="${alignment}" indent="${alignment === 'right' ? 1 : 0}" vertical="center" wrapText="1" readingOrder="${ro}"/></xf>`;
const palette = [
  [0, 0],
  [1, 2],
  [2, 3],
  [3, 4],
  [0, 0, 'center', 1],
  [0, 5, 'center', 1],
  [0, 5],
  [4, 4, 'center', 1],
  [4, 4],
  [5, 0, 'center', 1],
];
const styles = `<styleSheet xmlns="${X}"><fonts count="6">${font(11, '173D42') + font(15, 'FFFFFF', true) + font(11, 'FFFFFF', true) + font(11, '805110', true) + font(11, '0C625A', true) + font(9, '435F68')}</fonts><fills count="6"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill>${['074F4B', '12776B', 'E2F4ED', 'F2F6F7'].map(fill).join('')}</fills><borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders><cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs><cellXfs count="${palette.length}">${palette.map((g) => cellStyle(...g)).join('')}</cellXfs><cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>`;
const col = (i) => String.fromCharCode(65 + i);
const span = (val, style, width) => [{ v: val, style, width }];
const v = (v, style = 4) => ({ v, style, width: 1 });
const money = (z) => {
  const n = BigInt(z);
  return (
    (n / 100n).toString().replace(/\B(?=(\d{3})+(?!\d))/g, ' ') + ',' + String(n % 100n).padStart(2, '0')
  );
};
function sheet(widths, rows, freeze, filter, portrait = false) {
  const merges = [],
    last = col(widths.length - 1),
    end = last + rows.length;
  const cols = widths
    .map((n, i) => `<col min="${i + 1}" max="${i + 1}" width="${n}" customWidth="1"/>`)
    .join('');
  const data = rows
    .map(([height, cells], i) => {
      let x = 0;
      const t = cells
        .map((cell) => {
          const code = col(x) + (i + 1);
          x += cell.width;
          if (cell.width > 1) merges.push(`<mergeCell ref="${code}:${col(x - 1)}${i + 1}"/>`);
          return `<c r="${code}" s="${cell.style}" t="inlineStr"><is><t xml:space="preserve">${text(cell.v)}</t></is></c>`;
        })
        .join('');
      if (x !== widths.length) throw Error('Column count');
      return `<row r="${i + 1}" ht="${height}" customHeight="1">${t}</row>`;
    })
    .join('');
  return `<worksheet xmlns="${X}"><sheetPr><pageSetUpPr fitToPage="1"/></sheetPr><dimension ref="A1:${end}"/><sheetViews><sheetView rightToLeft="1" showGridLines="0" workbookViewId="0"><pane ySplit="${freeze}" topLeftCell="A${freeze + 1}" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews><sheetFormatPr defaultRowHeight="21"/><cols>${cols}</cols><sheetData>${data}</sheetData>${filter && rows.length > freeze ? `<autoFilter ref="A${freeze}:${end}"/>` : ''}${merges.length ? `<mergeCells count="${merges.length}">${merges.join('')}</mergeCells>` : ''}<printOptions horizontalCentered="1"/><pageMargins left="0.25" right="0.25" top="0.46" bottom="0.46" header="0.2" footer="0.2"/><pageSetup paperSize="${widths.length > 10 ? 8 : 9}" orientation="${portrait ? 'portrait' : 'landscape'}" fitToWidth="1" fitToHeight="${portrait ? 1 : 0}"/><headerFooter><oddFooter>&amp;LActaNext · Simulation&amp;R&amp;P / &amp;N</oddFooter></headerFooter></worksheet>`;
}
export function workbook(period, digest) {
  const { sha, ...r } = period;
  if (
    !hex64(sha) ||
    sha !== digest(r) ||
    r.schema !== 'AXL-PERIOD/1' ||
    r.trainingOnly !== true ||
    r.signature !== false ||
    r.official !== false ||
    r.scope !== 'assigned-only' ||
    r.count !== r.rows.length ||
    r.count > 300
  )
    throw Error('Period');
  const fiscal = r.kind === 'fiscal',
    title = trackNames[r.kind].join('  /  '),
    keys = fiscal ? sumKeys : [];
  const what = fiscal ? 'بيانات العمل الجبائي حسب يوم التسجيل المُراجع' : 'المراجع المُراجَعة حسب يوم الردّ';
  const where = r.office === 'oran' ? 'وهران / Oran' : 'تلمسان / Tlemcen';
  const legend = `تدريب داخلي فقط — ${where} — ${r.from} / ${r.to} — ${r.count} قيدًا`;
  const wrap = (xs, sty) => xs.map((x) => v(x, sty));
  const overview = [
    [38, span('ActaNext     /     ' + title, 1, 4)],
    [26, span(legend, 8, 4)],
    [34, span(what + ' · الملفات المسندة فقط بما فيها المؤرشف. لا إيداع أو توقيع أو تصريح رسمي.', 3, 4)],
    [28, wrap(['بداية الفترة', 'نهاية الفترة', 'يوم الاستخراج', 'عدد السطور'], 2)],
    [29, wrap([r.from, r.to, r.asOf, r.count], 7)],
    [30, span('بصمة التقرير   /   SHA-256  ·  AXL-PERIOD/1', 2, 4)],
    [28, span(sha, 9, 4)],
  ];
  if (fiscal) {
    overview.push([30, wrap(['البند', 'Libellé', 'المجموع · دج', 'السنتيم بالنص'], 2)]);
    keys.forEach((k, i) => {
      if (String(r.rows.reduce((total, x) => total + BigInt(x.amounts[k]), 0n)) !== r.totals[k])
        throw Error('Totals');
      const st = k === 'total' || k === 'price' ? 7 : i % 2 ? 5 : 4;
      overview.push([
        26,
        [
          v(amountNames[k][0], st === 7 ? 8 : i % 2 ? 6 : 0),
          ...wrap([amountNames[k][1], money(r.totals[k]), r.totals[k]], st),
        ],
      ]);
    });
    overview.push([
      42,
      span(
        'المبالغ نصوص دقيقة لحفظ السنتيم بلا تقريب جداول البيانات. المجموع يخصّ البطاقة ولا يشمل ثمن البيع. لا تجمع المجاميع الفرعية مع مكوّناتها.',
        3,
        4,
      ),
    ]);
  } else {
    overview.push([30, wrap(['القناة', 'Canal', 'عدد المراجع', 'الملفات المختلفة'], 2)]);
    for (const k of r.kind === 'publication' ? ['chahr', 'nrg', 'press'] : [r.kind]) {
      const rows = r.rows.filter((z) => z.channel === k);
      overview.push([
        26,
        [
          v(trackNames[k][0], 0),
          ...wrap([trackNames[k][1], rows.length, new Set(rows.map((x) => x.act)).size], 4),
        ],
      ]);
    }
  }
  overview.push([
    38,
    span(
      'راجع ورقة «القيود» للتفاصيل و«البصمات» لمطابقة المصدر. تقرير تجريبي غير موقّع.   /   Simulation uniquement.',
      8,
      4,
    ),
  ]);
  const labels = [
    'العقد',
    'نسخة',
    'القناة',
    'يوم الإيداع',
    'مرجع الإيداع',
    'يوم الردّ',
    'مرجع الردّ',
    'الفهرس',
    'يوم المراجعة',
    'مؤرشف',
    ...(fiscal ? ['مرجع العمل', 'مراجعة العمل', 'الثمن · دج', 'البطاقة · دج'] : []),
  ];
  const refs = [16, 9, 16, 13, 20, 13, 20, 11, 13, 11, ...(fiscal ? [20, 13, 21, 21] : [])];
  const records = [
    [31, span('القيود     /     ' + title, 1, refs.length)],
    [25, span(legend, 8, refs.length)],
    [32, wrap(labels, 2)],
  ];
  const hashes = [
    [31, span('بصمات الأساس والقيد     /     SHA-256', 1, 5)],
    [25, span(legend, 8, 5)],
    [30, wrap(['العقد', 'القناة', 'آخر قيد', 'بصمة المتابعة', 'بصمة الأساس'], 2)],
  ];
  r.rows.forEach((x, i) => {
    const data = [
      x.ref,
      x.ordinal,
      trackNames[x.channel][0],
      x.filed,
      x.deposit,
      x.day,
      x.reference,
      x.index,
      x.reviewed,
      x.archived ? 'نعم' : 'لا',
      ...(fiscal ? [x.workRef, x.confirmation, money(x.amounts.price), money(x.amounts.total)] : []),
    ];
    records.push([44, wrap(data, i % 2 ? 5 : 4)]);
    hashes.push([
      53,
      [...wrap([x.ref, trackNames[x.channel][0], x.seq], i % 2 ? 5 : 4), v(x.tip, 9), v(x.sourceSha, 9)],
    ]);
  });
  const names = ['الخلاصة', 'القيود', 'البصمات'];
  const files = {};
  const add = (name, data) => {
    files[name] = strToU8(header + data);
  };
  const type = (path, name) =>
    `<Override PartName="/xl/${path}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.${name}+xml"/>`;
  add(
    '[Content_Types].xml',
    `<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>${type('workbook', 'sheet.main') + type('styles', 'styles') + names.map((n, i) => type('worksheets/sheet' + (i + 1), 'worksheet')).join('')}</Types>`,
  );
  add(
    '_rels/.rels',
    `<Relationships xmlns="${P}">${rel(1, 'officeDocument', 'xl/workbook.xml')}</Relationships>`,
  );
  add(
    'xl/workbook.xml',
    `<workbook xmlns="${X}" xmlns:r="${R}"><bookViews><workbookView activeTab="0"/></bookViews><sheets>${names.map((n, i) => `<sheet name="${n}" sheetId="${i + 1}" r:id="rId${i + 1}"/>`).join('')}</sheets><definedNames>${names.map((n, i) => `<definedName name="_xlnm.Print_Titles" localSheetId="${i}">'${n}'!$1:$3</definedName>`).join('')}</definedNames></workbook>`,
  );
  add(
    'xl/_rels/workbook.xml.rels',
    `<Relationships xmlns="${P}">${names.map((n, i) => rel(i + 1, 'worksheet', `worksheets/sheet${i + 1}.xml`)).join('') + rel(4, 'styles', 'styles.xml')}</Relationships>`,
  );
  add('xl/styles.xml', styles);
  add('xl/worksheets/sheet1.xml', sheet([24, 29, 26, 26], overview, 3, false, true));
  add('xl/worksheets/sheet2.xml', sheet(refs, records, 3, true));
  add('xl/worksheets/sheet3.xml', sheet([19, 20, 11, 46, 46], hashes, 3, true));
  return zipSync(files, { level: 6, mtime: new Date(2026, 11, 12, 12, 0, 0) });
}
