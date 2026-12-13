#!/usr/bin/env python3
"""Optional LibreOffice interoperability check for local, exact, rebuilt training outputs only.
Conversion PDFs test pagination and selected text, not PDF/A, signatures or legal compliance.
"""

from pathlib import Path
import os, shutil, argparse, re
import fitz
from docx import Document
from support import command, digest, REPORT, parse, need, create, save


def squeeze(s):
    return "".join(s.split())


def test(src, folder, soffice):
    src = src.resolve() / "new"
    out = create(folder)
    inputs = out / "input"
    converted = out / "pages"
    inputs.mkdir()
    converted.mkdir()
    need(
        parse(src / "replay.json") == parse(REPORT / "replay.json"),
        "First run the exact replay against published captures",
    )
    plans = parse(REPORT / "replay.json")
    entries = {}
    for item in plans["outputs"]:
        d = src / "papers" / item["label"]
        (f,) = d.glob("*.docx")
        need(digest(f) == item["word"], "No foreign Word documents")
        p = inputs / (item["label"] + ".docx")
        shutil.copyfile(f, p)
        meta = parse(d / "trace.json")
        need(item["members"]["trace.json"] == digest(d / "trace.json"), "Trace")
        entries[p] = meta["source"]["ref"]
    for sheet in parse(REPORT / "tables.json"):
        d = src / "tables" / sheet["label"]
        f = d / "period.xlsx"
        need(digest(f) == sheet["xlsx"], "No foreign spreadsheets")
        p = inputs / (d.name + ".xlsx")
        shutil.copyfile(f, p)
        entries[p] = sheet["rows"]
    need(len(entries) == 33, "Expected 10 Word and 23 table conversions")
    opts = ("--headless", "--norestore", "-env:UserInstallation=" + (out / "profile").as_uri())
    build = command(inputs, soffice, "--version", quiet=True).decode().strip()
    for i, ext in enumerate(["docx", "xlsx"]):
        command(
            inputs,
            soffice,
            *opts,
            "--convert-to",
            "pdf",
            "--outdir",
            converted,
            *sorted(inputs.glob("*." + ext)),
            log=out / f"{ext}.log",
            quiet=True,
            timeout=220,
        )
    results = {}
    for f, label in entries.items():
        pdf = converted / (f.stem + ".pdf")
        need(pdf.is_file() and not pdf.is_symlink(), "Conversion missing for " + f.name)
        doc = fitz.open(pdf)
        need(
            not doc.is_encrypted and not any(pg.get_links() or not pg.get_text().strip() for pg in doc),
            "Every page carries content",
        )
        text = squeeze("\n".join(pg.get_text() for pg in doc))
        need("###" not in text and "\ufffd" not in text, "Undisplayable value: " + f.name)
        if f.suffix == ".docx":
            original = Document(f)
            t = "\n".join(p.text for p in original.paragraphs)
            need(
                "بلا أثر مالي" in t and label in t and "AXL/1" in t and "AXF/1" in t and "Simulation" in t,
                "Source Word",
            )
            need(
                len(doc) == 1
                and label in text
                and "Simulationsansvaleur" in text
                and "AXL/1" in text
                and "AXF/1" in text,
                "Writer " + f.stem,
            )
            need(
                "SIM-" in text and "AXL-" in text and ("H-" in text if "work" in f.stem else "R-" in text),
                "Reference",
            )
            results[f.name] = {"pages": len(doc), "paragraphs": len(original.paragraphs), "ref": label}
        else:
            need(
                len(doc) >= 3 and (len(doc) == 3 or f.stem.startswith("stress-")) and "ActaNext" in text,
                "Calc " + f.stem,
            )
            need(len(re.findall(r"ACT-2026-", text)) == label * 2, "Detail plus hash row count " + f.stem)
            source = parse(src / "tables" / f.stem / "source.json")
            need(source["sha"] in text, "Table digest")
            if source["totals"]:
                need(all(v in text for v in source["totals"].values()), "Exact centime strings " + f.stem)
            results[f.name] = {"pages": len(doc), "rows": label}
        doc.close()
    info = dict(
        software=build,
        profileTested=False,
        trainingOnly=True,
        word=10,
        workbooks=23,
        pages=sum(r["pages"] for r in results.values()),
        wordPages=sum(r["pages"] for k, r in results.items() if k.endswith(".docx")),
        results=results,
    )
    save(out / "office.json", info)
    print("Office PASS", len(entries), build, info["pages"], "pages. No archival assertion.")


if __name__ == "__main__":
    os.umask(0o077)
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("replay", type=Path)
    p.add_argument("--out", required=True, type=Path)
    p.add_argument("--soffice", default="soffice")
    a = p.parse_args()
    test(a.replay, a.out, a.soffice)
