"""Independent Decimal arithmetic oracle for the three *synthetic* frozen rule catalogues.

This deliberately does not consume tariff parameters from the JS inputs. If the
laboratory parameters change, review both the specification and the oracle.
It is not a reference to law and is not the professional validation trial.
"""

from decimal import Decimal as D, ROUND_HALF_UP, localcontext
import hashlib, json, subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def rounded(v):
    return v.quantize(D("0.01"), rounding=ROUND_HALF_UP)


def cents(v):
    return None if v is None else str(int(v * 100))


def expected(price, scheme, date, n):
    p = D(price)
    if scheme == "study":
        ref = "STUDY-3.5"
        fee = p * D("0.015")
        vat = D("0.19")
        unit = None
    else:
        a = date < "2026-07-01"
        ref = "LAB-A" if a else "LAB-B"
        unit = D(250 if a else 350) * n
        # Deliberately different algebra from the bracket-width accumulator in JS.
        fee = p * D("0.02") if p <= 1000000 else D(5000) + p * D("0.015")
        vat = D("0.10")
    fee = max(D(2000), rounded(fee))
    percent = rounded(p / D(100))
    third = [rounded(vat * fee), D(200), min(D(150000), percent), max(D(2000), percent)]
    office = fee + (unit or D(0))
    subtotal = office + sum(third)
    return [
        ref,
        list(map(cents, [fee, *third, unit])),
        cents(office),
        cents(sum(third)),
        cents(subtotal),
        None if unit is None else cents(subtotal),
    ]


def prices():
    cap = 10**15 - 1
    # Floor, marginal threshold, registration ceiling, study minimum, sub-cent rounding ties, extreme inputs.
    values = {
        1,
        2,
        3,
        25,
        49,
        50,
        51,
        75,
        99,
        100,
        101,
        cap,
        cap - 1,
        cap - 50,
        850000000,
        22500000,
    }
    for mark in (
        10_000_000,
        13_333_333,
        20_000_000,
        25_000_025,
        100_000_000,
        1_500_000_000,
    ):
        values.update(range(mark - 80, mark + 81))
    x = 11
    while len(values) < 2048:
        x = x * 48271 % 2147483647
        values.add(1 + (x * 1000003) % cap)
    return sorted(values)


NODE = """
import fs from 'node:fs';
import {compileCatalog,calculate} from './domain/tariffs.mjs';
import {digest} from './domain/digest.cjs';
const catalog=compileCatalog(JSON.parse(fs.readFileSync('fixtures/tariffs.json','utf8')),digest);
const cases=JSON.parse(fs.readFileSync(0,'utf8'));
const values=cases.map(([price,scheme,date,units])=>{
  const r=calculate({price,scheme,date,units,catalog,typeId:'sale.v1',actId:'SIM',revisionId:'SIM',ordinal:1,contentSha256:'a'.repeat(64)});
  return [r.reference,r.lines.map(l=>l.amountMinor),r.officeMinor,r.thirdMinor,r.subtotalMinor,r.totalMinor];
});
process.stdout.write(JSON.stringify(values));
"""


def audit():
    with localcontext() as ctx:
        ctx.prec = 42
        batch = []
        for i, p in enumerate(prices()):
            for scheme, date in [
                ("lab", "2026-06-30"),
                ("lab", "2026-07-01"),
                ("study", "2026-07-01"),
            ]:
                batch.append(
                    [
                        f"{p // 100}.{p % 100:02d}",
                        scheme,
                        date,
                        1 if scheme == "study" else 1 + i % 50,
                    ]
                )
        raw = subprocess.run(
            ["node", "--input-type=module", "-e", NODE],
            cwd=ROOT,
            check=True,
            input=json.dumps(batch),
            stdout=subprocess.PIPE,
            text=True,
            timeout=90,
        ).stdout
        actual = json.loads(raw)
        if len(batch) != 6144 or len(actual) != len(batch):
            raise ValueError("truncated batch")
        for row, j in zip(batch, actual):
            oracle = expected(*row)
            if j != oracle:
                raise ValueError((row, j, oracle))
        # Also check each numeric G fixture without regenerating or rewriting the fixtures.
        vectors = json.loads((ROOT / "fixtures/finance-checks.json").read_text())
        tested = 0
        for x in vectors:
            if "error" in x:
                continue
            ref, lines, _, _, subtotal, total = expected(
                x["price"], x["scheme"], x["date"], x["units"]
            )
            if [ref, lines, subtotal, total] != [
                x[k] for k in ["reference", "amounts", "subtotal", "total"]
            ]:
                raise ValueError("Frozen vector " + x["id"])
            tested += 1
        if tested != 16:
            raise ValueError("Incorrect reference case count")
        d = {
            "trainingOnly": True,
            "independentFormula": "Python Decimal HALF_UP, precision 42",
            "uniquePrices": len(batch) // 3,
            "scenarios": len(batch),
            "perRule": {"LAB-A": 2048, "LAB-B": 2048, "STUDY-3.5": 2048},
            "units": [1, 50],
            "linesCompared": 6 * len(batch),
            "mismatches": 0,
            "numericGVectors": tested,
            "resultSHA256": hashlib.sha256(raw.encode()).hexdigest(),
        }
        path = ROOT / "qa/decimal-oracle.json"
        path.parent.mkdir(exist_ok=True)
        path.write_text(json.dumps(d, ensure_ascii=False, indent=2) + "\n")
        print(
            "DECIMAL PASS: 2048 prices across 3 training rules = 6144 computations, 36864 lines, 0 differences.",
            d["resultSHA256"],
        )


if __name__ == "__main__":
    audit()
