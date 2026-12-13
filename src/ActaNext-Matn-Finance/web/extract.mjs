// Local, advisory conversion. Never serialize a dossier, an identifier, a field value or a rendered line
// into a library draft. Free text still needs human inspection; this is not anonymisation.
import { fieldValue, sellerKey, digits, C } from '../domain/document.mjs';
import { releaseById, tokens, lintRecipe } from '../domain/studio.mjs';
import { choiceValues } from '../domain/mandates.mjs';

const fold = (text) =>
  digits(text)
    .normalize('NFKC')
    .toLowerCase()
    .replace(/[إأآ]/g, 'ا')
    .replace(/[\u0640\u064b-\u065f\u0670\u200b-\u200f\u2060\ufeff\s]/gu, '');
function containsKnownValue(doc, text) {
  const body = fold(text);
  const literals = [doc.ref];
  for (const f of doc.fields) {
    if (!f.value || choiceValues(f.id)) continue;
    literals.push(f.value, fieldValue(f));
  }
  return literals.some((x) => {
    const value = fold(x);
    return value && body.includes(value);
  });
}

// Collapse a seller list only if it is the COMPLETE linked group, in order, with unchanged joiners.
// Never promote a reference to an individual seller into a reference to all owners by guessing.
function group(runs, start, count, withShares) {
  let at = start;
  const accept = (kind, value) => {
    const r = runs[at++];
    return r?.type === kind && r.bold === runs[start].bold && (kind === 'text' ? r.text : r.key) === value;
  };
  for (let i = 0; i < count; i++) {
    if (i && !accept('text', ' و')) return 0;
    if (!accept('fieldRef', sellerKey(i))) return 0;
    if (withShares && (!accept('text', ' بحصة ') || !accept('fieldRef', 'share.' + sellerKey(i)))) return 0;
  }
  return at - start;
}
export function outlineClause(doc, uid, type, studio) {
  const section = doc?.clauses.find((c) => c.uid === uid);
  if (!section || section.lock !== 'open') return { issue: 'لا يمكن اقتراح بند محمي أو غير متاح.' };
  const { title, runs } = section.variants.ar;
  const raw = title + '\0' + runs.map((r) => (r.type === 'text' ? r.text : '\0')).join('');
  if (containsKnownValue(doc, raw))
    return {
      issue:
        'يتضمن العنوان أو النص الحرّ قيمة مطابقة لبيانات الملف. استبدلها بحقل مرتبط، أو اكتب بندًا عامًا مستقلًا من الاستوديو.',
    };
  if (/[{}]|\*\*/u.test(raw))
    return {
      issue: 'لن نحوّل أقواسًا أو علامات تغليظ مكتوبة يدويًا إلى روابط. استعمل حقول المحرّر وأدوات تنسيقه.',
    };
  const sellerCount = doc.roles.filter((r) => r.role === 'seller').length;
  let text = '',
    bold = false,
    hasGroup = false;
  for (let i = 0; i < runs.length; i++) {
    const r = runs[i];
    if (bold !== !!r.bold) {
      bold = !bold;
      text += '**';
    }
    if (r.type === 'text') {
      text += r.text;
      continue;
    }
    let key = r.key;
    if (r.type !== 'fieldRef') return { issue: 'تعذّر فحص بنية البند.' };
    if (key === 'seller' && sellerCount) {
      const owners = sellerCount > 1 && group(runs, i, sellerCount, true);
      const n = owners || group(runs, i, sellerCount, false);
      if (!n) return { issue: 'قائمة البائعين ناقصة أو معدّلة. لا نعمّم اسم بائع منفرد على بقية الأطراف.' };
      i += n - 1;
      key = owners || (sellerCount === 1 && section.uid === 'parties') ? 'owners' : 'sellers';
      hasGroup = true;
    } else if (!Object.hasOwn(tokens, key) || ['owners', 'sellers'].includes(key)) {
      return {
        issue:
          'في البند حقل خاص بالقالب أو بالتمثيل أو بأحد البائعين. اكتب صيغة مستقلة بالحقول المشتركة من الاستوديو، دون نسخ القيم.',
      };
    }
    text += '{{' + key + '}}';
  }
  if (bold) text += '**';
  const source = releaseById(studio, section.originVersionId)?.recipe;
  const template = releaseById(studio, doc.templateVersionId)?.recipe;
  const original = template?.clauses?.find((c) => c.uid === uid);
  const labels = {
    parties: 'الأطراف',
    purpose: 'الأطراف',
    property: 'العقار',
    payment: 'الثمن',
    delivery: 'التسليم',
  };
  const recipe = {
    kind: 'clause',
    name: C.label(title),
    type,
    category: source?.category || (Object.hasOwn(labels, uid) ? labels[uid] : 'المراجعة'),
    when: source?.when || original?.when || (hasGroup ? (sellerCount > 1 ? 'joint' : 'single') : 'always'),
    text: text.trim(),
  };
  if (recipe.name.length > 90) return { issue: 'اختصر عنوان البند إلى 90 محرفًا أو أقلّ.' };
  const issues = lintRecipe(recipe);
  if (issues.length) return { issue: issues[0] };
  return { recipe };
}
