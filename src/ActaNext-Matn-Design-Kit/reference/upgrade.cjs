/* A one-way, deterministic Matn v1 -> proposed CDM v2 migration for portable projects.
   Only public fictional fixtures are supplied. It does not read a remote application. */
'use strict';
const fs = require('node:fs');
const C = require('./v1/core.js');
const { createHash } = require('node:crypto');
const reject = (message) => {
  throw Error(message);
};
function upgrade(payload) {
  const input = C.importProject(payload);
  // Keep each reference an atom. Never parse the value as markup, infer a party by
  // display name, or generate a French translation during import.
  let occurrence = 0;
  const clauses = input.sections.map((sec) => {
    if (
      /[\[\]{}]/.test(sec.text.replace(/\{\{[A-Za-z][A-Za-z0-9_.-]{0,79}\}\}/g, '')) ||
      /[\[\]{}]/.test(sec.title)
    )
      reject('UNSUPPORTED_MARKUP');
    if ((sec.text.match(/\*\*/g) || []).length % 2) reject('UNBALANCED_MARKUP');
    const runs = C.marked(input, sec).map((r) =>
      r.key
        ? {
            type: 'fieldRef',
            uid: 'occ.' + ++occurrence,
            key: r.key,
            bold: r.bold,
            format: 'display',
          }
        : { type: 'text', text: r.text, bold: r.bold },
    );
    return {
      uid: sec.id,
      originVersionId: null,
      lock: 'open',
      align: sec.align,
      variants: { ar: { title: sec.title, runs } },
    };
  });
  const next = {
    format: 'actanext.cdm',
    version: 2,
    ref: input.ref,
    title: { ar: input.title },
    testOnly: input.sample,
    templateVersionId: null,
    roles: [],
    assets: [],
    fields: input.fields.map((f) => {
      const { label, ...other } = f;
      return { ...other, labels: { ar: label }, roleId: null, assetId: null };
    }),
    clauses,
  };
  semanticCheck(next);
  return next;
}
// Semantic checks supplement the structural schema. These are not legal checks.
function semanticCheck(cdm) {
  const unique = (arr, k) => {
    const s = new Set();
    for (const x of arr) {
      if (s.has(x[k])) reject('DUPLICATE_ID');
      s.add(x[k]);
    }
    return s;
  };
  const roles = unique(cdm.roles, 'id'),
    ids = unique(cdm.fields, 'id');
  unique(cdm.clauses, 'uid');
  const assets = unique(cdm.assets, 'id');
  unique(cdm.assets, 'assetVersionId');
  const links = new Map(cdm.roles.map((r) => [r.id, r.representsRoleId]));
  for (const role of cdm.roles) {
    if (
      role.capacity === 'self' &&
      (role.representsRoleId !== null || role.mandateVersionId !== null)
    )
      reject('UNEXPECTED_MANDATE');
    if (
      ['representative', 'guardian'].includes(role.capacity) &&
      (!role.representsRoleId || !role.mandateVersionId)
    )
      reject('INCOMPLETE_MANDATE');
    let p = role.id;
    const seen = new Set();
    while (p !== null) {
      if (!roles.has(p)) reject('MISSING_ROLE');
      if (seen.has(p)) reject('ROLE_CYCLE');
      seen.add(p);
      p = links.get(p);
    }
  }
  for (const asset of cdm.assets) {
    unique(asset.shares, 'roleId');
    let n = 0n,
      den = 1n;
    for (const share of asset.shares) {
      if (!roles.has(share.roleId)) reject('MISSING_ROLE');
      const a = BigInt(share.numerator),
        b = BigInt(share.denominator);
      if (a < 1n || b < 1n || a > b) reject('INVALID_SHARE');
      n = n * b + den * a;
      den *= b;
      if (n > den) reject('EXCESS_SHARE');
    }
    // Demonstrator covers a single declared bundle of interest. Do not assume all
    // offices or instruments require complete coverage or have these legal semantics.
    if (asset.scope === 'whole' && n !== den) reject('INCOMPLETE_SHARES');
  }
  for (const f of cdm.fields) {
    if (f.roleId !== null && !roles.has(f.roleId)) reject('MISSING_ROLE');
    if (f.assetId !== null && !assets.has(f.assetId)) reject('MISSING_ASSET');
    if (f.assetId !== null && f.roleId !== null) reject('AMBIGUOUS_SOURCE');
  }
  const localeCount = { ar: 0, fr: 0 };
  const occ = new Set();
  for (const c of cdm.clauses) {
    if (c.lock === 'protected' && !c.originVersionId) reject('MISSING_ORIGIN');
    for (const [language, block] of Object.entries(c.variants))
      for (const r of block.runs) {
        if (r.type === 'fieldRef') {
          if (++localeCount[language] > 2500) reject('OCCURRENCE_LIMIT');
          if (!ids.has(r.key)) reject('UNBOUND_FIELD');
          if (occ.has(r.uid)) reject('DUPLICATE_OCCURRENCE');
          occ.add(r.uid);
          if (r.format !== 'display' && cdm.fields.find((x) => x.id === r.key).kind !== 'money')
            reject('FORMAT_KIND');
        }
      }
  }
  if (occ.size > 5000) reject('OCCURRENCE_LIMIT');
  return true;
}
// Read only the supported Arabic Matn v1 presentation subset. No legal export.
function arabicProjection(cdm) {
  semanticCheck(cdm);
  const dict = new Map(cdm.fields.map((x) => [x.id, x]));
  const sections = cdm.clauses.map((c, i) => {
    const { title, runs } = c.variants.ar;
    const parts = runs.map((r) => {
      if (r.type === 'text') return { text: r.text, bold: r.bold };
      if (r.format !== 'display') reject('UNSUPPORTED_FORMAT');
      const f = dict.get(r.key),
        v = { ...f, label: f.labels.ar };
      return {
        text: C.norm(v.value) ? C.format(v) : v.required ? '[' + v.label + ']' : '—',
        key: r.key,
        bold: r.bold,
      };
    });
    return { id: c.uid, head: C.prefix(i) + ' · ' + title, title, align: c.align, runs: parts };
  });
  return {
    title: cdm.title.ar,
    ref: cdm.ref,
    sample: cdm.testOnly,
    notice: C.notice({ sample: cdm.testOnly }),
    sections,
  };
}
// This diagnostic hash identifies the file, not a signature or a canonical revision digest.
const fileHash = (bytes) => createHash('sha256').update(bytes).digest('hex');
function report(project) {
  const before = C.importProject(project),
    cdm = upgrade(project),
    a = C.assess(before);
  return {
    version: cdm.version,
    clauses: cdm.clauses.length,
    fields: cdm.fields.length,
    slots: a.spots.length,
    sourceErrors: a.errors.length,
    sameArabicRuns: JSON.stringify(C.render(before)) === JSON.stringify(arabicProjection(cdm)),
    requiresReview: [
      'MISSING_TEMPLATE_APPROVAL',
      'ROLES_NOT_INFERRED',
      'FRENCH_NOT_GENERATED',
      'DRAFT_ONLY',
    ],
  };
}
if (require.main === module) {
  if (process.argv.length !== 4)
    reject('Usage: node reference/upgrade.cjs input.matn.json NEW-output.cdm.json');
  const bytes = fs.readFileSync(process.argv[2]);
  if (bytes.length > 2200000) reject('INPUT_LIMIT');
  const p = JSON.parse(bytes.toString('utf8'));
  const cdm = upgrade(p),
    facts = report(p);
  if (!facts.sameArabicRuns) reject('VIEW_MISMATCH');
  fs.writeFileSync(process.argv[3], JSON.stringify(cdm, null, 2) + '\n', { flag: 'wx' });
  console.log(JSON.stringify({ sourceFileSha256: fileHash(bytes), ...facts }, null, 2));
}
module.exports = { upgrade, semanticCheck, arabicProjection, report, fileHash };
