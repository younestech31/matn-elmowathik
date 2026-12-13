import { sha256 } from '@noble/hashes/sha2.js';
import { bytesToHex, utf8ToBytes } from '@noble/hashes/utils.js';
import { canonical } from '../../domain/canonical.cjs';
import { adjust, hex64, sumKeys } from '../../domain/flow.mjs';
import { trackNames } from '../../domain/flow-paper.mjs';
import { fmtDay } from '../common';
export const digest = (data) => bytesToHex(sha256(utf8ToBytes(canonical(data))));
export const bytesSha = (bytes) => bytesToHex(sha256(bytes));
export const asset = { flat: 'بيع شقة', land: 'بيع أرض', house: 'بيع منزل' };
export const stageTitles = {
  ready: 'جاهز للبدء',
  registration: 'التسجيل',
  publication: 'الشهر والنشر',
  worksheet: 'الإعداد الجبائي',
  done: 'مكتمل',
  stale: 'تغيّر الأساس',
  blocked: 'غير جاهز',
};
export const states = {
  todo: 'في الانتظار',
  filed: 'بانتظار الرد',
  returned: 'مرتجع',
  correction: 'طلب تصحيح',
  review: 'للمراجعة',
  verified: 'مؤكّد',
};
export const blocks = {
  approval: 'اعتماد العقد',
  proofs: 'استكمال الوثائق والتحقق',
  posting: 'ترحيل البطاقة',
  balance: 'تسوية الرصيد',
  pending: 'حسم المعلّق',
  future: 'حلول تاريخ التحرير',
};
export const title = (k) => trackNames[k]?.[0];
export const actTitles = {
  open: 'فتح دورة المتابعة',
  file: 'تدوين الإيداع',
  returned: 'تدوين الإرجاع',
  record: 'تدوين الردّ',
  draft: 'إحالة ورقة العمل',
  verify: 'تأكيد المراجعة',
  correct: 'طلب تصحيح',
  withdraw: 'إيقاف الدورة',
};
export const past = {
  open: 'فُتحت دورة المتابعة',
  file: 'دُوّن الإيداع',
  returned: 'سُجّل الإرجاع',
  record: 'سُجّل الردّ',
  draft: 'أُحيلت ورقة العمل',
  verify: 'تأكّدت المراجعة',
  correct: 'طُلب تصحيح',
  withdraw: 'أُوقفت الدورة',
};
export const icon = {
  registration: 'Landmark',
  chahr: 'Map',
  nrg: 'BookMarked',
  press: 'FileText',
  fiscal: 'Calculator',
  publication: 'LibraryBig',
};
export const pathOf = (k) =>
  k === 'registration' ? 'register' : k === 'fiscal' ? 'fiscal/situation-h' : 'publication';
export const onDuty = (x) => (x.state === 'review' ? 'reviewer' : 'writer');
export const canAct = (q, duty) =>
  !q.archived &&
  ((q.stage === 'ready' && duty === 'writer') ||
    (q.drift && duty === 'reviewer') ||
    q.jobInfo.some((x) => onDuty(x) === duty));
export const stamp = (d) => fmtDay(d, 'short');
export const timeTo = (d, t) =>
  d < t ? 'متأخر' : d === t ? 'اليوم' : d === adjust(t, 1) ? 'غدًا' : stamp(d);
export function todo(q, duty) {
  if (q.archived) return { text: 'الأرشيف', by: '', due: null };
  if (q.stage === 'ready') return { text: 'فتح الدورة', by: 'كاتب', due: null };
  if (q.stage === 'done') return { text: 'النسخ متاحة', by: '', due: null };
  if (q.stage === 'stale') return { text: 'مراجعة التغيّر', by: 'مراجع', due: null };
  if (q.stage === 'blocked') return { text: q.holds.map((x) => blocks[x]).join('، '), by: '', due: null };
  const x = q.jobInfo.find((j) => onDuty(j) === duty) || q.jobInfo[0];
  const word =
    x.state === 'todo' ? (x.track === 'fiscal' ? 'إعداد الورقة' : 'تدوين الإيداع') : states[x.state];
  return { text: title(x.track) + ' · ' + word, by: onDuty(x) === 'writer' ? 'كاتب' : 'مراجع', due: x.due };
}
export function priority(q, duty) {
  return [
    q.archived
      ? 8
      : q.drift
        ? 0
        : canAct(q, duty)
          ? 1
          : q.jobInfo.length
            ? 2
            : q.stage === 'ready'
              ? 3
              : q.stage === 'done'
                ? 4
                : 5,
    todo(q, duty).due || '9999',
    q.source.ref,
  ].join(':');
}
export function alerts(rows, user) {
  const list = [];
  for (const x of rows) {
    if (x.archived || x.source.office !== user.office) continue;
    const basic = { id: x.source.caseId, ref: x.source.ref };
    if (x.drift && user.duty === 'reviewer')
      list.push({ ...basic, desc: 'تغيّر أساس المتابعة', due: '', when: 'تنبيه', late: true });
    for (const task of x.jobInfo)
      if (onDuty(task) === user.duty && task.due <= adjust(x.today, 7))
        list.push({
          ...basic,
          desc: title(task.track) + ' · ' + states[task.state],
          due: task.due,
          when: timeTo(task.due, x.today),
          late: task.due < x.today,
        });
  }
  return list.sort((a, b) => a.due.localeCompare(b.due) || a.ref.localeCompare(b.ref));
}
export const checkThat = (ok) => {
  if (!ok)
    throw Object.assign(Error('لم تتطابق القراءة مع بيانات المكتب. حدّث البيانات.'), {
      status: 409,
      code: 'FLOW_CHECK',
    });
};
export function checkReport(r, who, query) {
  const { sha, ...body } = r;
  checkThat(
    r.schema === 'AXL-PERIOD/1' &&
      r.trainingOnly === true &&
      r.official === false &&
      !r.signature &&
      r.scope === 'assigned-only' &&
      r.office === who.office &&
      r.kind === query.kind &&
      r.from === query.from &&
      r.to === query.to &&
      digest(body) === sha &&
      r.count === r.rows.length,
  );
  for (const row of r.rows)
    checkThat(hex64(row.tip) && hex64(row.sourceSha) && row.day >= query.from && row.day <= query.to);
  if (r.kind === 'fiscal')
    for (const k of sumKeys)
      checkThat(String(r.rows.reduce((v, row) => v + BigInt(row.amounts[k]), 0n)) === r.totals[k]);
  else checkThat(r.totals === null);
  return r;
}
export function cleanError(e) {
  return e?.status || e?.public || e?.code === 'FLOW_CHECK'
    ? e.message
    : 'تعذّرت قراءة الطلب أو حفظه. راجع الاتصال والسجل قبل إعادة المحاولة.';
}
