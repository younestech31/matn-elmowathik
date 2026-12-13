#!/usr/bin/env python3
"""One complete acceptance run against an assembled, isolated Flow laboratory. Never uses the demo database."""

from pathlib import Path
import argparse, os, re, sys
from support import REPORT, CHECK, parse, save, digest, need, create, command, shells, bind
from replay import replay

EXPECTED = {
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
DB = {
    "api": [3, 41, 22, 4, 2, 1, 4],
    "server": [1, 22, 12, 1, 0, 0, 0],
    "edge": [1, 10, 5, 1, 0, 0, 0],
    "bridge": [0, 0, 0, 0, 0, 0, 0],
}
SLOTS = "files filings claims cycles reviewed stale references".split()


def test_units(office, dest):
    buf = command(
        office,
        "node",
        "--test",
        "--experimental-test-coverage",
        "--test-reporter=tap",
        "tests/flow_unit.test.mjs",
        log=dest / "unit.tap",
        env={"NODE_DISABLE_COLORS": "1"},
        quiet=True,
    ).decode("utf8")
    groups = re.findall("^ok [0-9]+ - ([^\\n]+)$", buf, re.M)
    n = EXPECTED["unit"]
    need(
        len(groups) == n
        and len(set(groups)) == n
        and f"# pass {n}\n" in buf
        and "# fail 0" in buf
        and "# skipped 0" in buf,
        "Unit suite",
    )
    coverage = {}
    for line in buf.splitlines():
        cells = [c.strip() for c in line.lstrip("# ").split("|")]
        if len(cells) >= 4 and cells[0] in ("domain/flow.mjs", "domain/flow-paper.mjs"):
            coverage[cells[0]] = dict(
                zip(["line", "branch", "functions"], map(float, cells[1:4]), strict=True)
            )
    need(
        len(coverage) == 2 and all(90 <= y <= 100 for c in coverage.values() for y in c.values()),
        "Check Node version for coverage output, use 20.20.2",
    )
    r = dict(groups=groups, passed=n, coverage=coverage)
    save(dest / "unit.json", r)
    print("Unit PASS", n, coverage, flush=True)


def geometry(name, r):
    n, m, total = {"layout": (38, 19, 722), "reader": (22, 12, 264)}[name]
    w = r["widths"]
    need(
        not r["bad"]
        and len(r["states"]) == m
        and len(set(r["states"])) == m
        and len(w) == n
        and w == sorted(set(w))
        and w[0] == 320
        and w[-1] == 1680
        and n * m == r["checks"] == total,
        "Geometry " + name,
    )
    if name == "layout":
        need(all(v == w for v in r["states"].values()), "Unequal viewport samples")
    return dict(widths=w, states=list(r["states"]), instances=r["checks"])


def record(lab, home, compare=False):
    profiles = home / "profiles"
    re = home / "trace"
    d = home / "proof"
    d.mkdir(mode=0o700)
    build = shells(lab, True)
    save(d / "outputs.json", parse(lab / "outputs.json"))
    u = parse(home / "unit.json")
    save(d / "unit.json", u)
    evidence = parse(re / "evidence.json")
    audit = parse(re / "new/replay.json")
    save(d / "evidence.json", evidence)
    save(d / "validation.json", parse(re / "pdf/validation.json"))
    need(
        evidence["passedChecks"] > 0
        and evidence["failedChecks"] == 0
        and evidence["audit"] == audit["passed"]
        and evidence["actualZips"] == 8
        and evidence["rtlSheets"] == 69,
        "Reissue",
    )
    versions = set()
    results = {}
    tests = {}
    shots = {}
    statistics = {}
    units = {}
    for k, count in EXPECTED.items():
        r = u if k == "unit" else audit if k == "audit" else parse(profiles / k / "result.json")
        items = r["tests"] if k == "audit" else r["groups"]
        tests[k] = items
        need(
            len(items) == len(set(items)) == r["passed"] == count and all(len(s) > 18 for s in items),
            "Test group: " + k,
        )
        if k in DOWNLOADS:
            versions.add(r["browser"])
            bridge = k.startswith("bridge")
            need(not r["errors"] and r["downloads"] == DOWNLOADS[k], "Downloads " + k)
            if bridge:
                need(
                    r["profile"] == ("device" if k.endswith("device") else "server")
                    and not r["http"]
                    and not r["outbound"]
                    and len(r["printed"]) == 12
                    and len(r["compared"]) == 8,
                    "Printed and checked: " + k,
                )
                need(
                    set(r["staticTools"])
                    == (set() if k.endswith("device") else {"press.html", "check.html"}),
                    "Channels " + k,
                )
                for f in r["printed"]:
                    need(f["zipSha256"] == digest(profiles / k / "files" / f["zip"]), "Pinned pack " + k)
            else:
                need(
                    r["trainingOnly"]
                    and r["mode"] == k
                    and not r["external"]
                    and r.get("httpErrors", []) == ([412, 503, 401, 401, 404] if k == "edge" else []),
                    "Browser " + k,
                )
                need(
                    len(r["files"]) == r["downloads"]
                    and all(
                        digest(profiles / k / "files" / key) == file["sha256"]
                        for key, file in r["files"].items()
                    ),
                    "Download integrity",
                )
                if k == "reader":
                    need(r["html"] == build["inspector"], "Independent UI")
            results[k] = r
        if k in DB:
            status = parse(profiles / k / "db.json")
            need(
                status["offices"] == 2
                and [status[z] for z in SLOTS] == DB[k]
                and len(status["orderedLeaves"]) == 64,
                "DB " + k,
            )
            statistics[k] = status
            units[k] = dict(zip(SLOTS, DB[k], strict=True))
    need(len(versions) == 1 and tests["bridge"] == tests["bridge-device"], "Same environment")
    restored = parse(profiles / "api/restore.json")
    need(
        restored["sameLedgerAndArtifacts"]
        and restored["sameTracking"]
        and restored["replayedSessions"] == 0
        and restored["flow"] == statistics["api"],
        "Restore",
    )
    counts = {k: v for k, v in restored["ledger"].items() if k != "sha256OrderedLeaves"}
    need(
        counts["events"] == 195
        and counts["money_journal"] == 36
        and counts["files"] == 18
        and counts["offices"] == 2,
        "Restored lab size",
    )
    save(d / "browsers.json", results)
    save(d / "databases.json", statistics)
    save(d / "restore.json", restored)
    save(d / "groups.json", tests)
    for n in ["layout", "reader"]:
        stats = parse(profiles / n / "geometry.json")
        shots[n] = geometry(n, stats)
        save(d / (n + "-geometry.json"), stats)
    layout = parse(profiles / "layout/result.json")
    need(
        layout["browser"] in versions
        and not layout["errors"]
        and not layout["httpErrors"]
        and not layout["external"]
        and not layout["downloads"],
        "Layout browser",
    )
    # The layout runner reuses the first startup check. Do not count that check twice.
    need(layout["groups"] == tests["device"][:1], "Repeated precondition differs")
    desc = dict(
        schema="AXL-ACCEPT/1",
        trainingOnly=True,
        counts=EXPECTED,
        groups=sum(EXPECTED.values()),
        newGroups=sum(EXPECTED.values()) - 42,
        layouts=shots,
        instances=sum(s["instances"] for s in shots.values()),
        downloads=DOWNLOADS,
        totalDownloads=sum(DOWNLOADS.values()),
        newDownloads=sum(DOWNLOADS.values()) - 138,
        db=units,
        restored=counts,
        sessionsRestored=0,
        exactRestore=True,
    )
    info = {
        "summary": desc,
        "shells": build,
        "browser": next(iter(versions)),
        "coverage": u["coverage"],
        "anchorsSha256": digest(profiles / "anchors.json"),
    }
    save(d / "summary.json", info)
    if compare:
        published = parse(REPORT / "summary.json")
        need(
            published["summary"] == desc
            and published["shells"] == build
            and published["coverage"] == u["coverage"],
            "Different environment or outcome",
        )
        need(
            parse(REPORT / "groups.json") == tests
            and parse(REPORT / "outputs.json") == parse(lab / "outputs.json"),
            "Divergent tests or integrated assets",
        )
        need(
            parse(REPORT / "evidence.json").keys() == evidence.keys()
            and all(
                v == parse(REPORT / "evidence.json")[k]
                for k, v in evidence.items()
                if k not in ("passedChecks", "actualChecks", "glyphs")
            ),
            "Different replay scope",
        )
        need(
            published["anchorsSha256"] != info["anchorsSha256"],
            "Expected a new generation, not the same IDs and dates",
        )
    print(
        "PASS Flow:",
        desc["groups"],
        "groups;",
        desc["instances"],
        "viewport checks;",
        desc["totalDownloads"],
        "browser downloads. Exact local restore / 0 sessions.",
        flush=True,
    )
    return info


def run(lab, path, verapdf, compare):
    lab = lab.resolve()
    office = lab / "office"
    home = create(path)
    profiles = home / "profiles"
    shells(lab, True)
    if compare:
        need(parse(lab / "outputs.json") == parse(REPORT / "outputs.json"), "Build changed")
    test_units(office, home)
    print("Server exercises: four disposable databases", flush=True)
    command(
        office,
        sys.executable,
        "-B",
        "-u",
        "tools/lab.py",
        "follow",
        "--reports",
        profiles,
        timeout=2400,
        log=home / "server.log",
    )
    for k in ["device", "preview", "limited"]:
        command(
            office,
            sys.executable,
            "-B",
            "-u",
            "tests/flow_browser.py",
            k,
            profiles / k,
            log=home / (k + ".log"),
        )
    command(
        office,
        sys.executable,
        "-B",
        "-u",
        "tests/flow_layout.py",
        profiles / "layout",
        log=home / "layout.log",
    )
    command(
        office,
        sys.executable,
        "-B",
        "-u",
        "tests/desk_ui.py",
        "device",
        profiles / "bridge-device",
        log=home / "bridge.log",
    )
    # The reviewer's exercises are deliberately fixed; newly minted pairs are checked
    # separately by the CLI below, not assumed to share the example hashes.
    command(
        office,
        sys.executable,
        "-B",
        "-u",
        "tests/flow_review.py",
        lab / CHECK,
        REPORT / "captures",
        profiles / "reader",
        log=home / "reader.log",
    )
    save(profiles / "anchors.json", bind(profiles))
    replay(lab, profiles, home / "trace", verapdf)
    return record(lab, home, compare)


if __name__ == "__main__":
    os.umask(0o077)
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("lab", type=Path)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--verapdf", default="verapdf")
    p.add_argument("--compare", action="store_true")
    a = p.parse_args()
    run(a.lab, a.out, a.verapdf, a.compare)
