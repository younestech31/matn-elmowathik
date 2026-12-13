import { sha, utf8, textOf, printJson, clean, pack64, key, need } from '../core/base.mjs';
import { segments } from '../core/search.mjs';
export const dictionary = {
  queued: ['في الطابور', 'En attente', 'clock'],
  failed: ['تعذّرت القراءة', 'Échec', 'alert'],
  draft: ['مسودة', 'Brouillon', 'pen'],
  review: ['قيد المراجعة', 'En révision', 'clock'],
  approved: ['مُعتمد', 'Validé', 'seal'],
  returned: ['مُعاد للتصحيح', 'À corriger', 'undo'],
  held: ['مستبعد', 'Mis à part', 'pause'],
  stale: ['مصدر سابق', 'Source périmée', 'history'],
};
export const languages = { 'ara+fra': 'العربية والفرنسية', ara: 'العربية', fra: 'الفرنسية' };
export const roles = {
  writer: 'كاتب العقود',
  reviewer: 'مراجع مستقل',
  reader: 'قارئ',
  worker: 'محرّك القراءة',
};
export const officeName = (id) => (id === 'oran' ? 'مكتب وهران' : 'مكتب تلمسان');
export const types = {
  property: 'وصف العقار',
  deposit: 'إيداع',
  money: 'تسوية مالية',
  notice: 'مراسلة',
  other: 'وثيقة أخرى',
};
export const origins = {
  sample: 'عينة تدريبية',
  scan: 'مسح محلي',
  evidence: 'مرفق من الملف',
  refs: 'مراجع المتابعة',
  work: 'ورقة إعداد جبائية',
};
export const operations = {
  add: 'حفظ الأصل وطلب القراءة',
  read: 'استخراج النص الآلي',
  fail: 'تعذّرت القراءة',
  submit: 'إحالة النص إلى المراجع',
  approve: 'اعتماد نص الفهرس',
  return: 'إعادة للتصحيح',
  hold: 'استبعاد من البحث',
  restore: 'إعادة إلى الفهرس',
  retry: 'إعادة القراءة',
  reopen: 'فتح للتصحيح',
  cancel: 'إلغاء القراءة',
};
export const choices = {
  submit: 'مقابلة وإحالة',
  approve: 'اعتماد النص',
  return: 'إعادة للكاتب',
  reopen: 'إعادة فتح النص',
  hold: 'استبعاد من البحث',
  restore: 'رفع الاستبعاد',
  retry: 'إعادة القراءة',
  cancel: 'إلغاء القراءة',
};
export const labels = { reference: 'مرجع', area: 'مساحة', date: 'تاريخ', money: 'مبلغ', other: 'رقم' };
export const how = {
  approve: 'اعتماد نص الفهرس للمراجعة الداخلية، لا يصادق على الوثيقة ولا يوقّع العقد.',
  return: 'سيرى الكاتب سبب الإعادة مع آخر نص. لن يُمحى تاريخ الإحالات.',
  hold: 'يخرج العنوان والمحتوى من نتائج البحث. يظل الأصل والتاريخ متاحين للمكلّفين في قائمة الوثائق.',
  restore: 'لا يُستعاد أي اعتماد سابق تلقائيًا. يعاد النص للتصحيح أو تظهر حالة القراءة المتعثّرة.',
  reopen: 'يزول اعتماد النص الحالي ويعود للكاتب. يظلّ الاعتماد السابق في السجل.',
  retry: 'تبدأ قراءة جديدة من بايتات الأصل. يبقى النص السابق في السجل ويخرج من الفهرس الحالي.',
  cancel: 'تغلق مهمة القراءة هذه. يبقى الأصل ويمكن للكاتب إعادة المحاولة ضمن حدود التدريب.',
};
export const errors = {
  ARC_INTERRUPTED: 'أُلغيت المهمة أو انقطعت محاولاتها.',
  ARC_DECODE: 'تعذّر فك الملف. جرّب صورة مسطّحة أو PDF جديدًا.',
  ARC_PIXELS: 'أبعاد الصورة خارج حدود المختبر.',
  ARC_ENGINE: 'تعذّرت قراءة الصفحة بهذه الإعدادات.',
  ARC_MEMORY: 'حجم المعاينات أو الذاكرة غير كافٍ.',
  ARC_MODEL: 'تعذّر تحميل لغات القراءة.',
  ARC_DENSE: 'النص أو المعاينات يتجاوزان السعة.',
  ARC_DENIED: 'تغيّر التكليف أو حالة الملف أو المصدر.',
  ARC_PAGES: 'يُقبل PDF من صفحة إلى خمس صفحات.',
  ARC_TIMEOUT: 'انتهت مهلة القراءة.',
  ARC_PROTECTED: 'رُفض الملف بسبب الحماية أو مرفقات أو عناصر غير مدعومة.',
  ARC_UNSUPPORTED: 'القراءة المحلية غير متاحة هنا. جرّب نسخة الملف الكاملة بمتصفح حديث.',
};
export const byteLabel = (n) =>
  n >= 1000000 ? (n / 1000000).toFixed(2) + ' م.ب' : Math.max(1, Math.round(n / 1000)) + ' ك.ب';
export const plural = (n, one, two, multi, single) =>
  n === 1 ? one : n === 2 ? two : n + ' ' + (n > 2 && n <= 10 ? multi : single);
export const documents = (n) => plural(n, 'وثيقة واحدة', 'وثيقتان', 'وثائق', 'وثيقة');
export const pageLabel = (n) => plural(n, 'صفحة واحدة', 'صفحتان', 'صفحات', 'صفحة');
export const compactTime = (at) =>
  new Intl.DateTimeFormat('ar-DZ-u-nu-latn', {
    timeZone: 'Africa/Algiers',
    dateStyle: 'medium',
    timeStyle: 'short',
    hourCycle: 'h23',
  }).format(new Date(at));
export const prettyState = (item) => (item?.stale ? 'stale' : item?.state || 'queued');
export const assignment = (c, duty) =>
  !!(
    c &&
    !c.stale &&
    (duty === 'writer'
      ? ['draft', 'returned', 'failed'].includes(c.state)
      : duty === 'reviewer' && c.state === 'review')
  );
export const slotName = (k) =>
  ({ sellerId: 'هوية البائع', buyerId: 'هوية المشتري', plan: 'المخطط', title: 'سند الملكية' })[k] ||
  (k.startsWith('mandate.') ? 'وكالة ' : 'سجل ') +
    (k.includes('buyer') ? 'المشتري' : 'البائع' + (k.endsWith('2') ? ' الثاني' : ''));
export const short = (s, n = 12) => (s ? s.slice(0, n) + '…' + s.slice(-6) : '—');
export const rawLine = (p) => p.map((w) => w[0]).join(' ');
export function pickup(items) {
  return items.find((c) => c.source?.key === 'jasmine') || items[0];
}
export const docName = (m) => 'AXR-' + m.office + '-' + m.ref + '-' + m.sha.slice(0, 12);
export function download(value, type, name) {
  const a = document.createElement('a');
  let url = URL.createObjectURL(new Blob([value], { type }));
  a.href = url;
  a.download = name;
  a.rel = 'noopener';
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 45000);
}
export function report(record, v) {
  const m = record.meta;
  let lines = [
    'مَتْن   /   ActaNext · ARCHIVE',
    'ورقة فهرسة تدريبية | Fiche d’indexation simulée',
    'ليست سندًا أو تصديقًا · Sans valeur juridique',
    '',
    'العنوان · Intitulé : ' + m.title,
    'المكتب / الملف · Dossier : ' + m.office + ' / ' + m.ref,
    'حالة النص · Texte : ' + dictionary[v.state].slice(0, 2).join(' / '),
    'SHA-256 original : ' + m.sha,
    'Dernière entrée : ' + v.tip,
    'OCR : ' + v.result.engine,
    'المقارنة بالصورة ضرورية · Comparer à l’image.',
  ];
  v.texts.forEach((s, i) =>
    lines.push(
      '',
      '════ ' + (i + 1) + ' / ' + v.texts.length + ' ════',
      '',
      'نص الفهرس الحالي · Texte indexé',
      s || '—',
      '',
      'قراءة المحرّك · Lecture brute',
      v.raw[i] || '—',
    ),
  );
  return lines.join('\n') + '\n';
}
function safeCSV(s) {
  s = String(s);
  return '"' + (/^[\s\uFEFF]*[=+@\-]/.test(s) ? "'" : '') + s.replaceAll('"', '""') + '"';
}
export function register(items) {
  const values = [
    [
      'المكتب / Bureau',
      'الملف / Réf.',
      'العنوان / Intitulé',
      'الصنف / Nature',
      'اللغة / Langue',
      'حالة النص / État',
      'عدد الصفحات / Pages',
      'Bytes',
      'SHA-256 original',
      'آخر قيد / UTC',
      'Usage',
    ],
    ...items.map((c) => [
      c.office,
      c.ref,
      c.title,
      types[c.kind],
      c.settings.lang,
      dictionary[prettyState(c)].slice(0, 2).join(' / '),
      c.count,
      c.bytes,
      c.sha,
      c.at,
      'تدريب / Simulation',
    ]),
  ];
  return '\uFEFF' + values.map((x) => x.map(safeCSV).join(';')).join('\r\n') + '\r\n';
}
export function followList(folders) {
  return (
    '\uFEFF' +
    [
      ['الملف / Dossier', 'الوصف / Adresse', 'المطلوب / Manque', 'Usage'],
      ...folders.map((f) => [f.ref, f.address, f.missing.map(slotName).join(' + '), 'تدريب / Simulation']),
    ]
      .map((x) => x.map(safeCSV).join(';'))
      .join('\r\n') +
    '\r\n'
  );
}
export const reminder = (f) =>
  [
    'تذكير داخلي • Rappel interne',
    f.ref,
    'استكمال ملف الإيداع · Pièces à compléter',
    ...f.missing.map((k) => '• ' + slotName(k)),
    '',
    'للتدريب فقط. يرجى مراجعة قائمة الإيداع الأصلية.',
    'Simulation. Contrôler la liste du dossier.',
    '',
  ].join('\n');
export const splitDelta = (base, next) => {
  if (base === next) return null;
  const a = Array.from(base),
    b = Array.from(next);
  let i = 0,
    j = 0;
  while (i < a.length && i < b.length && a[i] === b[i]) i++;
  while (j < a.length - i && j < b.length - i && a[a.length - 1 - j] === b[b.length - 1 - j]) j++;
  // Expand to whole words where possible (17/27, not just the leading digit).
  while (i > 0 && !/\s/u.test(b[i - 1])) i--;
  while (j > 0 && !/\s/u.test(b[b.length - j])) j--;
  return {
    prev: a.slice(i, a.length - j).join(''),
    next: b.slice(i, b.length - j).join(''),
    front: b.slice(0, i).join(''),
    end: b.slice(b.length - j).join(''),
  };
};
export function describe(v) {
  const changes = [];
  for (let page = 0; page < v.texts.length; page++) {
    const source = v.raw[page].split('\n'),
      target = v.texts[page].split('\n');
    for (let i = 0; i < Math.max(source.length, target.length); i++) {
      const d = splitDelta(source[i] || '', target[i] || '');
      if (d) changes.push({ ...d, page, i });
    }
  }
  return changes;
}
