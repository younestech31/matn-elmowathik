// All bytes stay local. Input filenames only select a format. We compare a
// fresh candidate against the exact bytes, never unpack or open supplied binaries.
import catalog from '../../fixtures/tariffs.json';
import { inspector, parse } from '../../domain/flow-check.mjs';
import { sha256 } from '@noble/hashes/sha2.js';
import { utf8ToBytes, bytesToHex } from '@noble/hashes/utils.js';
import { csv } from '../../domain/flow-paper.mjs';
import { workbook } from '../../../press/src/flow-sheet.mjs';
import { devicePrint } from '../../../press/src/flow-device.mjs';
import { zipSync } from '../../../press/src/flow-pack.mjs';
const hash = (x) => bytesToHex(sha256(typeof x === 'string' ? utf8ToBytes(x) : x));
const { replay, period, checkSheet, digest } = inspector(catalog, hash);
const demand = (ok, why) => {
  if (!ok) throw Object.assign(Error('No match'), { lab: why });
};
const equal = (a, b) => a.length === b.length && a.every((c, i) => c === b[i]);
export const ext = (f) => f.name.toLowerCase().split('.').at(-1);
export const names = {
  json: 'JSON',
  docx: 'Word',
  pdf: 'PDF',
  zip: 'ZIP',
  txt: 'TXT',
  csv: 'CSV',
  xlsx: 'Excel',
};
export const announce = Object.keys(names)
  .map((x) => '.' + x)
  .join(',');
export const failure = (e) =>
  e?.lab || 'لم تنجح المطابقة. اختر ملفات التجربة الأصلية دون تعديل، ومن يوم الاستخراج نفسه.';
export function limit(files) {
  demand(files.length <= 32, 'الحد 32 ملفًا. استعمل أداة سطر الأوامر للكشوف الأكبر.');
  demand(
    files.every((f) => f.name.includes('.') && Object.hasOwn(names, ext(f))),
    'اختر ملفات JSON والنسخ المذكورة في التعليمات فقط.',
  );
  demand(
    files.every((f) => f.size > 0 && f.size <= (ext(f) === 'json' ? 24000000 : 5000000)),
    'راجع الحجم: 24 ميغابايت لكل JSON و5 لكل نسخة أخرى. لا يُقبل ملف فارغ.',
  );
  demand(files.reduce((a, b) => a + b.size, 0) <= 32000000, 'حجم الدفعة يتجاوز 32 ميغابايت.');
}
export function example(id) {
  const entries = JSON.parse(document.getElementById('examples').textContent)[id];
  return entries.map((x) => {
    const b = Uint8Array.from(atob(x.data), (ch) => ch.charCodeAt(0));
    demand(hash(b) === x.sha, 'تغيّرت بيانات المثال.');
    return new File([b], x.name);
  });
}
export async function pack(id) {
  const files = {};
  for (const f of example(id)) files[f.name] = new Uint8Array(await f.arrayBuffer());
  return new Blob([zipSync(files, { level: 6, mtime: new Date(2026, 11, 12, 12, 0, 0) })], {
    type: 'application/zip',
  });
}
const desc = {
  log: 'سجل المتابعة',
  book: 'دفتر التحصيل',
  sheet: 'ورقة العمل',
  period: 'كشف الفترة',
  refs: 'مراجع المعاملة',
  work: 'ورقة الإعداد الجبائية',
};
export async function match(files, progress) {
  limit(files);
  const source = [],
    cash = [],
    sheets = [],
    registers = [],
    copies = [],
    seen = new Set();
  for (const file of files) {
    const b = new Uint8Array(await file.arrayBuffer());
    const fingerprint = hash(b);
    demand(!seen.has(fingerprint), 'هناك ملف مكرّر. احذف النسخة الزائدة.');
    seen.add(fingerprint);
    const entry = { b, sha: fingerprint, size: b.length, ext: ext(file), name: file.name };
    if (entry.ext !== 'json') {
      copies.push(entry);
      continue;
    }
    try {
      entry.data = parse(b);
    } catch {
      demand(false, 'تعذّرت قراءة JSON. استخدم التنزيل الأصلي من المكتب دون إعادة حفظه أو تغيير الترميز.');
    }
    const x = entry.data;
    if (x?.schema === 'AXL-FILE/1') {
      entry.type = 'log';
      source.push(entry);
    } else if (x?.schema === 'AXF-BUNDLE/1') {
      entry.type = 'book';
      cash.push(entry);
    } else if (x?.schema === 'AXL-PERIOD/1') {
      entry.type = 'period';
      registers.push(entry);
    } else if (x?.paper?.schema === 'AXL-WORK/1') {
      entry.type = 'sheet';
      sheets.push(entry);
    } else
      demand(
        false,
        'ملف JSON ليس من أنواع المتابعة المدعومة. لا تُدخل بيان الطباعة أو تقرير المطابقة بدل الأصل.',
      );
  }
  demand(
    source.length > 0 && source.length <= 12 && source.length === cash.length,
    'أضف لكل عقد زوجًا واحدًا: سجل المتابعة ودفتر التحصيل بصيغة JSON. الحد 12 عقدًا.',
  );
  demand(registers.length <= 1, 'اختر كشف فترة واحدًا فقط مع مصادره.');
  demand(source.length === 1 || registers.length === 1, 'للمقارنة بين عدة عقود أضف كشف الفترة المشترك.');
  demand(sheets.length <= source.length, 'عدد أوراق العمل أكبر من عدد العقود.');
  progress('مطابقة السلسلتين وإعادة حساب الأرصدة…');
  const items = [],
    office = source[0].data.source?.office,
    entries = [],
    add = (row, type, ref) =>
      entries.push({
        kind: type,
        ref,
        label: desc[type],
        format: row.ext,
        name: row.name,
        sha256: row.sha,
        bytes: row.size,
      });
  const used = new Set();
  for (const s of source) {
    const file = s.data;
    const books = cash.filter((v) => v.data.actId === file.source?.act && v.data.office === office);
    demand(
      books.length === 1 && !used.has(books[0]),
      'لا يتطابق معرّف العقد والمكتب بين السجلين أو تكرّر المصدر. لا تعتمد على الرقم الظاهر وحده.',
    );
    const b = books[0];
    used.add(b);
    let proof;
    try {
      proof = replay(file, b.data);
    } catch {
      demand(
        false,
        'لم يتطابق تاريخ المتابعة وأساس التحصيل. لا تخلط نسخة قبل العكس بنسخة بعده. تحقّق أيضًا من سلامة القيود والبصمات.',
      );
    }
    add(s, 'log', proof.ref);
    add(b, 'book', proof.ref);
    const docs = sheets.filter((v) => v.data.last === file.last);
    demand(docs.length <= 1, 'اختر ورقة عمل واحدة لكل عقد.');
    if (docs.length) {
      try {
        checkSheet(file, docs[0].data);
      } catch {
        demand(false, 'اختلفت ورقة العمل عن النسخة المراجَعة، أو لم تعد الدورة سارية.');
      }
      used.add(docs[0]);
      add(docs[0], 'sheet', proof.ref);
    }
    items.push({ file, proof, sheet: !!docs.length });
  }
  demand(
    sheets.every((s) => used.has(s)),
    'هناك ورقة عمل لا تخصّ رأس السجل الحالي.',
  );
  const r = registers[0]?.data;
  let summary = null;
  if (r) {
    try {
      summary = period(
        r,
        items.map((x) => x.file),
      );
    } catch {
      demand(
        false,
        'لم يتطابق الكشف مع المصادر. أضف أزواج السجلات لكل العقود في الكشف من اليوم والحالة نفسيهما.',
      );
    }
    add(registers[0], 'period', null);
  }
  const printed = new Set();
  for (const copy of copies) {
    const t = copy.ext;
    progress('مقارنة بايتات ' + names[t] + ' بالأصل المعاد توليده…');
    if (['xlsx', 'csv'].includes(t)) {
      demand(r, 'أضف كشف الفترة الأصلي بصيغة JSON قبل مطابقة CSV أو Excel.');
      demand(
        equal(copy.b, t === 'xlsx' ? workbook(r, digest) : utf8ToBytes(csv(r))),
        'لا تطابق نسخة ' + names[t] + ' كشف الفترة بايتًا ببايت.',
      );
      add(copy, 'period', null);
      continue;
    }
    demand(
      items.length === 1,
      'قارن النسخ المطبوعة لعقد واحد في كل مرة. يمكن مطابقة جداول الفترة بعدة عقود.',
    );
    const { file, proof } = items[0];
    const kinds = proof.reviewed ? ['work', 'refs'] : proof.stage === 'worksheet' ? ['refs'] : [];
    demand(kinds.length, 'هذه الحالة لا تتيح نسخة مطبوعة سارية. افحص السجلين وحدهما لقراءة التاريخ.');
    demand(
      !['zip', 'pdf'].includes(t) || typeof WebAssembly !== 'undefined',
      'يتطلّب فحص PDF والحزمة محرّك تنضيد. افتح الأداة في متصفح مستقل أو أزِل هاتين النسختين.',
    );
    let found = '';
    for (const k of kinds) {
      if (printed.has(k + t)) continue;
      const got = await devicePrint(file, k, String(file.seq), t, digest);
      if (got.size === copy.size && equal(copy.b, new Uint8Array(await got.arrayBuffer()))) {
        found = k;
        break;
      }
    }
    demand(
      found,
      'لا تطابق نسخة ' +
        names[t] +
        ' الإخراج المعاد توليده لهذا القيد. الحزمة المقبولة هنا هي حزمة الطباعة الأصلية فقط.',
    );
    printed.add(found + t);
    add(copy, found, proof.ref);
  }
  demand(entries.length === files.length, 'لم تُفحص كل الملفات.');
  return { items, period: r, summary, entries, office };
}
export function resultFor(x, mode, anchor) {
  return {
    schema: 'AXL-VIEW/1',
    trainingOnly: true,
    source: mode ? 'embedded-training-' + mode : 'user-selected',
    consistency: true,
    scope: 'supplied-only',
    signatureVerified: false,
    pdfaChecked: false,
    journals: x.items.map((z) => ({ ...z.proof, workSheetCompared: z.sheet })),
    period: x.summary,
    inputs: x.entries.map(({ name, label, ...r }) => r),
    additionalComparison: anchor,
  };
}
