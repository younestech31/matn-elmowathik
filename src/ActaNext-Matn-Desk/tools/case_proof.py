#!/usr/bin/env python3
"""Additional single-file case checks, separate from the full integrated QA count.
Run from the published release with a new output folder. No data are taken
from the running office. The test fixtures and their *test* pins are public.
"""

from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory
from zipfile import ZipFile
import argparse
import json
import os
import re
import sys
import subprocess as sp
from packet import guard, sha, encode, take, OUT_CAP
from replay import create

ROOT = Path(__file__).resolve().parents[1]
SAVED = ROOT / "reports"
CASE = "ActaNext-Desk-Case-AR.zip"
TIP = "5d736c2ffb76eea525a9e53de46523895fa3b9aaf683e2b12393de0f41139b24"
PERIOD = "7cb4af70f68abc0e93cecc33ce3cb3b95e9bb76276fd49a2ecab7b59f756646c"
PDF = "870598271d9a538552161bccdd66053a3d26abacc3cb06c394ef7fc2f391e71b"
WIDTHS = [320, 340, 360, 390, 410, 510, 585, 695, 696, 710, 768, 820, 960, 1024, 1366, 1680]


def read(p):
    return json.loads(take(p))


def view(index, dest, names):
    import fitz
    from playwright.sync_api import sync_playwright

    with sync_playwright() as w:
        b = w.chromium.launch(args=["--disable-dev-shm-usage"])
        pg = b.new_page(offline=True, locale="ar-DZ", timezone_id="Africa/Algiers")
        faults = []
        pg.on("request", lambda q: None if q.url.startswith(("file:", "data:")) else faults.append("request"))
        pg.on("pageerror", lambda e: faults.append("page"))
        pg.on("console", lambda e: faults.append(e.type) if e.type in ("error", "warning") else None)
        pg.goto(index.as_uri())
        pg.evaluate("document.fonts.ready")
        guard(pg.locator("script,form,iframe").count() == 0 and pg.locator(".row").count() == 3, "PAGE_SHAPE")
        links = pg.locator("a").evaluate_all("a=>a.map(l=>l.getAttribute('href'))")
        guard(len(links) == len(set(links)) == 13 and set(links) <= names, "LINKS")
        guard(
            pg.evaluate("[...document.fonts].filter(x=>x.status==='loaded').length >=2")
            and pg.locator(".row>bdi").all_text_contents() == ["6\u202f000,00", "− 6\u202f000,00", "—"],
            "PAGE_AMOUNTS",
        )
        guard(
            pg.locator(".facts bdi").all_text_contents() == ["316\u202f300,00", "0,00", "316\u202f300,00"],
            "PAGE_BALANCES",
        )
        pg.locator("summary").focus()
        pg.keyboard.press("Enter")
        guard(
            pg.locator("code").all_text_contents() == [TIP, PERIOD, PDF]
            and pg.locator("code").first.is_visible(),
            "DISCLOSURE",
        )
        for width in WIDTHS:
            pg.set_viewport_size({"width": width, "height": 887})
            pg.evaluate("document.fonts.ready")
            bad = pg.evaluate(
                """()=>[...document.querySelectorAll('html, main, .head, .facts, .row, .row>*, .panel, .pairs, details, code, .tally, footer, .focus, .hint, header, .open')].filter(e=>e.scrollWidth>e.clientWidth+1).map(e=>[e.tagName,e.className,e.scrollWidth,e.clientWidth])"""
            )
            guard(not bad, f"{width}: {bad}")
            if width in (390, 1024):
                pg.screenshot(path=dest / f"case-{width}.png", full_page=True)
        pg.keyboard.press("Enter")
        pg.set_viewport_size({"width": 1024, "height": 1000})
        pg.emulate_media(media="print")
        printed = pg.pdf(prefer_css_page_size=True, print_background=True, tagged=True)
        with fitz.open(stream=printed, filetype="pdf") as file:
            guard(len(file) == 1 and "ACT-2026-0014" in file[0].get_text(), "PAPER_REFLOW")
            file[0].get_pixmap().save(str(dest / "case-print.png"))
        guard(not faults, "OFFLINE_VIEW " + str(faults))
        v = b.version
        b.close()
        return {
            "browser": v,
            "links": len(links),
            "widths": WIDTHS,
            "printPreviewA4": 1,
            "pageErrors": 0,
            "external": 0,
        }


def office_packet(op, lab, book, register, tip, period, archive, vera, err=None):
    args = [
        sys.executable,
        ROOT / "tools/packet.py",
        op,
        lab,
        "--ledger",
        book,
        "--statement",
        register,
        "--tip",
        tip,
        "--period-pin",
        period,
        "--zip",
        archive,
        "--verapdf",
        vera,
    ]
    run = sp.run(list(map(str, args)), capture_output=True, timeout=410)
    if err:
        guard(
            run.returncode != 0 and run.stderr.decode().strip() == "BLOCKED: " + err and run.stdout == b"",
            err + " not refused cleanly: " + str(run.stderr[:80]),
        )
        return None
    guard(run.returncode == 0, str(run.stderr[:120]))
    return json.loads(run.stdout)


def proof(lab, dest, vera, compare):
    lab = lab.resolve()
    dest = create(dest)
    base = SAVED / "captures/server/files"
    second = SAVED / "captures/device/files"
    archive = dest / CASE
    book = base / "check-netzero-book.json"
    reg = base / "check-netzero-period.json"
    tests = []

    def ok(txt):
        tests.append(txt)
        print("OK", len(tests), txt, flush=True)

    a = office_packet("make", lab, book, reg, TIP, PERIOD, archive, vera)
    guard(
        a["schema"] == "AXD-CASE/1"
        and a["trainingOnly"]
        and not (a["encrypted"] or a["signatureVerified"] or a["professionalApproval"])
        and a["allSettlementsCovered"]
        and a["tipMatched"]
        and a["periodPinMatched"],
        "ASSERTIONS",
    )
    guard(a["archiveSha256"] == sha(take(archive, OUT_CAP)) and a["members"] == 17, "IDENTITY")
    ok("Original ledger and period with two fixture pins yield one non-encrypted synthetic packet")
    guard(
        a["rows"] == 2
        and a["grossMinor"] == a["reversedMinor"] == "600000"
        and a["netMinor"] == a["pendingMinor"] == "0"
        and a["outstandingMinor"] == "31630000",
        "AMOUNTS",
    )
    ok("Transfer and reversal both retained, signed net zero, full 316300 DZD outstanding")
    guard(
        a["pdfSha256"] == PDF
        and a["wordCompared"] == a["pages"] == 3
        and a["profile"] == "PDF/A-2u"
        and a["failedChecks"] == 0
        and a["passedChecks"] == 60339
        and a["version"] == "1.30.4",
        "PROFILE",
    )
    ok("Three Word files compared and three PDF pages validated externally with pinned digest")
    b = office_packet("check", lab, book, reg, TIP, PERIOD, archive, vera)
    guard(b == {**a, "operation": "check"}, "CHECK")
    ok("Regeneration from originals compares the whole ZIP byte for byte")
    # Read only the new archive produced by this process. Never extract the ZIP supplied to check.
    with TemporaryDirectory(dir=dest) as tmp:
        work = Path(tmp)
        home = work / "review"
        home.mkdir()
        with ZipFile(archive) as z:
            names = z.namelist()
            guard(len(names) == len(set(names)) == a["members"] and not z.testzip(), "MEMBERS")
            contents = {}
            for name in names:
                guard(
                    re.fullmatch("ActaNext-Desk-Case/(?:[a-z]+/)?[a-zA-Z0-9][a-zA-Z0-9_.-]+", name)
                    and ".." not in PurePosixPath(name).parts
                    and z.getinfo(name).file_size < 2_000_000,
                    "NAME",
                )
                local = name.split("/", 1)[1]
                contents[local] = z.read(name)
                p = home / local
                p.parent.mkdir(exist_ok=True)
                p.write_bytes(contents[local])
        guard(
            contents["source/ledger.json"] == take(book) and contents["source/statement.json"] == take(reg),
            "EXPORTS",
        )
        guard(
            contents["SHA256SUMS"]
            == "".join(
                sha(contents[k]) + "  " + k + "\n" for k in sorted(contents) if k != "SHA256SUMS"
            ).encode("ascii"),
            "DIGESTS",
        )
        with ZipFile(base / "press-all.zip") as z:
            guard(
                {n: z.read(n) for n in z.namelist()}
                == {n.split("/", 1)[1]: d for n, d in contents.items() if n.startswith("papers/")},
                "S11",
            )
        ok("Inventory, source bytes and all nine print files equal the S11 browser outputs")
        screen = view(home / "index.html", dest, set(contents))
        ok(
            "Offline Arabic review index, references, digest toggle, local links, narrow views and A4 overview"
        )
        candidate = work / "altered.zip"
        wire = take(archive, OUT_CAP)
        k = wire.index(PDF.encode())
        candidate.write_bytes(wire[:k] + b"X" + wire[k + 1 :])
        old = take(candidate, OUT_CAP)
        office_packet("check", lab, book, reg, TIP, PERIOD, candidate, vera, "BYTES_DIFFER")
        guard(take(candidate, OUT_CAP) == old, "READ_ONLY")
        ok("A single changed byte cannot pass the reproduction check or trigger a repair")
        office_packet("make", lab, book, reg, TIP, PERIOD, archive, vera, "NEW_PATH_REQUIRED")
        guard(take(archive, OUT_CAP) == wire, "EXISTING")
        ok("Existing output cannot be replaced")
        rejected = work / "blocked.zip"

        def refuse(reason, code, ledger=book, s=reg, t=TIP, r=PERIOD, v=vera):
            before = set(work.iterdir())
            office_packet("make", lab, ledger, s, t, r, rejected, v, code)
            guard(
                set(work.iterdir()) == before and not (rejected.exists() or rejected.is_symlink()), "PARTIAL"
            )
            ok(reason)

        refuse("Missing or malformed period anchor", "TWO_PINS_REQUIRED", r="")
        refuse("Wrong ledger tip", "LEDGER_OR_PERIOD", t="e" * 64)
        refuse("Wrong statement digest, including a raw file digest", "STATEMENT_PIN", r=sha(take(reg)))
        refuse(
            "Edited journal without matching projection",
            "LEDGER_OR_PERIOD",
            ledger=modified(book, work / "changed.json", True),
        )
        refuse(
            "Edited register amounts or totals",
            "LEDGER_OR_PERIOD",
            s=modified(reg, work / "edited.json", False),
        )
        other = second / "check-netzero-period.json"
        refuse(
            "Same visible reference but an independent device history",
            "LEDGER_OR_PERIOD",
            s=other,
            r=read(other)["sha"],
        )
        for many, ledger, s in [
            (True, base / "check-cash-book.json", base / "check-cash-period.json"),
            (
                False,
                lab / "office/examples/finance-bundle.json",
                lab / "office/examples/transfer-register.json",
            ),
        ]:
            refuse(
                "Valid partial match against a multi-case cash register"
                if many
                else "Valid single-case transfer filter omitting another payment method",
                "ONLY_ONE_FILE" if many else "PERIOD_NOT_COMPLETE",
                ledger,
                s,
                read(ledger)["ledger"]["last"],
                read(s)["sha"],
            )
        refuse(
            "No valid external validator means no ZIP, not an untested substitute",
            "EXTERNAL_PROFILE",
            v=str(work / "absent-validator"),
        )
        link = work / "copy.json"
        link.symlink_to(book)
        refuse("Symlink is not a source file", "FILE_OR_SIZE", ledger=link)
        guard(not any(p.name.startswith(".desk-") for p in dest.iterdir()), "RESIDUE")
    report = dict(
        schema="AXD-CASE-QA/1",
        trainingOnly=True,
        passed=len(tests),
        failed=0,
        tests=tests,
        archive=a,
        view=screen,
    )
    if compare:
        guard(
            take(SAVED / CASE, OUT_CAP) == take(archive, OUT_CAP) and report == read(SAVED / "case.json"),
            "REFERENCE",
        )
        print("Reference ZIP and report matched.")
    (dest / "case.json").write_bytes(encode(report))
    print("Packet PASS:", len(tests), "groups,", len(WIDTHS), "screen widths.", flush=True)


def modified(p, q, book):
    value = read(p)
    if book:
        value["ledger"]["balance"]["total"]["paid"] = "1"
    else:
        value["sums"]["net"] = "1"
    q.write_bytes(encode(value))
    return q


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("lab", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--compare", action="store_true")
    ap.add_argument("--verapdf", default="verapdf")
    o = ap.parse_args()
    os.umask(0o077)
    proof(o.lab, o.out, o.verapdf, o.compare)


if __name__ == "__main__":
    main()
