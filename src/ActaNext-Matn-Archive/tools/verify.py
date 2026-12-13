#!/usr/bin/env python3
"""Read-only Python 3.11+ check of recorded synthetic evidence, separately supplied HTML and/or ZIP.
Verify the published ZIP digest independently before running anything. Not a signature or a fresh OCR run.
"""

from pathlib import Path, PurePosixPath
from zipfile import ZipFile, BadZipFile
from io import BytesIO
import sys, re, argparse, xml.etree.ElementTree as ET

sys.dont_write_bytecode = True
from checks import ROOT, NAME, PAGE, need, sha, digest, read, load, accuracy, portable, evidence
from examples import PACK, verify as verify_examples
from spec import spec

GUIDE = "docs/ActaNext-Archive-Guide-AR.pdf"
BOOK = "docs/ActaNext-Archive-Review-AR.xlsx"
Q = ROOT / "reports/qa"


def valid(s):
    k = PurePosixPath(s)
    need(
        str(k) == s
        and re.fullmatch("[a-zA-Z0-9_+./-]+", s)
        and not k.is_absolute()
        and all(
            not p.startswith(".") and p not in ("node_modules", "__pycache__", "vendor", "storage")
            for p in k.parts
        ),
        "Bad inventory name",
    )
    return s


def raw(s):
    f = ROOT / valid(s)
    need(f.resolve().is_relative_to(ROOT), "Outside distribution")
    return read(f)


def workbook():
    info = load(ROOT / "reports/documents.json")["review"]
    m = load(ROOT / "reports/calc.json")
    need(m["sha256"] == info["sha"] == digest(ROOT / BOOK) and not m["humanResults"], "Review file")
    expected = [
        [60, 0, 0, 0, 60, 0, 60, 0],
        [60, 4, 1, 1, 54, 3, 57, 0.05],
        [60, 60, 0, 0, 0, 60, 0, 1],
        [60, 59, 1, 0, 0, 60, 0, 1],
    ]
    need(
        len(m["checks"]) == 4
        and all(
            x["formulaCells"] == 155 and x["dashboard"] == ref for x, ref in zip(m["checks"], expected)
        ),
        "Calc rehearsal",
    )
    with ZipFile(BytesIO(raw(BOOK))) as z:
        need(
            z.testzip() is None
            and not any("vbaProject" in n or "externalLinks" in n for n in z.namelist()),
            "Spreadsheet links",
        )
        ns = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
        names = [
            e.get("name") for e in ET.fromstring(z.read("xl/workbook.xml")).findall(".//" + ns + "sheet")
        ]
        need(len(names) == 10 and names[:3] == ["البداية", "المراجعة", "الصفحات"], "Workbook tabs")
        formulas = links = 0
        for i, title in enumerate(names, 1):
            root = ET.fromstring(z.read(f"xl/worksheets/sheet{i}.xml"))
            need(root.find(".//" + ns + "sheetView").get("rightToLeft") == "1", "RTL")
            for x in root.iter(ns + "hyperlink"):
                need(x.get("location", "").split("!")[0].strip("'") in names, "Bad link")
                links += 1
            for c in root.iter(ns + "c"):
                f = c.find(ns + "f")
                v = c.find(ns + "v")
                val = v.text if v is not None else None
                if f is not None:
                    need(val is not None and c.get("t") != "e", "Empty cache")
                    formulas += 1
                if i == 2 and re.fullmatch(r"[EFGHI](?:[6-9]|[1-5]\d|6[0-5])", c.get("r")):
                    need(f is None and not val and c.find(ns + "is") is None, "Unexpected human result")
        need(formulas == info["caches"] == 155 and links == info["links"] == 50, "Workbook contents")


def docs(pairs):
    z = load(ROOT / "reports/documents.json")
    pdf = raw(GUIDE)
    expected = z["guide"]
    need(
        sha(pdf) == expected["sha"]
        and expected["pages"] == 15
        and expected["internalLinks"] == 29
        and pdf.startswith(b"%PDF-")
        and b"%%EOF" in pdf[-50:],
        "Guide PDF",
    )
    html = raw("docs/guide/Guide-AR.html")
    need(html.count(b'<article class="sheet"') == 15 and html.count(b'href="#p') == 29, "Guide index")
    for path in re.findall(rb'(?:src|href)="([^"#]+)"', html):
        file = (ROOT / "docs/guide" / path.decode()).resolve()
        need(file.is_relative_to(ROOT) and file.is_file(), "Guide resource")
    shots = load(Q / "screens.json")
    for k, x in load(ROOT / "reports/guide-images.json").items():
        need(
            sha(raw("docs/guide/images/" + k + ".jpg")) == x["jpgSha"]
            and shots[x["source"]] == x["pngSha"],
            "Screenshot reference",
        )
    sample = z["example04"]
    need(
        sample["sha"] == pairs["04-worksheet"]["sha"]
        and sample["profile"] == "PDF/A-2u"
        and sample["isCompliant"]
        and sample["failedRules"] == sample["failedChecks"] == 0
        and sample["passedChecks"] == 23761,
        "Office sample PDF/A report",
    )
    workbook()


def check(exact=False):
    inv = {}
    lines = raw("SHA256SUMS").decode("ascii").splitlines()
    for line in lines:
        h, k = line.split("  ", 1)
        valid(k)
        need(re.fullmatch("[a-f0-9]{64}", h) and k not in inv and k != "SHA256SUMS", "Inventory")
        inv[k] = h
    need(len(inv) > 100 and list(inv) == sorted(inv), "Inventory order")
    if exact:
        present = set()
        for f in ROOT.rglob("*"):
            need(not f.is_symlink(), "Symlink in extraction")
            if f.is_file():
                present.add(f.relative_to(ROOT).as_posix())
        need(
            present == set(inv) | {"SHA256SUMS"},
            "Unexpected or missing file(s) in extraction; use a clean folder.",
        )
    for k, h in inv.items():
        need(sha(raw(k)) == h, "Mismatch: " + k)
    versions = load(ROOT / "reports/build.json")
    need(
        len(versions) == 23
        and versions["components.json"] == inv["reports/components.json"]
        and versions[PAGE] == "d89edebf3be062ffc49dcc2c02eec26ad50d6d469cfaae5af1de088acc867d41",
        "Build inventory",
    )
    payload = load(ROOT / "reports/components.json")
    need(
        len(payload) == 7
        and all(re.fullmatch("[0-9a-f]{64}", e["sha"]) and e["length"] > 20000 for e in payload.values()),
        "Payload sizes",
    )
    need(load(ROOT / "docs/archive.openapi.json") == spec(), "OpenAPI drift")
    result = evidence(Q)
    need(
        result["rates"] == accuracy() and result["pairedIntakes"] == 11 and result["pairs"] == 9,
        "Reading report",
    )
    legacy = load(Q / "regression.json")
    need(
        legacy["count"] == len(legacy["passed"]) == 112
        and not legacy["failed"]
        and not legacy["skipped"],
        "Regression",
    )
    need(
        len(load(Q / "screens.json")) == result["images"]
        and len(load(Q / "keys.json")["observed"]["focusChecks"]) == 6,
        "Rendered states",
    )
    docs(verify_examples(ROOT / "examples" / PACK, Q))
    return inv


def packaged(src, inv):
    need(
        src.is_file() and not src.is_symlink() and src.stat().st_size <= 20000000,
        "Expected the archive distribution ZIP",
    )
    paths = {**inv, "SHA256SUMS": digest(ROOT / "SHA256SUMS")}
    with ZipFile(src) as z:
        need(
            len(z.infolist()) == len(paths)
            and sorted(z.namelist()) == sorted(NAME + "/" + k for k in paths),
            "ZIP member list",
        )
        for k, h in paths.items():
            i = z.getinfo(NAME + "/" + k)
            need(
                not i.is_dir()
                and i.file_size == (ROOT / k).stat().st_size
                and i.external_attr >> 16 == 0o100644
                and sha(z.read(i)) == h,
                "ZIP member mismatch " + k,
            )


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--exact", action="store_true")
    ap.add_argument("--html", type=Path)
    ap.add_argument("--zip", type=Path)
    a = ap.parse_args()
    inv = check(a.exact)
    if a.html:
        portable(a.html)
        print("OK portable:", digest(a.html), "/ seven embedded payloads, notices and original scans")
    if a.zip:
        packaged(a.zip, inv)
        print("OK ZIP:", digest(a.zip))
    print(
        "OK",
        len(inv) + 1,
        "files incl. inventory, 11 scans / 13 pages; 172 archive groups, 112 inherited and 24 contract checks. Recorded evidence only.",
    )


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, BadZipFile, ET.ParseError) as ex:
        sys.exit("STOP: " + str(ex)[:180])
