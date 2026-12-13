"""Shared local QA helpers. Inputs are controlled training artifacts, never client records."""

from pathlib import Path
from hashlib import sha256
import json, os, re, sys, subprocess as sp, unicodedata as ud

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "reports"
PAGE = "ActaNext-Flow-AR.html"
CHECK = "ActaNext-Flow-Check-AR.html"
PRESS = "5353e932052d4532ad62c35c892b0c4b74aeb00a38d5d9ce4758c8d46f635e46"
BASIC = "022278e5317522d5eb76476e4f0b5d0cc461467f83b85c2a5fa8bf84b7b9511c"
VIEWS = ["server", "device", "preview", "limited", "edge", "layout"]
KINDS = ["registration", "publication", "chahr", "press", "nrg", "fiscal"]


def need(test, why):
    if not test:
        raise ValueError(why)


def sha(b):
    return sha256(b).hexdigest()


def raw(p, limit=32000000):
    need(
        not p.is_symlink() and p.is_file() and 0 < p.stat().st_size <= limit, "Not a regular input: " + p.name
    )
    return p.read_bytes()


def digest(p):
    return sha(raw(p))


def pairs(t):
    x = dict(t)
    need(len(t) == len(x), "Duplicate key")
    return x


def unpack(b):
    return json.loads(b, object_pairs_hook=pairs)


def parse(p):
    return unpack(raw(p))


def pretty(v):
    return (json.dumps(v, indent=2, ensure_ascii=False, allow_nan=False) + "\n").encode("utf8")


def save(p, v):
    with p.open("xb") as f:
        f.write(pretty(v))


def create(p):
    need(
        not p.is_symlink() and not p.exists() and p.absolute().parent.is_dir(),
        "New directory required: " + p.name,
    )
    p = p.resolve()
    need(not p.is_relative_to(ROOT), "Choose a destination outside the distribution")
    p.mkdir(mode=0o700)
    return p


def command(cwd, *args, timeout=600, log=None, env=None, quiet=False):
    env0 = {k: v for k, v in os.environ.items() if not k.startswith(("PG", "AX_", "DB_", "APP_"))}
    env0.setdefault("JAVA_OPTS", "-Xmx220m -XX:+UseSerialGC -Duser.language=en")
    env0.setdefault("PYTHONDONTWRITEBYTECODE", "1")
    if env:
        env0.update(env)
    proc = sp.run(list(map(str, args)), cwd=cwd, env=env0, timeout=timeout, stdout=sp.PIPE, stderr=sp.STDOUT)
    if log:
        with log.open("xb") as f:
            f.write(proc.stdout)
    if proc.returncode:
        print(proc.stdout.decode("utf8", "replace")[-1700:], file=sys.stderr)
        raise ValueError("Command failed: " + " ".join(map(str, args[:3])))
    if not quiet:
        print(proc.stdout.decode("utf8", "replace").strip()[-210:], flush=True)
    return proc.stdout


def axj(v):
    def check(x):
        if x is None or isinstance(x, bool):
            return x
        if isinstance(x, dict):
            need(all(re.fullmatch("[a-zA-Z][a-zA-Z0-9_.-]{0,79}", k) for k in x), "Bad key")
            return {k: check(y) for k, y in x.items()}
        if isinstance(x, list):
            return [check(y) for y in x]
        if isinstance(x, int):
            need(abs(x) <= 9007199254740991, "Integer range")
            return x
        need(isinstance(x, str) and "\ufffe" not in x and "\uffff" not in x, "String or safe integer")
        return ud.normalize("NFC", x.replace("\r\n", "\n").replace("\r", "\n"))

    return sha(
        json.dumps(
            check(v), sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":")
        ).encode("utf8")
    )


def sealed(x):
    need(x["sha"] == axj({k: v for k, v in x.items() if k != "sha"}), "AXJ seal mismatch")
    return x["sha"]


def embed(data, name):
    tags = re.findall(rb'<script type="application/json" id="' + name.encode() + rb'">([^<]+)</script>', data)
    need(len(tags) == 1, "Embedded data: " + name)
    return unpack(tags[0])


def shells(lab, companion=False):
    files = parse(lab / "outputs.json")
    need(all(digest(lab / p) == h for p, h in files.items()), "A build output has changed")
    x = raw(lab / PAGE)
    need(x == raw(lab / "office/ActaNext-Finance-AR.html"), "Portable copy")
    src = embed(x, "desk-tools-embedded")
    need(set(src) == {"press", "check"}, "Tools")
    for k, d in [("press", PRESS), ("check", BASIC)]:
        need(
            sha(src[k]["srcdoc"].encode("utf8"))
            == d
            == digest(lab / ("office/public/desk-tools/" + k + ".html")),
            "Embedded page: " + k,
        )
    (js,) = list((lab / "office/public/desk/assets").glob("index-*.js"))
    server = raw(js)
    client = x.split(b"</script><script>")[-1]
    need(len(client) > 550000, "Portable body")

    def separated(code, other, markers):
        for w in markers:
            need(w.encode() in code and w.encode() not in other, "Delivery boundary: " + w)

    separated(server, client, ["/api/v1/", "/desk-tools/", "ax.flow.v1.session"])
    separated(
        client,
        server,
        [
            "ActaNext.Matn.Flow.1",
            "ax.flow.v1.character",
            "embedded:hb",
            "PRESS_SOURCE",
            "AXP-TRACE/1",
            "hb_buffer_create",
            "desk-tools-embedded",
            PRESS,
        ],
    )
    need(
        b"connect-src 'none'" in x
        and b"object-src 'none'" in x
        and b"/api/v1/" not in x
        and b"/desk-tools/" not in x,
        "Offline boundary",
    )
    for w in [
        b"AXL-FILE/1",
        b"AXL-WORK/1",
        b"AXL-PERIOD/1",
        b"AXL-CARD/1",
        b"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ]:
        need(w in server and w in client, "Integration marker")
    result = {
        "files": len(files),
        "html": sha(x),
        "serverJS": sha(server),
        "check": BASIC,
        "press": PRESS,
        "markerSeparation": True,
    }
    if companion:
        data = raw(lab / CHECK)
        need(
            b"/api/v1/" not in data
            and b"connect-src 'none'" in data
            and b"AXL-FILE/1" in data
            and b"ActaNext.Matn.Flow.1" not in data,
            "Review boundary",
        )
        result["inspector"] = sha(data)
    return result


def bind(capture):
    pins = {
        "schema": "AXL-PINS/1",
        "trainingOnly": True,
        "signature": False,
        "origin": "cross-checked-exercise-fixtures",
        "files": {},
        "periods": {},
    }

    def paired(p, stem, key):
        log = p / (stem + ".json")
        file = parse(log)
        axf = parse(p / (stem + "-axf.json"))
        sealed(axf)
        src = file["source"]
        need(
            pretty(file) == raw(log)
            and src["ref"] == axf["ref"]
            and src["office"] == axf["office"]
            and src["act"] == axf["actId"]
            and axj(src) == file["sourceSha"],
            "Identity " + key,
        )
        for entries, tip, n, scope in [
            (file["log"], file["last"], file["seq"], "act"),
            (axf["entries"], axf["ledger"]["last"], src["ledger"]["seq"], "actId"),
        ]:
            last = None
            for i, event in enumerate(entries, 1):
                need(
                    event["previous"] == last and event["seq"] == i and event[scope] == src["act"],
                    "Entry chain " + key,
                )
                last = sealed(event)
            need(n > 0 and len(entries) == n and last == tip, "Tip mismatch " + key)
        need(src["ledger"]["tip"] == axf["ledger"]["last"], "Ledger tip")
        if file["stage"] == "done":
            sheet = parse(p / (stem + "-sheet.json"))
            sealed(sheet["paper"])
            need(
                sheet["last"] == file["last"]
                and sheet["paper"] == file["paperReady"]
                and sheet["paper"]["tip"] == src["ledger"]["tip"],
                "Reviewed copy",
            )
        pins["files"][key] = {"last": file["last"], "cash": src["ledger"]["tip"], "snapshot": digest(log)}

    for n in ["api", "device", "server", "limited"]:
        base = capture / n
        p = base if n == "api" else base / "files"
        if n != "api":
            note = parse(base / "result.json")
            need(set(note["files"]) == {z.name for z in p.iterdir()}, "Download names " + n)
            for k, z in note["files"].items():
                need(
                    z["sha256"] == digest(p / k) and z["bytes"] == (p / k).stat().st_size,
                    "Download differs: " + k,
                )
        for name in (
            ["multi", "new-sale", "drift", "reopened"]
            if n == "api"
            else (["case"] if n == "limited" else ["case", "drift"])
        ):
            paired(p, name, n + "-" + name)
        if n == "limited":
            continue
        for k in KINDS + (["two", "after"] if n == "api" else []):
            fn = (
                "multi-period"
                if n == "api" and k == "fiscal"
                else k + "-period"
                if k in ("two", "after")
                else "period-" + k
            )
            pins["periods"][n + "-" + k] = sealed(parse(p / (fn + ".json")))
    return pins
