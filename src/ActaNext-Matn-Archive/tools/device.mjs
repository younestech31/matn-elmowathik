// Offline verifier, no UI dependency. Supply the passphrase as one line of standard input.
import { readFileSync, lstatSync } from 'node:fs';
import { decryptDevice, buildIndex, check } from '../core/shelf.mjs';
import { verifyPair } from '../core/ledger.mjs';
import { sha, printJson, need, byteString, limit } from '../core/base.mjs';
const read = (p, cap) => {
  const v = lstatSync(p);
  need(v.isFile() && v.size <= cap);
  return new Uint8Array(readFileSync(p));
};
try {
  let [mode, first, file, term] = process.argv.slice(2);
  if (mode === 'record') {
    console.log(printJson(verifyPair(read(first, 10000000), read(file, limit.bytes))));
  } else {
    need(mode === 'backup' && ['oran', 'tlemcen'].includes(first));
    const bytes = read(file, limit.archive + 56);
    const data = await decryptDevice(bytes, byteString(readFileSync(0)).replace(/\r?\n$/, ''), first);
    const index = buildIndex(check(data.db, first).rows);
    const hits = term
      ? index({ term, phrase: false }).map((r) => ({ sha: r.sha, ref: r.ref, page: r.page + 1 }))
      : null;
    console.log(
      printJson({
        schema: 'AXR-COPY/1',
        at: data.at,
        ...data.stats,
        fileSha: sha(bytes),
        identityVerified: false,
        hits,
      }),
    );
  }
} catch (e) {
  console.error('STOP: ' + (e.public ? e.code : 'invalid data'));
  process.exitCode = 1;
}
