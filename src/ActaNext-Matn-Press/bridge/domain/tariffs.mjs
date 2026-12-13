import { minor, bounded, fromDzd, check, moneyWords } from './amount.mjs';
export const validDay = (s) => {
  if (typeof s !== 'string' || !/^\d{4}-\d\d-\d\d$/.test(s) || s < '0001-01-01') return false;
  const day = new Date(s + 'T00:00:00Z');
  return Number.isFinite(+day) && day.toISOString().slice(0, 10) === s;
};
export const exact = (obj, required, optional = []) =>
  obj &&
  typeof obj === 'object' &&
  !Array.isArray(obj) &&
  required.every((k) => Object.hasOwn(obj, k)) &&
  Object.keys(obj).every((k) => [...required, ...optional].includes(k));
const valid = (ok) => check(ok, 'BAD_TARIFF', 'تعريف التعريفة التدريبية غير صالح أو يحتوي تبعية غير متاحة.');
const bps = (n) => Number.isInteger(n) && n >= 0 && n <= 10000;
const round = (n) => (n + 5000n) / 10000n;
const overlap = (a, b) =>
  a.validFrom < b.validTo && a.validTo > b.validFrom && a.scheme === b.scheme && a.typeId === b.typeId;
function verifyRule(r) {
  valid(
    exact(r, [
      'id',
      'typeId',
      'reference',
      'scope',
      'scheme',
      'validFrom',
      'validTo',
      'currency',
      'rounding',
      'lines',
    ]),
  );
  valid(
    r.scope === 'training-only' &&
      r.typeId === 'sale.v1' &&
      r.currency === 'DZD' &&
      r.rounding === 'half-up-line' &&
      ['lab', 'study'].includes(r.scheme),
  );
  valid(
    typeof r.id === 'string' &&
      /^[a-z][a-z0-9.-]{1,37}$/.test(r.id) &&
      typeof r.reference === 'string' &&
      /^[A-Z][A-Z0-9.-]{1,40}$/.test(r.reference),
  );
  valid(
    validDay(r.validFrom) &&
      validDay(r.validTo) &&
      r.validFrom < r.validTo &&
      Array.isArray(r.lines) &&
      r.lines.length === 6,
  );
  const types = {
    fee: ['percent', 'progressive'],
    tva: ['percent'],
    stamp: ['flat'],
    publication: ['percent'],
    registration: ['percent'],
    unit: ['units'],
  };
  const known = new Set(['price']);
  for (const line of r.lines) {
    valid(line && typeof line === 'object' && !Array.isArray(line) && typeof line.code === 'string');
    const { op, code, basis, tiers } = line;
    valid(Object.hasOwn(types, code) && types[code].includes(op) && !known.has(code));
    valid(
      line.ref === r.reference + '#' + code &&
        line.bucket === (['fee', 'unit'].includes(code) ? 'office' : 'third'),
    );
    valid(
      exact(line.label, ['ar', 'fr']) &&
        Object.values(line.label).every(
          (s) => typeof s === 'string' && s.trim() && s.length <= 60 && !/[\p{C}]/u.test(s),
        ),
    );
    const keys = ['op', 'code', 'ref', 'label', 'bucket'];
    if (op === 'flat') {
      valid(exact(line, [...keys, 'amount']));
      minor(line.amount);
    } else if (op === 'units') {
      valid(exact(line, [...keys, 'price']));
      if (line.price !== null) valid(minor(line.price) > 0n);
      if (r.scheme === 'study') valid(line.price === null);
    } else {
      valid(exact(line, [...keys, 'basis', op === 'percent' ? 'bps' : 'tiers'], ['floor', 'cap']));
      valid(known.has(basis) && basis === (code === 'tva' ? 'fee' : 'price'));
      if ('floor' in line) minor(line.floor);
      if ('cap' in line) valid(minor(line.cap) >= minor(line.floor || '0'));
      if (op === 'percent') valid(bps(line.bps));
      else {
        valid(Array.isArray(tiers) && tiers.length >= 2 && tiers.length <= 10);
        let prev = 0n;
        tiers.forEach((tier, i) => {
          valid(exact(tier, ['to', 'bps']) && bps(tier.bps));
          const { to } = tier;
          if (i === tiers.length - 1) valid(to === null);
          else {
            valid(minor(to) > prev);
            prev = minor(to);
          }
        });
      }
    }
    known.add(code);
  }
}
export function compileCatalog(rules, digest) {
  valid(Array.isArray(rules) && rules.length > 0 && rules.length <= 32);
  return rules.map((spec, i) => {
    verifyRule(spec);
    const others = rules.slice(0, i);
    valid(!others.some((r) => r.id === spec.id || r.reference === spec.reference));
    check(
      !others.some((r) => overlap(r, spec)),
      'RULE_OVERLAP',
      'توجد تعريفتان متداخلتان للتاريخ والصنف نفسيهما.',
    );
    return { spec, sha: digest(spec) };
  });
}
export function verified(catalog, digest) {
  const result = compileCatalog(
    catalog.map((x) => x.spec),
    digest,
  );
  valid(catalog.every((c, i) => result[i].sha === c.sha));
  return result;
}
export function choose(catalog, typeId, scheme, day) {
  check(validDay(day), 'BASIS_DATE', 'أكمل تاريخ التحرير في مراجعة العقد أولًا.');
  const matches = catalog.filter(
    ({ spec: r }) => r.scheme === scheme && typeId === r.typeId && day >= r.validFrom && day < r.validTo,
  );
  check(
    matches.length === 1,
    matches.length ? 'RULE_OVERLAP' : 'NO_RULE',
    'لا توجد تعريفة تدريب وحيدة لهذا النوع وتاريخ التحرير.',
  );
  return matches[0];
}
function compute(l, values, units) {
  const { op, basis } = l;
  let raw;
  const steps = [];
  if (op === 'flat') raw = minor(l.amount);
  else if (op === 'units') raw = l.price === null ? null : minor(l.price) * BigInt(units);
  else if (op === 'percent') raw = round(values[basis] * BigInt(l.bps));
  else {
    // Progressive marginal brackets: round exactly once at the end of the line.
    let left = values[basis],
      start = 0n,
      n = 0n;
    for (const t of l.tiers) {
      const width = t.to === null ? left : minor(t.to) - start;
      const take = width < left ? width : left;
      steps.push({ sliceMinor: bounded(take), bps: t.bps });
      n += take * BigInt(t.bps);
      start += take;
      left -= take;
      if (left === 0n) break;
    }
    raw = round(n);
  }
  let amount = raw,
    limit = null;
  if ('floor' in l && amount < minor(l.floor)) {
    amount = minor(l.floor);
    limit = 'floor';
  }
  if ('cap' in l && amount > minor(l.cap)) {
    amount = minor(l.cap);
    limit = 'cap';
  }
  values[l.code] = amount;
  return {
    ...l,
    basisMinor: basis ? bounded(values[basis]) : null,
    units: op === 'units' ? units : null,
    steps,
    roundedMinor: raw === null ? null : bounded(raw),
    limit,
    amountMinor: amount === null ? null : bounded(amount),
  };
}
export function calculate({
  catalog,
  typeId,
  actId,
  revisionId,
  contentSha256,
  ordinal,
  price,
  date,
  scheme,
  units,
}) {
  check(
    ['lab', 'study'].includes(scheme) &&
      Number.isInteger(units) &&
      units >= 1 &&
      units <= (scheme === 'study' ? 1 : 50),
    'BAD_UNITS',
    'أدخل من 1 إلى 50 وحدة في التدريب. مثال الدراسة بوحدة واحدة فقط.',
  );
  check(
    typeof price === 'string' &&
      /^[1-9]\d{0,12}(\.\d{1,2})?$|^0\.\d{1,2}$/.test(price) &&
      minor(fromDzd(price)) > 0n,
    'BASIS_PRICE',
    'يلزم ثمن بيع صحيح وأكبر من صفر في المراجعة المحفوظة.',
  );
  const { spec, sha } = choose(catalog, typeId, scheme, date);
  const basisMinor = fromDzd(price),
    values = { price: minor(basisMinor) };
  const lines = spec.lines.map((l) => compute(l, values, units));
  const sums = { office: 0n, third: 0n },
    missing = [];
  for (const l of lines) {
    if (l.amountMinor === null) missing.push(l.code + '.price');
    else sums[l.bucket] += minor(l.amountMinor);
  }
  const subtotalMinor = bounded(sums.office + sums.third),
    totalMinor = missing.length ? null : subtotalMinor;
  return {
    schema: 'AXF/1',
    trainingOnly: true,
    currency: 'DZD',
    typeId,
    actId,
    revisionId,
    contentSha256,
    ordinal,
    fieldId: 'price',
    basisMinor,
    basisWords: moneyWords(basisMinor),
    effectiveDate: date,
    scheme,
    units,
    rulesId: spec.id,
    ruleSha: sha,
    reference: spec.reference,
    validFrom: spec.validFrom,
    validTo: spec.validTo,
    rounding: spec.rounding,
    lines,
    subtotalMinor,
    totalMinor,
    missing,
    officeMinor: bounded(sums.office),
    thirdMinor: bounded(sums.third),
    words: totalMinor === null ? null : moneyWords(totalMinor),
  };
}
