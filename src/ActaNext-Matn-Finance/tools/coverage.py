#!/usr/bin/env python3
"""Optional Node 20.20.2 line/branch/function measurements for the JS core, not PHP or the production application."""

from pathlib import Path
import json, re, subprocess

root = Path(__file__).resolve().parents[1]
qa = root / "qa"
qa.mkdir(exist_ok=True)
tests = ["domain", "studio", "extract", "finance", "values"]
args = ["node", "--experimental-test-coverage", "--test", "--test-reporter=tap"] + [
    "tests/" + x + ".test.mjs" for x in tests
]
proc = subprocess.run(args, cwd=root, capture_output=True, text=True)
log = proc.stdout
(qa / "coverage.log.txt").write_text(log)
if proc.returncode:
    print(log, proc.stderr)
    proc.check_returncode()
modules = {}
for line in log.splitlines():
    m = re.match(
        r"^# (domain/\S+|web/extract.mjs|tools/(?:check-finance|inspect-axf)\.mjs)\s*\|\s*([0-9.]+)\s*\|\s*([0-9.]+)\s*\|\s*([0-9.]+)\s*\|",
        line,
    )
    if m:
        modules[m[1]] = dict(
            zip(("lines", "branches", "functions"), map(float, m.groups()[1:]))
        )
required = sorted(
    {
        p.relative_to(root).as_posix()
        for p in (root / "domain").glob("*.*js")
        if p.name not in {"server.mjs", "portable-shape.cjs"}
    }
)
if not all(f in modules for f in required):
    raise RuntimeError("Expected Node 20.20.2 coverage format, see qa/coverage.log.txt")
d = {
    "node": subprocess.check_output(["node", "--version"], text=True).strip(),
    "tests": int(re.search(r"^# pass (\d+)", log, re.M)[1]),
    "scope": "JS domain tests only, not PHP, UI, DB, auth pathways or combined coverage",
    "percentByFile": modules,
    "lineGate70": required,
}
(qa / "coverage.json").write_text(json.dumps(d, indent=2) + "\n")
print(d["node"], d["tests"], "JS cases. Percent of executed lines:")
for f in required:
    print(f, modules[f]["lines"])
if min(modules[f]["lines"] for f in required) < 70:
    raise ValueError("A measured core file misses 70% line coverage")
