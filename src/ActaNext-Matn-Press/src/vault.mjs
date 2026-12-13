// AXV/1 · small, explicit, volatile shelf and portable encrypted backups.
// These checks do not establish issuer identity. The workbook is a training
// tool. Rollback detection requires a separately kept, trusted chain anchor.
import { assert, sha, utf8, equal } from './inputs.mjs';
import { bytes } from './run.mjs';
import { buildIndex } from './search.mjs';
export const caps = Object.freeze({
  count: 16,
  pages: 64,
  bytes: 24000000,
  source: 4000000,
  iterations: 600000,
});
export const scopes = Object.freeze(['oran', 'tlemcen']);
const magic = bytes('AXV1\r\n\x1A\n');
const headerBytes = 36,
  tagBytes = 16;
const encode = (value) => bytes(JSON.stringify(value));
const close = (x, msg = 'VAULT_DAMAGED') => assert(x, msg);
export const lastSeal = (items) => items.at(-1)?.meta.hash || null;
export const totals = (items) => ({
  count: items.length,
  office: items[0]?.meta.office || null,
  seal: lastSeal(items),
  pages: items.reduce((n, k) => n + k.meta.pages, 0),
  documents: items.reduce((n, k) => n + k.meta.documents, 0),
});
const manifest = (a) => encode({ schema: 'AXV/1', trainingOnly: true, ...totals(a) });
const chunks = (items) => [manifest(items), ...items.flatMap((e) => [encode(e.meta), e.raw, e.zip])];
export function packedLength(items) {
  return chunks(items).reduce((n, b) => n + 4 + b.length, headerBytes + tagBytes);
}
const validPin = (p) => p === null || (typeof p === 'string' && /^[a-f0-9]{64}$/.test(p));
// Every member is identified by office, reference and exact selection. Never
// infer a DOCX office or equate a contract with a financial posting by name.
export function append(items, office, raw, s, out) {
  assert(items.length < caps.count, 'VAULT_COUNT');
  assert(
    scopes.includes(office) &&
      (!items.length || items[0].meta.office === office) &&
      (s.kind !== 'finance' || s.office === office),
    'VAULT_OFFICE',
  );
  assert(raw instanceof Uint8Array && raw.length > 0 && raw.length <= caps.source, 'VAULT_SIZE');
  assert(
    sha(raw) === s.sourceSha &&
      out.trace.source.sha256 === s.sourceSha &&
      out.trace.source.ref === s.ref &&
      sha(out.pdf) === out.trace.pdf.sha256,
    'VAULT_SOURCE',
  );
  assert(totals(items).pages + out.trace.pdf.pages <= caps.pages, 'VAULT_PAGES');
  const selection = out.trace.selection;
  const identity =
    s.kind === 'contract'
      ? 'revision:' + s.revision
      : selection === 'collection'
        ? 'collection:' + s.journal.length
        : selection;
  for (const old of items) {
    if (old.meta.ref !== s.ref || old.meta.kind !== s.kind) continue;
    // If the journal has advanced we can keep both snapshots, but the common
    // prefix must match. A sample from another run is not the same journal.
    if (s.kind === 'finance') {
      const n = Math.min(old.journal.length, s.journal.length);
      for (let i = 0; i < n; i++) assert(s.journal[i] === old.journal[i], 'VAULT_FORK');
    }
    if (old.meta.identity === identity) {
      assert(old.meta.pdf === out.trace.pdf.sha256, 'VAULT_CONFLICT');
      assert(false, 'VAULT_DUPLICATE');
    }
  }
  const zip = out.bundle();
  const row = {
    no: items.length + 1,
    previous: lastSeal(items),
    office,
    scope: s.kind === 'finance' ? 'axf' : 'assigned',
    ref: s.ref,
    kind: s.kind,
    selection,
    identity,
    revision: s.revision,
    source: s.sourceSha,
    sourceTip: s.last,
    pdf: out.trace.pdf.sha256,
    zip: sha(zip),
    pages: out.trace.pdf.pages,
    documents: out.docs.length,
  };
  const meta = Object.freeze({ ...row, hash: sha(encode(row)) });
  const entry = {
    meta,
    raw,
    zip,
    journal: s.journal || null,
    rows: buildIndex(out.docs),
    title: out.docs.length > 1 ? 'حافظة التحصيل' : out.docs[0].snap.view.title,
    kind: out.docs.length > 1 ? 'collection' : out.docs[0].type,
  };
  const list = [...items, entry];
  assert(packedLength(list) <= caps.bytes, 'VAULT_SIZE');
  return list;
}
export function reopen(entry, engine) {
  const s = engine.open(entry.raw);
  const out = engine.render(s, entry.meta.selection);
  close(
    s.sourceSha === entry.meta.source &&
      out.trace.pdf.sha256 === entry.meta.pdf &&
      equal(out.bundle(), entry.zip),
  );
  return { s, out };
}
export function passwordBytes(v) {
  assert(typeof v === 'string' && !/[\p{C}\u2028\u2029]/u.test(v), 'VAULT_PASSWORD');
  const text = v.normalize('NFC');
  assert(Array.from(text.trim()).length >= 12 && Array.from(text).length <= 128, 'VAULT_PASSWORD');
  return bytes(text);
}
// The PBKDF2 work factor, digest, cipher and tag length are fixed by AXV/1;
// no file-controlled crypto parameters, URLs, names or extraction paths.
async function key(pass, header, provider, action) {
  assert(provider?.subtle, 'VAULT_CRYPTO');
  const p = passwordBytes(pass);
  try {
    const b = await provider.subtle.importKey('raw', p, 'PBKDF2', false, ['deriveKey']);
    return await provider.subtle.deriveKey(
      { name: 'PBKDF2', hash: 'SHA-256', salt: header.slice(8, 24), iterations: caps.iterations },
      b,
      { name: 'AES-GCM', length: 256 },
      false,
      [action],
    );
  } finally {
    p.fill(0);
  }
}
const params = (header) => ({
  name: 'AES-GCM',
  iv: header.slice(24, 36),
  additionalData: header,
  tagLength: 128,
});
export async function encryptVault(items, pass, provider = globalThis.crypto) {
  assert(items.length >= 1 && items.length <= caps.count, 'VAULT_COUNT');
  assert(provider?.subtle && provider?.getRandomValues, 'VAULT_CRYPTO');
  const header = provider.getRandomValues(new Uint8Array(headerBytes));
  header.set(magic);
  const secret = await key(pass, header, provider, 'encrypt');
  const n = packedLength(items);
  assert(n <= caps.bytes, 'VAULT_SIZE');
  const plain = new Uint8Array(n - headerBytes - tagBytes);
  const view = new DataView(plain.buffer);
  try {
    let p = 0;
    for (const chunk of chunks(items)) {
      view.setUint32(p, chunk.length, false);
      plain.set(chunk, p + 4);
      p += chunk.length + 4;
    }
    close(p === plain.length);
    const cipher = await provider.subtle.encrypt(params(header), secret, plain);
    const out = new Uint8Array(n);
    out.set(header);
    out.set(new Uint8Array(cipher), headerBytes);
    return out;
  } finally {
    plain.fill(0);
  }
}
// Commit only after *all* members have been replayed from the uncompressed
// original inputs. We never unpack data offered as a ZIP. Its exact bytes must
// equal a fresh, locally generated pack. Each entry's full header is re-derived.
export async function restoreVault(
  data,
  pass,
  engine,
  { pin = null, provider = globalThis.crypto, progress } = {},
) {
  assert(
    data instanceof Uint8Array && data.length > headerBytes + tagBytes + 4 && data.length <= caps.bytes,
    'VAULT_SIZE',
  );
  assert(validPin(pin), 'VAULT_PIN');
  const header = data.slice(0, headerBytes);
  close(equal(header.subarray(0, 8), magic), 'VAULT_FORMAT');
  const secret = await key(pass, header, provider, 'decrypt');
  let plain;
  try {
    plain = new Uint8Array(await provider.subtle.decrypt(params(header), secret, data.subarray(headerBytes)));
  } catch {
    assert(false, 'VAULT_AUTH');
  }
  const view = new DataView(plain.buffer);
  let pos = 0;
  function frame(cap) {
    close(pos + 4 <= plain.length);
    const n = view.getUint32(pos, false);
    pos += 4;
    close(n > 0 && n <= cap && pos + n <= plain.length);
    const field = plain.subarray(pos, pos + n);
    pos += n;
    return field;
  }
  try {
    const head = frame(2048);
    let info;
    try {
      info = JSON.parse(utf8(head));
    } catch {
      close(false);
    }
    close(
      info?.schema === 'AXV/1' &&
        info.trainingOnly === true &&
        scopes.includes(info.office) &&
        Number.isSafeInteger(info.count) &&
        info.count > 0 &&
        info.count <= caps.count,
    );
    let result = [];
    for (let i = 0; i < info.count; i++) {
      const record = frame(4096);
      let selection;
      try {
        selection = JSON.parse(utf8(record)).selection;
      } catch {
        close(false);
      }
      close(typeof selection === 'string' && selection.length <= 30);
      const raw = frame(caps.source).slice(),
        zip = frame(caps.bytes);
      if (progress) await progress(i + 1, info.count);
      const s = engine.open(raw);
      const out = engine.render(s, selection);
      const next = append(result, info.office, raw, s, out);
      const item = next.at(-1);
      close(equal(record, encode(item.meta)) && equal(zip, item.zip));
      result = next;
    }
    close(pos === plain.length && equal(head, manifest(result)));
    assert(pin === null || pin === lastSeal(result), 'VAULT_PIN');
    return result;
  } finally {
    plain.fill(0);
  }
}
