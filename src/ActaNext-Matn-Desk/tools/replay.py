#!/usr/bin/env python3
"""Offline replay of trusted synthetic Desk outputs. No browser, user account,
network, application server or database. Requires an assembled lab and veraPDF.
Writes decrypted test outputs to a *new* private folder, never the originals.
"""

from pathlib import Path
from hashlib import sha256
import argparse
import json
import os
import re
import subprocess as sp
import sys

ROOT = Path(__file__).resolve().parents[1]
REFERENCE = ROOT / "reports"
PROFILES = ("server", "device")
CHECKS = {
    "card": ("card:4", "card"),
    "receipt": ("receipt:3", "receipt"),
    "cash": ("receipt:3", "receipt"),
    "estimate": (None, None),
    "retained": ("receipt:6", "retained"),
    "void": ("receipt:7", "void"),
    "netzero": ("receipt:7", "void"),
    "second": ("card:2", "second"),
}


def need(value, why):
    if not value:
        raise ValueError(why)


def raw(p, limit=36_000_000):
    need(p.is_file() and not p.is_symlink() and 0 < p.stat().st_size <= limit, "File/size: " + p.name)
    return p.read_bytes()


def digest(p):
    return sha256(raw(p)).hexdigest()


def parse(p):
    return json.loads(raw(p, 24_000_000))


def save(p, x):
    with p.open("x", encoding="utf8") as stream:
        json.dump(x, stream, indent=2, ensure_ascii=False)
        stream.write("\n")


def create(p):
    need(
        not p.exists() and not p.is_symlink() and p.absolute().parent.is_dir(),
        "Choose a new output path with existing parent",
    )
    p = p.resolve()
    need(not p.is_relative_to(ROOT), "Write outside the distribution")
    p.mkdir(mode=0o700)
    return p


def command(home, *args, line=None, timeout=210, quiet=False):
    env = {k: v for k, v in os.environ.items() if not k.startswith(("PG", "AX_", "DB_", "APP_"))}
    env.setdefault("JAVA_OPTS", "-Xmx240m -XX:+UseSerialGC -Duser.language=en")
    proc = sp.run(
        list(map(str, args)),
        input=(line + "\n").encode("utf8") if line else None,
        stdout=sp.PIPE,
        stderr=sp.PIPE,
        cwd=home,
        env=env,
        timeout=timeout,
    )
    if proc.returncode:
        print(proc.stdout.decode("utf8", "replace")[-600:])
        print(proc.stderr.decode("utf8", "replace")[-800:], file=sys.stderr)
        raise ValueError("Command failed: " + str(args[0]))
    if not quiet:
        print(proc.stdout.decode("utf8", "replace").strip()[-200:], flush=True)
    return proc.stdout


def comparison(path, result, office):
    rows = []
    need(len(result) == len(CHECKS), "comparison count")
    for record, (label, (pick, press_label)) in zip(result, CHECKS.items(), strict=True):
        base = "check-" + label
        period = label in ("cash", "netzero")
        need(
            record["label"] == label
            and record["pick"] == pick
            and record["book"] == base + "-book.json"
            and record["report"] == base + "-report.json"
            and record["word"] == (base + ".docx" if pick else None)
            and record["period"] == (base + "-period.json" if period else None),
            "journal check plan",
        )
        journal = path / record["book"]
        report = path / record["report"]
        a = parse(journal)
        b = parse(report)
        argv = ["node", "tools/check-finance.mjs", journal]
        expected = []
        if pick:
            need(
                raw(journal) == raw(path / ("press-" + press_label + "-book.json")),
                "different check/press journal",
            )
            doc = path / record["word"]
            argv += ["--word", pick, doc]
        if period:
            st = path / record["period"]
            data = parse(st)
            argv += ["--register", st]
        cli = json.loads(command(office, *argv, quiet=True))
        need(
            cli["consistency"] is True
            and cli["trainingOnly"] is True
            and cli["signatureVerified"] is False
            and cli["pinMatched"] is False,
            "wrong assertion",
        )
        if period:
            need(
                label == "cash"
                and data["method"] == "cash"
                or label == "netzero"
                and data["method"] == "transfer"
                and data["sums"]["net"] == "0"
                and len(data["rows"]) == 2,
                "unexpected filtered period",
            )
            r = cli["registers"][0]
            need(r["matched"] > 0, "empty comparison")
            r.update({k: data[k] for k in ("from", "to", "method")}, sha256=data["sha"])
            expected = [r]
        if not pick:
            # Raw ledger projection has zero balances before posting; the UI
            # intentionally leaves the field null rather than implying a paid debt.
            need(
                not a["ledger"]["posted"] and all(x == "0" for x in cli["totalsMinor"].values()),
                "estimate projection",
            )
            calc = a["entries"][-1]["data"]["calculation"]
            need(
                calc["subtotalMinor"] == "32192500"
                and calc["totalMinor"] is None
                and calc["missing"] == ["unit.price"],
                "unresolved tariff",
            )
            cli["totalsMinor"] = None
        cli.update(schema="AXF-CHECK/1", example=False, posted=bool(pick), bundle=a["sha"])
        need(
            b == cli and expected == b["registers"] and b["count"] == record["count"],
            "AXF-CHECK/1 report: " + label,
        )
        rows.append(
            dict(
                label=label,
                pick=pick,
                reportSha256=digest(report),
                sourceSha256=digest(journal),
                journalEntries=b["count"],
                wordSha256=b["outputs"][0]["sha256"] if pick else None,
                period=expected,
            )
        )
    return rows


def replay(lab, captures, output, verapdf="verapdf", compare=False):
    lab = lab.resolve()
    office = lab / "office"
    press = lab / "press"
    captures = captures.resolve()
    home = create(output)
    dest = home / "packs"
    for t in ("tools/desk-replay.mjs", "tools/vault.mjs", "tools/validate.py"):
        need((press / t).is_file(), "Assemble a Desk lab first")
    command(press, "node", "tools/desk-replay.mjs", captures, dest)
    packs = parse(dest / "packs.json")
    need(len(packs) == 24, "package count")
    phrase = re.search(
        r'^TEST_PHRASE\s*=\s*"([^"\n]+)"$', (ROOT / "tests/desk_ui.py").read_text("utf8"), re.M
    )
    need(phrase, "training phrase missing")
    reviews = {}
    shelves = {}
    for profile in PROFILES:
        where = captures / profile
        files = where / "files"
        note = parse(where / "result.json")
        need(
            note["profile"] == profile and not note["errors"] and not note["outbound"] and not note["http"],
            "browser release",
        )
        reviews[profile] = comparison(files, note["compared"], office)
        table = {r["label"]: r for r in packs if r["profile"] == profile}
        for r in reviews[profile]:
            if r["wordSha256"]:
                mate = table[CHECKS[r["label"]][1]]
                need(
                    r["wordSha256"] == mate["word"][0] and r["sourceSha256"] == mate["sourceSha256"],
                    "word replay mismatch",
                )
        folder = home / ("opened-" + profile)
        shelf = files / "one.axv"
        pin = note["shelf"]
        need(re.fullmatch("[a-f0-9]{64}", pin), "bad test seal")
        opened = json.loads(
            command(
                press,
                "node",
                "tools/vault.mjs",
                "restore",
                shelf,
                "--pin",
                pin,
                "--out",
                folder,
                line=phrase[1],
                quiet=True,
            )
        )
        need(
            opened["verified"] is True
            and opened["signature"] is False
            and opened["count"] == 1
            and opened["pinMatched"] is True
            and opened["encryptedSha256"] == digest(shelf)
            and opened["seal"] == pin,
            "restore verification",
        )
        need(
            raw(folder / "originals/S01.json") == raw(files / "press-card-book.json")
            and raw(folder / "zips/S01.zip") == raw(files / "press-card.zip"),
            "restore bytes",
        )
        need(
            {p.name: raw(p) for p in (folder / "S01").iterdir()}
            == {p.name: raw(p) for p in (dest / table["card"]["id"]).iterdir()},
            "expanded shelf mismatch",
        )
        shelves[profile] = dict(
            encryptedSha256=digest(shelf),
            seal=pin,
            sourceSha256=table["card"]["sourceSha256"],
            zipSha256=table["card"]["zipSha256"],
            exactRestore=True,
        )
        print(
            profile,
            ": matched",
            len(reviews[profile]),
            "reports and independently reopened the synthetic browser backup.",
            flush=True,
        )
    need(
        shelves["server"]["sourceSha256"] != shelves["device"]["sourceSha256"],
        "the two ledgers must be independently seeded",
    )
    dirs = [dest / r["id"] for r in packs]
    authority = home / "validation"
    command(
        press,
        sys.executable,
        "tools/validate.py",
        *dirs,
        "--record",
        authority,
        "--verapdf",
        verapdf,
        timeout=275,
    )
    info = parse(authority / "validation.json")
    rows = info["results"]
    need(info["validator"] == "veraPDF" and info["profile"] == "PDF/A-2u", "external profile")
    for x, y in zip(packs, rows, strict=True):
        need(
            y["compliant"] is True
            and not y["failedRules"]
            and not y["failedChecks"]
            and y["passedChecks"] > 0
            and x["id"] == y["folder"]
            and x["name"] == y["file"]
            and x["sha256"] == y["sha256"]
            and x["pages"] == y["pages"]
            and len(x["word"]) == y["wordFiles"],
            "external report mismatch",
        )
    totals = {
        k: sum(r[k] for r in rows)
        for k in ("pages", "wordFiles", "fields", "paragraphs", "glyphs", "passedChecks", "failedChecks")
    }
    summary = dict(
        schema="AXD-REPLAY/1",
        trainingOnly=True,
        signature=False,
        authority="veraPDF",
        version=info["version"],
        profile=info["profile"],
        reports=sum(len(x) for x in reviews.values()),
        shelves=len(shelves),
        pdfOccurrences=len(packs),
        distinctPdfSha256=len({x["sha256"] for x in packs}),
        zipMembers=sum(x["members"] for x in packs),
        **totals,
    )
    report = {"summary": summary, "packs": packs, "comparisons": reviews, "shelves": shelves}
    save(home / "replay.json", report)
    if compare:
        need(
            report == parse(REFERENCE / "replay.json") and info == parse(REFERENCE / "validation.json"),
            "Reference comparison changed; confirm exact inputs and validator version",
        )
        print("PASS: reference bytes and external validation records agree.")
    print("PASS:", json.dumps(summary, ensure_ascii=False), flush=True)
    return report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("lab", type=Path)
    p.add_argument(
        "--captures",
        type=Path,
        default=REFERENCE / "captures",
        help="Trusted reference or fresh QA capture directory only",
    )
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--verapdf", default="verapdf")
    p.add_argument(
        "--compare", action="store_true", help="Require exact saved captures and same veraPDF version"
    )
    a = p.parse_args()
    os.umask(0o077)
    replay(a.lab, a.captures, a.out, a.verapdf, a.compare)


if __name__ == "__main__":
    try:
        main()
    except (OSError, KeyError, ValueError, sp.SubprocessError) as e:
        sys.exit("STOP: " + str(e)[:340])
