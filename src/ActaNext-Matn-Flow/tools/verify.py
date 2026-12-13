#!/usr/bin/env python3
"""Local, read-only check of the Flow DISTRIBUTION (not the generated lab).
Python 3.11+ standard library only. Checks recorded evidence, not authentication,
professional approval, production security, a fresh build or a new PDF/A run.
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

from base64 import b64decode
from support import ROOT, REPORT, PAGE as TOP, CHECK, PRESS, BASIC, bind, embed, sealed
from examples import check as sample_check, EX, PORT

NAME = "ActaNext-Matn-Flow"
HTML_DIGEST = "a47b040fe84df397e707fe8a5e45dd0dc6b6af5813b4bff66ccc49e09388a9c5"
READ_DIGEST = "fde0fd8d2884d5bb945e9028439649a2974ffe411b1ec8fa498f9e8cd00b4b0d"
GUIDE = "docs/ActaNext-Flow-Guide-AR.pdf"
BOOK = "docs/ActaNext-Flow-Review-AR.xlsx"
COUNTS = {
    "unit": 32,
    "api": 28,
    "server": 20,
    "device": 21,
    "edge": 12,
    "preview": 4,
    "limited": 6,
    "reader": 15,
    "audit": 31,
    "bridge": 21,
    "bridge-device": 21,
}
DOWNLOADS = {
    "server": 25,
    "device": 25,
    "edge": 0,
    "preview": 0,
    "limited": 8,
    "reader": 4,
    "bridge": 69,
    "bridge-device": 69,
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
        if strict or rel.startswith(("module/", "tests/", "tools/", "reports/", "examples/")):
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


def shells():
    m = report("outputs")
    x = raw(TOP)
    c = raw(CHECK)
    s = report("summary")["shells"]
    need(
        len(m) == s["files"] == 23
        and s["markerSeparation"]
        and m[TOP] == s["html"] == sha(x) == HTML_DIGEST
        and m[CHECK] == s["inspector"] == sha(c) == READ_DIGEST,
        "Browser application SHA-256",
    )
    need([v for k, v in m.items() if k.endswith(".js") and "/index-" in k] == [s["serverJS"]], "Office JS")
    for b in (x, c):
        need(
            b"connect-src 'none'" in b
            and b"object-src 'none'" in b
            and b"/api/v1/" not in b
            and b"AXL-FILE/1" in b
            and b"AXL-PERIOD/1" in b
            and b'dir="rtl"' in b,
            "Local shell",
        )
    need(b"ActaNext.Matn.Flow.1" in x and b"ActaNext.Matn.Flow.1" not in c, "Offline storage")
    for b, expected in [(x, {"press": PRESS, "check": BASIC}), (c, {"press": PRESS})]:
        pages = embed(b, "desk-tools-embedded")
        need(set(pages) == set(expected), "Embedded tools")
        for k, h in expected.items():
            need(
                sha(pages[k]["srcdoc"].encode()) == h == s[k] == m["office/public/desk-tools/" + k + ".html"],
                "Tool bytes",
            )
    samples = embed(c, "examples")
    for folder, names in {
        "done": [
            "case.json",
            "case-axf.json",
            "case-sheet.json",
            "period-fiscal.json",
            "period-fiscal.xlsx",
            "work.docx",
            "refs.txt",
        ],
        "stale": ["drift.json", "drift-axf.json"],
        "two": ["multi.json", "multi-axf.json", "new-sale.json", "new-sale-axf.json", "two-period.json"],
    }.items():
        entries = samples[folder]
        need([x["name"] for x in entries] == names, "Fixed examples")
        for f in entries:
            origin = "api/" if folder == "two" else "device/files/"
            data = b64decode(f["data"], validate=True)
            need(
                data == raw("reports/captures/" + origin + f["name"]) and sha(data) == f["sha"],
                "Embedded example",
            )
    spec = decode(raw("docs/flow.openapi.json"))
    snap = report("contract")
    need(
        digest("docs/flow.openapi.json") == snap["specSha256"]
        and spec["openapi"] == "3.1.0"
        and len(spec["paths"]) == 7
        and sum(map(len, spec["paths"].values())) == 8
        and snap["assembledOperations"] == 52
        and snap["samples"]["negative"] == 13,
        "Contract record",
    )
    print("OK Flow + reader, embedded tools, 3 embedded exercises and contract record")


def round_trip(prefix=""):
    def r(k):
        return report(prefix + k)

    desc = r("summary")
    scope = desc["summary"]
    labels = report("groups")
    u = report("unit")
    browser = r("browsers")
    db = r("databases")
    restore = r("restore")
    a = r("replay")
    proof = r("evidence")
    periods = r("tables")
    model = report("summary")
    need(
        scope == model["summary"]
        and scope["schema"] == "AXL-ACCEPT/1"
        and scope["trainingOnly"]
        and scope["counts"] == COUNTS
        and scope["groups"] == sum(COUNTS.values()) == 211
        and scope["newGroups"] == 169
        and scope["downloads"] == DOWNLOADS
        and sum(DOWNLOADS.values()) == scope["totalDownloads"] == 200
        and scope["newDownloads"] == 62,
        "Acceptance scope",
    )
    need(
        desc["shells"] == model["shells"]
        and desc["coverage"] == u["coverage"]
        and list(sorted(labels)) == list(sorted(COUNTS))
        and set(browser) == set(DOWNLOADS),
        "Proof scope",
    )
    need(
        u["coverage"]
        == {
            "domain/flow-paper.mjs": {"line": 100.0, "branch": 95.92, "functions": 100.0},
            "domain/flow.mjs": {"line": 100.0, "branch": 98.29, "functions": 100.0},
        },
        "Unit metrics",
    )
    tap = raw("reports/unit.tap").decode("utf8")
    need(
        re.findall(r"^ok \d+ - ([^\n]+)$", tap, re.M) == u["groups"] and "# pass 32\n# fail 0" in tap,
        "Recorded TAP",
    )
    for k, n in COUNTS.items():
        need(len(labels[k]) == len(set(labels[k])) == n, "Test labels " + k)
        if k == "audit":
            need(a["passed"] == n and a["tests"] == labels[k], "Audit groups")
            continue
        if k == "unit":
            item = u
        elif k == "api":
            item = report("captures/api/result")
        else:
            item = browser[k]
            need(
                not item["errors"]
                and item["browser"] == desc["browser"]
                and item["downloads"] == DOWNLOADS[k],
                "Browser run " + k,
            )
            if k.startswith("bridge"):
                need(
                    not item["http"]
                    and not item["outbound"]
                    and len(item["printed"]) == 12
                    and len(item["compared"]) == 8,
                    "Bridge",
                )
            else:
                need(
                    item["mode"] == k
                    and not item["external"]
                    and len(item["files"]) == DOWNLOADS[k]
                    and item.get("httpErrors", []) == ([412, 503, 401, 401, 404] if k == "edge" else []),
                    "Browser effects " + k,
                )
        need(item["passed"] == n and item["groups"] == labels[k], "Group " + k)
    need(
        labels["bridge"] == labels["bridge-device"] and browser["reader"]["html"] == READ_DIGEST,
        "Reader and Desk cases",
    )
    for name, x, y in [("layout", 38, 19), ("reader", 22, 12)]:
        g = report(name + "-geometry")
        p = scope["layouts"][name]
        w = g["widths"]
        need(
            not g["bad"]
            and g["checks"] == p["instances"] == x * y
            and len(g["states"]) == y
            and list(g["states"]) == p["states"]
            and len(w) == x
            and w == p["widths"] == sorted(set(w))
            and w[0] == 320
            and w[-1] == 1680,
            "Recorded geometry: " + name,
        )
    need(
        scope["instances"] == 986
        and scope["exactRestore"]
        and scope["sessionsRestored"] == restore["replayedSessions"] == 0
        and restore["sameTracking"]
        and restore["sameLedgerAndArtifacts"]
        and restore["flow"] == db["api"],
        "Restore",
    )
    book = restore["ledger"].copy()
    need(
        len(book.pop("sha256OrderedLeaves")) == 64
        and book == scope["restored"]
        and (book["offices"], book["files"], book["events"], book["money_journal"]) == (2, 18, 195, 36),
        "Ledger restore",
    )
    for k, item in db.items():
        h = item.copy()
        need(
            len(h.pop("orderedLeaves")) == 64 and h.pop("offices") == 2 and h == scope["db"][k],
            "Office records " + k,
        )
    need(
        [db["api"][k] for k in "files filings claims cycles reviewed stale".split()] == [3, 41, 22, 4, 2, 1],
        "Tracked contracts",
    )
    pins = report(prefix + "anchors" if prefix else "captures/anchors")
    anchor = digest("reports/" + (prefix if prefix else "captures/") + "anchors.json")
    need(
        anchor == desc["anchorsSha256"] and len(pins["files"]) == 9 and len(pins["periods"]) == 20,
        "Fixture anchors",
    )
    if prefix:
        need(
            anchor != model["anchorsSha256"]
            and db["api"]["orderedLeaves"] != report("databases")["api"]["orderedLeaves"]
            and restore["ledger"]["sha256OrderedLeaves"]
            != report("restore")["ledger"]["sha256OrderedLeaves"],
            "New exercise required",
        )
    v = verdicts(prefix + "validation", [prefix + "vera.xml"], 10, proof["passedChecks"], 10)
    need(
        len(v) == 10
        and len({p["sha256"] for p in v.values()}) == 10
        and sum(1 for p in a["outputs"] if p["zip"]) == 8,
        "Prints",
    )
    for k in ["pages", "wordFiles", "paragraphs", "fields", "passedChecks", "failedChecks"]:
        need(sum(row[k] for row in v.values()) == proof[k], "PDF validation " + k)
    need(
        [
            proof[k]
            for k in "audit pairs sets actualZips members periods exactTabularDownloads outputOnlyTests tables rtlSheets cells csvFields pages wordFiles paragraphs fields failedChecks".split()
        ]
        == [31, 9, 10, 8, 50, 20, 12, 3, 23, 69, 8091, 9680, 10, 10, 112, 661, 0],
        "Audit totals",
    )
    need(
        [proof["passedChecks"], proof["actualChecks"]] == ([237876, 195725] if prefix else [237869, 195701]),
        "Archived validation counts",
    )
    need(
        len(a["sources"]) == 9
        and len(a["periods"]) == 20
        and len(a["outputs"]) == 10
        and len(a["layoutCases"]) == 3
        and len(periods) == 23,
        "Evidence quantities",
    )
    for x in a["sources"]:
        need(
            x["pinsCompared"] and x["pins"] == pins["files"][x["label"]] and not x["signature"],
            "Journal comparison",
        )
    checks = 0
    for item in a["outputs"]:
        key = item["label"]
        source = key.rsplit("-", 1)[0]
        m = item["members"]
        pdf = v[key]
        need(
            len(m) == 5
            and item["pdf"] == pdf["sha256"] == m[pdf["file"]]
            and item["word"] in m.values()
            and item["source"] == pins["files"][source]["snapshot"]
            and item["profileChecked"] is False,
            "Print sources",
        )
        if item["zip"]:
            checks += pdf["passedChecks"]
        else:
            need(key.startswith("limited-"), "Unmatched print")
    need(
        checks == proof["actualChecks"] and sum(len(q["matched"]) for q in a["periods"]) == 12,
        "Original download counts",
    )
    byname = {p["label"]: p for p in periods}
    need(
        len(byname) == 23
        and sum(p["cells"] for p in periods) == 8091
        and sum(p["fields"] for p in periods) == 9680
        and all(p["rtlSheets"] == 3 for p in periods),
        "Tabular coverage",
    )
    for q in a["periods"]:
        label = q["label"]
        need(
            q["scope"] == "supplied-only"
            and q["periodPinCompared"]
            and q["sha"] == pins["periods"][label]
            and all(byname[label][k] == q[k] for k in ("rows", "csv", "xlsx")),
            "Period digests",
        )
    need(
        byname["api-two"]["total"] == "66362500"
        and byname["api-after"]["total"] == "31630000"
        and byname["stress-100"]["price"] == "99999999999999994750"
        and byname["stress-300"]["rows"] == 300
        and byname["empty"]["rows"] == 0,
        "Register totals",
    )
    print(
        "OK",
        prefix or "primary",
        "211 group records / 986 layouts / 200 downloads / exact restoration / 0 sessions /",
        proof["passedChecks"],
        "saved checks",
    )


def captures():
    cap = REPORT / "captures"
    anchors = report("captures/anchors")
    need(bind(cap) == anchors, "Was a journal changed?")
    r = report("replay")
    notes = report("browsers")
    for key in ["device", "server", "limited"]:
        need(report("captures/" + key + "/result") == notes[key], "Download report " + key)
    need(
        report("captures/api/db") == report("databases")["api"]
        and report("captures/api/restore") == report("restore"),
        "Captured DB proof",
    )

    def item(profile, name):
        return "reports/captures/" + profile + ("/" if profile == "api" else "/files/") + name

    for x in r["sources"]:
        where, stem = x["label"].split("-", 1)
        f = decode(raw(item(where, stem + ".json")))
        need(
            x["axf"] == digest(item(where, stem + "-axf.json"))
            and x["stage"] == f["stage"]
            and x["seq"] == f["seq"]
            and x["ref"] == f["source"]["ref"]
            and x["archived"] == f["archived"],
            "Source " + stem,
        )
    for entry in r["outputs"]:
        where, stem = entry["label"].rsplit("-", 1)[0].split("-", 1)
        k = entry["kind"]
        label = stem + "-" + k if where == "api" else k
        files = entry["members"]
        for ext in entry["individual"]:
            if ext == "duplicate":
                need(digest(item(where, "limited-copy.docx")) == entry["word"], "Fallback Word")
            else:
                (key,) = (kk for kk in files if kk.endswith("." + ext))
                need(digest(item(where, label + "." + ext)) == files[key], "Standalone file " + k + " " + ext)
        if entry["zip"]:
            data = raw(item(where, label + ".zip"))
            need(sha(data) == entry["zip"], "Original ZIP digest")
            with ZipFile(BytesIO(data)) as z:
                names = members(z, cap=5_000_000)
                need(len(names) == 5 and {n: sha(z.read(n)) for n in names} == files, "Original pack")
                t = decode(z.read("trace.json"))
                f = decode(raw(item(where, stem + ".json")))
                need(
                    t["pdf"]["sha256"] == entry["pdf"]
                    and t["source"]["sha256"] == entry["source"]
                    and t["selection"] == k + ":" + str(f["seq"])
                    and t["documents"][0]["entrySha"] == f["last"]
                    and not t["signature"],
                    "Source trace",
                )
    for q in r["periods"]:
        profile, tag = q["label"].split("-", 1)
        for ext in q["matched"]:
            need(digest(item(profile, "period-" + tag + "." + ext)) == q[ext], "Downloaded report")
    multi = report("captures/api/multi")
    sale = report("captures/api/new-sale")
    drift = report("captures/api/drift")
    later = report("captures/api/reopened")
    a = report("captures/api/two-period")
    b = report("captures/api/after-period")
    need(
        multi["seq"] == 21
        and multi["stage"] == "done"
        and sale["seq"] == 9
        and sale["stage"] == "done"
        and sale["archived"]
        and multi["last"] == drift["last"]
        and drift["drift"]
        and later["drift"]
        and later["seq"] == 23
        and later["cycles"] == 2,
        "Exercise chronology",
    )
    need(
        sealed(a) != sealed(b)
        and b["rows"] == [e for e in a["rows"] if e["archived"]]
        and len(b["rows"]) == 1,
        "Before and after",
    )
    for period, total in [(a, "66362500"), (b, "31630000")]:
        need(
            period["totals"]["total"] == total
            and period["count"] == len(period["rows"])
            and len({z["act"] for z in period["rows"]}) == len(period["rows"])
            and all(
                sum(int(z["amounts"][k]) for z in period["rows"]) == int(value)
                for k, value in period["totals"].items()
            ),
            "Recompute amounts",
        )
    print("OK captured AXL/AXF envelope / 8 original ZIPs / 12 original tabular downloads / before and after")


def office_and_examples():
    inv = sample_check(ROOT / "examples" / EX)
    need(
        len(inv) == 48 and all(digest("examples/" + n) == inv[q] for n, q in PORT.items()),
        "Selected examples",
    )
    x = report("examples")
    need(
        x["html"] == READ_DIGEST
        and x["archive"] == digest("examples/" + EX)
        and x["downloads"] == 6
        and not x["errors"]
        and x["passed"] == len(x["groups"]) == 9,
        "Browser exercises",
    )
    for r, n, t in zip(
        x["results"],
        [7, 7, 14, 11, 5, 2],
        ["663 625,00", "316 300,00", "347 325,00", None, None, None],
        strict=True,
    ):
        need(
            n == r["files"] == sum(k.startswith(r["folder"] + "/") for k in inv)
            and r["displayedDZD"] == t
            and len(r["download"]) == 64,
            "Folder " + r["folder"],
        )
    c = report("office")
    need(
        not c["profileTested"]
        and c["word"] == 10
        and c["workbooks"] == 23
        and c["wordPages"] == 10
        and len(c["results"]) == 33
        and sum(r["pages"] for r in c["results"].values()) == c["pages"] == 155,
        "Office exercise record",
    )
    for r in report("tables"):
        need(c["results"][r["label"] + ".xlsx"]["rows"] == r["rows"], "Calc row count")
    for r in report("validation")["results"]:
        w = c["results"][r["folder"] + ".docx"]
        need(w["pages"] == 1 and w["paragraphs"] == r["paragraphs"], "Writer pages")
    print(
        "OK exercises: 6 folders / 46 tested members / 3 substitutions refused / 10 DOCX and 23 workbook records"
    )


def review():
    b = raw(GUIDE)
    source = raw("docs/guide/Guide-AR.html")
    need(
        b.startswith(b"%PDF-")
        and b.rstrip().endswith(b"%%EOF")
        and len(re.findall(rb"/Type\s*/Page\b", b)) == 17
        and len(re.findall(rb"/Subtype\s*/Link\b", b)) == 32
        and source.count(b'class="sheet"') == 17
        and source.count(b'href="#p') == 32,
        "Guide structure",
    )
    names = re.findall(rb'<img[^>]*src="img/([\w-]+\.png)"', source)
    need(
        len(names) == 14 and all(raw("docs/guide/img/" + a.decode()).startswith(b"\x89PNG") for a in names),
        "Local images",
    )
    calc = report("calc")
    need(calc["trainingOnly"] and not calc["humanResults"] and len(calc["checks"]) == 4, "Formula report")
    for r, key, head in zip(
        calc["checks"],
        ("blank", "mixed", "pending", "closed"),
        [[0, 0, 0, 0, 100, 0], [1, 1, 1, 4, 93, 1], [100, 0, 0, 0, 0, 1], [100, 0, 0, 0, 0, 0]],
        strict=True,
    ):
        need(
            r["scenario"] == key and r["dashboard"][:6] == head and r["formulaCells"] == 220, "Calc variants"
        )
    with ZipFile(BytesIO(raw(BOOK))) as book:
        need(
            len(book.namelist()) == 21
            and not book.testzip()
            and all(
                x.endswith((".xml", ".rels")) and b'TargetMode="External"' not in book.read(x)
                for x in book.namelist()
            ),
            "Review workbook",
        )
        count = links = 0
        for i, f in enumerate([34, 32, 36, 20, 51, 0, 4, 0, 0, 0, 1, 12, 30], 1):
            ws = xml(book.read(f"xl/worksheets/sheet{i}.xml"))
            cells = {q.get("r"): q for q in ws.findall(".//{*}c")}

            def val(pos):
                return cells[pos].findtext("{*}v") or cells[pos].findtext("{*}is/{*}t")

            need(
                ws.find(".//{*}sheetView").get("rightToLeft") == "1"
                and ws.find(".//{*}pane").get("state") == "frozen",
                "Sheet layout",
            )
            forms = ws.findall(".//{*}f")
            need(
                len(forms) == f
                and all(
                    not any(x in el.text for x in ["[", "]", "!#REF", "HYPERLINK(", "WEBSERVICE("])
                    for el in forms
                ),
                "Formula cells",
            )
            count += len(forms)
            refs = ws.findall(".//{*}hyperlink")
            need(all(ln.get("location") for ln in refs), "Links")
            links += len(refs)
            if i in (2, 3, 4, 12):
                need(
                    len(ws.findall(".//{*}dataValidation")) == 2
                    and all(
                        val("L" + str(r)) == "بانتظار"
                        and val("G" + str(r)) == "لم يُختبر"
                        and all(not val(c + str(r)) for c in "HIJK")
                        for r in range(6, 6 + f)
                    ),
                    "No human answers",
                )
            elif i == 1:
                need(
                    [val(p) for p in "B9 C9 G9 C10 B18 E18 F18 G18".split()]
                    == ["100", "0", "100", "0", "211", "986", "200", "10"],
                    "Review dashboard",
                )
            elif i == 5:
                need(
                    [val(p) for p in "D15 E15 F15 G15 H15 I15 I24".split()]
                    == ["663625", "663625", "0", "316300", "-347325", "0", "9175"],
                    "Exercises",
                )
            elif i == 10:
                need(ws.find("{*}dimension").get("ref") == "A1:F216", "Automatic tests")
            elif i == 13:
                need(all(val("L" + str(r)) == "فارغ" for r in range(6, 36)), "Blank cases")
        need(count == 220 and links == 42, "Workbook inventory")
    print("OK Arabic materials: 17 guide pages / 13 RTL sheets / 220 formulas / 100 undecided manual items")


def check(strict=False, archive=None):
    sums = listing(strict)
    shells()
    round_trip()
    round_trip("repeat/")
    captures()
    office_and_examples()
    review()
    if archive:
        packaged(archive, sums)
    print("PASS saved distribution evidence only. Not authentication, legal approval or a fresh PDF/A run.")
    return sums


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--exact", action="store_true", help="Strict comparison, including extra files and generated caches"
    )
    p.add_argument("--zip", type=Path, help="Also compare the Flow ZIP against the extracted directory")
    opt = p.parse_args()
    try:
        check(opt.exact, opt.zip)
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
        sys.exit("STOP: " + str(e)[:195])
