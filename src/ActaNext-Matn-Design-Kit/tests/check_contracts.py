"""Validate specifications and synthetic examples offline, not a live server."""

from __future__ import annotations

import csv, json, hashlib, re, unicodedata, zipfile, xml.etree.ElementTree as ET
from pathlib import Path
from collections import Counter
import yaml
from jsonschema import Draft202012Validator as V, FormatChecker
from openapi_spec_validator import validate

BASE = Path(__file__).resolve().parents[1]


def load(p):
    return json.loads((BASE / p).read_text(encoding="utf-8"))


def table(p):
    with (BASE / "trace" / f"{p}.csv").open(encoding="utf-8-sig", newline="") as stream:
        raw = list(csv.reader(stream))
        assert len(raw) > 1 and all(len(r) == len(raw[0]) for r in raw)
    return raw[1:]


def inline(spec, node):
    if isinstance(node, list):
        return [inline(spec, k) for k in node]
    if not isinstance(node, dict):
        return node
    if "$ref" in node:
        assert len(node) == 1 and node["$ref"].startswith("#/components/")
        x = spec
        for part in node["$ref"].split("/")[1:]:
            x = x[part]
        return inline(spec, x)
    return {k: inline(spec, v) for k, v in node.items()}


def validate_body(s, instance, ok=True):
    errors = list(V(s, format_checker=FormatChecker()).iter_errors(instance))
    assert (not errors) == ok, ([err.message[:180] for err in errors[:2]], ok)


def normal(x):
    if isinstance(x, dict):
        return {k: normal(x[k]) for k in sorted(x)}
    if isinstance(x, list):
        return [normal(a) for a in x]
    if isinstance(x, str):
        return unicodedata.normalize("NFC", x.replace("\r\n", "\n").replace("\r", "\n"))
    if type(x) in (bool, int, type(None)):
        return x
    raise ValueError("Not an AXJ/1 value")


def sha(x):
    b = json.dumps(
        normal(x), ensure_ascii=False, allow_nan=False, separators=(",", ":")
    ).encode("utf-8")
    return hashlib.sha256(b).hexdigest()


def main():
    sources = load("results/provenance.json")["verbatim_matn_files"]
    assert len(sources) == 8
    for relative, anchor in sources.items():
        assert (
            hashlib.sha256((BASE / relative).read_bytes()).hexdigest()
            == anchor["sha256"]
        )
    print("OK: 8 Matn reference files match the recorded release hashes")
    assert __debug__, "The tests must not run under -O"
    api = yaml.safe_load(
        (BASE / "contracts/actanext.openapi.yaml").read_text(encoding="utf-8")
    )
    assert api["servers"] == [{"url": "/api/v1"}]
    validate(api)
    root = load("contracts/cdm-v2.schema.json")
    V.check_schema(root)
    assert {k: v for k, v in root.items() if k not in ("$schema", "title")} == api[
        "components"
    ]["schemas"]["CDM"]
    ops = {}
    for p, path in api["paths"].items():
        for method, meta in path.items():
            op = meta["operationId"]
            assert op not in ops
            row = inline(api, meta)
            ops[op] = (method.upper(), p, row)
            params = {
                v["name"] for v in row.get("parameters", []) if v["in"] == "header"
            }
            assert ("If-Match" in params) == (
                op in ("replaceDocument", "applyBindings")
            )
            assert ("Idempotency-Key" in params) == (
                method != "get" and op != "validateDocument"
            )
            assert {"401", "403", "404"} <= set(row["responses"])
            if "If-Match" in params:
                assert {"412", "428"} <= set(row["responses"])
    assert len(ops) == 33 and len(api["paths"]) == 31
    assert len(table("operations")) == len(ops)
    assert {(r[0], r[1], r[2]) for r in table("operations")} == {
        (o, m, p) for o, (m, p, _) in ops.items()
    }
    print(
        "OK: OpenAPI 3.1, 31 paths, 33 operations; strong precondition + key policy and CSV match"
    )
    projects = sorted((BASE / "fixtures/v2").glob("*.cdm.json"))
    assert len(projects) == 6
    for p in projects:
        c = load(p)
        validate_body(root, c)
        refs = {f["id"] for f in c["fields"]}
        occ = set()
        for clause in c["clauses"]:
            langsets = []
            for variant in clause["variants"].values():
                fids = []
                for r in variant["runs"]:
                    if r["type"] == "fieldRef":
                        assert r["uid"] not in occ and r["key"] in refs
                        occ.add(r["uid"])
                        fids.append(r["key"])
                langsets.append(set(fids))
            assert all(x == langsets[0] for x in langsets)
    print(
        "OK: JSON Schema 2020-12; identical embedded CDM; five migrated drafts + role/share demonstrator"
    )
    trace = load("fixtures/http-flow.json")["trace"]
    assert len(trace) == 10
    for m in trace:
        _, path, op = ops[m["operation"]]
        assert set(m["path"]) == set(re.findall(r"{([^}]+)}", path))
        for par in op.get("parameters", []):
            source = m["path"] if par["in"] == "path" else m.get("headers", {})
            if par.get("required"):
                assert par["name"] in source
            if par["name"] in source:
                validate_body(par["schema"], source[par["name"]])
        if "requestBody" in op:
            validate_body(
                op["requestBody"]["content"]["application/json"]["schema"], m["body"]
            )
        else:
            assert "body" not in m
        resp = op["responses"][str(m["status"])]
        validate_body(resp["content"]["application/json"]["schema"], m["bodyOut"])
        for key, hdr in resp.get("headers", {}).items():
            validate_body(hdr["schema"], m["headersOut"][key])
        if m["operation"] == "readDocument":
            assert m["headersOut"]["X-Content-SHA256"] == sha(m["bodyOut"])
    assert trace[0]["bodyOut"] == load("fixtures/v2/sale.cdm.json")
    assert (
        trace[1] == trace[2]
        and trace[1]["bodyOut"]["contentSha256"]
        == sha(trace[5]["bodyOut"])
        == trace[8]["body"]["contentSha256"]
    )
    print("OK: 10 synthetic HTTP exchanges; cross-runtime content digests of r1 and r2")
    schemas = api["components"]["schemas"]
    pin = {"revisionId": "r2", "contentSha256": "b" * 64}
    quote = {
        "id": "q",
        "status": "blocked",
        "currency": "DZD",
        "ruleSetVersionId": "demo",
        "lines": [],
        "missing": ["unitPrice"],
        "subtotalMinor": "32192500",
        "quoteDigest": "a" * 64,
        "totalMinor": None,
        **pin,
    }
    final = {
        **trace[8]["body"],
        "format": "pdfa-3b",
        "purpose": "final",
        "approvalId": "R02",
    }
    cases = [
        ("CDM", {**trace[0]["bodyOut"], "office_id": "B"}, False),
        ("CDM", {**trace[0]["bodyOut"], "versions": []}, False),
        ("CDM", {**trace[0]["bodyOut"], "version": 1}, False),
        (
            "QuoteInput",
            {**pin, "effectiveDate": "2026-12-12", "basisFieldId": "price", "rate": 1},
            False,
        ),
        ("Quote", quote, True),
        ("Quote", {**quote, "totalMinor": "32192500"}, False),
        ("Payment", {"quoteId": "q", "method": "cash", "amountMinor": 1000}, False),
        ("Payment", {"quoteId": "q", "method": "cash", "amountMinor": "0"}, False),
        (
            "Payment",
            {
                "quoteId": "q",
                "method": "cheque",
                "amountMinor": "1",
                "instrumentReference": "check-A",
            },
            False,
        ),
        ("OutputRequest", final, True),
        ("OutputRequest", {**final, "format": "docx"}, False),
        ("OutputRequest", {k: v for k, v in final.items() if k != "approvalId"}, False),
        ("Review", {**pin, "action": "return", "expectedStateVersion": 1}, False),
    ]
    for typ, body, ok in cases:
        validate_body(inline(api, schemas[typ]), body, ok)
    match = api["components"]["parameters"]["Match"]["schema"]
    for tag in ("*", 'W/"old"', '"tag","other"', "old"):
        validate_body(match, tag, False)
    print("OK: 13 body cases and 4 invalid tag cases; structural checks only")
    functional = table("functional")
    nfr = table("nonfunctional")
    legacy = table("matn")
    assert len(functional) == 16 and len(nfr) == 9 and len(legacy) == 25
    keys = {r[0] for r in functional + nfr}
    assert keys == {f"F-{i:02d}" for i in range(1, 17)} | {
        f"N-{i:02d}" for i in range(1, 10)
    }
    assert Counter(r[3] for r in functional) == {
        "إعادة استخدام": 3,
        "تجربة جزئية": 6,
        "جديد": 5,
        "مشروط": 2,
    }
    assert [r[0] for r in legacy] == [f"MT{i:02d}" for i in range(1, 26)]
    for row in legacy:
        assert set(row[4].split(";")) <= keys
    for name in ["migration", "operations", "gates"]:
        for row in table(name):
            assert set(row[-1].split(";")) <= keys
    assert (
        len(table("milestones")) == 8
        and sum(int(r[2]) for r in table("milestones")) == 31
    )
    assert (
        len(table("decisions")) == 13
        and len(table("migration")) == 25
        and len(table("fee-scenarios")) == 20
        and len(table("gates")) == 12
    )
    print(
        "OK: 16 F, 9 N, 25 MT; 13 design decisions; 8 milestones/31 baseline weeks; 25 mappings, 20 unapproved fee scenarios, 12 gates"
    )
    rows = load("results/conversion.json")
    assert len(rows) == 5 and all(r["sameArabicRuns"] for r in rows.values())
    money = load("results/arithmetic.json")
    assert (
        money["illustrativeOnly"]
        and money["totalMinor"] is None
        and sum(map(int, money["lines"].values())) == 32192500
    )
    diagrams = sorted((BASE / "blueprint").glob("*.svg"))
    assert len(diagrams) == 3
    for d in diagrams:
        s = ET.parse(d).getroot()
        ns = "{http://www.w3.org/2000/svg}"
        assert (
            s.tag == ns + "svg"
            and len(s.findall(ns + "text")) > 20
            and not s.findall(".//" + ns + "script")
        )
    with zipfile.ZipFile(BASE / "ActaNext-Matn-Trace-AR.xlsx") as wb:
        assert wb.testzip() is None
        sheets = [
            p for p in wb.namelist() if re.fullmatch("xl/worksheets/sheet[0-9]+.xml", p)
        ]
        assert len(sheets) == 10
        for p in sheets:
            assert 'rightToLeft="1"' in wb.read(p).decode()
    print(
        "OK: report facts, 3 parseable SVGs and 10 RTL OOXML worksheets; no live calls"
    )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Do not use Python -O")
    main()
