#!/usr/bin/env node
// Offline proof check. Only built-in Node modules + the frozen AXF engine / training catalogue.
// No SQL, network, uploaded source document, account or install is needed. The output is
// a consistency check; the caller must establish independent provenance for any anchor.
import { readFileSync, statSync, realpathSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { createHash } from 'node:crypto';
import { decode, verifier } from './inspect-axf.mjs';
export { decode };
const usage =
  'node tools/check-finance.mjs LEDGER.json [--pin LAST_SHA256] [--register PERIOD.json] [--word receipt:10|card:11 file.docx] …';
const ensure = (ok, problem) => {
  if (!ok) throw new Error(problem);
};
const sha = (b) => createHash('sha256').update(b).digest('hex');
const file = (path, cap) => {
  const s = statSync(path);
  ensure(s.isFile() && s.size > 0 && s.size <= cap, 'File size or type');
  return readFileSync(path);
};
const input = (name) => decode(new TextDecoder('utf-8', { fatal: true }).decode(file(name, 24000000)));
export const { reconstruct, compareWord, compareRegister } = verifier(
  JSON.parse(readFileSync(new URL('../fixtures/tariffs.json', import.meta.url), 'utf8')),
  sha,
);
function main(args) {
  if (args[0] === '--help') {
    console.log(usage);
    return;
  }
  ensure(args.length > 0, usage);
  const book = input(args.shift()),
    words = [],
    periods = [];
  let pin = null;
  while (args.length) {
    const option = args.shift();
    if (option === '--pin' && pin === null && args.length) pin = args.shift();
    else if (option === '--register' && args.length) periods.push(args.shift());
    else if (option === '--word' && args.length >= 2) words.push([args.shift(), args.shift()]);
    else throw new Error(usage);
  }
  const context = reconstruct(book, pin);
  const outputs = words.map(([type, path]) => ({
    type,
    sha256: compareWord(context, type, file(path, 6000000)),
  }));
  const registers = periods.map((path) => compareRegister(context, input(path)));
  console.log(
    JSON.stringify({
      consistency: true,
      trainingOnly: true,
      pinMatched: pin !== null,
      signatureVerified: false,
      reference: book.ref,
      count: book.entries.length,
      last: book.ledger.last,
      totalsMinor: book.ledger.balance.total,
      outputs,
      registers,
    }),
  );
}
if (process.argv[1] && realpathSync(process.argv[1]) === fileURLToPath(import.meta.url)) {
  try {
    main(process.argv.slice(2));
  } catch (e) {
    console.error('FAIL –', e.public ? e.code : String(e.message).slice(0, 170));
    process.exitCode = 1;
  }
}
