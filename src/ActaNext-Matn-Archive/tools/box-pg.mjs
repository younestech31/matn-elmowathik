// Invoked by custody.py with a private 0700 scratch directory. No secrets in argv or environment.
import { readFileSync, writeFileSync, lstatSync } from 'node:fs';
import { seal, open, jsonStrict } from '../core/box.mjs';
import { sha, need, utf8, shape, isSha, byteString } from '../core/base.mjs';
const [action, path, raw, status] = process.argv.slice(2);
const load = (p, max) => {
  let stat = lstatSync(p);
  need(stat.isFile() && stat.size > 0 && stat.size <= max);
  return new Uint8Array(readFileSync(p));
};
const put = (p, v) => writeFileSync(p, v, { flag: 'wx', mode: 0o600 });
try {
  const pw = byteString(readFileSync(0));
  if (action === 'protect') {
    let dump = load(raw, 159990000);
    let report = JSON.parse(byteString(load(status, 8000)));
    const header = utf8(JSON.stringify({ schema: 'AXR-OFFICE/1', sha: sha(dump), n: dump.length, report }));
    need(header.length < 9500);
    const plain = new Uint8Array(header.length + 4 + dump.length);
    new DataView(plain.buffer).setUint32(0, header.length);
    plain.set(header, 4);
    plain.set(dump, 4 + header.length);
    dump.fill(0);
    let id = sha(plain);
    let cipher = await seal('postgres', plain, pw);
    plain.fill(0);
    // Verify authenticated round trip before making the new file available.
    let again = await open('postgres', cipher, pw);
    need(sha(again) === id);
    again.fill(0);
    put(path, cipher);
    console.log(sha(cipher));
  } else {
    need(action === 'recover');
    const b = load(path, 160000056);
    let plain = await open('postgres', b, pw);
    const k = new DataView(plain.buffer).getUint32(0);
    need(k > 0 && k < 9500);
    const meta = jsonStrict(plain.subarray(4, 4 + k));
    const dump = plain.subarray(4 + k);
    need(
      shape(meta, 'schema sha n report') &&
        meta.schema === 'AXR-OFFICE/1' &&
        isSha(meta.sha) &&
        meta.n === dump.length &&
        sha(dump) === meta.sha &&
        byteString(dump.subarray(0, 5)) === 'PGDMP',
    );
    put(raw, dump);
    plain.fill(0);
    put(status, JSON.stringify(meta.report));
    console.log(sha(b));
  }
} catch {
  console.error('STOP: Backup integrity, passphrase, destination or size. No database changed.');
  process.exitCode = 1;
}
