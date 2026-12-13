#!/usr/bin/env python3
"""Optional headless LibreOffice Calc recalculation. Uses disposable copies of this synthetic workbook only."""

from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from openpyxl import load_workbook
import subprocess as sp, math, os, sys, json, argparse

sys.dont_write_bytecode = True
from checks import ROOT, digest, need

source = ROOT / "docs/ActaNext-Archive-Review-AR.xlsx"


def write(p):
    w = load_workbook(source)
    s = w["المراجعة"]

    def one(i, x="مطابق"):
        for j, y in enumerate((x, "QA", date(2026, 12, 12), "TEST-ONLY"), 5):
            s.cell(i, j).value = y

    if p.stem == "mixed":
        one(6)
        one(7, "مخالف")
        one(8, "متعذّر")
        one(9)
        one(10, "خيار غير صالح")
        one(11)
        one(12)
        s["H9"] = "   "
        s["F11"] = ""
        s["G12"] = "ليس تاريخا"
    elif p.stem in ("documented", "mismatch"):
        for i in range(6, 66):
            one(i)
        if p.stem == "mismatch":
            one(64, "مخالف")
    w.calculation.fullCalcOnLoad = True
    w.save(p)


def check(w, original, reference, case):
    totals = {
        "blank": [60, 0, 0, 0, 60, 0, 60, 0],
        "mixed": [60, 4, 1, 1, 54, 3, 57, 0.05],
        "documented": [60, 60, 0, 0, 0, 60, 0, 1],
        "mismatch": [60, 59, 1, 0, 0, 60, 0, 1],
    }
    count = 0
    need(w.sheetnames == original.sheetnames, "Names")
    for s in original:
        for row in s.rows:
            for a in row:
                if a.data_type != "f":
                    continue
                x = w[s.title][a.coordinate]
                need(x.data_type != "e" and x.value is not None, "Formula error")
                count += 1
                if case == "blank" or s.title not in ("المراجعة", "البداية"):
                    need(
                        math.isclose(x.value, reference[s.title][a.coordinate].value, abs_tol=1e-10),
                        s.title + " " + a.coordinate,
                    )
    values = [w.worksheets[0].cell(12, c).value for c in range(2, 10)]
    need(count == 155 and values == totals[case], f"{case}: {values}")
    return {"scenario": case, "formulaCells": count, "dashboard": values}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--soffice", default="soffice")
    a = ap.parse_args()
    os.umask(0o077)
    with TemporaryDirectory(prefix="axr-book-") as tmp:
        d = Path(tmp)
        res = d / "results"
        res.mkdir()
        inputs = [d / (name + ".xlsx") for name in ("blank", "mixed", "documented", "mismatch")]
        for p in inputs:
            write(p)
        cmd = [
            a.soffice,
            "-env:UserInstallation=" + (d / "user").as_uri(),
            "--headless",
            "--nologo",
            "--norestore",
            "--nodefault",
            "--nofirststartwizard",
            "--convert-to",
            "xlsx",
            "--outdir",
            res,
            *inputs,
        ]
        sp.run(cmd, capture_output=True, check=True, timeout=240)
        original = load_workbook(source)
        reference = load_workbook(source, data_only=True)
        result = [
            check(load_workbook(res / p.name, data_only=True), original, reference, p.stem)
            for p in inputs
        ]
        print(
            json.dumps(
                {"trainingOnly": True, "humanResults": False, "sha256": digest(source), "checks": result},
                indent=2,
            )
        )


if __name__ == "__main__":
    main()
