#!/usr/bin/env python3
"""Desk acceptance. Run on a NEW, fully assembled, private synthetic lab.
--full additionally replays the entire Office and Press suites against the
integrated builds. --compare checks the published invariants, never demands
fresh timestamps, encryption salt, financial IDs or PDF hashes repeat.
"""

from pathlib import Path
import argparse
import re
import os
import subprocess as sp
import sys
import shutil
import platform
import importlib.metadata
from replay import ROOT, REFERENCE, need, digest, parse, save, raw, replay, create

PLANNED = {"server": 21, "device": 21, "edge": 13, "preview": 6, "limited": 4}
CLASSIC = {
    "integration": 36,
    "finance-http": 21,
    "browser": 21,
    "portable": 8,
    "studio-shared": 14,
    "studio-local": 15,
    "finance-shared": 17,
    "finance-local": 18,
    "inspector": 10,
}


def run(log, cwd, *args):
    print("→", log.name, flush=True)
    with log.open("xb") as output:
        proc = sp.run(list(map(str, args)), cwd=cwd, stdout=output, stderr=sp.STDOUT)
    text = log.read_text("utf8", errors="replace")
    if proc.returncode:
        print(text[-2500:])
        raise ValueError("See " + str(log))
    print(text.rstrip().splitlines()[-1][:175], flush=True)


def read_assets(lab, compare=False):
    manifest = parse(lab / "outputs.json")
    office = lab / "office"
    public = office / "public"
    paths = [
        lab / "ActaNext-Desk-AR.html",
        office / "ActaNext-Finance-AR.html",
        office / "ActaNext-Check-AR.html",
        lab / "press/ActaNext-Press-AR.html",
        *(p for d in ("desk", "desk-tools") for p in (public / d).rglob("*") if p.is_file()),
    ]
    need(manifest == {p.relative_to(lab).as_posix(): digest(p) for p in paths}, "Rendered files changed")
    need(
        manifest["ActaNext-Desk-AR.html"] == manifest["office/ActaNext-Finance-AR.html"]
        and manifest["office/ActaNext-Check-AR.html"] == manifest["office/public/desk-tools/check.html"]
        and manifest["press/ActaNext-Press-AR.html"] == manifest["office/public/desk-tools/press.html"],
        "not testing the integrated shells",
    )
    if compare:
        need(manifest == parse(REFERENCE / "outputs.json"), "lab asset list differs from Desk release")
    return manifest


def office_snapshot(lab, output):
    office = lab / "office"
    before = office / "evidence"
    qa = office / "qa"
    tests = {}
    areas = {}
    log = (output / "office-run.txt").read_text("utf8")
    node = re.findall(r"^ok \d+ - (.+)$", log, flags=re.M)
    need(
        len(node) == 80
        and "# pass 80" in log
        and not re.search(r"^# (fail|cancelled|skipped|todo) [1-9]", log, re.M),
        "Node baseline",
    )
    need(
        "Acceptance complete." in log
        and "Word parity: identical bytes" in log
        and "Finance parity: same 6 lines" in log
        and log.count("OFFLINE CHECK ") == 2,
        "Office acceptance stopped",
    )
    need(
        node == re.findall(r"^ok \d+ - (.+)$", (before / "run.log.txt").read_text("utf8"), re.M),
        "different Node test names",
    )
    tests["node"] = node
    for name, n in CLASSIC.items():
        a = parse(before / (name + ".json"))
        b = parse(qa / (name + ".json"))
        need(
            n == a["passed"] == b["passed"] == len(b["tests"]) and a["tests"] == b["tests"],
            "changed suite: " + name,
        )
        need(
            all(not b.get(k) for k in ("externalRequests", "pageErrors", "uncaughtErrors"))
            and b.get("expectedHttp") == a.get("expectedHttp"),
            "unexpected browser event: " + name,
        )
        tests[name] = b["tests"]
        for key in (
            "example",
            "layout",
            "layoutChecks",
            "layouts",
            "widths",
            "sample",
            "receiptRetained",
        ):
            if key in a:
                need(a[key] == b[key], name + " " + key)
        if "layoutChecks" in b:
            areas[name] = b["layoutChecks"]
        if name == "browser":
            areas[name] = sum(b["layout"]["areas"].values())
    need(sum(areas.values()) == 1008 and sum(map(len, tests.values())) == 240, "Office counts")
    need(
        parse(qa / "portable.json")["portableSha256"] == digest(office / "ActaNext-Finance-AR.html")
        and parse(qa / "inspector.json")["htmlSha256"] == digest(office / "ActaNext-Check-AR.html"),
        "Office suite read different HTML",
    )
    a = parse(before / "restore.json")
    b = parse(qa / "restore.json")
    seal = b["sourceAndRestored"].pop("sha256OrderedLeaves")
    a["sourceAndRestored"].pop("sha256OrderedLeaves")
    need(
        a == b
        and b["sameLedgerAndArtifacts"]
        and b["replayedSessions"] == 0
        and re.fullmatch("[a-f0-9]{64}", seal),
        "restore invariant",
    )
    oracle = parse(qa / "decimal-oracle.json")
    need(
        oracle == parse(before / "decimal-oracle.json")
        and oracle["scenarios"] == 6144
        and oracle["mismatches"] == 0,
        "decimal reference",
    )
    for mode in ("shared", "local"):
        need(
            raw(qa / ("studio-" + mode + "-verified.docx"))
            == raw(office / "examples/ActaNext-Representation-AR-r6.docx")
            and raw(qa / ("studio-" + mode + "-paragraphs.json"))
            == raw(office / "examples/representation-paragraphs.json"),
            "frozen r6 parity",
        )
        need(
            raw(qa / ("finance-" + mode + "-original.docx"))
            == raw(qa / ("finance-" + mode + "-receipt.docx")),
            "receipt retained",
        )
    return {
        "passed": 240,
        "groups": tests,
        "layouts": areas,
        "decimal": oracle,
        "restore": b,
        "restoredRoot": seal,
        "expectedHTTP": "Negative-path checks are included. The published expectation for each suite was matched.",
    }


def press_snapshot(lab, output):
    press = lab / "press"
    before = press / "reports/release"
    now = output / "press/report"
    real = digest(press / "ActaNext-Press-AR.html")
    summary = parse(now / "summary.json")
    need(
        summary["html"] == real
        and summary["passed"] == 91
        and summary["layouts"] == 340
        and summary["failed"] == 0,
        "Press counts",
    )
    for name in (
        "summary",
        "node",
        "commands",
        "validation",
        "gate",
        "render-index",
        "browser",
        "probes",
        "vault",
    ):
        a = parse(before / (name + ".json"))
        b = parse(now / (name + ".json"))
        if name in ("summary", "browser", "vault"):
            need(b["html"] == real, "Press integrated asset")
            del a["html"], b["html"]
        if name == "summary":
            del a["tools"], b["tools"]
        if name == "render-index":
            for rr in a + b:
                del rr["parseMs"], rr["renderMs"]
        need(a == b, "changed Press evidence: " + name)
    return {
        "summary": summary,
        "groups": {
            "node": parse(now / "node.json")["tests"],
            "command": parse(now / "commands.json"),
            "browser": parse(now / "browser.json")["groups"],
            "vault": parse(now / "vault.json")["groups"],
        },
        "equality": [
            "all 82 PDF and ZIP hashes",
            "13 limited samples",
            "35 SVG raster comparisons",
            "same eight core coverage reports",
            "same AX05 external gate and same 82 independent validation results",
        ],
    }


def record(lab, out, full, compare=False):
    data = out / "bridge"
    labels = {}
    received = {}
    browsers = set()
    for name, expected in PLANNED.items():
        result = parse(data / name / "result.json")
        need(
            result["profile"] == name
            and len(result["groups"]) == result["passed"] == expected
            and not result["errors"]
            and not result["outbound"]
            and result["http"] == ([401] if name == "edge" else []),
            "profile " + name,
        )
        need(
            result["downloads"] == (69 if name in ("server", "device") else 13 if name == "limited" else 0),
            "unexpected downloads " + name,
        )
        need(
            set(result["staticTools"])
            == ({"press.html", "check.html"} if name in ("server", "edge") else set()),
            "unexpected shell request " + name,
        )
        received[name] = result["downloads"]
        labels[name] = result["groups"]
        browsers.add(result["browser"])
    need(labels["server"] == labels["device"] and len(browsers) == 1, "two profile paths changed")
    src = parse(lab / "press/samples/index.json")
    need(
        parse(data / "limited/limited.json") == [{"id": q["dir"], "sha256": q["sha256"]} for q in src]
        and len(src) == 13,
        "frozen fallback",
    )
    layout = parse(out / "geometry/geometry.json")
    widths = layout["widths"]
    need(
        not (layout["issues"] or layout["errors"] or layout["unexpectedRequests"])
        and layout["browser"] in browsers
        and len(widths) == len(set(widths)) == 32
        and min(widths) == 320
        and max(widths) == 1680
        and len(layout["states"]) == 17
        and all(r == widths for r in layout["states"].values())
        and layout["total"] == 544,
        "geometry",
    )
    rec = parse(out / "rebuilt/replay.json")["summary"]
    need(
        rec["pdfOccurrences"] == 24
        and rec["pages"] == 30
        and rec["failedChecks"] == 0
        and rec["wordFiles"] == 30
        and rec["reports"] == 16
        and rec["shelves"] == 2,
        "replay invariants",
    )
    manifest = read_assets(lab, compare)
    version = {
        "python": platform.python_version(),
        "playwright": importlib.metadata.version("playwright"),
        "chromium": next(iter(browsers)),
        "node": sp.check_output(["node", "--version"], text=True).strip(),
        "veraPDF": rec["version"],
    }
    integration = {
        "widths": widths,
        "areas": list(layout["states"]),
        "groups": labels,
        "counts": PLANNED,
        "passed": sum(PLANNED.values()),
        "layouts": layout["total"],
        "downloads": received,
        "limitedExactPDFs": len(src),
        "checkReports": rec["reports"],
        "pressed": rec["pdfOccurrences"],
        "wordFiles": rec["wordFiles"],
        "pages": rec["pages"],
        "shelves": rec["shelves"],
        "unexpectedNetwork": 0,
        "unexpectedBrowserErrors": 0,
    }
    results = {
        "schema": "AXD-QA/1",
        "trainingOnly": True,
        "html": manifest["ActaNext-Desk-AR.html"],
        "tools": version,
        "bridge": integration,
        "fullRegression": full,
    }
    passed = integration["passed"]
    layouts = integration["layouts"]
    extra = {}
    if full:
        work = office_snapshot(lab, out)
        printing = press_snapshot(lab, out)
        save(out / "office.json", work)
        save(out / "press.json", printing)
        passed += work["passed"] + printing["summary"]["passed"]
        layouts += sum(work["layouts"].values()) + printing["summary"]["layouts"]
        extra = {
            "office": work["passed"],
            "press": printing["summary"]["passed"],
            "layoutsOffice": sum(work["layouts"].values()),
            "layoutsPress": printing["summary"]["layouts"],
        }
        need(passed == 396 and layouts == 1892, "full counts")
    results.update(**extra, passed=passed, layouts=layouts, failed=0)
    if compare:
        base = parse(REFERENCE / "summary.json")
        need(results["bridge"] == base["bridge"], "fresh UI checks differ")
        if full:
            need(base == results, "full suite or tools differ from reference")
            a = parse(REFERENCE / "office.json")
            a.pop("restoredRoot")
            work.pop("restoredRoot")
            need(work == a and printing == parse(REFERENCE / "press.json"), "inherited invariants")
        print(
            "PASS reference invariants (not timestamps, generated journal identifiers, encrypted bytes or fresh case hashes)"
        )
    save(out / "summary.json", results)
    print("Desk PASS:", passed, "groups,", layouts, "layout instances. See", out, flush=True)
    return results


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("lab", type=Path)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--full", action="store_true")
    ap.add_argument("--compare", action="store_true")
    ap.add_argument("--verapdf", default="verapdf")
    opts = ap.parse_args()
    lab = opts.lab.resolve()
    office = lab / "office"
    press = lab / "press"
    need(shutil.which(opts.verapdf), "Install local veraPDF CLI first")
    need((office / "vendor/autoload.php").is_file(), "Use full assembly, not --browser-only")
    if opts.full:
        need(
            not (office / "qa/browser.json").exists(),
            "For a full acceptance run use a new lab, never reuse old DB/browser reports",
        )
    for f in (ROOT / "tests").glob("desk_*.py"):
        need(raw(office / "tests" / f.name) == raw(f), "stale test copy")
    read_assets(lab, opts.compare)
    os.umask(0o077)
    out = create(opts.out)
    bridge = out / "bridge"
    py = sys.executable
    run(out / "network-run.txt", office, py, "-u", "tools/lab.py", "handoff", "--reports", bridge)
    for mode in ["device", "preview", "limited"]:
        run(
            out / (mode + "-run.txt"),
            office,
            py,
            "-u",
            "tests/desk_ui.py" if mode == "device" else "tests/desk_offline.py",
            mode,
            bridge / mode,
        )
    run(out / "layout-run.txt", office, py, "-u", "tests/desk_layout.py", out / "geometry")
    replay(lab, bridge, out / "rebuilt", opts.verapdf)
    if opts.full:
        run(out / "office-run.txt", office, py, "-u", "tools/lab.py", "acceptance")
        run(
            out / "press-run.txt",
            press,
            py,
            "-u",
            "tools/proof.py",
            out / "press",
            "--verapdf",
            opts.verapdf,
        )
    record(lab, out, opts.full, opts.compare)


if __name__ == "__main__":
    try:
        main()
    except (OSError, KeyError, ValueError, sp.SubprocessError) as e:
        sys.exit("STOP: " + str(e)[:340])
