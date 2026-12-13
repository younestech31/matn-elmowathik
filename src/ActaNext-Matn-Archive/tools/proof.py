#!/usr/bin/env python3
"""Full training acceptance. Only on a fresh build. Serial; uses new, private, disposable databases.
Does not take input from a started office or use an installed profile. See README-AR.md.
"""

import sys, os, shutil, subprocess as sp, argparse, re, platform, importlib.metadata as md
from pathlib import Path

sys.dont_write_bytecode = True
from checks import (
    ROOT,
    COUNTS,
    need,
    read,
    load,
    save,
    digest,
    portable,
    check_pair,
    evidence,
    accuracy,
    PAGE,
)


def built(lab):
    need(
        (lab / "office/vendor/autoload.php").is_file()
        and not (lab / "office/storage/office-pg17").exists(),
        "Only a clean, unused full lab may be exercised",
    )
    pinned = load(ROOT / "reports/build.json")
    need(load(lab / "build.json") == pinned and len(pinned) == 23, "Build inventory")
    need(all(digest(lab / path) == expected for path, expected in pinned.items()), "Build bytes")
    for folder in ["module", "client", "core", "tests", "samples", "support"]:
        for f in (ROOT / folder).rglob("*"):
            if f.is_file() and "__pycache__" not in f.parts:
                need(
                    digest(f) == digest(lab / "archive" / f.relative_to(ROOT)),
                    "Refresh your build: " + f.name,
                )
    need(
        read(lab / "office/public/archive.html").count(b'<template id="third-parties">') == 1,
        "Server notices",
    )
    portable(lab / PAGE)


def gather(lab, out):
    # Retain summaries; discard nothing from the operator's separate private QA directory.
    ev = out / "evidence"
    ev.mkdir(mode=0o700)

    def take(name, f):
        shutil.copyfile(f, ev / (name + ".json"))

    for k in ("unit", "drill"):
        take(k, out / (k + ".json"))
    take("contract", out / "api/api/contract.json")
    take("latency", out / "api/api/latency.json")
    for k in ("sale", "linked"):
        take(k, out / "chain/chain" / (k + ".json"))
    pairs = {}
    images = {}
    downloads = 0
    groups = {}
    for k in COUNTS:
        if k in ("unit", "drill"):
            groups[k] = load(ev / (k + ".json"))["count"]
            continue
        d = out / k
        if k in ("api", "files", "chain", "server", "edge", "bridge"):
            d = d / k
        if k in ("api", "files", "chain"):
            take(k + "-restore", d / "restore.json")
        take(k, d / "result.json")
        v = load(d / "result.json")
        groups[k] = v["count"]
        for entry in v.get("downloads", []):
            name = entry["name"]
            need(Path(name).name == name, "Download name")
            f = d / "downloads" / name
            need(
                digest(f) == entry["sha256"] and f.stat().st_size == entry["bytes"],
                "Browser download: " + name,
            )
            downloads += 1
        for frame in v.get("screens", []):
            images[k + "/" + frame] = digest(d / (frame + ".png"))
        if k in ("device", "server", "bridge"):
            files = d / "downloads"
            pairs[k] = {}
            samples = (
                ["archive.pdf"] if k == "bridge" else ["jasmine.png", "duo.pdf", "mix.png", "receipt.png"]
            )
            for name in samples:
                src = files / name
                pair = check_pair(src.with_suffix(".json"), src)
                pairs[k][name] = pair
                ref = files / "source.pdf" if k == "bridge" else ROOT / "samples/ink" / name
                need(pair["sha"] == digest(ref), "Bytes differ: " + name)
    need(groups == COUNTS, "Unexpected acceptance groups")
    save(ev / "pairs.json", pairs)
    save(ev / "screens.json", images)
    for f, g in [
        ("node/ocr.json", "reports/ocr.json"),
        ("node/initial.json.gz", "support/initial.json.gz"),
        ("bench/device-ocr.json", "reports/device-ocr.json"),
    ]:
        need(digest(out / f) == digest(ROOT / g), "Different readings: " + g)
    # Independent cross-runtime check across all 11 new original intakes.
    browser = load(out / "bench/readings.json")
    for name in browser:
        need(
            browser[name] == load(out / "node" / (name + ".json")),
            "Different browser and Node readings for " + name,
        )
    need(len(browser) == 11, "Corpus")
    tap = read(out / "regression.log").decode()
    passed = re.findall(r"^ok [0-9]+ - (.+)$", tap, re.M)
    need(
        len(passed) == 112 and "# pass 112\n" in tap and "# fail 0\n" in tap and "# skipped 0\n" in tap,
        "Regression",
    )
    save(ev / "regression.json", {"passed": passed, "count": len(passed), "skipped": 0, "failed": 0})

    def version(*args):
        return sp.check_output(args, text=True, stderr=sp.STDOUT).splitlines()[0][:125]

    versions = {
        "platform": platform.system() + " " + platform.machine(),
        "python": platform.python_version(),
        "node": version("node", "-v"),
        "php": version("php", "-r", "echo PHP_VERSION;"),
        "npm": version("npm", "--version"),
        "pg": version("psql", "--version"),
        "chromium": load(ev / "bench.json")["observed"]["browser"],
        **{p: md.version(p) for p in ("PyMuPDF", "Pillow", "playwright", "requests")},
    }
    save(
        ev / "summary.json",
        {
            "schema": "AXR-QA/1",
            "syntheticOnly": True,
            "build": digest(ROOT / "reports/build.json"),
            "groups": groups,
            "passed": sum(groups.values()),
            "regression": len(passed),
            "schemaChecks": load(ev / "contract.json")["count"],
            "downloads": downloads,
            "layouts": load(ev / "layout.json")["observed"]["count"],
            "images": len(images),
            "pairs": sum(len(v) for v in pairs.values()),
            "pairedIntakes": len(browser),
            "rates": accuracy(),
            "environment": versions,
        },
    )
    s = evidence(ev)
    print(
        "PASS",
        s["passed"],
        "archive groups /",
        s["regression"],
        "inherited unit /",
        s["schemaChecks"],
        "contract /",
        s["layouts"],
        "layouts /",
        s["downloads"],
        "verified downloads",
    )


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("lab", type=Path)
    ap.add_argument("out", type=Path)
    a = ap.parse_args()
    need(os.geteuid() and __debug__, "Run unprivileged, without optimization")
    os.umask(0o077)
    lab = a.lab.resolve()
    d = lab / "archive"
    home = lab / "office"
    out = a.out.absolute()
    need(
        not a.lab.is_symlink()
        and not out.is_symlink()
        and not out.exists()
        and out.parent.is_dir()
        and not out.resolve().is_relative_to(ROOT)
        and not out.resolve().is_relative_to(lab),
        "Use a new private directory outside the distribution and lab",
    )
    built(lab)
    out.mkdir(mode=0o700)
    env = {
        k: v
        for k, v in os.environ.items()
        if not k.startswith(("PG", "AX_", "AXR_", "DB_", "APP_", "NODE_OPTIONS", "PYTHONOPTIMIZE"))
    }
    env.update(
        PYTHONDONTWRITEBYTECODE="1", TZ="Africa/Algiers", OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1"
    )

    def run(k, *args, base=d):
        print("Run", k, flush=True)
        log = out / (k + ".log")
        with log.open("xb") as f:
            r = sp.run(
                [str(x) for x in args], cwd=base, stdout=f, stderr=sp.STDOUT, env=env, stdin=sp.DEVNULL
            )
        need(not r.returncode, "Step " + k + " failed. Inspect private log " + log.name)

    py = [sys.executable, "-B", "-u"]
    run("spec", *py, "tools/spec.py", "docs/archive.openapi.json", "--compare")
    run("unit", "node", "tests/unit.mjs", out / "unit.json")
    run(
        "regression",
        "node",
        "--test",
        "--test-concurrency=1",
        *sorted((home / "tests").glob("*.test.mjs")),
        base=home,
    )
    run(
        "node",
        "node",
        "--max-old-space-size=96",
        "--max-semi-space-size=2",
        "--v8-pool-size=1",
        "--liftoff-only",
        "--no-wasm-tier-up",
        "tools/benchmark.mjs",
        out / "node",
        "--compare",
    )
    for k in ("api", "files", "chain", "server", "edge", "bridge"):
        run(k, *py, "tools/lab.py", "follow", "--part", k, "--reports", out / k, base=home)
    for k in ("device", "preview", "limited", "special", "keys", "layout", "bench"):
        runner = k if k in ("keys", "special", "layout", "bench") else "browser"
        run(
            k,
            *py,
            "tests/" + runner + ".py",
            k,
            out / k,
            lab / PAGE,
            *(["--compare"] if k == "bench" else []),
        )
    run("drill", *py, ROOT / "tools/drill.py", lab, out / "drill.json")
    built(lab)
    gather(lab, out)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError) as e:
        sys.exit("STOP: " + str(e)[:220])
