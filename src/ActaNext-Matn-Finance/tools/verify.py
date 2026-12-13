#!/usr/bin/env python3
"""Read-only verification of a pristine training finance delivery. Requires only Python 3.11+.
This checks a local SHA256SUMS and cross-references, not publisher identity or legal validity.
"""

from pathlib import Path, PurePosixPath
from hashlib import sha256
from zipfile import ZipFile, BadZipFile
from html.parser import HTMLParser
from xml.etree import ElementTree as ET
import argparse, json, csv, sys, re, unicodedata, base64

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
    docs/THIRD_PARTY_NOTICES.txt docs/ActaNext-Finance-Guide-AR.pdf docs/ActaNext-Finance-Review-AR.xlsx
    db/004-studio.sql app/Services/Studio.php domain/mandates.mjs domain/studio.mjs web/studio.css
    web/components/Studio.vue web/components/Designer.vue web/components/ExtractClause.vue web/extract.mjs
    web/components/Mandates.vue web/components/Library.vue web/components/RecipeEditor.vue web/components/AgentForm.vue
    tests/studio.test.mjs tests/extract.test.mjs tests/studio_ui.py tools/portable.mjs tools/guide.py tools/book.py
    docs/guide/Guide-AR.html examples/ActaNext-Representation-AR-r6.docx examples/representation-paragraphs.json
    examples/office-template.json examples/office-clause.json evidence/studio-local.json evidence/studio-shared.json
    ActaNext-Finance-AR.html examples/ActaNext-Sale-AR-r2.docx evidence/run.log.txt evidence/restore.json
    db/005-finance.sql app/Services/Money.php bin/verify-money.php domain/finance.mjs domain/amount.mjs domain/paper.mjs domain/statement.mjs domain/tariffs.mjs
    fixtures/tariffs.json fixtures/finance-checks.json web/funds.mjs web/finance.css web/components/Finance.vue web/components/FinanceBook.vue
    web/components/MoneyDialog.vue web/components/MoneySlip.vue web/components/QuotePane.vue web/components/Register.vue
    tests/finance.test.mjs tests/values.test.mjs tests/decimal_oracle.py tests/finance_http.py tests/finance_ui.py tests/inspect_ui.py
    tools/check-finance.mjs tools/inspect-axf.mjs tools/check-build.mjs tools/coverage.py web/check/Inspect.vue web/check/main.js web/check/read.mjs web/check/style.css
    docs/Finance-AR.md ActaNext-Check-AR.html evidence/decimal-oracle.json evidence/coverage.json evidence/inspector.json
    examples/finance-bundle.json examples/finance-trace.json examples/transfer-register.json examples/sample-check.json examples/ActaNext-Check-Report-AR.pdf
    examples/ActaNext-Payment-Card-AR-FR.docx examples/ActaNext-Reversal-AR-FR.docx examples/ActaNext-Receipt-AR-FR.docx""".split()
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
    need(doc("package-lock.json")["version"] == version == "0.4.0", "Wrong front-end version")
    packages = doc("composer.lock")["packages"]
    need(
        any(
            d["name"] == "laravel/framework" and d["version"].lstrip("v") == "13.46.0" for d in packages
        ),
        "Framework lock",
    )
    routes = (ROOT / "routes/api.php").read_text(encoding="utf8")
    need(
        len(re.findall(r"^\s*\['(?:GET|POST|DELETE|PATCH|PUT)',", routes, re.M)) == 44,
        "Operation inventory",
    )
    api_doc = (ROOT / "docs/API-AR.md").read_text(encoding="utf8")
    route_set = re.findall(r"^\s*\['(GET|POST|DELETE|PATCH|PUT)', '([^']+)',", routes, re.M)
    documented = [
        (method, path)
        for methods, path in re.findall(r"^\| ([A-Z /]+) \| `([^`]+)` \|", api_doc, re.M)
        for method in methods.split(" / ")
    ]
    need(len(set(route_set)) == 44 and sorted(route_set) == sorted(documented), "API references")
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
    for asset in ["ActaNext-Finance-AR.html", "ActaNext-Check-AR.html"]:
        standalone = (ROOT / asset).read_text(encoding="utf8")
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
    payload = re.search(r'<script type="application/json" id="sample">(.*?)</script>', standalone, re.S)
    need(payload, "Inspector sources")
    pack = json.loads(payload.group(1))
    need(
        [item["name"] for item in pack]
        == [
            "finance-bundle.json",
            "transfer-register.json",
            "ActaNext-Receipt-AR-FR.docx",
            "ActaNext-Reversal-AR-FR.docx",
            "ActaNext-Payment-Card-AR-FR.docx",
        ],
        "Inspector sample layout",
    )
    for item in pack:
        need(
            sha256(base64.b64decode(item["source"], validate=True)).hexdigest()
            == entries["examples/" + item["name"]],
            "Inspector example " + item["name"],
        )
    print("OK    Office", version, "| 44 API operations | assets, lockfiles and portable notices")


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


# Cross-check the captured financial example even before installing Node/Composer.
# This is a deterministic check of THESE frozen fixtures; it is not a replacement
# for replay by the CLI or an authorization decision made in the database.
def axj(value):
    def normalize(data):
        if data is None or isinstance(data, bool):
            return data
        if isinstance(data, int) and abs(data) <= 9007199254740991:
            return data
        if isinstance(data, str):
            return unicodedata.normalize("NFC", data.replace("\r\n", "\n").replace("\r", "\n"))
        if isinstance(data, list):
            return [normalize(x) for x in data]
        if isinstance(data, dict) and all(re.fullmatch("[A-Za-z][A-Za-z0-9_.-]{0,79}", k) for k in data):
            return {k: normalize(v) for k, v in data.items()}
        raise ValueError("AXJ/1 sample value")

    return sha256(
        json.dumps(normalize(value), ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode(
            "utf8"
        )
    ).hexdigest()


def sealed(x):
    return x.get("sha") == axj({k: v for k, v in x.items() if k != "sha"})


def pdf_check(rel, expected):
    buf = (ROOT / rel).read_bytes()
    need(
        buf.startswith(b"%PDF-")
        and buf.rstrip().endswith(b"%%EOF")
        and len(re.findall(rb"/Type\s*/Page\b", buf)) == expected,
        "Expected PDF pages: " + rel,
    )


def money_word(name, kind, digest, revision, entry=None, quote_sha=None, match_lines=None):
    need(sha(name) == digest, "Financial Word digest: " + name)
    parts = office_package(name)
    body = parts["word/document.xml"]
    foot = parts["word/footer1.xml"]
    rows = body.findall(".//{*}body/{*}p")
    text = []
    for row in rows:
        line = "".join(
            n.text or ""
            if n.tag.endswith("}t")
            else "\n"
            if n.tag.endswith("}br")
            else "\t"
            if n.tag.endswith("}tab")
            else ""
            for n in row.iter()
        )
        text.append(line)
    title = {"receipt": "Reçu fictif", "reversal": "Contrepassation", "card": "Fiche de paiement"}[kind]
    need(
        len(text) == (12 if kind == "card" else 10)
        and title in text[1]
        and text[0].endswith("مراجعة " + str(revision)),
        "Financial labels: " + name,
    )
    need(
        all(r.find("./{*}pPr/{*}bidi") is not None for r in rows)
        and body.find(".//{*}rtl") is not None
        and foot.find(".//{*}fldSimple") is not None,
        "Financial bidi/footer",
    )
    for phrase in ["بلا أثر مالي", "Simulation sans valeur"]:
        need(phrase in text[0] and phrase in "".join(foot.itertext()), "Training notice: " + name)
    all_text = "\n".join(text)
    if kind == "reversal":
        need("ناقص ستة آلاف دينار" in all_text and "moins six mille dinars" in all_text, "Signed words")
    if kind == "receipt":
        need(
            "ستة آلاف دينار" in all_text
            and "six mille dinars" in all_text
            and "moins six mille" not in all_text,
            "Receipt words",
        )
    if kind == "card":
        need("عشرة آلاف دينار" in all_text and "dix mille dinars" in all_text, "Card words")
    if entry:
        need(
            entry["sha"] in all_text and quote_sha in all_text and entry["ref"] in text[0],
            "Missing quote / journal pins: " + name,
        )
        if kind != "card":
            need(text[2] == entry["data"]["receiptNo"], "Receipt number")
    if match_lines is not None:
        need(text == match_lines, "Captured paragraphs: " + name)


def financial_set(kind, observation, rules):
    demo = kind == "example"
    pre = "examples/" if demo else "evidence/finance-" + kind + "-"
    book = doc(pre + ("finance-" if demo else "") + "bundle.json")
    statement = doc(pre + ("transfer-register.json" if demo else "statement.json"))
    check = doc(pre + ("sample-check.json" if demo else "check.json"))
    trace = doc("examples/finance-trace.json") if demo else observation
    need(
        sealed(book)
        and book["trainingOnly"]
        and book["currency"] == "DZD"
        and book["schema"] == "AXF-BUNDLE/1"
        and book["office"] == "oran"
        and book["ref"] == "ACT-2026-0014",
        "Bundle header: " + kind,
    )
    ledger = book["ledger"]
    entries = book["entries"]
    last = None
    need(
        [e["kind"] for e in entries]
        == ["quote"] * 4 + ["post", "pay", "pay", "reject", "pay", "settle", "reverse"],
        "Financial events",
    )
    for i, e in enumerate(entries, 1):
        need(
            e["seq"] == i
            and sealed(e)
            and e["previous"] == last
            and all(e[key] == book[key] for key in ["actId", "ref", "office"]),
            "Entry chain: " + kind + " #" + str(i),
        )
        last = e["sha"]
        if i <= 4:
            data = e["data"]
            c = data["calculation"]
            q = ledger["quotes"][4 - i]
            need(
                q["calculation"] == c
                and q["quoteSha"] == data["quoteSha"] == axj(c)
                and e["id"] == q["quoteId"] == data["quoteId"],
                "Reconciled quote #" + str(i),
            )
            rule = rules[c["reference"]]
            need(
                axj(rule) == c["ruleSha"]
                and rule["validFrom"] <= c["effectiveDate"] < rule["validTo"]
                and c["trainingOnly"],
                "Bound rule: " + kind,
            )
            need(
                len(c["lines"]) == 6
                and sum(int(v["amountMinor"] or "0") for v in c["lines"])
                == int(c["subtotalMinor"])
                == int(c["officeMinor"]) + int(c["thirdMinor"]),
                "Quote sum",
            )
    quotes = [x["data"]["calculation"] for x in entries[:4]]
    need(
        [x["ordinal"] for x in quotes] == [2, 3, 3, 4]
        and [x["totalMinor"] for x in quotes] == ["46230000", None, "31645000", "1000000"]
        and quotes[1]["subtotalMinor"] == "32192500"
        and quotes[1]["missing"] == ["unit.price"]
        and quotes[1]["words"] is None,
        "Expected schedules and incomplete study",
    )
    need(
        [x["amountMinor"] for x in quotes[3]["lines"]]
        == ["450000", "45000", "20000", "225000", "225000", "35000"],
        "LAB-B six lines",
    )
    need(
        ledger["posted"]["calculation"] == quotes[3]
        and ledger["posted"]["quoteSha"]
        == entries[4]["data"]["quoteSha"]
        == entries[3]["data"]["quoteSha"],
        "Single pinned posting",
    )
    need(
        ledger["last"] == last == trace["lastObserved"] == check["last"]
        and ledger["seq"] == check["count"] == 11
        and check["consistency"]
        and check["trainingOnly"]
        and check["pinMatched"]
        and not check["signatureVerified"],
        "End of exported financial chain",
    )
    bal = ledger["balance"]
    total = bal["total"]
    need(
        total
        == check["totalsMinor"]
        == {
            "total": "1000000",
            "paid": "400000",
            "outstanding": "600000",
            "pending": "0",
            "available": "600000",
        }
        and bal["office"]["outstanding"] == "85000"
        and bal["third"]["outstanding"] == "515000",
        "Balances",
    )
    for k, v in total.items():
        need(int(v) == int(bal["office"][k]) + int(bal["third"][k]), "Breakdown: " + k)
    need(
        [e["data"]["delta"] for e in entries[5:]] == ["400000", "0", "0", "0", "600000", "-600000"]
        and entries[-1]["data"]["against"] == entries[-2]["data"]["receiptNo"],
        "Cash, rejected cheque, transfer and reversal",
    )
    need(
        [e["state"] for e in ledger["payments"]] == ["reversed", "rejected", "cleared"],
        "Final payment states",
    )
    need(
        check["registers"] == [{"matched": 2, "statementRows": 2, "matchedNet": "0"}]
        and sealed(statement)
        and statement["method"] == "transfer"
        and statement["zone"] == "Africa/Algiers"
        and statement["office"] == book["office"]
        and statement["trainingOnly"]
        and len(statement["rows"]) == 2
        and statement["sums"]
        == {"gross": "600000", "reversed": "600000", "net": "0", "office": "0", "third": "0"},
        "Register",
    )
    for row, entry in zip(statement["rows"], entries[-1:-3:-1]):
        need(
            row["seq"] == entry["seq"]
            and row["sha"] == entry["sha"]
            and row["amount"] == entry["data"]["delta"]
            and row["receiptNo"] == entry["data"]["receiptNo"]
            and row["actId"] == book["actId"]
            and int(row["amount"]) == int(row["officeMinor"]) + int(row["thirdMinor"]),
            "Receipt in period",
        )
    if demo:
        view = observation["sample"]
        need(
            not view["pinMatched"]
            and view["example"]
            and not view["signatureVerified"]
            and view["bundle"] == book["sha"]
            and view["last"] == last
            and view["outputs"] == check["outputs"]
            and view["registers"][0]["sha256"] == statement["sha"],
            "Embedded sample parity",
        )
    else:
        need(
            observation["receiptRetained"]
            and sha(pre + "original.docx") == sha(pre + "receipt.docx")
            and observation["example"]["balance"] == bal,
            "Original preserved: " + kind,
        )
    need(
        [d["type"] for d in check["outputs"]] == ["receipt:10", "receipt:11", "card:11"],
        "Three verified prints",
    )
    for k, o in zip(("receipt", "reversal", "card"), check["outputs"]):
        captured = trace["prints"][k] if demo else None
        stem = pre + (captured["name"] if demo else k)
        if demo:
            need(
                captured["type"] == o["type"]
                and captured["docx"]["sha256"] == o["sha256"]
                and sha(stem + ".pdf") == captured["pdf"]["sha256"],
                "Print trace",
            )
            for ext in ["pdf", "docx"]:
                need((ROOT / (stem + "." + ext)).stat().st_size == captured[ext]["bytes"], "Print bytes")
        money_word(
            stem + ".docx",
            k,
            o["sha256"],
            4,
            entries[9 if k == "receipt" else 10],
            ledger["posted"]["quoteSha"],
            captured["docx"]["paragraphs"] if demo else None,
        )
        pdf_check(stem + ".pdf", 1)
    return last


def financial_checks(f, x, y, ins, entries, log):
    need(
        f["example"]
        == {
            "total": "1000000",
            "paid": "400000",
            "outstanding": "600000",
            "officeOpen": "85000",
            "thirdOpen": "515000",
            "seq": 10,
            "revision": 2,
            "head": 3,
        },
        "Finance HTTP case",
    )
    for k in ("receipt", "reversal", "card"):
        file = "evidence/finance-" + k + ".docx"
        info = f["artifacts"][k]
        money_word(file, k, info["sha256"], 2)
        need(info["bytes"] == (ROOT / file).stat().st_size, "HTTP output length")
    for rec, n in [(x, 17), (y, 17), (ins, 4)]:
        need(
            not rec["pageErrors"]
            and not rec["externalRequests"]
            and len(rec["layouts"]) == n
            and rec["widths"]
            == [320, 360, 390, 430, 560, 680, 768, 820, 960, 1024, 1160, 1280, 1440, 1680]
            and all(v == 14 for v in rec["layouts"].values())
            and rec["layoutChecks"] == 14 * n,
            "Finance / inspector layout evidence",
        )
    need(
        x["profile"] == "finance-shared"
        and y["profile"] == "finance-local"
        and x["expectedHttp"] == [[409, "payments"]]
        and not y["expectedHttp"]
        and x["example"] == y["example"]
        and x["tests"][:16] == y["tests"][:16],
        "Browser finance parity",
    )
    rules = {s["reference"]: s for s in doc("fixtures/tariffs.json")}
    need(
        set(rules) == {"LAB-A", "LAB-B", "STUDY-3.5"}
        and all(s["scope"] == "training-only" for s in rules.values()),
        "Synthetic rules",
    )
    need(ins["htmlSha256"] == entries["ActaNext-Check-AR.html"], "Offline inspector bytes")
    last = [
        financial_set(k, record, rules) for k, record in [("example", ins), ("shared", x), ("local", y)]
    ]
    need(len(set(last)) == 3, "Expected three distinct sample sessions")
    pdf_check("examples/ActaNext-Check-Report-AR.pdf", 1)
    pdf_check("examples/ActaNext-Finance-Sample-AR-FR.pdf", 4)
    oracle = doc("evidence/decimal-oracle.json")
    need(
        oracle["mismatches"] == 0
        and oracle["uniquePrices"] == 2048
        and oracle["scenarios"] == 6144
        and oracle["linesCompared"] == 36864
        and oracle["numericGVectors"] == 16
        and oracle["resultSHA256"] == "d1f1adaca5e42f1850058b80b56d8ba9d6b12d1e6d33688f983ecbb12bcf593c"
        and oracle["resultSHA256"] in log,
        "Independent decimal calculation",
    )
    cov = doc("evidence/coverage.json")
    tap = (ROOT / "evidence/coverage.log.txt").read_text(encoding="utf-8")
    measured = set(cov["lineGate70"])
    js = {n for n in entries if re.fullmatch(r"domain/[^/]+\.[cm]js", n) and n != "domain/server.mjs"}
    need(
        measured == js
        and len(js) == 14
        and cov["tests"] == 80
        and "# pass 80" in tap
        and "# fail 0" in tap
        and re.findall(r"^ok \d+ - .+$", tap, re.M) == re.findall(r"^ok \d+ - .+$", log, re.M),
        "Node scope and lines",
    )
    for fn in measured:
        item = cov["percentByFile"][fn]
        raw = re.search(
            r"^# " + re.escape(fn) + r"\s*\|\s*([0-9.]+)\s*\|\s*([0-9.]+)\s*\|\s*([0-9.]+)\s*\|",
            tap,
            re.M,
        )
        need(
            raw
            and list(map(float, raw.groups())) == [item[k] for k in ["lines", "branches", "functions"]]
            and item["lines"] >= 70,
            "Core line report: " + fn,
        )
    print(
        "OK    AXF: three 11-entry chains; 6 register rows; 9 exact DOCX and 9 single-page PDF envelopes; pilot HTTP outputs"
    )
    print("OK    Decimal: 6144 calculations, 36864 line items, 0 mismatches | line gate: 14 JS modules")


def artifacts(entries):
    log = (ROOT / "evidence/run.log.txt").read_text(encoding="utf8")
    need(
        "# pass 80" in log
        and "# tests 80" in log
        and "# skipped 0" in log
        and "# cancelled 0" in log
        and "Finance HTTP: 21 groups passed" in log
        and "INSPECTOR PASS 10 56" in log
        and "FINANCE PASS finance-shared 17 238" in log
        and "FINANCE PASS finance-local 18 238" in log
        and "Finance parity:" in log
        and log.count("OFFLINE CHECK") == 2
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
    finance_http, x, y, ins = [
        doc("evidence/" + fn + ".json")
        for fn in ("finance-http", "finance-shared", "finance-local", "inspector")
    ]
    for item, n in [
        (d, 36),
        (w, 21),
        (l, 8),
        (u, 14),
        (p, 15),
        (finance_http, 21),
        (x, 17),
        (y, 18),
        (ins, 10),
    ]:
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
        l["portableSha256"] == entries["ActaNext-Finance-AR.html"],
        "Standalone file was not the tested build",
    )
    need(
        r["sameLedgerAndArtifacts"]
        and r["replayedSessions"] == 0
        and all(
            r["sourceAndRestored"][k] == n
            for k, n in {
                "offices": 2,
                "files": 24,
                "events": 236,
                "revisions": 45,
                "reviewDecisions": 9,
                "attachments": 58,
                "word": 4,
                "studioEvents": 17,
                "published": 4,
                "mandateVersions": 6,
                "mandateChecks": 6,
                "rules": 6,
                "quotes": 15,
                "postings": 9,
                "payments": 14,
                "payment_events": 19,
                "money_journal": 43,
                "moneyPrints": 17,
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
        "OK    Saved evidence: 80 + 57 + 52 + 41 + 10 = 240 | 1008 layouts | restore, 0 replayed sessions"
    )
    financial_checks(finance_http, x, y, ins, entries, log)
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
    need(
        guide.count('<section class="sheet') == 17
        and "ActaNext-Check-AR.html" in guide
        and "ActaNext-Finance-AR.html" in guide,
        "Guide references",
    )
    for t in html.targets:
        if t.startswith("#"):
            need(t[1:] in html.ids, "Guide anchor: " + t)
        else:
            need(
                (ROOT / "docs/guide" / t).resolve().relative_to(ROOT).as_posix() in entries,
                "Missing guide asset: " + t,
            )
    pdf_check("docs/ActaNext-Finance-Guide-AR.pdf", 17)
    with (ROOT / "docs/decision-gates.csv").open(encoding="utf-8-sig") as f:
        gates = list(csv.reader(f))[1:]
    need([g[0] for g in gates] == [f"A{i:02}" for i in range(1, 13)], "Decision gates")
    book = office_package("docs/ActaNext-Finance-Review-AR.xlsx")
    need(len(book["xl/workbook.xml"].findall(".//{*}sheet")) == 8, "Workbook sheets")
    for i, n in enumerate([24, 59, 245, 17, 29, 28, 25, 25], 1):
        sheet = book[f"xl/worksheets/sheet{i}.xml"]
        need(
            sheet.find(".//{*}sheetView").get("rightToLeft") == "1"
            and len(sheet.findall(".//{*}row")) == n,
            "Worksheet " + str(i),
        )
    manual = book["xl/worksheets/sheet2.xml"]
    for i in range(6, 60):
        for col in "EF":
            cell = manual.find(f".//{{*}}c[@r='{col}{i}']")
            need(
                cell is not None and "".join(cell.itertext()) == "لم يُختبر",
                "Human decisions must start blank",
            )
    recorded = book["xl/worksheets/sheet3.xml"]
    tap = re.findall(r"^ok \d+ - (.+)$", log, re.M)
    originals = (
        tap[:25]
        + tap[63:77]
        + tap[25:63]
        + tap[77:]
        + [t for record in (d, finance_http, w, l, u, p, x, y, ins) for t in record["tests"]]
    )
    need(len(tap) == 80 and len(originals) == 240, "Test count")
    for i, test in enumerate(originals, 6):
        cell = recorded.find(f".//{{*}}c[@r='E{i}']")
        need(
            cell is not None and "".join(cell.itertext()) == test,
            "Recorded test caption #" + str(i - 5),
        )

    def val(sheet, key):
        cell = book[f"xl/worksheets/sheet{sheet}.xml"].find(f".//{{*}}c[@r='{key}']")
        return cell.findtext("./{*}v") if cell.find("./{*}f") is not None else "".join(cell.itertext())

    need(
        [val(1, k) for k in ["C11", "E11", "G11", "C12", "E12", "G12"]] == ["0", "0", "54"] * 2,
        "Session caches",
    )
    need(
        [float(val(6, k)) for k in ["F16", "G16", "H16", "I16"]] == [4000, 0, 6000, 6000]
        and val(6, "A27") == ins["sample"]["last"],
        "Worked example",
    )
    need(len(manual.findall(".//{*}hyperlink")) == 54, "References from manual steps")
    for i in range(6, 26):
        need(
            val(7, "A" + str(i)) == f"G{i - 5:02}"
            and val(8, "A" + str(i)) == f"P-{i - 5:02}"
            and all(val(8, col + str(i)) == "لم يُختبر" for col in "JL"),
            "Unapproved synthetic versus professional examples",
        )
    need(val(7, "N22") == "غير متاح" and float(val(7, "M22")) == 321925, "Partial subtotal in workbook")
    print(
        "OK    Guide: 17 pages | 8 RTL worksheets | 54 manual steps per office | 12 gates | 20 empty professional cases"
    )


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
