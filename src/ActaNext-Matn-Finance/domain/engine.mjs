import { agentData, bindMandates, textBlocker } from './mandates.mjs';
import {
  advancedRecipe,
  studioTransition,
  verifySnapshot,
  materialize,
  builtins,
  placeClause,
} from './studio.mjs';
import { finance } from './finance.mjs';
import W from './docx.cjs';
import {
  C,
  digits,
  createDoc,
  assess,
  shareError,
  catalog,
  reviewView,
  updateProjection,
  fraction,
  reportDiff,
  sellerKey,
} from './document.mjs';

// Synchronous domain logic shared by the authoritative Unix service and the optional local simulator.
export function engine({ shape, hex, canonical, digest, renderer, templateHash, encode }) {
  const fail = (code, message, detail = []) => {
    throw Object.assign(new Error(message), { code, detail, public: true });
  };
  const same = (a, b) => canonical(a) === canonical(b);
  function text(v, cap = 160, single = true) {
    if (
      typeof v !== 'string' ||
      v.length > cap ||
      /[\u0000-\u0008\u000b-\u001f\u007f\u202a-\u202e\u2066-\u2069\ufffe\uffff\ud800-\udfff]/u.test(v) ||
      (single && /[\n\t]/.test(v))
    )
      fail('INVALID_TEXT', 'راجع طول النص أو وجود محارف غير مسموحة.');
    return (single ? v.trim() : v).normalize('NFC');
  }
  const check = (cond, msg = 'بيانات غير صالحة.') => {
    if (!cond) fail('INVALID', msg);
  };
  function formData(input) {
    check(input && catalog.some((t) => t.id === input.type), 'اختر نوع العقار.');
    const f = { type: input.type };
    if (input.chosen) {
      check(
        typeof input.chosen === 'string' && /^st_[a-zA-Z0-9]{8,36}\.v\d{1,6}$/.test(input.chosen),
        'نسخة قالب غير صالحة.',
      );
      f.chosen = input.chosen;
    }
    for (const k of ['city', 'area', 'address', 'price', 'date', 'delivery', 'titleNo']) {
      const v = text(input[k] ?? '', k === 'address' ? 280 : 120);
      let c = C.valueCheck({
        kind: { date: 'date', delivery: 'date', area: 'area', price: 'money' }[k] || 'text',
        value: v,
      });
      f[k] = c.error ? v : c.value;
    }
    const person = (x, seller) => {
      check(x && ['person', 'organization'].includes(x.kind));
      const p = { name: text(x.name || ''), kind: x.kind };
      if (seller) p.share = digits(text(x.share || '', 22)).replaceAll(' ', '');
      if (x.agent != null || x.kind === 'organization') p.agent = agentData(p, x.agent, check, text);
      return p;
    };
    check(
      Array.isArray(input.sellers) && input.sellers.length > 0 && input.sellers.length <= 5,
      'أضف بائعًا واحدًا إلى خمسة بائعين.',
    );
    f.sellers = input.sellers.map((s) => person(s, true));
    f.buyer = person(input.buyer, false);
    return f;
  }
  function clean(cdm, prev, space, insertion = null) {
    if (!shape(cdm)) fail('INVALID_STRUCTURE', 'تعذّر قبول بنية الوثيقة. راجع الحقول والبنود.');
    let n = 0,
      o = 0;
    const d = JSON.parse(canonical(cdm));
    text(d.title.ar, 130);
    check(!('fr' in d.title));
    if (prev) {
      for (const k of ['templateVersionId', 'format', 'version', 'testOnly', 'ref', 'roles', 'assets'])
        if (!same(d[k], prev[k])) fail('BAD_METADATA', 'لا يمكن تغيير هوية الملف أو الأطراف من النص.');
      if (!same(d.edition ?? null, prev.edition ?? null)) fail('BAD_METADATA', 'بيانات إصدار القالب ثابتة.');
      const prot = prev.clauses.filter((c) => c.lock === 'protected');
      if (
        !same(prot, d.clauses.slice(-prot.length)) ||
        d.clauses.filter((c) => c.lock === 'protected').length !== prot.length
      )
        fail('LOCKED_CHANGE', 'لا يمكن حذف البند المحمي أو تغييره أو نقله.');
      const meta = (x) => x.fields.map(({ value, ...a }) => a);
      if (!same(meta(prev), meta(d))) fail('BAD_FIELDS', 'لا يُسمح بتغيير تعريفات حقول نموذج البيع.');
    }
    const previousSlots = new Map(
      prev?.clauses
        .flatMap((c) => c.variants.ar.runs)
        .filter((r) => r.type === 'fieldRef')
        .map((r) => [r.uid, r.key]),
    );
    const ids = new Set(d.fields.map((f) => f.id)),
      slots = new Set(),
      sections = new Set();
    check(ids.size === d.fields.length);
    for (const f of d.fields) {
      f.value = text(f.value, 400);
      const c = C.valueCheck(f);
      if (!c.error) f.value = c.value;
    }
    for (const c of d.clauses) {
      check(!sections.has(c.uid), 'معرّف بند مكرر.');
      sections.add(c.uid);
      check(!('fr' in c.variants));
      const original = prev?.clauses.find((x) => x.uid === c.uid);
      if (
        prev &&
        (original?.originVersionId ?? (insertion?.uid === c.uid ? insertion.origin : null)) !==
          c.originVersionId
      )
        fail('UNEXPECTED_ORIGIN', 'مصدر البند لا يطابق النموذج.');
      const v = c.variants.ar;
      text(v.title, 150);
      let len = 0,
        rs = [];
      for (const r of v.runs) {
        if (r.type === 'text') {
          r.text = text(r.text, 30000, false);
          len += r.text.length;
          if (!r.text) continue;
          let a = rs.at(-1);
          if (a?.type === 'text' && a.bold === r.bold) {
            a.text += r.text;
            continue;
          }
        } else {
          check(
            r.format === 'display' &&
              ids.has(r.key) &&
              !slots.has(r.uid) &&
              (!previousSlots.has(r.uid) || previousSlots.get(r.uid) === r.key),
            'حقل غير معروف أو موضع مكرّر.',
          );
          slots.add(r.uid);
          o++;
        }
        rs.push(r);
      }
      v.runs = rs;
      check(len <= 30000, 'البند طويل جدًا.');
      n += len;
    }
    check(o <= 2500 && n <= 250000, 'تجاوزت حدود حجم العقد.');
    for (const r of d.roles) {
      r.partyVersionId =
        'p.' + digest({ space, role: r.id, value: d.fields.find((f) => f.id === r.id).value }).slice(0, 35);
    }
    for (const share of d.assets[0].shares) {
      if (
        d.assets[0].shares.length > 1 &&
        d.fields.find((f) => f.id === 'share.' + share.roleId)?.value !==
          share.numerator + '/' + share.denominator
      )
        fail('SHARE_LOCK', 'لا تُعدّل الحصص الثابتة من النص.');
    }
    d.assets[0].assetVersionId =
      'a.' + digest({ space, asset: d.fields.filter((f) => f.assetId).map((f) => f.value) }).slice(0, 35);
    bindMandates(d, space, digest, check);
    check(shape(d));
    return d;
  }
  function handle({
    op,
    doc,
    base,
    space,
    ref,
    form,
    entries,
    clear = [],
    proofs = [],
    ordinal,
    sourceSha,
    expectedRenderer,
    checked = [],
    studio,
    cash,
    office,
    release,
    libraryId,
    afterUid = null,
  }) {
    if (op === 'finance') return finance(cash, { shape, digest, hex, encode });
    if (op === 'studioWrite') return studioTransition(studio, digest, templateHash);
    if (op === 'inspectRevision') {
      check(shape(doc) && digest(doc) === sourceSha, 'تعذّر مطابقة المراجعة.');
      const next = clean(doc, null, space);
      check(digest(next) === sourceSha, 'تغيّرت بيانات إسقاط المراجعة.');
      return { ok: true };
    }
    if (op === 'studioSample') return { recipe: advancedRecipe() };
    if (op === 'studioVerify') return { ok: verifySnapshot(release, office, digest, templateHash) };
    let insertion = null;
    if (op === 'meta')
      return {
        renderer,
        catalog,
        digests: catalog.map((t) => digest({ template: t, source: templateHash })),
      };
    if (op === 'form') return { form: formData(form) };
    if (op === 'render') {
      check(
        shape(doc) && renderer === expectedRenderer && digest(doc) === sourceSha,
        'توقفت المهمة: إصدار المولد أو بصمة المراجعة غير متطابقة.',
      );
      check(!assess(doc, proofs).errors.some(textBlocker), 'المراجعة غير جاهزة لإنتاج مسودة.');
      let bytes = W.make({ view: reviewView(doc), revision: ordinal });
      return { data: encode(bytes), sha: hex(bytes) };
    }
    if (op === 'read') return { validation: assess(doc, proofs, checked), sha: digest(doc) };
    if (op === 'create') {
      form = formData(form);
      let error = shareError(form.sellers);
      if (error) fail('SHARES', error);
      if (form.chosen) {
        check(
          release?.releaseId === form.chosen && release.kind === 'template' && release.state === 'published',
          'الإصدار المطلوب غير منشور في هذا المكتب.',
        );
        verifySnapshot(release, office, digest, templateHash);
        doc = materialize(release.recipe, form, ref, release);
      } else doc = createDoc(form, ref);
    }
    if (op === 'insertLibrary') {
      const standard = builtins.find((c) => c.releaseId === libraryId);
      if (!standard) {
        check(release?.releaseId === libraryId && release?.kind === 'clause', 'البند غير متاح.');
        verifySnapshot(release, office, digest, templateHash);
      }
      const result = placeClause(base, standard || release, form, afterUid);
      doc = result.doc;
      insertion = { uid: result.uid, origin: libraryId };
    }
    if (op === 'bind') {
      check(
        Array.isArray(entries) &&
          entries.length <= 2500 &&
          Array.isArray(clear) &&
          clear.every((k) => base.fields.some((f) => f.id === k)),
      );
      let os = base.clauses.flatMap((c) => c.variants.ar.runs).filter((x) => x.type === 'fieldRef');
      for (let e of entries)
        check(
          e &&
            typeof e.value === 'string' &&
            base.fields.some((f) => f.id === e.key) &&
            (!('occurrenceId' in e) || os.some((r) => r.uid === e.occurrenceId && r.key === e.key)),
          'الموضع لا يطابق الحقل المطلوب.',
        );
      const res = C.reconcile(base, entries, clear);
      if (!res.ok)
        fail(
          'CONFLICT',
          'قيم متعارضة أو غير صالحة؛ لم يتغيّر أي حقل.',
          res.conflicts.map((v) => v.key),
        );
      doc = res.doc;
    }
    if (op === 'restore') {
      check(digest(doc) === sourceSha);
      base = null;
    }
    const next = clean(doc, base, space, insertion);
    return {
      doc: next,
      ...(insertion ? { inserted: insertion.uid } : {}),
      sha: digest(next),
      validation: assess(next, proofs),
      form: updateProjection(form, next),
    };
  }

  return { handle, formData };
}
