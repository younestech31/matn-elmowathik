#!/usr/bin/env python3
"""Try each published folder through the standalone offline picker. Never opens submitted binaries."""

from pathlib import Path
import os, argparse
from zipfile import ZipFile
from playwright.sync_api import sync_playwright, expect
from support import ROOT, REPORT, CHECK, create, parse, digest, need, sha, save
from examples import CASES, EX, PREFIX, check


def exercise(out, compare):
    out = create(out)
    page = ROOT / CHECK
    pack = ROOT / "examples" / EX
    stats = check(pack)
    need(digest(page) == parse(REPORT / "outputs.json")[CHECK], "Only the distributed reader")
    totals = ["663 625,00", "316 300,00", "347 325,00", None, None, None]
    passed = []
    seen = []
    alert = []
    results = []
    with ZipFile(pack) as z:

        def group(name):
            return [
                dict(
                    name=k.split("/")[1], mimeType="application/octet-stream", buffer=z.read(PREFIX + "/" + k)
                )
                for k in sorted(stats)
                if k.startswith(name + "/")
            ]

        with sync_playwright() as ps:
            b = ps.chromium.launch(args=["--disable-dev-shm-usage"])
            version = b.version
            c = b.new_context(
                locale="ar-DZ",
                timezone_id="Africa/Algiers",
                accept_downloads=True,
                offline=True,
                viewport={"width": 1290, "height": 905},
            )
            p = c.new_page()
            p.set_default_timeout(32000)
            l = p.locator
            p.on("pageerror", lambda e: alert.append("error"))
            p.on("websocket", lambda e: alert.append("websocket"))
            p.on("console", lambda e: alert.append("console") if e.type in ("warning", "error") else None)
            p.on(
                "request",
                lambda r: alert.append("external")
                if r.url.startswith(("http:", "https:", "ws:", "wss:"))
                else None,
            )
            p.on("download", lambda d: seen.append(d.suggested_filename))
            p.goto(page.as_uri())
            l(".entrance").wait_for()

            def tab(key):
                l("[data-page=" + key + "]").click()
                l("[data-panel=" + key + "]").wait_for()

            def accepted(msg):
                need(not alert, alert)
                print("PASS", msg, flush=True)
                passed.append(msg)

            def run(files):
                l("input[type=file]").set_input_files(files)
                expect(l(".pick")).to_have_count(len(files))
                l(".run").click()

            for i, (name, (pairs, report, prints)) in enumerate(CASES.items()):
                items = group(name)
                run(items)
                state = "stale" if i in [1, 5] else "match"
                l("[data-state=" + state + "]").wait_for()
                expect(l(".get")).to_have_count(0)
                if report:
                    tab("period")
                    expect(l(".periodRow")).to_have_count([2, 1, 1, 0, 3, 0][i])
                    if totals[i]:
                        expect(l("[data-amount=total] bdi")).to_have_text(totals[i])
                    else:
                        expect(l("[data-amount]")).to_have_count(0)
                    if i == 1:
                        expect(l(".periodRow")).to_contain_text("ACT-2026-0015")
                else:
                    expect(l("[data-page=period]")).to_have_count(0)
                    tab("log")
                    expect(l(".event")).to_have_count(9 if i == 3 else 23)
                if i in (0, 1, 4):
                    p.evaluate("document.fonts.ready")
                    p.screenshot(path=out / (name + ".png"), animations="disabled", full_page=True)
                tab("files")
                expect(l(".input-proof")).to_have_count(len(items))
                expect(l("[data-copy=zip]")).to_have_count(2 if prints else 0)
                with p.expect_download() as d:
                    l(".result-btn").click()
                rep = parse(d.value.path())
                need(
                    rep["scope"] == "supplied-only"
                    and rep["source"] == "user-selected"
                    and rep["consistency"]
                    and not rep["signatureVerified"]
                    and not rep["pdfaChecked"],
                    "Report boundary",
                )
                need(
                    len(rep["journals"]) == len(pairs)
                    and all(t["workSheetCompared"] == prints for t in rep["journals"])
                    and sum(x["drift"] for x in rep["journals"]) == int(state == "stale"),
                    "Replayed journals",
                )
                need(
                    sorted(h["sha256"] for h in rep["inputs"]) == sorted(sha(it["buffer"]) for it in items)
                    and rep["additionalComparison"] == {"state": "absent", "keys": []},
                    "Files checked",
                )
                results.append(
                    dict(
                        folder=name,
                        files=len(items),
                        stage=state,
                        displayedDZD=totals[i],
                        download=digest(d.value.path()),
                    )
                )
                l(".again").click()
                l(".entrance").wait_for()
                expect(l(".pick,.error")).to_have_count(0)
                accepted(name + " — full folder, source hashes, displayed result and exported report")
            before, after = group("01-before"), group("02-after")
            for suffix, notice in [("json", "الكشف"), ("xlsx", "Excel"), ("csv", "CSV")]:
                label = "period." + suffix
                mix = [v for v in after if v["name"] != label] + [v for v in before if v["name"] == label]
                run(mix)
                expect(l(".error")).to_contain_text(notice)
                expect(l(".result-btn,.resultHead")).to_have_count(0)
                l(".clear").click()
                accepted("Before/after period substitution refused: " + suffix)
            need(
                seen == ["ActaNext-Flow-match.json"] * 6 and not alert and len(passed) == 9, "No side effects"
            )
            b.close()
    summary = dict(
        trainingOnly=True,
        html=digest(page),
        archive=digest(pack),
        groups=passed,
        passed=len(passed),
        browser=version,
        downloads=len(seen),
        errors=alert,
        results=results,
    )
    save(out / "examples.json", summary)
    if compare:
        need(summary == parse(REPORT / "examples.json"), "Different sample verification report")
    print(
        "Published exercises PASS",
        len(passed),
        "checks,",
        sum(t["files"] for t in results),
        "submitted entries",
    )


if __name__ == "__main__":
    os.umask(0o077)
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--compare", action="store_true")
    a = p.parse_args()
    exercise(a.out, a.compare)
