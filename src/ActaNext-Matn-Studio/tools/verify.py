#!/usr/bin/env python3
"""Read-only verification of a pristine studio delivery. Requires only Python 3.11+.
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
    docs/THIRD_PARTY_NOTICES.txt docs/ActaNext-Studio-Guide-AR.pdf docs/ActaNext-Studio-Review-AR.xlsx
    db/004-studio.sql app/Services/Studio.php domain/mandates.mjs domain/studio.mjs web/studio.css
    web/components/Studio.vue web/components/Designer.vue web/components/ExtractClause.vue web/extract.mjs
    web/components/Mandates.vue web/components/Library.vue web/components/RecipeEditor.vue web/components/AgentForm.vue
    tests/studio.test.mjs tests/extract.test.mjs tests/studio_ui.py tools/portable.mjs tools/guide.py tools/book.py
    docs/guide/Guide-AR.html examples/ActaNext-Representation-AR-r6.docx examples/representation-paragraphs.json
    examples/office-template.json examples/office-clause.json evidence/studio-local.json evidence/studio-shared.json
    ActaNext-Studio-AR.html examples/ActaNext-Sale-AR-r2.docx evidence/run.log.txt evidence/restore.json""".split()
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
    need(doc("package-lock.json")["version"] == version == "0.3.0", "Wrong front-end version")
    packages = doc("composer.lock")["packages"]
    need(
        any(
            d["name"] == "laravel/framework" and d["version"].lstrip("v") == "13.46.0" for d in packages
        ),
        "Framework lock",
    )
    routes = (ROOT / "routes/api.php").read_text(encoding="utf8")
    need(
        len(re.findall(r"^\s*\['(?:GET|POST|DELETE|PATCH|PUT)',", routes, re.M)) == 34,
        "Operation inventory",
    )
    api_doc = (ROOT / "docs/API-AR.md").read_text(encoding="utf8")
    route_set = re.findall(r"^\s*\['(GET|POST|DELETE|PATCH|PUT)', '([^']+)',", routes, re.M)
    documented = [
        (method, path)
        for methods, path in re.findall(r"^\| ([A-Z /]+) \| `([^`]+)` \|", api_doc, re.M)
        for method in methods.split(" / ")
    ]
    need(len(set(route_set)) == 34 and sorted(route_set) == sorted(documented), "API references")
    for kind in ("template", "clause"):
        example = doc("examples/office-" + kind + ".json")
        need(
            example["action"] == "save"
            and example["expected"] == 0
            and example["recipe"]["kind"] == kind,
            "Recipe example: " + kind,
        )
    page = Resources()
    page.feed((ROOT / "public/desk/index.html").read_text(encoding="utf8"))
    need(
        len(page.targets) >= 3
        and all(t.startswith("/desk/assets/") and "public" + t in entries for t in page.targets),
        "Missing desk entry points",
    )
    standalone = (ROOT / "ActaNext-Studio-AR.html").read_text(encoding="utf8")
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
    print("OK    Office", version, "| 34 API operations | assets, lockfiles and portable notices")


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
        "# pass 39" in log
        and "# fail 0" in log
        and "36 groups passed" in log
        and "BROWSER PASS 21 140" in log
        and "STUDIO PASS studio-shared 14 168" in log
        and "STUDIO PASS studio-local 15 168" in log
        and "Word parity: identical bytes and paragraph lists across office and portable." in log
        and "Acceptance complete." in log
        and not re.search(r"^not ok |^Traceback", log, re.M),
        "Incomplete test log",
    )
    d, w, l, r = (
        doc("evidence/" + n + ".json") for n in ("integration", "browser", "portable", "restore")
    )
    u, p = doc("evidence/studio-shared.json"), doc("evidence/studio-local.json")
    for item, n in [(d, 36), (w, 21), (l, 8), (u, 14), (p, 15)]:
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
        l["portableSha256"] == entries["ActaNext-Studio-AR.html"],
        "Standalone file was not the tested build",
    )
    need(
        r["sameLedgerAndArtifacts"]
        and r["replayedSessions"] == 0
        and all(
            r["sourceAndRestored"][k] == n
            for k, n in {
                "offices": 2,
                "files": 21,
                "events": 178,
                "revisions": 40,
                "reviewDecisions": 9,
                "attachments": 58,
                "word": 4,
                "studioEvents": 17,
                "published": 4,
                "mandateVersions": 6,
                "mandateChecks": 6,
            }.items()
        )
        and r["sourceAndRestored"]["sha256OrderedLeaves"] in log,
        "Restore evidence",
    )
    for run, profile, http in [(u, "studio-shared", [[409, "changes"]]), (p, "studio-local", [])]:
        need(
            run["profile"] == profile
            and run["expectedHttp"] == http
            and not run["pageErrors"]
            and not run["externalRequests"]
            and run["word"]["exactAfterPublication"]
            and run["oldRelease"] == "1.0.0"
            and run["newRelease"] == "1.1.0",
            "Studio browser evidence: " + profile,
        )
        need(
            len(run["widths"]) == 14
            and len(run["layouts"]) == 12
            and min(run["widths"]) == 320
            and max(run["widths"]) == 1680
            and sum(run["layouts"].values()) == run["layoutChecks"] == 168,
            "Studio layouts: " + profile,
        )
    need(u["word"] == p["word"] and u["tests"][:13] == p["tests"][:13], "Studio profiles disagree")
    print(
        "OK    Saved evidence: 39 + 36 + 21 + 8 + 14 + 15 = 133 | 476 layouts | restore, 0 replayed sessions"
    )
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
    details = d["studio"]
    need(
        details["pinned"] == 4
        and details["checkedParagraphs"] == 22
        and details["sameDocumentAfterPublish"]
        and details["oldProofCount"] == 6
        and details["newProofCount"] == 5
        and details["oldRelease"] == u["oldRelease"]
        and details["newRelease"] == u["newRelease"],
        "Studio publication scenario",
    )
    word(
        "evidence/studio-sale-r4.docx",
        {"sha256": details["wordSHA256"], "bytes": details["bytes"]},
        4,
        22,
    )
    sample6 = doc("examples/representation-paragraphs.json")
    need(
        sample6["sha256"] == u["word"]["sha256"]
        and sample6["bytes"] == u["word"]["bytes"]
        and sample6["version"] == u["word"]["ordinal"] == 6
        and u["word"]["paragraphs"] == 22
        and all(t in "\n".join(sample6["paragraphs"]) for t in ("SIM-ENT-777", "SIM-POA-572", "1.0.0")),
        "Portable/office Word evidence",
    )
    word("examples/ActaNext-Representation-AR-r6.docx", sample6, 6, 22)
    guide = (ROOT / "docs/guide/Guide-AR.html").read_text(encoding="utf-8")
    html = Resources()
    html.feed(guide)
    need(guide.count('<section class="sheet') == 13 and sample6["sha256"] in guide, "Guide references")
    for t in html.targets:
        if t.startswith("#"):
            need(t[1:] in html.ids, "Guide anchor: " + t)
        else:
            need(
                (ROOT / "docs/guide" / t).resolve().relative_to(ROOT).as_posix() in entries,
                "Missing guide asset: " + t,
            )
    pdf = (ROOT / "docs/ActaNext-Studio-Guide-AR.pdf").read_bytes()
    need(pdf.startswith(b"%PDF-") and pdf.rstrip().endswith(b"%%EOF"), "PDF envelope")
    with (ROOT / "docs/decision-gates.csv").open(encoding="utf-8-sig") as f:
        gates = list(csv.reader(f))[1:]
    need([g[0] for g in gates] == [f"A{i:02}" for i in range(1, 13)], "Decision gates")
    book = office_package("docs/ActaNext-Studio-Review-AR.xlsx")
    need(len(book["xl/workbook.xml"].findall(".//{*}sheet")) == 5, "Workbook sheets")
    for i, n in enumerate([24, 41, 138, 17, 29], 1):
        sheet = book[f"xl/worksheets/sheet{i}.xml"]
        need(
            sheet.find(".//{*}sheetView").get("rightToLeft") == "1"
            and len(sheet.findall(".//{*}row")) == n,
            "Worksheet " + str(i),
        )
    manual = book["xl/worksheets/sheet2.xml"]
    for i in range(6, 42):
        for col in "EF":
            cell = manual.find(f".//{{*}}c[@r='{col}{i}']")
            need(
                cell is not None and "".join(cell.itertext()) == "لم يُختبر",
                "Human decisions must start blank",
            )
    recorded = book["xl/worksheets/sheet3.xml"]
    originals = re.findall(r"^ok \d+ - (.+)$", log, re.M) + [
        t for record in (d, w, l, u, p) for t in record["tests"]
    ]
    need(len(originals) == 133, "Count of original automation captions")
    for i, test in enumerate(originals, 6):
        cell = recorded.find(f".//{{*}}c[@r='E{i}']")
        need(
            cell is not None and "".join(cell.itertext()) == test,
            "Recorded test caption #" + str(i - 5),
        )
    print("OK    Guide and 5 RTL worksheets | 36 manual steps per office | 12 decision gates")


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
    except (
        ValueError,
        TypeError,
        KeyError,
        IndexError,
        AttributeError,
        OSError,
        ET.ParseError,
        BadZipFile,
    ) as exc:
        print("FAIL ", exc, file=sys.stderr)
        return 1
    print("Delivery checks passed. This does not run the application or confer professional approval.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
