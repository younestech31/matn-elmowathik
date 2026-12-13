// Compare originals in memory only. Do not render an input as markup, invoke Word,
// unzip a document, trust a filename, or import user data into a dossier.
import { sha256 } from '@noble/hashes/sha2.js';
import { bytesToHex, utf8ToBytes } from '@noble/hashes/utils.js';
import { decode, verifier } from '../../tools/inspect-axf.mjs';
import rules from '../../fixtures/tariffs.json';
const sha = (v) => bytesToHex(sha256(typeof v === 'string' ? utf8ToBytes(v) : v));
const { compareWord, compareRegister, reconstruct } = verifier(rules, sha);
const message = (text, name = '') => {
  throw Object.assign(new Error(text), { local: true, filename: name });
};
export const cleanName = (x) => x.replace(/[\p{C}\u2028\u2029]/gu, '').slice(0, 145);
export const wordFile = (f) => /\.docx$/i.test(f.name);
export function validate(files) {
  if (!files.length || files.length > 12) message('اختر من ملف واحد إلى 12 ملفًا في كل فحص.');
  let sum = 0;
  for (const f of files) {
    if (!/\.(?:docx|json)$/i.test(f.name))
      message('الامتداد غير مدعوم. اختر تنزيلات JSON أو DOCX الأصلية فقط.', f.name);
    if (f.size === 0 || f.size > (wordFile(f) ? 6000000 : 24000000))
      message('الملف فارغ أو يتجاوز الحد المسموح به.', f.name);
    sum += f.size;
  }
  if (sum > 42000000) message('المجموع أكبر من 42 ميغابايت. افصل الفحص إلى دفعات مع السجل نفسه.');
}
function paperKey(ctx, bytes) {
  // A fixed marker in the plain OOXML store is only a hint to select a reconstruction.
  // The result depends on matching every original byte, not the marker or document name.
  const t = new TextDecoder().decode(bytes),
    id = t.match(/(?:FP|RC|RV)-[A-Z\d._-]{2,110}-\d{4}-\d{4,10}-\d{1,3}(?=<)/)?.[0];
  if (!id) throw Error('No marker');
  const n = Number(id.split('-').at(-1)),
    evt = ctx.entries[n - 1];
  if (!evt) throw Error('Unknown sequence');
  if (id === evt.data.receiptNo) return 'receipt:' + n;
  if (id === `FP-${ctx.office.toUpperCase()}-${ctx.ref}-${n}`) return 'card:' + n;
  throw Error('Unrecognized print');
}
export function demoFiles() {
  return JSON.parse(document.getElementById('sample').textContent).map(
    (f) => new File([Uint8Array.from(atob(f.source), (c) => c.charCodeAt(0))], f.name),
  );
}
async function bytesOf(file) {
  try {
    return new Uint8Array(await file.arrayBuffer());
  } catch {
    message('تعذّرت قراءة الملف. اختره من جهازك مرة أخرى.', file.name);
  }
}
export async function inspect(files, pin, example) {
  validate(files);
  if (pin && !/^[0-9a-f]{64}$/.test(pin)) message('تتكوّن بصمة آخر حركة من 64 رمزًا من 0 إلى 9 ومن a إلى f.');
  const words = [],
    registers = [],
    outputs = [],
    extras = [];
  let book = null,
    ledgerName = '';
  for (const f of files) {
    if (wordFile(f)) {
      words.push(f);
      continue;
    }
    const bytes = await bytesOf(f);
    let obj;
    try {
      obj = decode(new TextDecoder('utf-8', { fatal: true }).decode(bytes));
    } catch {
      message('صيغة JSON مختلفة عن التنزيل الأصلي. أعد تنزيل الملف من دون تعديل أو إعادة حفظ.', f.name);
    }
    if (obj?.schema === 'AXF-BUNDLE/1') {
      if (book) message('أضفت سجلّين. افحص كل ملف عقد على حدة مع مستنداته.', f.name);
      ledgerName = f.name;
      book = obj;
    } else if (Array.isArray(obj?.rows) && obj?.sums) extras.push({ name: f.name, data: obj });
    else message('ليست هذه حزمة حركات أو كشف تحصيل. استخدم زر «البيانات» في مالية الملف.', f.name);
  }
  if (!book) message('يلزم ملف بيانات واحد من «المالية» داخل العقد. لا يكفي كشف الدفتر أو مستند Word وحده.');
  let ctx;
  try {
    ctx = reconstruct(book);
  } catch {
    message(
      'لا يتطابق السجل مع بصمته أو حساباته. راجع المصدر ونسخة التعريفة قبل الاعتماد على أي مبلغ.',
      ledgerName,
    );
  }
  if (pin && book.ledger.last !== pin)
    message('بصمة آخر حركة لا تطابق المرجع المُدخل. راجع رقم الملف وتوقيت التصدير.', ledgerName);
  const unique = new Set();
  for (const { name, data } of extras) {
    if (unique.has(data.sha)) message('أضفت كشف التحصيل نفسه مرتين.', name);
    try {
      const r = compareRegister(ctx, data);
      registers.push({ ...r, from: data.from, to: data.to, method: data.method, sha256: data.sha });
    } catch {
      message(
        'الكشف لا يطابق السجل. اختر كشفًا لهذا المكتب يتضمن وصلًا واحدًا على الأقل من الملف، وتحقّق من المدة والمجاميع.',
        name,
      );
    }
    unique.add(data.sha);
  }
  for (const f of words) {
    const b = await bytesOf(f);
    let type, sha256;
    try {
      type = paperKey(ctx, b);
      sha256 = compareWord(ctx, type, b);
    } catch {
      message(
        'مستند Word لا يطابق النسخة التي يعيد السجل إنشاءها. تأكد من الملف والترتيب واستعمل التنزيل الأصلي دون إعادة حفظ.',
        f.name,
      );
    }
    if (unique.has(sha256)) message('أضفت المستند نفسه مرتين.', f.name);
    unique.add(sha256);
    outputs.push({ type, sha256 });
  }
  const { ledger, entries, ref } = book;
  // The downloadable report leaves out the selected file paths, free text, account
  // names, reasons, instrument identifiers, and unrelated rows from the statement.
  const report = {
    schema: 'AXF-CHECK/1',
    trainingOnly: true,
    example,
    consistency: true,
    signatureVerified: false,
    pinMatched: Boolean(pin),
    reference: ref,
    count: entries.length,
    last: ledger.last,
    bundle: book.sha,
    posted: !!ledger.posted,
    totalsMinor: ledger.posted ? ledger.balance.total : null,
    registers,
    outputs,
  };
  const events = entries.map(({ seq, kind, data: d }) => ({
    seq,
    kind,
    method: d.method,
    delta: d.delta,
    reference: d.receiptNo ?? d.calculation?.reference,
    partial: !!d.calculation && d.calculation.totalMinor === null,
  }));
  return { report, events };
}
