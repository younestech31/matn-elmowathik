#!/usr/bin/env python3
"""Offline cross-check of Flow's incremental OpenAPI paths and JSON Schema samples.
No requests, database or live office; not an OpenAPI meta-schema certification.
"""

from pathlib import Path
import argparse, re, json
from collections import Counter
from jsonschema import Draft202012Validator as V, FormatChecker
from support import ROOT, REPORT, need, digest, parse, save, command, unpack

spec = ROOT / "docs/flow.openapi.json"


def run(root):
    office = root.resolve() / "office"
    api = parse(spec)
    caps = REPORT / "captures"
    ops = []
    counts = Counter()

    def walk(x):
        if isinstance(x, dict):
            if "$ref" in x:
                r = x["$ref"]
                need(r.startswith("#/components/"), "Remote ref")
                value = api
                for part in r[2:].split("/"):
                    value = value[part]
            for v in x.values():
                walk(v)
        if isinstance(x, list):
            for z in x:
                walk(z)

    walk(api)
    need(api["openapi"] == "3.1.0" and api["servers"] == [{"url": "/api/v1"}], "Version and path")
    for path, verbs in api["paths"].items():
        for method, verb in verbs.items():
            code = verb["operationId"]
            ops.append((method.upper(), path[1:], code))
            keys = [i["$ref"].split("/")[-1] for i in verb["parameters"]]
            need(
                set(keys)
                == set(re.findall(r"\{([^}]+)\}", path))
                | (
                    {"If-Match", "Idempotency-Key"}
                    if code in ["axPublish", "axWork", "axRegister"]
                    else set()
                ),
                "Parameters",
            )
            need(("requestBody" in verb) == (method == "post") and "200" in verb["responses"], "Operation")
    lab = re.findall(r"\['([A-Z]+)', '([^']+)', '([^']+)'\]", (office / "routes/api.php").read_text())
    need(
        len(lab) == len(set(lab)) == 52
        and len(ops) == 8
        and sorted(ops) == sorted(a for a in lab if a[-1].startswith("ax")),
        "Path drift",
    )
    suite = api["components"]["schemas"]
    compiled = {}
    for k in suite:
        schema = {"components": api["components"], "$ref": "#/components/schemas/" + k}
        V.check_schema(suite[k])
        compiled[k] = V(schema, format_checker=FormatChecker())

    def test(schema, d, accept=True):
        issue = next(compiled[schema].iter_errors(d), None)
        if (issue is None) != accept:
            raise ValueError(
                schema
                + ": "
                + (
                    str(issue.absolute_path) + " " + issue.message[-130:]
                    if issue
                    else "Unexpected acceptance"
                )
            )
        counts[schema if accept else "negative"] += 1

    files = []
    seen = set()
    routes = {n: "Publish" for n in ("press", "nrg", "chahr")}
    routes.update({"registration": "Register", "fiscal": "Work"})
    for scope in ("api", "device", "server", "limited"):
        src = caps / scope if scope == "api" else caps / scope / "files"
        for f in sorted(src.glob("*.json")):
            d = parse(f)
            kind = d.get("schema")
            if kind == "AXL-FILE/1":
                files.append(f)
                test("File", d)
                for v in d["log"]:
                    if v["id"] in seen:
                        continue
                    seen.add(v["id"])
                    item = {k: v[k] for k in ("action", "track", "data")}
                    test(routes[v["track"]], item)
            elif kind == "AXL-PERIOD/1":
                test("Period", d)
                test("Query", {k: d[k] for k in ("from", "to", "kind")})
            elif "paper" in d:
                test("Reviewed", d)
    program = """import { compact } from './domain/flow.mjs';import { readFileSync } from 'node:fs';
const cards=process.argv.slice(1).map(p=>compact(JSON.parse(readFileSync(p,'utf8'))));console.log(JSON.stringify(cards))"""
    values = unpack(command(office, "node", "--input-type=module", "-e", program, *files, quiet=True))
    need(len(values) == len(files) == 9, "Nine readings")
    for p in values:
        test("Card", p)
    t = {
        "track": "registration",
        "action": "open",
        "data": {"checked": True, "channels": ["chahr"], "due": "2026-12-12"},
    }
    for k, v in [
        ("checked", False),
        ("channels", ["nrg"]),
        ("channels", ["chahr", "press", "nrg"]),
        ("price", 1),
        ("due", "2026-02-29"),
    ]:
        test("Register", {**t, "data": {**t["data"], k: v}}, False)
    for key in ["Work", "Publish"]:
        test(key, t, False)
    for key in ["memberId", "actor", "office"]:
        test("Register", {**t, key: "x"}, False)
    test("Tag", "*", False)
    test("Ref", "123456", False)
    test("Query", {"kind": "other", "from": "2026-12-12", "to": "2026-12-12"}, False)
    need(
        counts["negative"] == 13
        and counts["File"] == 9
        and counts["Period"] == 20
        and counts["Reviewed"] == 5,
        "Fixture selection",
    )
    return {
        "trainingOnly": True,
        "specSha256": digest(spec),
        "assembledOperations": len(lab),
        "paths": len(api["paths"]),
        "increment": len(ops),
        "schemas": len(suite),
        "samples": dict(sorted(counts.items())),
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("lab", type=Path)
    p.add_argument("--out", type=Path)
    p.add_argument("--compare", action="store_true")
    a = p.parse_args()
    v = run(a.lab)
    if a.out:
        save(a.out, v)
    if a.compare:
        need(parse(REPORT / "contract.json") == v, "Different contract report")
    print("PASS", json.dumps(v, sort_keys=True))
