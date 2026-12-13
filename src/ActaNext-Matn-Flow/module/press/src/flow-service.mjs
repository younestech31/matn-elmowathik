import { nodeType } from '../tools/node-type.mjs';
import { produce } from './flow-render.mjs';
import { check } from '../../office/domain/amount.mjs';
// Runs only in the private domain worker. No client-supplied source or path.
let fonts;
export function service(info, digest) {
  const { file, kind, num, extension } = info;
  check(
    ['work', 'refs'].includes(kind) && ['docx', 'pdf', 'zip', 'txt'].includes(extension),
    'FLOW_INPUT',
    'صيغة إخراج غير مدعومة.',
  );
  try {
    const type = ['pdf', 'zip'].includes(extension) ? (fonts ||= nodeType()) : null;
    const value = produce(file, kind, num, digest, type, extension);
    return { binary: { ...value, data: Buffer.from(value.data).toString('base64') } };
  } catch (e) {
    if (e.public) throw e;
    check(false, 'FLOW_PRINT', 'تعذّر إعداد هذه النسخة. جرّب ملف Word وحقّق من الحروف.');
  }
}
