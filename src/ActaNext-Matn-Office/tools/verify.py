#!/usr/bin/env python3
"""Read-only verification of a pristine pilot delivery. Requires only Python 3.11+.
This checks a local SHA256SUMS and cross-references, not publisher identity or legal validity.
"""

from pathlib import Path, PurePosixPath
from hashlib import sha256
from zipfile import ZipFile, BadZipFile
from html.parser import HTMLParser
from xml.etree import ElementTree as ET
import argparse, json, csv, sys, re

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = "SHA256SUMS"


def need(cond, msg):
    if not cond:
        raise ValueError(msg)


def sha(rel):
    return sha256((ROOT / rel).read_bytes()).hexdigest()


def doc(rel):
    return json.loads((ROOT / rel).read_text(encoding="utf8"))


def manifest(exact):
    entries = {}
    for line in (ROOT / MANIFEST).read_text(encoding="utf8").splitlines():
        m = re.fullmatch(r"([a-f0-9]{64})  ([A-Za-z0-9._/-]+)", line)
        need(m, "Bad SHA256SUMS format")
        h, name = m.groups()
        path = PurePosixPath(name)
        need(
            not path.is_absolute()
            and ".." not in path.parts
            and str(path) == name
            and name != MANIFEST
            and name not in entries,
            "Unsafe or repeated file: " + name,
        )
        f = ROOT / name
        need(
            f.is_file() and not f.is_symlink() and f.resolve() == f.absolute(),
            "Missing or linked: " + name,
        )
        need(sha(name) == h, "Digest differs: " + name)
        entries[name] = h
    required = """tools/verify.py tools/lab.py README-AR.md package-lock.json composer.lock public/desk/index.html
    web/store.js web/components/ClauseEditor.vue web/portable/adapter.js domain/document.mjs domain/engine.mjs
    domain/cdm-v2.schema.json routes/api.php bin/verify-ledger.php tests/restore.sh tests/domain.test.mjs
    tests/integration.py tests/browser.py tests/portable.py docs/API-AR.md docs/Acceptance-AR.md docs/Engineering-AR.md
    docs/THIRD_PARTY_NOTICES.txt docs/ActaNext-Pilot-Guide-AR.pdf docs/ActaNext-Pilot-Acceptance-AR.xlsx
    ActaNext-Local-AR.html examples/ActaNext-Sale-AR-r2.docx evidence/run.log.txt evidence/restore.json""".split()
    need(set(required) <= entries.keys(), "Incomplete delivery list")
    if exact:
        actual = {
            f.relative_to(ROOT).as_posix() for f in ROOT.rglob("*") if f.is_file() or f.is_symlink()
        }
        need(
            actual == set(entries) | {MANIFEST},
            "Additional files found. Run --exact only on a fresh extraction.",
        )
    print("OK    SHA-256:", len(entries), "listed files")
    return entries


class Resources(HTMLParser):
    def __init__(self):
        super().__init__()
        self.targets = []
        self.ids = []

    def handle_starttag(self, tag, attrs):
        self.targets.extend(v for k, v in attrs if k in ("href", "src") and v)
        self.ids.extend(v for k, v in attrs if k == "id")


def builds(entries):
    for f in entries:
        if f.endswith(".json") or f == "composer.lock":
            doc(f)
    version = doc("package.json")["version"]
    need(doc("package-lock.json")["version"] == version == "0.2.0", "Wrong front-end version")
    packages = doc("composer.lock")["packages"]
    need(
        any(
            d["name"] == "laravel/framework" and d["version"].lstrip("v") == "13.46.0" for d in packages
        ),
        "Framework lock",
    )
    routes = (ROOT / "routes/api.php").read_text(encoding="utf8")
    need(
        len(re.findall(r"^\s*\['(?:GET|POST|DELETE|PATCH|PUT)',", routes, re.M)) == 29,
        "Operation inventory",
    )
    page = Resources()
    page.feed((ROOT / "public/desk/index.html").read_text(encoding="utf8"))
    need(
        len(page.targets) >= 3
        and all(t.startswith("/desk/assets/") and "public" + t in entries for t in page.targets),
        "Missing desk entry points",
    )
    standalone = (ROOT / "ActaNext-Local-AR.html").read_text(encoding="utf8")
    local = Resources()
    local.feed(standalone)
    need(
        not local.targets
        and {"app", "licenses"} <= set(local.ids)
        and "default-src 'none'" in standalone
        and "/api/v1/" not in standalone,
        "Standalone build is not self-contained",
    )
    licenses = re.search(
        r'<script type="application/json" id="licenses">(.*?)</script>', standalone, re.S
    )
    need(
        licenses
        and json.loads(licenses.group(1))
        == (ROOT / "docs/THIRD_PARTY_NOTICES.txt").read_text(encoding="utf8"),
        "Standalone notices",
    )
    print("OK    Office", version, "| 29 API operations | assets, lockfiles and portable notices")


def office_package(name):
    result = {}
    with ZipFile(ROOT / name) as z:
        need(
            z.testzip() is None and len(set(z.namelist())) == len(z.namelist()),
            "Office ZIP/CRC: " + name,
        )
        for item in z.namelist():
            need(not item.lower().endswith((".bin", ".exe")), "Unexpected embedded file")
            if item.endswith((".xml", ".rels")):
                result[item] = ET.fromstring(z.read(item))
                if item.endswith(".rels"):
                    need(
                        all(t.get("TargetMode", "") != "External" for t in result[item]),
                        "External relationship",
                    )
    return result


def word(filename, info, ord_num, paragraphs):
    need(info["sha256"] == sha(filename), "Word evidence SHA: " + filename)
    if "bytes" in info:
        need(info["bytes"] == (ROOT / filename).stat().st_size, "Word length")
    parts = office_package(filename)
    body = parts["word/document.xml"]
    footer = parts["word/footer1.xml"]
    rows = body.findall(".//{*}body/{*}p")
    need(
        len(rows) == paragraphs
        and len(body.findall(".//{*}rtl")) > 0
        and all(row.find("./{*}pPr/{*}bidi") is not None for row in rows),
        "Paragraphs or RTL: " + filename,
    )
    need(
        "مسودة تجريبية" in "".join(footer.itertext()) and footer.find(".//{*}fldSimple") is not None,
        "Footer: " + filename,
    )

    def text(p):
        out = []
        for n in p.iter():
            tag = n.tag.split("}")[-1]
            if tag == "t":
                out.append(n.text or "")
            if tag == "br":
                out.append("\n")
            if tag == "tab":
                out.append("\t")
        return "".join(out)

    lines = list(map(text, rows))
    need(
        lines[0].endswith("مراجعة " + str(ord_num)) and "مسودة تجريبية" in lines[0],
        "Revision label: " + filename,
    )
    if "reference" in info:
        need(
            info["reference"] in lines[0] and info["paragraphs"] == lines,
            "Word text differs from captured preview",
        )
    print("OK    Word r" + str(ord_num), len(lines), "paragraphs |", filename)


def artifacts(entries):
    log = (ROOT / "evidence/run.log.txt").read_text(encoding="utf8")
    need(
        "# pass 20" in log
        and "# fail 0" in log
        and "23 groups passed" in log
        and "BROWSER PASS 21 140" in log
        and "Acceptance complete." in log,
        "Incomplete test log",
    )
    d, w, l, r = (
        doc("evidence/" + n + ".json") for n in ("integration", "browser", "portable", "restore")
    )
    for item, n in [(d, 23), (w, 21), (l, 8)]:
        need(
            item["passed"] == len(item["tests"]) == n and all(s in log for s in item["tests"]),
            "Test log mismatch",
        )
    need(
        w["expectedHttp"] == [[412, "document"]]
        and not w["externalRequests"]
        and not w["uncaughtErrors"]
        and w["lostReplySimulated"],
        "Browser evidence",
    )
    need(
        len(w["layout"]["widths"]) == 14 and sum(w["layout"]["areas"].values()) == 140,
        "Layout verification",
    )
    need(
        l["portableSha256"] == entries["ActaNext-Local-AR.html"],
        "Standalone file was not the tested build",
    )
    need(
        r["sameLedgerAndArtifacts"]
        and r["replayedSessions"] == 0
        and r["sourceAndRestored"]["files"] == 18
        and r["sourceAndRestored"]["sha256OrderedLeaves"] in log,
        "Restore evidence",
    )
    print("OK    Saved evidence: 20 + 23 + 21 + 8 | 140 layout checks | restore, 0 replayed sessions")
    sample = doc("examples/word-paragraphs.json")
    need(
        sample["version"] == 2 and d["word"]["pinned"] == 7 and d["word"]["headAtExecution"] == 8,
        "Expected revision pins",
    )
    word("examples/ActaNext-Sale-AR-r2.docx", sample, 2, 14)
    word("evidence/verified-r7.docx", d["word"], 7, d["word"]["checkedParagraphs"])
    word(
        "evidence/browser-verified.docx",
        w["document"],
        w["document"]["ordinal"],
        w["document"]["paragraphs"],
    )
    pdf = (ROOT / "docs/ActaNext-Pilot-Guide-AR.pdf").read_bytes()
    need(pdf.startswith(b"%PDF-") and pdf.rstrip().endswith(b"%%EOF"), "PDF envelope")
    with (ROOT / "docs/decision-gates.csv").open(encoding="utf-8-sig") as f:
        gates = list(csv.reader(f))[1:]
    need([g[0] for g in gates] == [f"A{i:02}" for i in range(1, 13)], "Decision gates")
    book = office_package("docs/ActaNext-Pilot-Acceptance-AR.xlsx")
    need(len(book["xl/workbook.xml"].findall(".//{*}sheet")) == 5, "Workbook sheets")
    for i, n in enumerate([24, 25, 77, 17, 29], 1):
        sheet = book[f"xl/worksheets/sheet{i}.xml"]
        need(
            sheet.find(".//{*}sheetView").get("rightToLeft") == "1"
            and len(sheet.findall(".//{*}row")) == n,
            "Worksheet " + str(i),
        )
    print("OK    Guide and 5 RTL worksheets | 20 manual steps per office | 12 decision gates")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--exact", action="store_true", help="Also reject extra files, before installation only"
    )
    args = parser.parse_args()
    try:
        entries = manifest(args.exact)
        builds(entries)
        artifacts(entries)
    except (ValueError, KeyError, OSError, ET.ParseError, BadZipFile) as exc:
        print("FAIL ", exc, file=sys.stderr)
        return 1
    print("Delivery checks passed. This does not run the application or confer professional approval.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
