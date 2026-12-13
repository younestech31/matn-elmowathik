// AXpress/1. Deterministic restricted PDF 1.7 writer, targeting PDF/A-2u.
// No actions, external streams, image fallback for text, forms, signatures,
// encryption or attachments. Only trusted static TrueType fonts and RGB.
import { zlibSync } from 'fflate';
import { assert, sha, limits } from './inputs.mjs';
import { WIDTH, HEIGHT } from './pages.mjs';
export const profile = 'PDF/A-2u';
export const renderer = 'AXpress/1.0';
const text = (str) => new TextEncoder().encode(str);
const hex4 = (n) => n.toString(16).toUpperCase().padStart(4, '0');
const uni = (s) =>
  s
    .split('')
    .map((c) => hex4(c.charCodeAt(0)))
    .join('');
const str = (s) => {
  // Bound each PDF string, including the 2-byte UTF-16BE BOM. Long runs of
  // spaces may have zero ink but are still present in logical text.
  assert(s.length <= 16382, 'CAPACITY');
  return '<FEFF' + uni(s) + '>';
};
const escaped = (s) =>
  s.replace(
    /[&<>"']/g,
    (ch) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&apos;' })[ch],
  );
const float = (n) => {
  assert(Number.isFinite(n) && Math.abs(n) < 32767, 'COORDINATE');
  return String(Math.round(n * 1000) / 1000);
};
const color = (v) =>
  [0, 2, 4].map((i) => Number((parseInt(v.slice(i, i + 2), 16) / 255).toFixed(5))).join(' ') + ' rg\n';
function join(chunks) {
  const n = chunks.reduce((a, v) => a + v.length, 0);
  assert(n <= limits.pdf, 'CAPACITY');
  const out = new Uint8Array(n);
  let k = 0;
  for (const c of chunks) {
    out.set(c, k);
    k += c.length;
  }
  return out;
}
function pack() {
  const objects = [null];
  function reserve() {
    objects.push(null);
    return objects.length - 1;
  }
  function set(id, v) {
    assert(objects[id] === null && id > 0, 'WRITER');
    objects[id] = typeof v === 'string' ? text(v) : v;
    return `${id} 0 R`;
  }
  const add = (v) => set(reserve(), v);
  function stream(bytes, settings = '', deflate = true) {
    const data = deflate ? zlibSync(bytes, { level: 7 }) : bytes;
    return add(
      join([
        text(
          `<< ${settings} ${deflate ? '/Filter /FlateDecode ' : ''}/Length ${data.byteLength} >>\nstream\n`,
        ),
        data,
        text('\nendstream'),
      ]),
    );
  }
  function finish() {
    const chunks = [text('%PDF-1.7\n%'), Uint8Array.from([0xe2, 0xe3, 0xcf, 0xd3, 10])];
    let pos = chunks[0].length + 5;
    let xref = `xref\n0 ${objects.length}\n0000000000 65535 f \n`;
    for (let n = 1; n < objects.length; n++) {
      assert(objects[n], 'WRITER');
      xref += String(pos).padStart(10, '0') + ' 00000 n \n';
      const start = text(n + ' 0 obj\n'),
        end = text('\nendobj\n');
      chunks.push(start, objects[n], end);
      pos += start.length + objects[n].length + end.length;
    }
    const body = join(chunks);
    const id = sha(body).slice(0, 32);
    return join([
      body,
      text(
        `${xref}trailer\n<< /Root 1 0 R /Size ${objects.length} /ID [<${id}><${id}>] >>\nstartxref\n${pos}\n%%EOF\n`,
      ),
    ]);
  }
  return { reserve, set, add, stream, finish };
}
function metadata(title) {
  return text(`<?xpacket begin="\uFEFF" id="W5M0MpCehiHzreSzNTczkc9d"?>
<x:xmpmeta xmlns:x="adobe:ns:meta/">
 <rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">
  <rdf:Description rdf:about="" xmlns:pdfaid="http://www.aiim.org/pdfa/ns/id/" xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:xmp="http://ns.adobe.com/xap/1.0/" xmlns:pdf="http://ns.adobe.com/pdf/1.3/">
   <pdfaid:part>2</pdfaid:part><pdfaid:conformance>U</pdfaid:conformance>
   <dc:format>application/pdf</dc:format>
   <dc:title><rdf:Alt><rdf:li xml:lang="x-default">${escaped(title)}</rdf:li></rdf:Alt></dc:title>
   <dc:description><rdf:Alt><rdf:li xml:lang="x-default">نسخة تدريبية غير موقعة، لا أثر رسمي أو مالي لها. Simulation non signée, sans valeur officielle ni financière.</rdf:li></rdf:Alt></dc:description>
   <dc:creator><rdf:Seq><rdf:li>ActaNext × مَتْن</rdf:li></rdf:Seq></dc:creator>
   <xmp:CreatorTool>ActaNext Matn Press</xmp:CreatorTool>
   <pdf:Producer>${renderer}</pdf:Producer>
  </rdf:Description>
 </rdf:RDF>
</x:xmpmeta>
<?xpacket end="w"?>`);
}
function tounicode(values) {
  let s = `/CIDInit /ProcSet findresource begin
12 dict begin
begincmap
/CIDSystemInfo << /Registry (Adobe) /Ordering (UCS) /Supplement 0 >> def
/CMapName /Adobe-Identity-UCS def
/CMapType 2 def
1 begincodespacerange
<0000> <FFFF>
endcodespacerange
`;
  for (let i = 0; i < values.length; i += 100) {
    const set = values.slice(i, i + 100);
    s += set.length + ' beginbfchar\n';
    set.forEach(({ u }, j) => {
      assert(u && u.length <= 48, 'UNICODE');
      s += `<${hex4(i + j + 1)}> <${uni(u)}>\n`;
    });
    s += 'endbfchar\n';
  }
  return text(s + 'endcmap\nCMapName currentdict /CMap defineresource pop\nend\nend\n');
}
const cachedFonts = new WeakMap();
function fontBlock(pdf, k, vals, type) {
  const f = type.assets.fonts[k];
  let data = cachedFonts.get(f.ttf);
  if (!data) {
    data = zlibSync(f.ttf, { level: 8 });
    cachedFonts.set(f.ttf, data);
  }
  const stream = pdf.stream(data, `/Length1 ${f.ttf.length} /Filter /FlateDecode`, false);
  const descriptor = pdf.add(
    `<< /Type /FontDescriptor /FontName /${f.name} /Flags 4 /FontBBox [${f.bbox.join(' ')}] /ItalicAngle 0 /Ascent ${f.ascent} /Descent ${f.descent} /CapHeight ${f.cap} /StemV ${f.stem} /FontFile2 ${stream} >>`,
  );
  const unicode = pdf.stream(tounicode(vals));
  const bytes = new Uint8Array((vals.length + 1) * 2);
  const dataView = new DataView(bytes.buffer);
  const widths = vals.map(({ id }, i) => {
    assert(id > 0 && id < 65536, 'FONT');
    dataView.setUint16(2 * i + 2, id, false);
    return type.metrics(k, id).w;
  });
  const cidmap = pdf.stream(bytes);
  const cid = pdf.add(
    `<< /Type /Font /Subtype /CIDFontType2 /BaseFont /${f.name} /FontDescriptor ${descriptor} /CIDSystemInfo << /Registry (Adobe) /Ordering (Identity) /Supplement 0 >> /CIDToGIDMap ${cidmap} /DW 1000 /W [1 [${widths.join(' ')}]] >>`,
  );
  return pdf.add(
    `<< /Type /Font /Subtype /Type0 /BaseFont /${f.name} /Encoding /Identity-H /DescendantFonts [${cid}] /ToUnicode ${unicode} >>`,
  );
}
function pageStream(sheet, assign) {
  const commands = ['q\n'];
  for (const o of sheet.ops) {
    commands.push(color(o.color));
    if (o.kind === 'rect')
      commands.push(`${float(o.x)} ${float(HEIGHT - o.y - o.h)} ${float(o.w)} ${float(o.h)} re f\n`);
    else if (o.kind === 'poly')
      commands.push(
        o.p.map(([x, y], i) => `${float(x)} ${float(HEIGHT - y)} ${i ? 'l' : 'm'}`).join(' ') + ' h f\n',
      );
    else {
      commands.push(
        `/Span << /Alt ${str(o.line.raw)} /Lang (${o.line.dir === 'rtl' ? 'ar-DZ' : 'fr-FR'}) >> BDC\nBT\n`,
      );
      let face = '';
      // Keep mixed-direction runs in source order (not backwards dates / IDs).
      // Within each run the visual positions are the same as on the preview.
      for (const g of o.line.glyphs.slice().sort((a, b) => a.from - b.from)) {
        if (g.f !== face) {
          face = g.f;
          commands.push(`/${face} ${float(o.size)} Tf\n`);
        }
        const x = float(o.x + (g.x * o.size) / 1000),
          y = float(HEIGHT - o.y + (g.y * o.size) / 1000);
        commands.push(`1 0 0 1 ${x} ${y} Tm <${hex4(assign(g))}> Tj\n`);
      }
      commands.push('ET\nEMC\n');
    }
  }
  commands.push('Q\n');
  return text(commands.join(''));
}
function bookmarks(pdf, docs, plan, numbers) {
  const list = [];
  docs.forEach((doc, i) => {
    if (docs.length > 1 || doc.type !== 'contract') {
      list.push({ label: doc.snap.view.title + ' · ' + doc.name, page: plan.parts[i].first - 1, y: HEIGHT });
    } else {
      doc.snap.view.sections.forEach((s, j) => {
        const field = `s${j}.head`;
        const page = plan.sheets.findIndex((x) => x.ops.some((o) => o.field === field));
        assert(page >= 0, 'BOOKMARK');
        const op = plan.sheets[page].ops.find((o) => o.field === field);
        list.push({ label: s.head, page, y: HEIGHT - op.y + 25 });
      });
    }
  });
  const root = pdf.reserve(),
    ids = list.map(() => pdf.reserve());
  list.forEach((o, i) => {
    const prev = i ? `/Prev ${ids[i - 1]} 0 R` : '',
      next = i < list.length - 1 ? `/Next ${ids[i + 1]} 0 R` : '';
    pdf.set(
      ids[i],
      `<< /Title ${str(o.label)} /Parent ${root} 0 R ${prev} ${next} /Dest [${numbers[o.page]} 0 R /XYZ null ${float(o.y)} null] >>`,
    );
  });
  return pdf.set(
    root,
    `<< /Type /Outlines /First ${ids[0]} 0 R /Last ${ids.at(-1)} 0 R /Count ${list.length} >>`,
  );
}
export function renderPDF(docs, plan, type) {
  const pdf = pack();
  const catalog = pdf.reserve(),
    tree = pdf.reserve();
  const title =
    docs.length > 1
      ? 'حافظة التحصيل · ' + docs[0].snap.view.ref
      : docs[0].snap.view.title + ' · ' + docs[0].name;
  const xmp = pdf.stream(metadata(title), ' /Type /Metadata /Subtype /XML', false);
  const rgb = pdf.stream(type.assets.icc, '/N 3');
  const intent = pdf.add(
    `<< /Type /OutputIntent /S /GTS_PDFA1 /OutputConditionIdentifier (sRGB IEC61966-2.1) /Info (sRGB) /DestOutputProfile ${rgb} >>`,
  );
  const maps = new Map();
  function assign(g) {
    if (!maps.has(g.f)) maps.set(g.f, { index: new Map(), glyphs: [] });
    const { index, glyphs } = maps.get(g.f);
    const token = g.id + ':' + g.u;
    if (!index.has(token)) {
      const n = glyphs.push({ id: g.id, u: g.u });
      assert(n < 65535, 'CAPACITY');
      index.set(token, n);
    }
    return index.get(token);
  }
  const streams = plan.sheets.map((page) => pdf.stream(pageStream(page, assign)));
  const refs = Array.from(maps, ([k, { glyphs }]) => `/${k} ${fontBlock(pdf, k, glyphs, type)}`).join(' ');
  const resources = pdf.add(`<< /Font << ${refs} >> >>`);
  const pages = plan.sheets.map((sheet, i) => {
    const n = pdf.reserve();
    pdf.set(
      n,
      `<< /Type /Page /Parent ${tree} 0 R /MediaBox [0 0 ${WIDTH} ${HEIGHT}] /Resources ${resources} /Contents ${streams[i]} >>`,
    );
    return n;
  });
  const outlines = bookmarks(pdf, docs, plan, pages);
  pdf.set(
    tree,
    `<< /Type /Pages /Count ${pages.length} /Kids [${pages.map((n) => n + ' 0 R').join(' ')}] >>`,
  );
  pdf.set(
    catalog,
    `<< /Type /Catalog /Lang (ar-DZ) /Metadata ${xmp} /Pages ${tree} 0 R /OutputIntents [${intent}] /Outlines ${outlines} /ViewerPreferences << /Direction /R2L /DisplayDocTitle true >> >>`,
  );
  return pdf.finish();
}
