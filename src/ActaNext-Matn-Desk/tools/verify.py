#!/usr/bin/env python3
"""Local, read-only check of the Desk DISTRIBUTION (not the generated lab).
Python 3.11+ standard library only. Checks recorded evidence, not authentication,
clinical/legal approval, production security, a fresh build or a new PDF/A run.
Before running any supplied code compare the public ZIP digest independently.
"""

from hashlib import sha256
from pathlib import Path, PurePosixPath
from zipfile import ZipFile, BadZipFile
from io import BytesIO
import argparse
import json
import re
import sys
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
NAME = "ActaNext-Matn-Desk"
TOP = "ActaNext-Desk-AR.html"
HTML_DIGEST = "168a93639abb649cf44092def913df20c09d5596ad0c0f6bf20c6ae0cc070108"
PDF_DIGEST = "870598271d9a538552161bccdd66053a3d26abacc3cb06c394ef7fc2f391e71b"
CASE = "ActaNext-Desk-Case-AR.zip"
KIT_DETAILS = {
    "Finance": ("e3116b19fa8f12fe394e1e1e7faad69d7540e6f1f7758cc71ca4b88e27bd225f", 246),
    "Press": ("724d1dde0ddb5508a8dbf2518f97e53f9cb6a4a87e6bc993f8251a069376b7c1", 221),
}


def need(value, msg):
    if not value:
        raise ValueError(msg)


def valid(name):
    path = PurePosixPath(name)
    need(
        re.fullmatch("[A-Za-z0-9_./+-]+", name)
        and not path.is_absolute()
        and ".." not in path.parts
        and str(path) == name,
        "Non-canonical file path",
    )


def raw(n, limit=48_000_000):
    valid(n)
    q = ROOT / n
    need(
        q.resolve().is_relative_to(ROOT)
        and not q.is_symlink()
        and q.is_file()
        and 0 < q.stat().st_size <= limit,
        "Bad file: " + n,
    )
    b = q.read_bytes()
    need(len(b) == q.stat().st_size, "File changed while reading")
    return b


def sha(data):
    return sha256(data).hexdigest()


def digest(n):
    return sha(raw(n))


def pairs(data):
    out = {}
    for k, x in data:
        need(k not in out, "Duplicate key")
        out[k] = x
    return out


def decode(b):
    return json.loads(b.decode("utf8"), object_pairs_hook=pairs)


def report(key):
    return decode(raw("reports/" + key + ".json"))


def manifest(wire):
    out = {}
    for line in wire.decode("utf8").splitlines():
        sig, sep, target = line.partition("  ")
        valid(target)
        need(sep and re.fullmatch("[a-f0-9]{64}", sig) and target not in out, "Invalid inventory")
        out[target] = sig
    return out


def listing(strict):
    expected = manifest(raw("SHA256SUMS"))
    need(
        "SHA256SUMS" not in expected and expected.get(TOP) == HTML_DIGEST and "tools/verify.py" in expected,
        "Distribution manifest",
    )
    for name, word in expected.items():
        need(digest(name) == word, "Changed file: " + name)
    found = set()
    for f in ROOT.rglob("*"):
        rel = f.relative_to(ROOT).as_posix()
        need(not f.is_symlink(), "Symlink in release: " + rel)
        if f.is_dir():
            continue
        if not strict and ("__pycache__" in f.parts or ".ruff_cache" in f.parts):
            continue
        if strict or rel.startswith(("overlay/", "kits/", "tests/", "tools/", "reports/captures/")):
            need(rel in expected or rel == "SHA256SUMS", "Extra file: " + rel)
        found.add(rel)
    if strict:
        need(found == set(expected) | {"SHA256SUMS"}, "Exact inventory")
    print("OK SHA-256:", len(expected), "listed files" + (" · exact inventory" if strict else ""))
    return expected


def members(z, prefix="", cap=90_000_000):
    seen = set()
    size = 0
    result = []
    for entry in z.infolist():
        name = entry.filename
        valid(name)
        size += entry.file_size
        need(
            name.startswith(prefix)
            and ".." not in name
            and not entry.flag_bits & 1
            and 0 < entry.file_size <= 48_000_000
            and name not in seen
            and size <= cap
            and (entry.external_attr >> 16) & 0o170000 in (0, 0o100000),
            "Unexpected member",
        )
        seen.add(name)
        result.append(name[len(prefix) :])
    need(z.testzip() is None, "CRC failed")
    return result


def baseline():
    for title, (sig, n) in KIT_DETAILS.items():
        base = "ActaNext-Matn-" + title
        wire = raw("kits/" + base + ".zip")
        need(sha(wire) == sig, "Wrong kit " + title)
        with ZipFile(BytesIO(wire)) as z:
            lead = base + "/"
            keys = members(z, lead)
            entries = manifest(z.read(lead + "SHA256SUMS"))
            need(
                len(keys) == n
                and set(keys) == set(entries) | {"SHA256SUMS"}
                and all(sha(z.read(lead + k)) == v for k, v in entries.items()),
                title + " original manifest",
            )
    print("OK original Finance and Press ZIPs and all their published entries")


def shells():
    output = report("outputs")
    html = raw(TOP)
    want = digest(TOP)
    need(
        output[TOP] == output["office/ActaNext-Finance-AR.html"] == want == HTML_DIGEST and len(output) == 23,
        "Wrong bundle",
    )
    need(
        b"connect-src 'none'" in html[:900] and b"/api/v1/" not in html and b"/desk-tools/" not in html,
        "Not the offline edition",
    )
    marker = b'<script type="application/json" id="desk-tools-embedded">'
    need(html.count(marker) == 1, "Embedded tools")
    embedded = decode(html.partition(marker)[2].partition(b"</script>")[0])
    need(set(embedded) == {"press", "check"}, "Tools")
    for name, reference in [
        ("press", "press/ActaNext-Press-AR.html"),
        ("check", "office/ActaNext-Check-AR.html"),
    ]:
        e = embedded[name]
        need(
            set(e) == {"srcdoc"}
            and "connect-src 'none'" in e["srcdoc"]
            and "MatnDesk/1" in e["srcdoc"]
            and sha(e["srcdoc"].encode("utf8"))
            == output[reference]
            == output["office/public/desk-tools/" + name + ".html"],
            "Incorrect embedded page: " + name,
        )
    print("OK standalone Desk and exact offline copies of both isolated tool documents")


def xml(b):
    need(b"<!" not in b, "Unexpected XML")
    return ET.fromstring(b)


def verdicts(key, files, total, checks, pages):
    v = report(key)
    rows = v["results"]
    need(
        v["profile"] == "PDF/A-2u" and v["validator"] == "veraPDF" and v["version"] == "1.30.4",
        "Recorded PDF/A profile",
    )
    byname = {q["folder"] + "/" + q["file"]: q for q in rows}
    seen = set()
    hits = 0
    need(
        len(byname) == len(rows) == total and sum(q["pages"] for q in rows) == pages, "Recorded PDF inventory"
    )
    for filename in files:
        view = xml(raw("reports/" + filename))
        jobs = view.findall("jobs/job")
        batch = view.find("batchSummary")
        need(
            view.find('buildInformation/releaseDetails[@id="apps"]').get("version") == v["version"]
            and len(jobs) == int(batch.get("totalJobs"))
            and all(
                int(batch.get(a)) == 0
                for a in ("failedToParse", "veraExceptions", "encrypted", "outOfMemory")
            ),
            "Incomplete saved validation",
        )
        for job in jobs:
            key = job.findtext("item/name")
            need(key in byname and key not in seen, "Unexpected validator job")
            seen.add(key)
            row = byname[key]
            rep = job.find("validationReport")
            detail = rep.find("details")
            need(
                rep.get("jobEndStatus") == "normal"
                and rep.get("isCompliant") == "true"
                and rep.get("profileName") == "PDF/A-2u validation profile"
                and row["compliant"]
                and int(job.find("item").get("size")) == row["size"],
                "Recorded result",
            )
            for k in ["passedChecks", "passedRules", "failedChecks", "failedRules"]:
                need(
                    row[k] == int(detail.get(k))
                    and ((row[k] > 0) if k.startswith("passed") else row[k] == 0),
                    "Validator counts",
                )
            hits += row["passedChecks"]
    need(seen == set(byname) and hits == checks, "Total validator checks")
    return {x["folder"]: x for x in rows}


def check_office(record):
    a = report("office")
    b = report("office-evidence/restore")
    counts = {k: len(t) for k, t in a["groups"].items()}
    logs = raw("reports/office-run.txt").decode()
    need(
        sum(counts.values()) == a["passed"] == record["office"] == 240
        and sum(a["layouts"].values()) == record["layoutsOffice"] == 1008,
        "Office test coverage",
    )
    for k, rows in a["groups"].items():
        if k == "node":
            need(len(rows) == 80 and rows == re.findall(r"^ok \d+ - (.+)$", logs, re.M), "Node log")
            continue
        data = report("office-evidence/" + k)
        need(
            data["tests"] == rows
            and data["passed"] == counts[k]
            and all(not data.get(x) for x in ["externalRequests", "uncaughtErrors", "pageErrors"]),
            "Saved office " + k,
        )
    need("Acceptance complete." in logs and logs.count("OFFLINE CHECK ") == 2, "Interrupted Office suite")
    need(
        b["sourceAndRestored"].pop("sha256OrderedLeaves") == a["restoredRoot"]
        and b == a["restore"]
        and b["sameLedgerAndArtifacts"]
        and b["replayedSessions"] == 0
        and b["sourceAndRestored"]["money_journal"] == 43,
        "Database restore",
    )
    decimal = report("office-evidence/decimal-oracle")
    need(
        a["decimal"] == decimal
        and decimal["scenarios"] == 6144
        and decimal["linesCompared"] == 36864
        and decimal["mismatches"] == 0,
        "Arithmetic oracle",
    )
    need(
        report("office-evidence/portable")["portableSha256"] == HTML_DIGEST
        and report("office-evidence/inspector")["htmlSha256"]
        == report("outputs")["office/ActaNext-Check-AR.html"],
        "Inspector page",
    )


def stored():
    s = report("summary")
    b = s["bridge"]
    layout = report("geometry")
    counts = {"device": 21, "server": 21, "edge": 13, "preview": 6, "limited": 4}
    need(
        s["trainingOnly"]
        and s["fullRegression"]
        and s["html"] == HTML_DIGEST
        and s["passed"] == 396
        and s["failed"] == 0
        and s["layouts"] == 1892,
        "Summary",
    )
    need(
        counts == b["counts"]
        and sum(counts.values()) == b["passed"] == 65
        and b["unexpectedNetwork"] == b["unexpectedBrowserErrors"] == 0,
        "Bridge counts",
    )
    for key, n in counts.items():
        entry = report("captures/" + key + "/result")
        need(
            entry["profile"] == key
            and entry["groups"] == b["groups"][key]
            and len(entry["groups"]) == entry["passed"] == n
            and not entry["errors"]
            and not entry["outbound"]
            and entry["http"] == ([401] if key == "edge" else [])
            and entry["downloads"] == b["downloads"][key],
            "Bridge " + key,
        )
    need(
        not (layout["errors"] or layout["issues"] or layout["unexpectedRequests"])
        and layout["total"] == b["layouts"] == 544
        and layout["widths"] == b["widths"]
        and len(set(b["widths"])) == 32
        and len(layout["states"]) == 17
        and all(w == b["widths"] for w in layout["states"].values()),
        "Desk geometry",
    )
    check_office(s)
    p = report("press")
    pr = report("press-evidence/summary")
    need(
        p["summary"] == pr
        and pr["html"] == report("outputs")["press/ActaNext-Press-AR.html"]
        and not pr["failed"]
        and pr["passed"] == sum(len(g) for g in p["groups"].values()) == s["press"] == 91
        and pr["layouts"] == s["layoutsPress"] == 340,
        "Press evidence",
    )
    for file, name, field in [
        ("node", "node", "tests"),
        ("commands", "command", ""),
        ("browser", "browser", "groups"),
        ("vault", "vault", "groups"),
    ]:
        x = report("press-evidence/" + file)
        need(p["groups"][name] == (x[field] if field else x), "Press groups")
    check = verdicts(
        "press-evidence/validation",
        ["press-evidence/vera-1.xml", "press-evidence/vera-2.xml"],
        82,
        2942599,
        138,
    )
    limited = report("captures/limited/limited")
    need(
        len(limited) == 13
        and all(
            x["sha256"] == check[f"QA{i:03d}"]["sha256"] and x["id"] == f"AX{i:02d}"
            for i, x in enumerate(limited, 1)
        ),
        "Fallback pages",
    )
    print(
        "OK recorded 396 groups, 1892 layouts, 6144 decimal calculations, restore and 82 external validations"
    )


def captures():
    rp = report("replay")
    packs = rp["packs"]
    summary = rp["summary"]
    audit = verdicts("validation", ["vera.xml"], 24, 626074, 30)
    need(
        len(packs) == summary["pdfOccurrences"] == 24
        and summary["distinctPdfSha256"] == len({q["sha256"] for q in packs}) == 20
        and summary["zipMembers"] == sum(q["members"] for q in packs) == 132
        and sum(len(q["word"]) for q in packs) == 30,
        "Reference packs",
    )
    for k in ("paragraphs", "pages", "fields", "glyphs", "wordFiles", "passedChecks", "failedChecks"):
        need(summary[k] == sum(q[k] for q in audit.values()), "Replay: " + k)
    for who, letter in [("device", "D"), ("server", "S")]:
        prefix = "reports/captures/" + who + "/files/"
        record = report("captures/" + who + "/result")
        expected = {"one.axv"}
        lst = [r for r in packs if r["profile"] == who]
        need(
            len(lst) == len(record["printed"]) == 12
            and record["downloads"] == 69
            and len(rp["comparisons"][who]) == len(record["compared"]) == 8,
            "Browser outputs",
        )
        for i, (src, r) in enumerate(zip(record["printed"], lst, strict=True), 1):
            expected.update([src["source"], src["zip"]])
            ident = letter + f"{i:02d}"
            v = audit[ident]
            need(
                r["id"] == ident
                and all(r[k] == src[k] for k in ("label", "pick", "pages", "sha256", "zipSha256"))
                and r["sourceSha256"] == digest(prefix + src["source"])
                and r["zipSha256"] == digest(prefix + src["zip"]),
                "Reference " + ident,
            )
            with ZipFile(BytesIO(raw(prefix + src["zip"]))) as z:
                files = members(z)
                pdf = z.read(r["name"])
                trace = decode(z.read("trace.json"))
                hashes = manifest(z.read("SHA256SUMS"))
                need(
                    set(files) == set(hashes) | {"SHA256SUMS"}
                    and len(files) == r["members"]
                    and all(sha(z.read(n)) == sig for n, sig in hashes.items()),
                    "Payload inventory " + ident,
                )
                need(
                    v["sha256"] == r["sha256"] == sha(pdf) == trace["pdf"]["sha256"]
                    and v["size"] == r["bytes"] == len(pdf)
                    and v["pages"] == r["pages"] == trace["pdf"]["pages"]
                    and pdf.startswith(b"%PDF-")
                    and trace["source"]["sha256"] == r["sourceSha256"],
                    "PDF " + ident,
                )
                need(
                    not trace["signature"]
                    and trace["trainingOnly"]
                    and [sha(z.read(d["word"]["name"])) for d in trace["documents"]] == r["word"]
                    and len(r["word"]) == v["wordFiles"],
                    "DOCX " + ident,
                )
        for src, c in zip(record["compared"], rp["comparisons"][who], strict=True):
            expected.update(src[k] for k in ("book", "report", "period", "word") if src[k])
            value = decode(raw(prefix + src["report"]))
            need(
                src["label"] == c["label"]
                and digest(prefix + src["report"]) == c["reportSha256"]
                and value["registers"] == c["period"]
                and value["consistency"]
                and value["trainingOnly"]
                and not value["signatureVerified"]
                and not value["pinMatched"]
                and not value["example"],
                "Report " + c["label"],
            )
            need(
                c["sourceSha256"] == digest(prefix + src["book"])
                and c["journalEntries"] == src["count"] == value["count"],
                "Report source",
            )
            if src["word"]:
                need(
                    c["wordSha256"] == digest(prefix + src["word"]) == value["outputs"][0]["sha256"],
                    "Word vs. check",
                )
            if src["period"]:
                need(
                    decode(raw(prefix + src["period"]))["sha"] == c["period"][0]["sha256"], "Period vs. check"
                )
        vault = rp["shelves"][who]
        need(
            vault["exactRestore"]
            and vault["seal"] == record["shelf"]
            and vault["encryptedSha256"] == digest(prefix + "one.axv"),
            "Demo AXV",
        )
        need(expected == {p.name for p in (ROOT / prefix).iterdir()}, "Saved fixture set")
    print(
        "OK stored 24 browser packs and external reports, 30 Word documents, 16 checks, 2 encrypted fixtures"
    )


def packet():
    rec = report("case")
    a = rec["archive"]
    payload = raw("reports/" + CASE)
    root = "ActaNext-Desk-Case/"
    need(
        rec["failed"] == 0
        and rec["passed"] == len(rec["tests"]) == 18
        and len(set(rec["view"]["widths"])) == 16
        and rec["view"]["links"] == 13
        and rec["view"]["external"] == 0,
        "Case proof",
    )
    need(
        a["archiveSha256"] == sha(payload)
        and a["trainingOnly"]
        and a["allSettlementsCovered"]
        and a["periodPinMatched"]
        and a["tipMatched"]
        and not (a["professionalApproval"] or a["signatureVerified"] or a["encrypted"]),
        "Training scope",
    )
    with ZipFile(BytesIO(payload)) as z:
        keys = members(z, root)
        files = {k: z.read(root + k) for k in keys}
        hashes = manifest(files["SHA256SUMS"])
        index = files["index.html"].decode()
        need(
            len(keys) == a["members"] == 17
            and set(keys) == set(hashes) | {"SHA256SUMS"}
            and all(sha(files[k]) == value for k, value in hashes.items()),
            "Case content",
        )
        links = re.findall(r'<a [^>]*href="([^"]+)"', index)
        need(
            len(links) == len(set(links)) == 13
            and set(links) <= set(keys)
            and "<script" not in index
            and "connect-src 'none'" in index,
            "Case index",
        )
        v = decode(files["proof/validation.json"])["results"][0]
        proof = decode(files["proof/comparison.json"])
        s = decode(files["proof/summary.json"])
        need(
            s == {k: q for k, q in a.items() if k not in ("members", "operation", "archiveSha256")},
            "Case summary",
        )
        need(
            a["pdfSha256"]
            == v["sha256"]
            == PDF_DIGEST
            == digest("examples/ActaNext-Desk-Collection-AR-FR.pdf")
            and v["passedChecks"] == 60339
            and not v["failedChecks"]
            and v["compliant"]
            and v["pages"] == 3,
            "Tested example",
        )
        src = "reports/captures/server/files/"
        with ZipFile(BytesIO(raw(src + "press-all.zip"))) as browser:
            need(
                {k: browser.read(k) for k in browser.namelist()}
                == {k[7:]: b for k, b in files.items() if k.startswith("papers/")},
                "Case differs from S11",
            )
        need(
            files["source/ledger.json"] == raw(src + "check-netzero-book.json")
            and files["source/statement.json"] == raw(src + "check-netzero-period.json")
            and files["papers/RV-ORAN-2026-0014-007.docx"]
            == raw("examples/ActaNext-Desk-Reversal-AR-FR.docx"),
            "Case sources",
        )
        need(
            proof["pinMatched"]
            and proof["consistency"]
            and not proof["signatureVerified"]
            and proof["last"] == a["last"]
            and proof["registers"] == [{"matched": 2, "statementRows": 2, "matchedNet": "0"}]
            and [w["type"] for w in proof["outputs"]] == ["receipt:6", "receipt:7", "card:7"]
            and a["grossMinor"] == a["reversedMinor"] == "600000"
            and a["pendingMinor"] == a["netMinor"] == "0"
            and a["outstandingMinor"] == "31630000",
            "Case reconciliation",
        )
    print("OK S11 human review ZIP: included sources, receipt, reversal and card; 18 checks and 16 widths")


def handoff():
    guide = raw("docs/ActaNext-Desk-Guide-AR.pdf")
    need(
        guide.startswith(b"%PDF-")
        and len(re.findall(rb"/Type\s*/Page\b", guide)) == 15
        and len(re.findall(rb"/Subtype\s*/Link\b", guide)) == 29,
        "Field guide",
    )
    views = raw("docs/guide/Guide-AR.html").decode()
    need(
        set(re.findall('src="img/([^/]+?.png)"', views))
        == {f.name for f in (ROOT / "docs/guide/img").glob("*.png")},
        "Editable guide figures",
    )

    def label(element):
        return "".join(element.itertext())

    with ZipFile(BytesIO(raw("docs/ActaNext-Desk-Review-AR.xlsx"))) as z:
        need(
            z.testzip() is None
            and not any("vba" in k.lower() or "external" in k.lower() for k in z.namelist()),
            "Workbook format",
        )
        sheets = xml(z.read("xl/workbook.xml")).findall(".//{*}sheet")
        need(len(sheets) == 11, "Workbook tabs")
        n = c = 0
        for j in range(1, 12):
            e = xml(z.read("xl/worksheets/sheet%d.xml" % j))
            need(
                e.find(".//{*}sheetView").get("rightToLeft") == "1"
                and e.find(".//{*}pane").get("state") == "frozen",
                "Sheet view",
            )
            n += len(e.findall(".//{*}hyperlink"))
            cells = {x.get("r"): x for x in e.findall(".//{*}c")}
            values = {
                k: (x.findtext("{*}v") if x.find("{*}v") is not None else label(x)) for k, x in cells.items()
            }
            for x in cells.values():
                if x.find("{*}f") is not None:
                    c += 1
                    need(x.findtext("{*}v") not in (None, ""), "Empty result")
            if j == 1:
                need(
                    values["A4"] == "المراجعة البشرية"
                    and values["B9"] == values["G9"] == "123"
                    and values["C9"] == "0"
                    and values["B18"] == "396"
                    and values["E18"] == "1892",
                    "Dashboard",
                )
            if j in (2, 3, 4, 10):
                for i in range(6, 6 + {2: 40, 3: 44, 4: 24, 10: 15}[j]):
                    need(
                        values["G" + str(i)] == "لم يُختبر"
                        and values["L" + str(i)] == "بانتظار"
                        and all(not values.get(k + str(i)) for k in "HIJK"),
                        "Human result present",
                    )
        need(n == 76 and c == 207, "Workbook links & calculations")
    calc = report("sheets")
    need(
        not calc["humanResults"]
        and len(calc["checks"]) == 4
        and all(s["formulaCells"] == 207 for s in calc["checks"]),
        "Saved spreadsheet QA",
    )
    print("OK 15-page field guide and 11 RTL worksheets: 207 formulas and 123 human items without decisions")


def repeat():
    q = report("repeat/record")
    need(
        q["trainingOnly"] and q["schema"] == "AXD-REPEAT/1" and all(q["requiredChecks"].values()),
        "Repeat record",
    )
    need(
        all(digest(k) == v for k, v in q["sameSources"].items())
        and all(digest("reports/" + k) == v for k, v in q["exactReproductions"].items()),
        "Repeat pins",
    )
    for name in ["summary", "press", "geometry", "outputs"]:
        need(report(name) == report("repeat/" + name), "Repeat " + name)
    one = report("office")
    two = report("repeat/office")
    need(
        (one.pop("restoredRoot") != two.pop("restoredRoot")) == q["changedRestoredRootOnNewRun"]
        and one == two,
        "Repeat office invariants",
    )
    rr = report("repeat/replay")
    s = rr["summary"]
    need(
        s == q["freshPrints"]
        and s["reports"] == 16
        and s["shelves"] == 2
        and s["wordFiles"] == 30
        and not s["failedChecks"]
        and s["pdfOccurrences"] == 24
        and s["pages"] == 30,
        "Repeat print counts",
    )
    reviewed = verdicts("repeat/validation", ["repeat/vera.xml"], 24, s["passedChecks"], 30)
    need(
        len(rr["packs"]) == 24 and all(reviewed[x["id"]]["sha256"] == x["sha256"] for x in rr["packs"]),
        "Repeat recorded validator digests",
    )
    need(
        b"Acceptance complete." in raw("reports/repeat/office-run.txt")
        and b"PASS: reference" in raw("reports/repeat/fixed-run.txt")
        and b"Packet PASS: 18" in raw("reports/repeat/case-run.txt"),
        "Repeat logs",
    )
    print(
        "OK second fresh installation: same assets and groups, 24 new validations, repeat of frozen reference"
    )


def packaged(path, listing):
    need(path.is_file() and not path.is_symlink(), "Missing distribution ZIP")
    with ZipFile(path) as z:
        prefix = NAME + "/"
        keys = members(z, prefix, 120_000_000)
        allfiles = {**listing, "SHA256SUMS": digest("SHA256SUMS")}
        need(
            set(keys) == set(allfiles) and all(sha(z.read(prefix + k)) == h for k, h in allfiles.items()),
            "Distribution ZIP differs from this tree",
        )
    print("OK distribution ZIP,", len(keys), "entries")


def check(strict=False, archive=None):
    sums = listing(strict)
    baseline()
    shells()
    stored()
    captures()
    packet()
    handoff()
    repeat()
    if archive:
        packaged(archive, sums)
    print("PASS saved integrity evidence; no new PDF/A run, signature or approval.")
    return sums


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--exact",
        action="store_true",
        help="For the freshly extracted tree; reject any extra files including caches.",
    )
    ap.add_argument("--zip", type=Path, help="Also compare a Desk ZIP with the unpacked release")
    args = ap.parse_args()
    try:
        check(args.exact, args.zip)
    except (
        ValueError,
        KeyError,
        TypeError,
        IndexError,
        AttributeError,
        OSError,
        BadZipFile,
        ET.ParseError,
    ) as e:
        sys.exit("STOP: " + str(e)[:190])
