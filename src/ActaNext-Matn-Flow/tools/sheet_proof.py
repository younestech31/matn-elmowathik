#!/usr/bin/env python3
"""Optional spreadsheet QA. Recalculate disposable variants of the *bundled*
review workbook using a locally installed LibreOffice Calc CLI. Never pass
personal/third-party workbooks. All modified answers are synthetic and erased.
"""

from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from openpyxl import load_workbook
import argparse
import subprocess as sp
import json
import os

root = Path(__file__).resolve().parents[1]
source = root / "docs/ActaNext-Flow-Review-AR.xlsx"
error = "راجع الإخفاقات والتعذّر والفروق قبل المتابعة"
wait = "بانتظار استكمال المراجعة البشرية"
complete = "اكتمل توثيق التمرين · القرار مستقل وليس تصريحًا"


def need(v, msg):
    if not v:
        raise ValueError(msg)


def modify(wb, key):
    exercise = wb.worksheets[1]
    server = wb.worksheets[2]
    review = wb.worksheets[11]
    issues = wb.worksheets[12]
    for ws in wb.worksheets:
        need(ws.sheet_view.rightToLeft and ws.freeze_panes, "missing RTL or freeze")
        for row in ws.rows:
            for c in row:
                if c.hyperlink:
                    need(c.hyperlink.location and not c.hyperlink.target, "external link")

    def done(s, i):
        for j, v in enumerate(["اجتاز", "لقطة تدريبية", "TEST-ONLY", "QA", date(2026, 12, 12)], 7):
            s.cell(i, j).value = v

    if key == "mixed":
        exercise["G6"] = "اجتاز"
        exercise["G7"] = "أخفق"
        exercise["G8"] = "متعذّر"
        done(exercise, 9)
        exercise["G10"] = "خيار غير مدرج"
        done(server, 6)
        server["K6"] = "ليس تاريخًا"
        done(review, 8)
        review["J8"] = "  "
        issues["B6"] = "D-03"
        issues["K6"] = "مغلق"
    if key in ("closed", "pending"):
        for s in [*wb.worksheets[1:4], review]:
            for n in range(6, s.max_row + 1):
                done(s, n)
        for j, v in enumerate(
            [
                "D-06",
                "حرج",
                "تجريبي",
                "تمرين بدء",
                "قيمة مغايرة",
                "QA",
                date(2026, 12, 12),
                "أعيد الاختبار",
                "TEST-ONLY",
                "مغلق",
            ],
            2,
        ):
            issues.cell(6, j).value = v
        if key == "pending":
            issues["J6"] = None
    # Saving through openpyxl removes result caches. Calc has to evaluate every formula.
    wb.calculation.fullCalcOnLoad = True


def values(proof, key, original, baseline):
    w = load_workbook(proof, data_only=True)
    f = w.worksheets[0]
    observed = {}
    formulas = 0
    need(w.sheetnames == original.sheetnames, "sheet names")
    for a in original.worksheets:
        for row in a.rows:
            for c in row:
                if c.data_type != "f":
                    continue
                x = w[a.title][c.coordinate]
                need(x.value is not None and x.data_type != "e", f"formula {key} {a.title} {c.coordinate}")
                if key == "blank" or a.title in ("قبل العكس وبعده", "النسخ العشر", "قياس العرض"):
                    need(
                        x.value == baseline[a.title][c.coordinate].value,
                        f"cached value {key} {a.title} {c.coordinate}: {x.value}",
                    )
                formulas += 1
    expected = {
        "blank": (0, 0, 0, 0, 100, 0, wait),
        "mixed": (1, 1, 1, 4, 93, 1, error),
        "pending": (100, 0, 0, 0, 0, 1, error),
        "closed": (100, 0, 0, 0, 0, 0, complete),
    }
    row = tuple(f[k].value for k in ["C9", "D9", "E9", "F9", "G9", "C10", "D10"])
    need(row == expected[key], (key, row))
    need(
        f["B9"].value == 100 and f["B18"].value == 211 and f["E18"].value == 986 and formulas == 220,
        "counts",
    )
    observed.update(scenario=key, dashboard=list(row), formulaCells=formulas)
    return observed


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--soffice", default="soffice")
    o = ap.parse_args()
    os.umask(0o077)
    need(source.is_file() and not source.is_symlink(), "Missing packaged workbook")
    with TemporaryDirectory(prefix="flow-sheets-") as tmp:
        t = Path(tmp)
        dest = t / "results"
        dest.mkdir()
        wc = load_workbook(source, data_only=True)
        wf = load_workbook(source)
        cmd = []
        for k in ["blank", "mixed", "pending", "closed"]:
            wb = load_workbook(source)
            modify(wb, k)
            target = t / (k + ".xlsx")
            wb.save(target)
            cmd.append(target)
        req = [
            o.soffice,
            "-env:UserInstallation=" + (t / "user").as_uri(),
            "--headless",
            "--nologo",
            "--norestore",
            "--nodefault",
            "--nofirststartwizard",
            "--convert-to",
            "xlsx",
            "--outdir",
            dest,
            *cmd,
        ]
        pr = sp.run([str(arg) for arg in req], capture_output=True, timeout=260)
        need(pr.returncode == 0 and all((dest / q.name).is_file() for q in cmd), "Calc conversion failed")
        report = [values(dest / q.name, q.stem, wf, wc) for q in cmd]
        print(
            json.dumps(
                {"schema": "AXL-CALC-QA/1", "trainingOnly": True, "humanResults": False, "checks": report},
                indent=2,
                ensure_ascii=False,
            )
        )


if __name__ == "__main__":
    main()
