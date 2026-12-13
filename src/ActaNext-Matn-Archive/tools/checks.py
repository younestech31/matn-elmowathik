"""Local, read-only checks on *synthetic* AXR artifacts, no npm, server or downloads required."""

from pathlib import Path
from hashlib import sha256
from base64 import b64decode
from statistics import median
import json, math, re, gzip, unicodedata as ud

ROOT = Path(__file__).resolve().parents[1]
PAGE = "ActaNext-Archive-AR.html"
NAME = "ActaNext-Matn-Archive"
COUNTS = dict(
    unit=40,
    api=17,
    files=11,
    chain=12,
    server=17,
    edge=8,
    bridge=7,
    device=19,
    special=9,
    limited=6,
    preview=5,
    keys=2,
    bench=12,
    layout=1,
    drill=6,
)
DL = dict(device=13, server=11, special=1, bridge=3)


def need(cond, msg):
    if not cond:
        raise ValueError(msg)


def sha(data):
    return sha256(data).hexdigest()


def read(path, limit=32000000):
    need(
        path.is_file() and not path.is_symlink() and path.stat().st_size <= limit,
        "File: " + str(path.name),
    )
    return path.read_bytes()


def digest(path):
    return sha(read(path))


def pairs(entries):
    z = dict(entries)
    need(len(z) == len(entries), "Duplicate key")
    return z


def parse(data):
    return json.loads(data.decode("utf8"), object_pairs_hook=pairs)


def load(path):
    return parse(read(path))


def save(path, value):
    with path.open("x", encoding="utf8") as f:
        f.write(json.dumps(value, indent=2, ensure_ascii=False) + "\n")


def axj(x):
    def clean(v):
        if isinstance(v, str):
            return ud.normalize("NFC", v).replace("\r\n", "\n").replace("\r", "\n")
        if v is None or isinstance(v, bool) or type(v) is int and abs(v) < 2**53:
            return v
        if isinstance(v, list):
            return list(map(clean, v))
        need(
            type(v) is dict
            and all(
                re.fullmatch("[a-zA-Z][a-zA-Z0-9_.-]{0,79}", k) and k not in ("constructor", "prototype")
                for k in v
            ),
            "AXJ/1",
        )
        return {k: clean(t) for k, t in v.items()}

    return sha(json.dumps(clean(x), ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode())


def check_pair(record, source):
    r = load(record)
    m = r["meta"]
    b = read(source, 4000000)
    h = sha(b)
    prev = None
    commands = set()
    info = axj(m)
    need(
        m["schema"] == "AXR-DOC/1"
        and h == m["sha"]
        and len(b) == m["bytes"]
        and 1 <= len(r["events"]) <= 52,
        "AXR record",
    )
    for i, z in enumerate(r["events"], 1):
        need(
            z["seq"] == i and z["meta"] == info and z["prev"] == prev and z["command"] not in commands,
            "AXR sequence",
        )
        commands.add(z["command"])
        prev = axj({k: v for k, v in z.items() if k != "sha"})
        need(prev == z["sha"], "AXR event")
        if z["op"] == "read":
            need(z["data"]["sha"] == h, "OCR reference")
    return {
        "ref": m["ref"],
        "sha": h,
        "tip": prev,
        "n": len(commands),
        "operation": z["op"],
        "recordSha": digest(record),
    }


def distance(a, b):
    prev = list(range(len(b) + 1))
    for i, u in enumerate(a, 1):
        cur = [i]
        for j, v in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[-1] + 1, prev[j - 1] + int(u != v)))
        prev = cur
    return prev[-1]


def normalize(s, loose=False):
    if not loose:
        return " ".join(ud.normalize("NFC", s).split())
    s = (
        ud.normalize("NFKD", s.lower())
        .translate(str.maketrans("ىةٱکی٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "يهاكي01234567890123456789"))
        .replace("œ", "oe")
        .replace("æ", "ae")
        .replace("ß", "ss")
    )
    return " ".join(
        "".join(
            c if ud.category(c)[0] in "LN" else " "
            for c in s
            if c != "ـ" and ud.category(c)[0] != "M" and ud.category(c) != "Cf"
        ).split()
    )


def accuracy():
    ink = ROOT / "samples/ink"
    cases = load(ink / "index.json")
    labels = load(ink / "truth.json")
    prepared = parse(gzip.decompress(read(ROOT / "support/initial.json.gz")))
    ref = load(ROOT / "reports/ocr.json")
    web = load(ROOT / "reports/device-ocr.json")
    need(
        len(cases) == 11
        and len(labels) == 11
        and sum(c["size"] for c in cases) == 638999
        and len(prepared) == 6,
        "Corpus size",
    )
    need(ref["results"] == web["results"] and len(ref["results"]) == 13, "Page alignment")
    sums = {"strict": [0, 0, 0, 0], "folded": [0, 0, 0, 0]}
    index = 0
    for case in cases:
        k = case["key"]
        raw = read(ink / case["file"])
        need(len(raw) == case["size"] and sha(raw) == case["sha"], "Source " + k)
        want = labels[k]["pages"]
        need(len(want) == case["n"], "Page count")
        for j, truth in enumerate(want):
            r = ref["results"][index]
            index += 1
            need(
                r["id"] == k
                and r["page"] == j + 1
                and r["fileSha"] == case["sha"]
                and r["textSha"] == sha(r["raw"].encode())
                and r["refSha"] == sha(truth.encode()),
                "Page hashes",
            )
            if k in prepared:
                core = prepared[k]
                p = core["result"]["pages"][j]
                need(
                    axj(p) == r["pageSha"]
                    and sha(b64decode(core["photos"][j], validate=True)) == r["photo"] == p["image"],
                    "Prepared page",
                )
                need(
                    "\n".join(" ".join(w[0] for w in line) for line in p["lines"]) == r["raw"],
                    "Prepared words",
                )
            for mode in sums:
                x, y = [normalize(t, mode == "folded") for t in (truth, r["raw"])]
                values = [len(x), distance(x, y), len(x.split(" ")), distance(x.split(" "), y.split(" "))]
                need(
                    values == [r[mode][t] for t in ("characters", "errors", "words", "wrong")],
                    f"Edit distance {mode} {k} {j + 1}",
                )
                sums[mode] = [a + b for a, b in zip(sums[mode], values)]
    for k, (n, e, w, f) in sums.items():
        need(
            ref["totals"][k]
            == web["totals"][k]
            == dict(
                characters=n,
                errors=e,
                words=w,
                wrong=f,
                cerPercent=round(e * 100 / n, 2),
                werPercent=round(f * 100 / w, 2),
            ),
            "Rates",
        )
    need(
        sums == {"strict": [2766, 29, 482, 23], "folded": [2732, 29, 477, 20]}
        and "عمارة 27" in ref["results"][0]["raw"]
        and "عمارة 17" in labels["jasmine"]["pages"][0],
        "Calibration",
    )
    return ref["totals"]


def portable(page: Path):
    b = read(page)
    parts = load(ROOT / "reports/components.json")
    versions = load(ROOT / "reports/build.json")
    need(digest(page) == versions[PAGE] and b"connect-src 'none'" in b and b"/api/v1/" not in b, "Device")
    totals = parse(re.search(rb'<script id="axr-sums" type="application/json">([^<]+)</script>', b)[1])
    need(
        set(parts) == set(totals) == {"worker", "wasm", "ara", "fra", "pdf", "pdf-worker", "library"},
        "Payloads",
    )
    for k, d in parts.items():
        parts0 = re.findall(
            rb'(<script id="axr-' + k.encode() + rb'" type="application/octet-stream">([^<]+)</script>)',
            b,
        )
        need(len(parts0) == 1 and len(parts0[0][0]) == d["length"], "Component " + k)
        raw = gzip.decompress(b64decode(parts0[0][1], validate=True))
        need(sha(raw) == totals[k] == d["sha"], "Integrity " + k)
        if k == "library":
            lib = parse(raw)
            ink = ROOT / "samples/ink"
            need(
                lib["ink"] == load(ink / "index.json")
                and lib["pre"] == parse(gzip.decompress(read(ROOT / "support/initial.json.gz"))),
                "Library",
            )
            need(
                all(
                    sha(b64decode(lib["records"][c["key"]], validate=True)) == c["sha"]
                    for c in lib["ink"]
                ),
                "Input files",
            )
    legal = read(ROOT / "docs/NOTICE.txt").replace(b"&", b"&amp;").replace(b"<", b"&lt;")
    need(b.count(legal) == 1, "Attribution")


def evidence(path):
    z = load(path / "summary.json")
    need(
        z["groups"] == COUNTS
        and z["passed"] == sum(COUNTS.values())
        and z["downloads"] == sum(DL.values()),
        "Suite totals",
    )
    for k, n in COUNTS.items():
        r = load(path / (k + ".json"))
        need(
            r["count"] == len(r["ok"]) == n
            and r["suite"] == k
            and not r.get("foreign")
            and not r.get("pageErrors"),
            "Suite: " + k,
        )
        need(
            len(r.get("downloads", [])) == DL.get(k, 0) and not (k != "edge" and r.get("httpErrors")),
            "Network/downloads: " + k,
        )
        if k in ("api", "files", "chain"):
            backup = load(path / (k + "-restore.json"))
            need(
                backup["proof"]["archive"] == r["audit"]
                and not r["audit"]["pending"]
                and not backup["restoredSessions"],
                "Restore " + k,
            )
        if k == "layout":
            v = r["observed"]
            need(
                v["count"] == len(v["widths"]) * len(v["views"]) == 1290
                and not v["issues"]
                and v["inspected"]["fields"] > 12000,
                "Layout",
            )
        if k == "bench":
            v = r["observed"]
            need(
                v["n"]
                == v["samePageRecord"]
                == v["sameRawText"]
                == v["sameRasterPreview"]
                == v["sameDeskew"]
                == 13
                and not v["changed"]
                and v["totals"] == load(ROOT / "reports/ocr.json")["totals"],
                "WASM",
            )
        if k == "bridge":
            need(
                r["downloads"][0]["sha256"]
                == r["downloads"][1]["sha256"]
                == r["observed"]["worksheet"]["sha"],
                "Office print",
            )
        if k == "drill":
            need(
                r["cold"]["proof"]["archive"]["documents"] == 6 and r["cold"]["restoredSessions"] == 0,
                "Cold recovery",
            )
    t = load(path / "latency.json")
    need(
        t["n"] == len(t["values"]) == 24
        and t["median"] == median(t["values"])
        and t["p95nearest"] == sorted(t["values"])[math.ceil(t["n"] * 0.95) - 1],
        "Timings",
    )
    s = load(path / "sale.json")
    need(
        s["ref"] == "ACT-2026-0015"
        and s["closed"]
        and s["filings"] == 9
        and s["paidMinor"] == "31630000"
        and s["trainingOnly"]
        and s["simulatedReview"] == "parallel TXT after OCR"
        and s["ocrWords"] > 10,
        "Sale",
    )
    c = load(path / "contract.json")
    need(
        c["count"] == len(c["ok"]) + len(c["negatives"]) == 24
        and c["schemas"] == 16
        and c["sha256"] == digest(ROOT / "docs/archive.openapi.json"),
        "Contract",
    )
    need(
        z["regression"] == 112
        and z["build"] == digest(ROOT / "reports/build.json")
        and z["schemaChecks"] == 24,
        "Receipts",
    )
    return z
