#!/usr/bin/env python3
"""Optional QA of the supplied training guide, spreadsheet and only the Office PDF in example 04."""

from pathlib import Path
from zipfile import ZipFile
from tempfile import TemporaryDirectory
import argparse, subprocess as sp, sys, json, xml.etree.ElementTree as ET
import fitz
from openpyxl import load_workbook

sys.dont_write_bytecode = True
from checks import ROOT, need, sha, digest, load
from examples import PACK


def inspect(cli):
    d = ROOT / "docs"
    guide = d / "ActaNext-Archive-Guide-AR.pdf"
    book = d / "ActaNext-Archive-Review-AR.xlsx"
    with fitz.open(guide) as r:
        links = [[a.get("page", -1) for a in p.get_links()] for p in r]
        need(
            len(r) == 15 and sorted(links[0]) == list(range(15)) and all(z == [0] for z in links[1:]),
            "Guide navigation",
        )
        need(
            all(
                len(p.get_text()) > 700 and abs(p.rect.width - 595) < 1 and abs(p.rect.height - 842) < 1
                for p in r
            ),
            "Guide page structure",
        )
        need(
            not r.embfile_count() and not r.needs_pass and sum(len(p.get_images()) for p in r) == 11,
            "Guide illustrations",
        )
        a = {
            "sha": digest(guide),
            "pages": len(r),
            "internalLinks": sum(map(len, links)),
            "illustrations": 11,
            "outlineEntries": len(r.get_toc()),
        }
    f = load_workbook(book)
    w = load_workbook(book, data_only=True)
    need(
        len(w.sheetnames) == 10 and all(x.sheet_view.rightToLeft and x.freeze_panes for x in w), "Sheets"
    )
    checks = links = 0
    for x in f:
        for row in x:
            for c in row:
                p = w[x.title][c.coordinate]
                if c.data_type == "f":
                    need(p.value is not None and p.data_type != "e", "Missing cache")
                    checks += 1
                if c.hyperlink:
                    formula = c.hyperlink.location
                    need(
                        not c.hyperlink.target and formula.split("!")[0].strip("'") in w.sheetnames,
                        "Internal link",
                    )
                    links += 1
    need(
        checks == 155
        and links == 50
        and w["البداية"]["G12"].value == 0
        and w["المسارات"]["C21"].value == 172,
        "Workbook totals",
    )
    need(
        all(not w["المراجعة"].cell(i, c).value for i in range(6, 66) for c in range(5, 10)),
        "Manual review must be blank",
    )
    need([w["الصفحات"].cell(19, c).value for c in (4, 5, 7, 8)] == [2766, 29, 482, 23], "Corpus")
    b = {
        "sha": digest(book),
        "rtl": len(w.sheetnames),
        "caches": checks,
        "links": links,
        "humanDecisions": 0,
    }
    with ZipFile(ROOT / "examples" / PACK) as z:
        pdf = z.read("Matn-AXR/04-worksheet/archive.pdf")
    need(sha(pdf) == load(ROOT / "reports/qa/bridge.json")["observed"]["worksheet"]["sha"], "PDF bytes")
    with TemporaryDirectory(prefix="axr-docs-") as folder:
        p = Path(folder) / "example.pdf"
        p.write_bytes(pdf)
        raw = sp.run(
            [cli, "--flavour", "2u", "--format", "xml", str(p)],
            check=True,
            capture_output=True,
            timeout=130,
        ).stdout
        report = ET.fromstring(raw)
        ver = report.find('.//releaseDetails[@id="core"]').attrib["version"]
        z = report.find(".//validationReport")
        score = z.find("details")
        need(
            z.attrib["isCompliant"] == "true"
            and z.attrib["jobEndStatus"] == "normal"
            and "PDF/A-2u" in z.attrib["profileName"]
            and score.attrib["failedChecks"] == score.attrib["failedRules"] == "0",
            "04 PDF/A",
        )
        with fitz.open(p) as d:
            pages = len(d)
        sample = {
            "sha": sha(pdf),
            "size": len(pdf),
            "pages": pages,
            "veraPDF": ver,
            "profile": "PDF/A-2u",
            "isCompliant": True,
            **{k: int(x) for k, x in score.attrib.items()},
        }
    return {"schema": "AXR-DOCS-QA/1", "guide": a, "review": b, "example04": sample}


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--verapdf", default="verapdf")
    a = ap.parse_args()
    print(json.dumps(inspect(a.verapdf), indent=2))
