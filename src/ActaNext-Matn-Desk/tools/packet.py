#!/usr/bin/env python3
"""Create or reproduce an UNENCRYPTED single-case review packet, from TWO
original synthetic JSON exports plus TWO separately obtained digest anchors.
Refuses multi-case periods, missing receipts, mixed histories and untested PDF.
Never extracts an untrusted ZIP. 'check' regenerates bytes using the originals.
No legal approval, timestamp, trusted publisher, signature or assertion of payment.
"""

from hashlib import sha256
from pathlib import Path
from html import escape
from io import BytesIO
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZipInfo, ZIP_STORED
from string import Template
import base64
import argparse
import json
import os
import re
import subprocess as sp
import sys

HERE = Path(__file__).resolve().parent
FONTS = HERE.parent / "assets/fonts"
OUT_CAP = 80_000_000


def guard(v, code):
    if not v:
        raise ValueError(code)


def take(p, cap=24_000_000):
    guard(not p.is_symlink() and p.is_file() and 0 < p.stat().st_size <= cap, "FILE_OR_SIZE")
    b = p.read_bytes()
    guard(len(b) == p.stat().st_size, "CHANGED")
    return b


def encode(d):
    return (json.dumps(d, indent=2, ensure_ascii=False) + "\n").encode("utf8")


def sha(b):
    return sha256(b).hexdigest()


def money(x):
    guard(isinstance(x, str) and re.fullmatch("-?(?:0|[1-9][0-9]{0,21})", x), "MONEY")
    n = int(x)
    d, c = divmod(abs(n), 100)
    return ("− " if n < 0 else "") + format(d, ",").replace(",", "\u202f") + "," + str(c).zfill(2)


def call(at, code, *args):
    env = {k: v for k, v in os.environ.items() if not k.startswith(("PG", "AX_", "DB_", "APP_"))}
    env.setdefault("JAVA_OPTS", "-Xmx240m -XX:+UseSerialGC -Duser.language=en")
    try:
        p = sp.run(list(map(str, args)), cwd=at, capture_output=True, env=env, timeout=230)
    except (OSError, sp.TimeoutExpired) as exc:
        raise ValueError(code) from exc
    guard(not p.returncode, code)
    return p.stdout


def reviewed_page(bk, period, trace, verified):
    papers = []
    labels = {
        "card": ("بطاقة الدفع", "Fiche de paiement"),
        "receipt": ("وصل تحصيل", "Reçu"),
        "reversal": ("إشعار عكس", "Contrepassation"),
    }
    rows = {r["seq"]: r for r in period["rows"]}
    d = bk["ledger"]["balance"]["total"]
    for doc in trace["documents"]:
        k = doc["kind"]
        seq = doc["seq"]
        ar, fr = labels[k]
        is_card = k == "card"
        r = rows.get(seq)
        key = doc["word"]["name"][:-5]
        line = key
        guard(
            re.fullmatch("[A-Za-z0-9_.-]+", key)
            and doc["word"]["name"] == key + ".docx"
            and doc["text"]["name"] == key + ".txt",
            "PAPER_NAME",
        )
        if not is_card:
            guard(r["receiptNo"] == key, "RECEIPT_NUMBER")
            line += " · " + r["day"]
            if r["against"]:
                line += " · ↩ " + r["against"]
        tick = "negative" if k == "reversal" else "amount"
        amt = "—" if is_card else money(r["amount"])
        papers.append(
            f'''<div class="row"><b class="no">{seq}</b><div><b>{ar} · <bdi lang="fr">{fr}</bdi></b><small><bdi dir="ltr">{escape(line)}</bdi></small></div><bdi dir="ltr" class="{tick}">{amt}</bdi><div class="file"><a href="papers/{key}.docx">Word</a><a href="papers/{key}.txt">TXT</a></div></div>'''
        )
    method = {"all": "كل الوسائل", "cheque": "صك", "transfer": "تحويل", "cash": "نقد"}[period["method"]]

    def inline(m):
        font = base64.b64encode(take(FONTS / m[1])).decode("ascii")
        return "url(data:font/woff2;base64," + font + ")"

    fonts = re.sub(r"url\(([a-zA-Z0-9_-]+\.woff2)\)", inline, (FONTS / "ibm.css").read_text("utf8"))
    guard(fonts.count("url(data:font/woff2;base64,") == 4, "FONT_SET")
    note = (
        "تساوى التحصيل والعكس فعاد الصافي إلى الصفر. يبقى المبلغ الظاهر على البطاقة مستحقًا في التمرين."
        if period["sums"]["net"] == "0"
        else "الصافي هو المحصّل بعد خصم المبالغ المعكوسة."
    )
    values = dict(
        pending=money(d["pending"]),
        note=note,
        office={"oran": "مكتب وهران", "tlemcen": "مكتب تلمسان"}[bk["office"]],
        ref=bk["ref"],
        pdf=trace["pdf"]["name"],
        total=money(d["total"]),
        paid=money(d["paid"]),
        outstanding=money(d["outstanding"]),
        from_day=period["from"],
        to_day=period["to"],
        method=method,
        matched=len(rows),
        gross=money(period["sums"]["gross"]),
        reversed=money(period["sums"]["reversed"]),
        net=money(period["sums"]["net"]),
        entries=bk["ledger"]["seq"],
        validator=verified["version"],
        pages=trace["pdf"]["pages"],
        passed=f"{verified['results'][0]['passedChecks']:,}".replace(",", "\u202f"),
        tip=bk["ledger"]["last"],
        statement=period["sha"],
        pdf_sha=trace["pdf"]["sha256"],
    )
    src = (HERE / "card.html").read_text("utf8")
    return (
        Template(src)
        .substitute({k: escape(str(v)) for k, v in values.items()}, papers="\n".join(papers), fonts=fonts)
        .encode("utf8")
    )


def packed(members):
    members["SHA256SUMS"] = "".join(sha(members[k]) + "  " + k + "\n" for k in sorted(members)).encode(
        "ascii"
    )
    guard(sum(map(len, members.values())) < OUT_CAP - 30000, "PACK_LIMIT")
    stream = BytesIO()
    with ZipFile(stream, "w") as z:
        for name, b in sorted(members.items()):
            guard(re.fullmatch(r"(?:[a-z]+/)?[A-Za-z0-9][A-Za-z0-9_.-]+", name), "MEMBER")
            # Fixed packaging metadata is NOT an official timestamp.
            info = ZipInfo("ActaNext-Desk-Case/" + name, (2026, 12, 12, 12, 0, 0))
            info.create_system = 3
            info.compress_type = ZIP_STORED
            info.external_attr = 0o100600 << 16
            z.writestr(info, b)
    result = stream.getvalue()
    with ZipFile(BytesIO(result)) as z:
        guard(z.testzip() is None and len(z.namelist()) == len(members), "CRC")
    return result


def packet(op, lab, ledger, statement, tip, period_sha, archive, verapdf="verapdf"):
    guard(op in ("make", "check") and archive.suffix.lower() == ".zip", "OPERATION")
    lab = lab.resolve()
    office = lab / "office"
    press = lab / "press"
    guard(
        all(isinstance(v, str) and re.fullmatch("[a-f0-9]{64}", v) for v in (tip, period_sha)),
        "TWO_PINS_REQUIRED",
    )
    if op == "make":
        guard(archive.parent.is_dir() and not (archive.exists() or archive.is_symlink()), "NEW_PATH_REQUIRED")
    else:
        guard(archive.is_file() and not archive.is_symlink(), "CHECK_PATH")
    # Only the explicit pair is admitted, never a discovered directory or files extracted from the ZIP.
    lb = take(ledger)
    rb = take(statement)
    with TemporaryDirectory(prefix=".desk-", dir=archive.parent.resolve() if op == "make" else None) as tmp:
        work = Path(tmp)
        left = work / "ledger.json"
        right = work / "statement.json"
        left.write_bytes(lb)
        right.write_bytes(rb)
        check = ("node", "tools/check-finance.mjs", left, "--pin", tip, "--register", right)
        first = json.loads(call(office, "LEDGER_OR_PERIOD", *check))
        b = json.loads(lb)
        r = json.loads(rb)
        guard(r["sha"] == period_sha, "STATEMENT_PIN")
        reg = first["registers"][0]
        guard(
            b["office"] in ("oran", "tlemcen")
            and first["pinMatched"]
            and first["consistency"]
            and not first["signatureVerified"]
            and first["trainingOnly"]
            and b["ledger"]["posted"],
            "UNPOSTED",
        )
        guard(
            reg["matched"] == reg["statementRows"] == len(r["rows"])
            and len({v["dossier"] for v in r["rows"]}) == 1,
            "ONLY_ONE_FILE",
        )
        receipts = [v for v in b["entries"] if v["data"].get("receiptNo")]
        all_rows = {x["seq"]: x["sha"] for x in r["rows"]}
        guard(
            0 < len(receipts) < 32 and {x["seq"]: x["sha"] for x in receipts} == all_rows,
            "PERIOD_NOT_COMPLETE",
        )
        guard(first["totalsMinor"]["paid"] == reg["matchedNet"] == r["sums"]["net"], "NET_MISMATCH")
        out = work / "papers"
        cmd = ("node", "tools/press.mjs")
        options = (left, "--out", out, "--select", "collection", "--pin", tip)
        made = json.loads(call(press, "RENDER", *cmd, "make", *options))
        trace = json.loads(take(out / "trace.json"))
        expected = ["receipt:" + str(x["seq"]) for x in receipts] + ["card:" + str(b["ledger"]["seq"])]
        guard(
            [x["key"] for x in trace["documents"]] == expected
            and trace["source"]["sha256"] == sha(lb)
            and made["sourcePinMatched"]
            and not made["digitalSignature"],
            "PRINT_SCOPE",
        )
        args = list(check)
        proof = []
        for doc in trace["documents"]:
            word = doc["word"]
            guard(re.fullmatch("[A-Za-z0-9_-]+[.]docx", word["name"]), "WORD_NAME")
            args.extend(["--word", doc["key"], out / word["name"]])
            proof.append({"type": doc["key"], "sha256": word["sha256"]})
        final = json.loads(call(office, "WORD_COMPARISON", *args))
        guard(final == {**first, "outputs": proof}, "WORD_MISMATCH")
        dest = work / "report"
        call(
            press,
            "EXTERNAL_PROFILE",
            sys.executable,
            "tools/validate.py",
            out,
            "--record",
            dest,
            "--verapdf",
            verapdf,
        )
        validation = json.loads(take(dest / "validation.json"))
        v = validation["results"][0]
        guard(
            len(validation["results"]) == 1
            and validation["profile"] == "PDF/A-2u"
            and validation["validator"] == "veraPDF"
            and v["compliant"]
            and not v["failedChecks"]
            and not v["failedRules"]
            and v["passedChecks"] > 0
            and v["sha256"] == trace["pdf"]["sha256"]
            and v["file"] == trace["pdf"]["name"]
            and v["wordFiles"] == len(proof),
            "EXTERNAL_RECORD",
        )
        guard(json.loads(call(press, "REBUILD", *cmd, "check", *options)) == made, "REBUILD_CHANGED")
        result = dict(
            schema="AXD-CASE/1",
            trainingOnly=True,
            encrypted=False,
            signatureVerified=False,
            professionalApproval=False,
            reference=b["ref"],
            office=b["office"],
            last=tip,
            period=period_sha,
            ledgerBytesSha256=sha(lb),
            periodBytesSha256=sha(rb),
            tipMatched=True,
            periodPinMatched=True,
            grossMinor=r["sums"]["gross"],
            reversedMinor=r["sums"]["reversed"],
            pendingMinor=first["totalsMinor"]["pending"],
            allSettlementsCovered=True,
            rows=reg["matched"],
            wordCompared=len(proof),
            netMinor=reg["matchedNet"],
            outstandingMinor=first["totalsMinor"]["outstanding"],
            pdfSha256=v["sha256"],
            pages=v["pages"],
            validator=validation["validator"],
            version=validation["version"],
            profile=validation["profile"],
            failedChecks=v["failedChecks"],
            passedChecks=v["passedChecks"],
        )
        members = {"papers/" + p.name: take(p, 36_000_000) for p in out.iterdir()}
        members.update(
            {
                "source/ledger.json": lb,
                "source/statement.json": rb,
                "proof/validation.json": encode(validation),
                "proof/comparison.json": encode(final),
                "proof/summary.json": encode(result),
                "OFL-IBM-Plex.txt": take(FONTS / "ibmplexsansarabic-OFL.txt"),
                "index.html": reviewed_page(b, r, trace, validation),
            }
        )
        built = packed(members)
        guard(take(ledger) == lb and take(statement) == rb, "CHANGED")
        if op == "make":
            temp = work / "reviewed.zip"
            temp.write_bytes(built)
            temp.chmod(0o600)
            guard(take(temp, OUT_CAP) == built, "WRITE")
            os.link(temp, archive)
        else:
            guard(take(archive, OUT_CAP) == built, "BYTES_DIFFER")
        return {**result, "operation": op, "members": len(members), "archiveSha256": sha(built)}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("operation", choices=["make", "check"])
    ap.add_argument("lab", type=Path)
    ap.add_argument("--ledger", type=Path, required=True)
    ap.add_argument("--statement", type=Path, required=True)
    ap.add_argument("--tip", required=True, help="Independent last movement digest")
    ap.add_argument(
        "--period-pin", required=True, help="Independent statement digest, not the SHA of its bytes"
    )
    ap.add_argument(
        "--zip", type=Path, required=True, help="New .zip file for make, existing .zip file for check"
    )
    ap.add_argument("--verapdf", default="verapdf")
    a = ap.parse_args()
    os.umask(0o077)
    value = packet(a.operation, a.lab, a.ledger, a.statement, a.tip, a.period_pin, a.zip, a.verapdf)
    sys.stdout.buffer.write(encode(value))


if __name__ == "__main__":
    try:
        main()
    except (OSError, KeyError, TypeError, ValueError, RecursionError, IndexError, sp.SubprocessError) as e:
        reason = (
            str(e)
            if isinstance(e, ValueError) and re.fullmatch("[A-Z_]{3,50}", str(e))
            else "CHECK_FILES_AND_TOOLS"
        )
        sys.exit("BLOCKED: " + reason)
