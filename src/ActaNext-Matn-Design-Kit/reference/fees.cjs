/* Arithmetic verification of the illustrative values in the supplied study only.
   Not a tariff, professional calculation, statutory reference or production fee engine.
   Nonnegative integers in DZD centimes. Half-up for this fixture only. */
'use strict';
function parse(s) {
  if (typeof s !== 'string' || !/^(0|[1-9]\d{0,17})$/.test(s))
    throw Error('EXPECTED_MINOR_UNIT_STRING');
  return BigInt(s);
}
const max = (a, b) => (a > b ? a : b),
  min = (a, b) => (a < b ? a : b);
const bps = (x, points) => (x * points + 5000n) / 10000n;
function simulate({ basisMinor = '850000000', unitPriceMinor = null } = {}) {
  const base = parse(basisMinor);
  const fee = max(200000n, bps(base, 150n));
  const lines = {
    fee,
    tva: bps(fee, 1900n),
    stamp: 20000n,
    registration: min(15000000n, bps(base, 100n)),
    publication: max(200000n, bps(base, 100n)),
  };
  const subtotal = Object.values(lines).reduce((a, b) => a + b, 0n);
  const unit = unitPriceMinor === null ? null : parse(unitPriceMinor);
  return {
    illustrativeOnly: true,
    currency: 'DZD',
    basisMinor,
    lines: Object.fromEntries(Object.entries(lines).map(([k, v]) => [k, String(v)])),
    unitPriceMinor,
    subtotalMinor: String(subtotal),
    totalMinor: unit === null ? null : String(subtotal + unit),
    status: unit === null ? 'BLOCKED_MISSING_UNIT_PRICE' : 'SIMULATION_ONLY',
  };
}
module.exports = { simulate, bps };
if (require.main === module) console.log(JSON.stringify(simulate(), null, 2));
