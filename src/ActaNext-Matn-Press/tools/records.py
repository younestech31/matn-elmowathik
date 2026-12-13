"""Read stable, synthetic case data. Compute the six example AXV records independently from the published traces.
Standard library only. Do not use the resulting values as evidence of a real-world identity or a timestamp.
"""

from pathlib import Path
import json
from validate import need, keys, sha, hash_list

ROOT = Path(__file__).resolve().parents[1]
RELEASE = ROOT / "reports/release"


def read(path):
    return json.loads(path.read_text("utf8"), object_pairs_hook=keys)


def report(name):
    return read(RELEASE / (name + ".json"))


def demo():
    items = read(ROOT / "samples/index.json")
    cases = report("render-index")
    plan = read(ROOT / "examples/plan.json")
    summary = report("summary")
    financial = read(ROOT / "examples/finance-bundle.json")
    previous = None
    rows = []
    need(
        plan["office"] == financial["office"] == "oran"
        and len(plan["records"]) == 6
        and len(items) == 13,
        "Vault plan",
    )
    for i, item in enumerate(plan["records"], 1):
        name = item["source"]
        selection = item["selection"]
        [n] = [j for j, d in enumerate(items) if d["source"] == name and d["choice"] == selection]
        sample = items[n]
        case = cases[n]
        trace = read(ROOT / "samples" / sample["dir"] / "trace.json")
        s = trace["source"]
        fin = s["format"] == "AXF-BUNDLE/1"
        pin = s["financialLast"] if fin else s["sha256"]
        need(
            pin == case["pin"] == item["pin"]
            and sha((ROOT / "examples" / name).read_bytes()) == case["source"] == s["sha256"],
            "Plan input",
        )
        need(
            sample["sha256"] == case["sha256"] == trace["pdf"]["sha256"]
            and trace["selection"] == selection == case["selection"]
            and trace["pdf"]["pages"] == case["pages"] == sample["pages"],
            "Plan trace",
        )
        rev = trace["documents"][0]["revision"]
        kind = "finance" if fin else "contract"
        if not fin:
            identity = f"revision:{rev}"
        elif selection == "collection":
            identity = "collection:" + str(len(financial["entries"]))
        else:
            identity = selection
        row = {
            "no": i,
            "previous": previous,
            "office": plan["office"],
            "scope": "axf" if fin else "assigned",
            "ref": s["ref"],
            "kind": kind,
            "selection": selection,
            "identity": identity,
            "revision": rev,
            "source": s["sha256"],
            "sourceTip": pin,
            "pdf": case["sha256"],
            "zip": case["zip"],
            "pages": case["pages"],
            "documents": len(trace["documents"]),
        }
        previous = hash_list(row)
        row["hash"] = previous
        rows.append({"sample": sample["dir"], "id": case["id"], "record": row})
    need(
        sum(d["record"]["pages"] for d in rows) == 10
        and sum(d["record"]["documents"] for d in rows) == 9
        and summary["lastSeal"] == previous == report("vault")["seal"],
        "AXV chain",
    )
    return rows


if __name__ == "__main__":
    print(json.dumps(demo(), indent=2, ensure_ascii=False))
