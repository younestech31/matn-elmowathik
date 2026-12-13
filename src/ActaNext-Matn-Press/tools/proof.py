#!/usr/bin/env python3
"""Full sequential QA from an installed source tree. A new, writable output directory is required.
No credential, live database, API, system printer or online validation service is used.
"""

from pathlib import Path
import argparse, hashlib, json, os, subprocess as sp, sys, re, shutil, platform, importlib.metadata
from validate import need, validate

root = Path(__file__).resolve().parents[1]


def read(p):
    return json.loads(p.read_text("utf8"))


def save(p, value):
    p.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", "utf8")


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def version(cmd):
    return sp.check_output(cmd, text=True, cwd=root).strip()


def node_results(tap):
    modules = {}
    for m in re.finditer(
        r"^# (src/\S+\.mjs)\s*\|\s*([0-9.]+)\s*\|\s*([0-9.]+)\s*\|\s*([0-9.]+)\s*\|", tap, re.M
    ):
        modules[m[1]] = dict(zip(("lines", "branches", "functions"), map(float, m.groups()[1:])))
    expected = sorted(p.relative_to(root).as_posix() for p in (root / "src").glob("*.mjs"))
    need(sorted(modules) == expected, "Expected Node 20.20.2 coverage format")
    need(min(rec["lines"] for rec in modules.values()) >= 70, "A press core module missed 70% lines")
    rows = re.findall(r"^ok \d+ - (.+)$", tap, re.M)
    need(
        rows
        and int(re.search(r"^# tests (\d+)", tap, re.M)[1]) == len(rows)
        and not re.search(r"^# (fail|cancelled|skipped|todo) [1-9]", tap, re.M),
        "Node suite count",
    )
    return {
        "scope": "Executed lines in src/*.mjs only, using the two Node test files. Not UI, CLI, bridge, dependencies or finance coverage.",
        "modules": modules,
        "tests": rows,
    }


def summarize(dest, output, tools):
    browser = read(output / "browser/results.json")
    shelf = read(output / "vault/results.json")
    cases = read(dest / "render-index.json")
    pixels = read(dest / "probes.json")
    report = read(dest / "validation.json")
    unit = read(dest / "node.json")
    independent = read(dest / "commands.json")
    need(
        all(
            not s["errors"]
            and not s["external"]
            and s["html"] == digest(root / "ActaNext-Press-AR.html")
            for s in [browser, shelf]
        ),
        "Network, browser errors or stale build",
    )
    need(
        len(unit["tests"]) == 51
        and len(independent) == 14
        and len(browser["groups"]) == 15
        and len(shelf["groups"]) == 11,
        "Test inventory",
    )
    need(
        len(browser["cases"]["normal"]) == 82
        and len(browser["cases"]["limited"]) == 13
        and len(cases) == 82
        and len(pixels["rasterChecks"]) == 35,
        "Comparison count",
    )
    need(browser["totalLayouts"] == 221 and shelf["totalLayouts"] == 119, "Layout count")
    rows = report["results"]
    sums = {
        k: sum(x[k] for x in rows)
        for k in (
            "size",
            "pages",
            "wordFiles",
            "paragraphs",
            "fields",
            "glyphs",
            "passedChecks",
            "failedChecks",
        )
    }
    for k, v in sums.items():
        if k in pixels["totals"]:
            need(v == pixels["totals"][k], "Count disagreement: " + k)
    for a, b, c in zip(cases, rows, pixels["files"], strict=True):
        need(
            a["id"] == b["folder"] == c["id"]
            and a["sha256"] == b["sha256"] == c["sha256"]
            and a["pdf"] == b["file"] == c["file"],
            "Case disagreement",
        )
    tools.update(
        {
            "veraPDF": report["version"],
            "chromium": browser["chromium"],
            "pymupdf": pixels["mupdf"],
            "pillow": pixels["pillow"],
        }
    )
    save(dest / "browser.json", browser)
    save(dest / "vault.json", shelf)
    counts = {
        "node": len(unit["tests"]),
        "python": len(independent),
        "pressBrowser": len(browser["groups"]),
        "vaultBrowser": len(shelf["groups"]),
    }
    result = {
        "schema": "AXP-QA/1",
        "scope": "Synthetic examples and negative controls only; groups are not assertions. veraPDF on the exact hashes. Preview comparison is not an official template check.",
        "html": browser["html"],
        "tools": tools,
        "groups": counts,
        "passed": sum(counts.values()),
        "failed": 0,
        "normalPacks": len(browser["cases"]["normal"]),
        "restrictedPacks": len(browser["cases"]["limited"]),
        "widths": browser["layouts"]["sources"],
        "layouts": browser["totalLayouts"] + shelf["totalLayouts"],
        "savedProofsInBrowser": 13,
        "distinctSourceFiles": len({x["source"] for x in cases}),
        "pdfFiles": len(cases),
        "distinctPdfHashes": len({x["sha256"] for x in cases}),
        "inputsByGroup": {
            k: sum(x["group"] == k for x in cases) for k in ("demo", "downloads", "drafts", "stress")
        },
        "validation": sums,
        "rasterComparisons": len(pixels["rasterChecks"]),
        "maxGrayMAE": pixels["maxGrayMAE"],
        "maxUnmatchedPct": pixels["maxUnmatchedPct"],
        "bookmarks": pixels["totals"]["bookmarks"],
        "outputMembers": pixels["totals"]["members"],
        "lastSeal": shelf["seal"],
    }
    save(dest / "summary.json", result)
    return result


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("output", type=Path)
    ap.add_argument("--verapdf", default="verapdf")
    ap.add_argument(
        "--compare",
        action="store_true",
        help="Compare stable results with reports/release in this package",
    )
    args = ap.parse_args()
    dest = args.output.resolve()
    need(not dest.exists(), "Choose a new output directory")
    dest.mkdir(mode=0o700, parents=True)
    reports = dest / "report"
    reports.mkdir()
    stage = dest / "rendered"
    env = os.environ.copy()
    env.setdefault("JAVA_OPTS", "-Xmx256m -XX:+UseSerialGC -Duser.language=en")
    py = sys.executable

    def run(key, *cmd, timeout=480):
        print("→", key, flush=True)
        log = dest / (key + ".txt")
        with log.open("wb") as stream:
            proc = sp.run(
                list(map(str, cmd)), env=env, cwd=root, timeout=timeout, stdout=stream, stderr=sp.STDOUT
            )
        text = log.read_text("utf8", errors="replace")
        if proc.returncode:
            print(text[-2400:])
            raise RuntimeError("See " + str(log))
        if key != "node":
            print(text.strip().splitlines()[-1], flush=True)
        return text

    tools = {
        "python": platform.python_version(),
        "node": version(["node", "-v"]),
        "playwright": importlib.metadata.version("playwright"),
    }
    need(shutil.which(args.verapdf), "Install veraPDF CLI locally or pass --verapdf PATH")
    run("build", "node", "tools/build.mjs", dest / "rebuilt.html")
    need(
        digest(dest / "rebuilt.html") == digest(root / "ActaNext-Press-AR.html"),
        "Rebuild differs from published HTML",
    )
    tap = run(
        "node",
        "node",
        "--experimental-test-coverage",
        "--test",
        "--test-concurrency=1",
        "--test-reporter=tap",
        *sorted(p.relative_to(root) for p in (root / "tests").glob("*.test.mjs")),
    )
    node = node_results(tap)
    save(reports / "node.json", node)
    print(len(node["tests"]), "Node groups", node["modules"], flush=True)
    cli = run("commands", py, "tests/checks.py")
    cmds = re.findall(r"^(test_\w+) \(.*\) \.\.\. ok$", cli, re.M)
    need(len(cmds) == 14 and "skipped" not in cli, "Unexpected CLI tests")
    save(reports / "commands.json", cmds)
    gate_json = run(
        "gate",
        py,
        "tools/gate.py",
        "examples/finance-bundle.json",
        "--select",
        "collection",
        "--pin",
        read(root / "examples/finance-trace.json")["lastObserved"],
        "--out",
        dest / "AX05-tested.zip",
        "--verapdf",
        args.verapdf,
    )
    g = json.loads(gate_json)
    need(
        g["pdf"]["compliant"] and g["pdf"]["sha256"] == read(root / "samples/index.json")[4]["sha256"],
        "QA gate package",
    )
    save(reports / "gate.json", g)
    run("render", "node", "tests/render.mjs", stage)
    shutil.copyfile(stage / "index.json", reports / "render-index.json")
    rows = read(stage / "index.json")
    need(len(rows) == 82, "Render count")
    allrows = []
    v = set()
    for i in range(2):
        print("→ veraPDF batch", i + 1, flush=True)
        d, xml = validate([stage / q["id"] for q in rows[i * 41 : i * 41 + 41]], exe=args.verapdf)
        v.add(d["version"])
        allrows += d["results"]
        (reports / f"vera-{i + 1}.xml").write_bytes(xml)
    need(len(v) == 1, "Validator changed during run")
    save(
        reports / "validation.json",
        {"validator": "veraPDF", "version": v.pop(), "profile": "PDF/A-2u", "results": allrows},
    )
    run("ui", py, "-u", "tests/browser.py", stage, dest / "browser", timeout=900)
    run("preview", py, "-u", "tests/pdf_probes.py", stage, dest / "browser", reports / "probes.json")
    run("shelf", py, "-u", "tests/vault_ui.py", stage, dest / "vault")
    result = summarize(reports, dest, tools)
    if args.compare:
        base = root / "reports/release"
        need(read(base / "summary.json") == result, "Summary changed")
        for file in ["validation", "node", "commands", "probes", "browser", "vault", "gate"]:
            need(
                read(base / (file + ".json")) == read(reports / (file + ".json")),
                "Result changed: " + file,
            )
        strip = lambda entries: [
            {k: v for k, v in r.items() if k not in ["parseMs", "renderMs"]} for r in entries
        ]
        need(strip(read(base / "render-index.json")) == strip(rows), "Reconstruction changed")
        print(
            "Stable report values equal the packaged reference. Timers and raw CLI timestamps excluded.",
            flush=True,
        )
    print(json.dumps(result, indent=2, ensure_ascii=False))
    print(
        "PASS",
        result["passed"],
        "groups,",
        result["layouts"],
        "layouts,",
        result["pdfFiles"],
        "PDF/A-2u files",
    )


if __name__ == "__main__":
    main()
