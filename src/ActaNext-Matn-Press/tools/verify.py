#!/usr/bin/env python3
"""Check the released Press files and cross-check archived evidence offline. Standard library only.
Not a signature, an authentication decision, a fresh veraPDF run or a re-execution of the software.
Before installing dependencies, --exact also rejects extra files and directories.
"""

import sys

sys.dont_write_bytecode = True
import argparse, base64, json, re, unicodedata, zlib
import xml.etree.ElementTree as ET
from collections import Counter
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile
from records import ROOT, RELEASE, read, report, demo
from validate import audit, word, sha, keys, need

# Fixed for this release. This guard catches an independently regenerated inventory,
# not malicious replacement of the entire archive including the verifier itself.
SET_PIN = "e1e4a1696cadc2d19ff0dedbc795dbf8be0f41c7ce856bad745c5ef5a797c7a2"
FINANCE = "e3116b19fa8f12fe394e1e1e7faad69d7540e6f1f7758cc71ca4b88e27bd225f"
WASM = "6eeed8e1bc9ad7773038e48ff8f9e07e0ad228572c594b45e5357e9c2f7a0b2e"
EXAMPLES = ROOT / "examples"
SAMPLES = ROOT / "samples"
REPORTS = ROOT / "reports"


def binary(name):
    return (ROOT / name).read_bytes()


def parse(blob):
    return json.loads(blob, object_pairs_hook=keys)


def hex_sha(s):
    return bool(re.fullmatch(r"[a-f0-9]{64}", s))


def inventory(exact):
    manifest = ROOT / "SHA256SUMS"
    need(
        manifest.is_file() and not manifest.is_symlink() and 0 < manifest.stat().st_size < 100000,
        "Publication manifest",
    )
    txt = manifest.read_bytes().decode("ascii")
    names = set()
    folders = set()
    filtered = []
    for row in txt.splitlines(keepends=True):
        m = re.fullmatch(r"([0-9a-f]{64})  ([a-zA-Z0-9_./-]+)\n", row)
        need(m, "Manifest line")
        digest, name = m.groups()
        parts = name.split("/")
        need(
            not any(q in ["", ".", ".."] for q in parts) and name not in names and name != "SHA256SUMS",
            "Manifest path",
        )
        names.add(name)
        f = ROOT
        for j, part in enumerate(parts):
            f /= part
            need(not f.is_symlink(), "Unexpected symlink: " + name)
            if j < len(parts) - 1:
                folders.add(f.relative_to(ROOT).as_posix())
        need(
            f.is_file() and 0 < f.stat().st_size <= 6_000_000 and sha(f.read_bytes()) == digest,
            "Missing or changed: " + name,
        )
        if name != "tools/verify.py":
            filtered.append(row)
    need(
        "tools/verify.py" in names
        and sorted(names) == [r.split("  ")[1] for r in txt.splitlines()]
        and len({p.casefold() for p in names}) == len(names),
        "Manifest coverage/order",
    )
    need(sha("".join(filtered)) == SET_PIN, "Re-listed content differs from published release")
    if exact:
        for f in ROOT.rglob("*"):
            key = f.relative_to(ROOT).as_posix()
            need(
                not f.is_symlink()
                and (
                    (f.is_dir() and key in folders)
                    or (f.is_file() and (key in names or key == "SHA256SUMS"))
                ),
                "Extra path in exact mode: " + key,
            )
    print(
        "OK", len(names), "files listed; release inventory matches" + (" (no extras)" if exact else "")
    )
    return names


def axf(path):
    # Verify only the original training package and its literal fields. Full ledger
    # semantics, including rules and replay, live in bridge/ + the application tests.
    v = read(path)

    def checked(value):
        without = {k: x for k, x in value.items() if k != "sha"}
        text = json.dumps(without, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
        return sha(unicodedata.normalize("NFC", text)) == value["sha"]

    need(
        v["schema"] == "AXF-BUNDLE/1"
        and v["currency"] == "DZD"
        and v["trainingOnly"] is True
        and v["office"] == "oran"
        and checked(v),
        "AXF envelope",
    )
    end = None
    for i, e in enumerate(v["entries"], 1):
        need(
            checked(e)
            and e["seq"] == i
            and e["previous"] == end
            and e["ref"] == v["ref"]
            and e["actId"] == v["actId"]
            and e["office"] == v["office"],
            "Entry chain",
        )
        end = e["sha"]
    ledger = v["ledger"]
    need(end == ledger["last"] and ledger["seq"] == len(v["entries"]), "Entry count")
    for k in ("total", "office", "third"):
        b = ledger["balance"][k]
        need(
            int(b["paid"]) + int(b["outstanding"]) == int(b["total"])
            and int(b["available"]) + int(b["pending"]) == int(b["outstanding"]),
            "Amounts",
        )
    for k, val in ledger["balance"]["total"].items():
        need(
            int(val) == sum(int(ledger["balance"][o][k]) for o in ("office", "third")), "Account split"
        )
    return v


def office(zipfile, cases, names):
    m = read(REPORTS / "office-map.json")
    shared = m["shared"]
    pairs = m["downloads"]
    need(
        m["schema"] == "AXP-OFFICE-SOURCES/1"
        and m["trainingOnly"] is True
        and m["sha256"] == FINANCE
        and len(shared) == 28
        and len(pairs) == 12,
        "Office reference map",
    )
    need(
        all(x["press"] in names and sha(binary(x["press"])) == x["sha256"] for x in shared),
        "Office reference bytes",
    )
    if zipfile:
        need(
            zipfile.is_file() and zipfile.stat().st_size == 5992566,
            "Use the original Finance ZIP, not an unpacked folder",
        )
        raw = zipfile.read_bytes()
        need(sha(raw) == FINANCE, "Finance ZIP digest")
        with ZipFile(BytesIO(raw)) as z:
            need(z.testzip() is None and len(z.namelist()) == 246, "Finance archive")
            for record in shared:
                need(
                    z.read("ActaNext-Matn-Finance/" + record["office"]) == binary(record["press"]),
                    "Office/Press mismatch",
                )
        print("OK Finance 0.4.0 original ZIP; 28/28 shared files identical")
    matches = {}
    lookup = {q["id"]: q for q in cases}
    for item in pairs:
        q = lookup[item["case"]]
        pair = (item["ref"], item["mode"])
        step = ROOT / item["source"]
        v = axf(step)
        ledger = v["ledger"]
        doc = binary(item["word"])
        need(
            pair not in matches
            and v["ref"] == q["ref"] == item["ref"]
            and q["initial"]
            and q["name"] == step.name,
            "Training capture identity",
        )
        need(
            sha(step.read_bytes()) == item["sha256"] == q["source"]
            and item["tip"] == ledger["last"] == q["pin"]
            and sha(doc) == item["wordHash"]
            and item["pdfHash"] == q["sha256"],
            "Training capture anchors",
        )
        need(ledger["last"] in "\n".join(word(doc)), "Last Word entry pin")
        matches[pair] = (
            ledger["balance"],
            ledger["posted"]["calculation"]["lines"],
            [a["selection"] for a in cases if a["name"] == q["name"]],
        )
    for tail in ("0002", "0005", "0006", "0007", "0009", "0010"):
        ref = "ACT-2026-" + tail
        need(matches[ref, "device"] == matches[ref, "server"], "Different facts across modes")
    value = axf(EXAMPLES / "finance-bundle.json")
    other = axf(ROOT / "tests/data/office/finance-local-bundle.json")
    t = read(EXAMPLES / "finance-trace.json")
    b = value["ledger"]
    left = b["balance"]
    need(
        t["trainingOnly"] is True
        and t["lastObserved"] == b["last"]
        and len(value["entries"]) == 11
        and value["ref"] == t["reference"] == "ACT-2026-0014",
        "Example identity",
    )
    need(
        b["last"] != other["ledger"]["last"]
        and left == other["ledger"]["balance"]
        and [left[k]["outstanding"] for k in ("total", "office", "third")]
        == ["600000", "85000", "515000"]
        and left["total"]["paid"] == "400000"
        and left["total"]["pending"] == "0",
        "Example closing balance",
    )
    known = {x["choice"]: x for x in read(SAMPLES / "index.json")}
    for item in t["prints"].values():
        raw = (EXAMPLES / (item["name"] + ".docx")).read_bytes()
        d = item["docx"]
        a = known[item["type"]]
        need(
            d["sha256"] == sha(raw)
            and d["paragraphs"] == word(raw)
            and d["bytes"] == len(raw)
            and next((SAMPLES / a["dir"]).glob("*.docx")).read_bytes() == raw,
            "Financial Word",
        )
    for number, label in [(6, "word"), (7, "representation")]:
        d = read(EXAMPLES / (label + "-paragraphs.json"))
        raw = next((SAMPLES / f"AX{number:02}").glob("*.docx")).read_bytes()
        need(d["sha256"] == sha(raw) and word(raw) == d["paragraphs"], "Contract Word")
    print("OK 12 paired downloads across two modes; 14 journal chains; 5 pinned example Word files")


def xml_report(raw, rows):
    need(b"<!" not in raw and len(raw) < 120000, "Report format")
    tree = ET.fromstring(raw)
    ver = tree.find('buildInformation/releaseDetails[@id="apps"]')
    jobs = tree.findall("jobs/job")
    b = tree.find("batchSummary")
    expected = {r["folder"] + "/" + r["file"]: r for r in rows}
    need(
        len(expected) == len(jobs) == len(rows) == int(b.get("totalJobs"))
        and ver.get("version") == "1.30.4"
        and all(
            b.get(k) == "0" for k in ["failedToParse", "encrypted", "outOfMemory", "veraExceptions"]
        ),
        "Batch summary",
    )
    for job in jobs:
        item = job.find("item")
        name = item.findtext("name")
        need(name in expected, "Tested path")
        q = expected.pop(name)
        v = job.find("validationReport")
        d = v.find("details")
        need(
            int(item.get("size")) == q["size"]
            and q["compliant"] is True
            and v.get("profileName") == "PDF/A-2u validation profile"
            and v.get("jobEndStatus") == "normal"
            and v.get("isCompliant") == "true",
            "Saved validation status",
        )
        need(
            q["failedChecks"] == q["failedRules"] == 0
            and q["passedRules"] > 0
            and q["passedChecks"] > 0
            and all(
                q[k] == int(d.get(k))
                for k in ("passedChecks", "passedRules", "failedChecks", "failedRules")
            ),
            "Validation record",
        )
    need(not expected, "Saved validation batch has missing jobs")


def validated(meta, count):
    need(
        meta["profile"] == "PDF/A-2u"
        and meta["version"] == "1.30.4"
        and meta["validator"] == "veraPDF"
        and len(meta["results"]) == count,
        "Validation profile and batch length",
    )
    return meta["results"]


def identical(a, b):
    return {k: v for k, v in a.items() if k != "folder"} == {
        k: v for k, v in b.items() if k != "folder"
    }


def published():
    folder = REPORTS / "archive"
    idx = read(SAMPLES / "index.json")
    meta = read(folder / "validation.json")
    rows = validated(meta, 13)
    xml_report((folder / "vera.xml").read_bytes(), rows)
    need(
        len(idx) == 13
        and sum(q["pages"] for q in rows) == 17
        and sum(q["passedChecks"] for q in rows) == 362675,
        "Archive totals",
    )
    for i, (rec, q) in enumerate(zip(idx, rows, strict=True), 1):
        base = SAMPLES / rec["dir"]
        need(
            rec["dir"] == q["folder"] == f"AX{i:02}"
            and rec["file"] == q["file"]
            and rec["sha256"] == q["sha256"]
            and rec["pages"] == q["pages"],
            "Sample reference index",
        )
        facts = audit(base)
        need(all(q[k] == v for k, v in facts.items()), "Logical and archived observations differ")
        trace = read(base / "trace.json")
        need(
            trace["source"]["sha256"] == sha((EXAMPLES / rec["source"]).read_bytes())
            and rec["choice"] == trace["selection"],
            "Published origin",
        )
    print(
        "OK 13 sample sets: local PDF structure and logical content vs. Word, TXT, digests and archived XML"
    )
    return rows, meta


def gate(reference):
    with ZipFile(REPORTS / "AX05-tested.zip") as z:
        payload = {"payload/" + file.name: file.read_bytes() for file in (SAMPLES / "AX05").iterdir()}
        expected = set(payload) | {"SHA256SUMS", "result.json", "validation.json", "vera.xml"}
        need(
            len(expected) == len(z.namelist())
            and set(z.namelist()) == expected
            and z.testzip() is None,
            "Gate ZIP",
        )
        for k, b in payload.items():
            need(z.read(k) == b, "Gate payload")
        need(
            z.read("SHA256SUMS").decode("ascii")
            == "".join(sha(z.read(n)) + "  " + n + "\n" for n in sorted(expected - {"SHA256SUMS"})),
            "Gate inventory",
        )
        r = parse(z.read("result.json"))
        [v] = validated(parse(z.read("validation.json")), 1)
        xml_report(z.read("vera.xml"), [v])
        need(
            r == report("gate")
            and r["schema"] == "AXP-GATE/1"
            and r["trainingOnly"] is True
            and r["pinMatched"] is True
            and r["signature"] is False
            and r["professionalApproval"] is False
            and r["selection"] == "collection",
            "Gate scope",
        )
        need(
            r["source"] == read(SAMPLES / "AX05/trace.json")["source"]
            and r["pdf"] == v
            and identical(v, reference[4]),
            "Gate selection",
        )
    print("OK saved gate package identical to AX05 payload with its own saved validation")


def recovery(reference):
    directory = REPORTS / "recovery"
    index = read(directory / "index.json")
    rows = validated(read(directory / "validation.json"), 6)
    xml_report((directory / "vera.xml").read_bytes(), rows)
    rebuilt = demo()
    need(
        index["schema"] == "AXV-INDEX/1"
        and index["trainingOnly"] is True
        and not index["externallyTestedByThisCommand"]
        and index["count"] == 6
        and index["documents"] == 9
        and index["pages"] == 10
        and index["office"] == "oran"
        and index["seal"] == rebuilt[-1]["record"]["hash"],
        "Saved recovery index",
    )
    need(sum(q["passedChecks"] for q in rows) == 211953, "Recovery checks")
    for i, (item, v, calc) in enumerate(zip(index["records"], rows, rebuilt, strict=True), 1):
        expected = calc["record"]
        key = f"S{i:02}"
        ext = ".json" if expected["kind"] == "finance" else ".docx"
        need(
            item == {"dir": key, "original": "originals/" + key + ext, **expected}
            and key == v["folder"]
            and identical(v, reference[int(calc["sample"][2:]) - 1]),
            "Recovered set, seal or checks",
        )
    print("OK AXV example: 6 chain records recomputed, 9 documents and 10 saved pages matched")


def expanded(cases, reference):
    summary = report("summary")
    unit = report("node")
    cmd = report("commands")
    ui = report("browser")
    shelf = report("vault")
    probes = report("probes")
    rows = validated(report("validation"), 82)
    for i in range(2):
        xml_report((RELEASE / f"vera-{i + 1}.xml").read_bytes(), rows[i * 41 : i * 41 + 41])
    for i, (q, v, p) in enumerate(zip(cases, rows, probes["files"], strict=True), 1):
        need(
            q["id"] == v["folder"] == p["id"] == f"QA{i:03}"
            and q["pdf"] == v["file"] == p["file"]
            and hex_sha(q["sha256"])
            and q["sha256"] == v["sha256"] == p["sha256"],
            "Case identity",
        )
        need(
            q["bytes"] == v["size"]
            and q["pages"] == v["pages"]
            and q["words"] == v["wordFiles"]
            and all(
                p[k] == v[k] for k in ("size", "wordFiles", "pages", "paragraphs", "fields", "glyphs")
            )
            and p["members"] == 3 + 2 * q["words"],
            "Case counts",
        )
        need(all(hex_sha(q[k]) for k in ("source", "pin", "zip")), "Case pin")
        if i <= 13:
            need(identical(v, reference[i - 1]), "Reference case mismatch")
        if q["group"] != "stress":
            path = (EXAMPLES if q["group"] == "demo" else ROOT / "tests/data/office") / q["name"]
            need(
                q["source"] == sha(path.read_bytes())
                and q["pin"]
                == (read(path)["ledger"]["last"] if path.suffix == ".json" else q["source"]),
                "Case source hash",
            )
    need(
        len({q["source"] for q in cases}) == summary["distinctSourceFiles"] == 25
        and len({q["sha256"] for q in cases})
        == len({q["zip"] for q in cases})
        == summary["distinctPdfHashes"]
        == summary["pdfFiles"]
        == 82,
        "Unique case counts",
    )
    need(
        dict(Counter(q["group"] for q in cases))
        == summary["inputsByGroup"]
        == {"demo": 13, "downloads": 59, "drafts": 4, "stress": 6},
        "Case distribution",
    )
    need(
        {k: sum(r[k] for r in rows) for k in summary["validation"]}
        == summary["validation"]
        == dict(
            size=24057046,
            pages=138,
            wordFiles=127,
            paragraphs=1412,
            fields=8063,
            glyphs=169717,
            passedChecks=2942599,
            failedChecks=0,
        ),
        "Validation totals",
    )
    need(
        probes["totals"]["bookmarks"]
        == summary["bookmarks"]
        == sum(p["bookmarks"] for p in probes["files"])
        == 177
        and summary["outputMembers"]
        == probes["totals"]["members"]
        == sum(p["members"] for p in probes["files"])
        == 500,
        "Packed totals",
    )
    need(
        len(probes["rasterChecks"]) == summary["rasterComparisons"] == 35
        and probes["dpi"] == 144
        and probes["negativeControlShift7px"]["unmatchedPct"] > 2,
        "Raster evidence",
    )
    need(
        max(x["grayMAE"] for x in probes["rasterChecks"])
        == summary["maxGrayMAE"]
        == probes["maxGrayMAE"]
        <= 6
        and max(x["unmatchedPct"] for x in probes["rasterChecks"])
        == summary["maxUnmatchedPct"]
        == probes["maxUnmatchedPct"]
        < 2,
        "Raster tolerances",
    )
    need(
        summary["groups"]
        == dict(
            node=len(unit["tests"]),
            python=len(cmd),
            pressBrowser=len(ui["groups"]),
            vaultBrowser=len(shelf["groups"]),
        )
        == dict(node=51, python=14, pressBrowser=15, vaultBrowser=11)
        and summary["passed"] == 91
        and summary["failed"] == 0,
        "QA group counts",
    )
    need(
        sorted(unit["modules"])
        == sorted(p.relative_to(ROOT).as_posix() for p in (ROOT / "src").glob("*.mjs"))
        and min(q["lines"] for q in unit["modules"].values()) >= 70,
        "Unit coverage",
    )
    need(
        ui["cases"]["normal"] == [q["id"] for q in cases]
        and ui["cases"]["limited"] == [q["id"] for q in cases[:13]],
        "Browser byte comparisons",
    )
    for s, count in [(ui, 221), (shelf, 119)]:
        need(
            not s["errors"]
            and not s["external"]
            and s["html"] == summary["html"]
            and s["chromium"] == summary["tools"]["chromium"]
            and all(w == summary["widths"] for w in s["layouts"].values())
            and s["totalLayouts"] == sum(map(len, s["layouts"].values())) == count,
            "Browser scope",
        )
    need(len(set(summary["widths"])) == 17 and summary["layouts"] == 340, "Display widths")
    print("OK archived QA: 91 groups / 340 layouts / 82 validated PDF hashes / 35 raster comparisons")


def unpack(s):
    obj = zlib.decompressobj()
    b = obj.decompress(base64.b64decode(s, validate=True), 5000000)
    need(obj.eof and not obj.unused_data, "Embedded compressed data")
    return b


def page(meta):
    raw = binary("ActaNext-Press-AR.html")
    need(sha(raw) == report("summary")["html"], "Published HTML digest")
    src = raw.decode("utf8")

    def embedded(key):
        [block] = re.findall(
            r'<script type="application/json" id="' + key + r'">(.*?)</script>', src, re.S
        )
        return parse(block)

    need(
        src.count("<script") == 3
        and "connect-src 'none'" in src
        and "script src=" not in src
        and "/api/v1/" not in src,
        "Page container",
    )
    v = embedded("assets")
    need(
        v["plan"] == read(EXAMPLES / "plan.json")
        and v["report"] == meta
        and v["rules"] == read(ROOT / "bridge/fixtures/tariffs.json"),
        "Embedded data",
    )
    need(
        len(v["assets"]) == 5
        and all(unpack(data) == binary(p) for p, data in v["assets"].items())
        and sha(unpack(v["wasm"])) == WASM,
        "Embedded font, ICC or shaping data",
    )
    need(
        len(v["samples"]) == 3
        and all(unpack(data) == (EXAMPLES / name).read_bytes() for name, data in v["samples"].items()),
        "Embedded sources",
    )
    need(
        embedded("licenses") == binary("docs/THIRD_PARTY.txt").decode("utf8")
        and len(parse(unpack(v["cache"]))["docs"]) == 12,
        "Browser notices or restricted fallback",
    )
    print(
        "OK self-contained HTML, embedded fonts, ICC, WASM, profiles, examples, notices and saved results"
    )


def documentation(cases):
    pdf = binary("docs/ActaNext-Press-Guide-AR.pdf")
    need(
        pdf.startswith(b"%PDF-")
        and len(re.findall(rb"/Type /Page\b", pdf)) == 13
        and pdf.count(b"/Subtype /Link") == 24
        and b"/URI" not in pdf,
        "Guide PDF",
    )
    guide = binary("docs/guide/Guide-AR.html").decode("utf8")
    need(
        len(re.findall(r'<section class="sheet"', guide)) == 13
        and len(set(re.findall(r'src="img/(.+?\.png)"', guide))) == 14,
        "Guide illustrations",
    )
    for link in re.findall(r'<(?:img|link)\b[^>]*?(?:src|href)="([^"<>]+)"', guide):
        need((ROOT / "docs/guide" / link).is_file(), "Guide source link")
    for doc in ["README-AR.md", "docs/FORMAT.md", "docs/ORIGINS.md"]:
        path = ROOT / doc
        for name in re.findall(r"\]\((?!https://)([^() ]+)\)", path.read_text("utf8")):
            need((path.parent / name).is_file(), "Documentation reference: " + name)
    with ZipFile(ROOT / "docs/ActaNext-Press-Review-AR.xlsx") as w:
        need(
            w.testzip() is None
            and all(
                "vbaProject" not in n
                and "externalLink" not in n
                and b'TargetMode="External"' not in w.read(n)
                for n in w.namelist()
            ),
            "Workbook archive",
        )
        titles = ET.fromstring(w.read("xl/workbook.xml")).findall("./{*}sheets/{*}sheet")
        need(len(titles) == 9, "Worksheet count")
        sheets = [ET.fromstring(w.read(f"xl/worksheets/sheet{j}.xml")) for j in range(1, 10)]
        need(
            [s.find("{*}dimension").get("ref") for s in sheets]
            == [
                "A1:H30",
                "A1:I53",
                "A1:I18",
                "A1:L87",
                "A1:H30",
                "A1:H19",
                "A1:F96",
                "A1:K41",
                "A1:G19",
            ],
            "Workbook dimensions",
        )
        need(
            all(
                s.find("./{*}sheetViews/{*}sheetView").get("rightToLeft") == "1"
                and s.find(".//{*}pane").get("state") == "frozen"
                for s in sheets
            ),
            "Workbook views",
        )
        need(
            sum(len(s.findall(".//{*}hyperlink")) for s in sheets) == 236
            and sum(len(s.findall(".//{*}f")) for s in sheets) == 51
            and sum(len(s.findall(".//{*}dataValidation")) for s in sheets) == 5,
            "Workbook navigation and formulas",
        )

        def val(i, k):
            c = sheets[i - 1].find(f'.//{{*}}c[@r="{k}"]')
            return c.findtext("./{*}is/{*}t") if c.get("t") == "inlineStr" else c.findtext("{*}v")

        for i, n in enumerate([48, 48, 13, 13, 14], 11):
            need([val(1, f"{j}{i}") for j in "CEG"] == ["0", "0", str(n)], "Summary cache")
        for num, cols, end in [(2, "EF", 53), (3, "FG", 18), (9, "F", 19)]:
            need(
                all(val(num, f"{col}{r}") == "لم يُختبر" for col in cols for r in range(6, end + 1)),
                "Human forms must be unfilled",
            )
        need(
            [val(4, f"L{i}") for i in range(6, 88)] == [q["sha256"] for q in cases]
            and val(6, "H11") == val(6, "A19") == report("summary")["lastSeal"],
            "Workbook case evidence",
        )
        need([val(8, "J" + str(r)) for r in range(6, 42)] == ["1"] * 35 + ["0"], "Raster formula cache")
    print(
        "OK Arabic guide: 13 pages, 14 illustrations, 24 links; workbook: 9 RTL sheets, 51 formula caches, no recorded human decisions"
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--exact", action="store_true")
    parser.add_argument(
        "--finance",
        type=Path,
        help="Optional original ActaNext-Matn-Finance.zip for direct byte comparison",
    )
    args = parser.parse_args()
    names = inventory(args.exact)
    cases = report("render-index")
    office(args.finance, cases, names)
    ref, meta = published()
    gate(ref)
    recovery(ref)
    expanded(cases, ref)
    page(meta)
    documentation(cases)
    print("PASS offline inventory and stored evidence. Not a signature or a fresh PDF/A run.")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        sys.exit("FAIL: " + str(exc)[:220])
