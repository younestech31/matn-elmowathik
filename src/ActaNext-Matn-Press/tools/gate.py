#!/usr/bin/env python3
"""Create a new QA ZIP only if the pinned reproduction, logical checks and external veraPDF gate all pass.
This is a technical training record, not a signature, timestamp, professional approval or legal release.
Needs local Node, npm ci and veraPDF. No uploading. Keep the source and trusted pin separately.
"""

from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZIP_DEFLATED
from io import BytesIO
import json, os, re, subprocess, sys, argparse
from validate import need, validate, sha

root = Path(__file__).resolve().parents[1]


def encode(v):
    return (json.dumps(v, ensure_ascii=False, indent=2) + "\n").encode()


def gate(source, selection, pin, out, exe="verapdf"):
    need(
        isinstance(pin, str) and re.fullmatch("[0-9a-f]{64}", pin),
        "Provide the independent lowercase SHA-256 pin",
    )
    need(
        isinstance(selection, str)
        and re.fullmatch(r"contract|collection|(?:card|receipt):[1-9]\d{0,2}", selection),
        "Select an explicit document",
    )
    need(
        source.is_file()
        and not source.is_symlink()
        and source.suffix.lower() in [".docx", ".json"]
        and 0 < source.stat().st_size <= 24_000_000,
        "Original source required",
    )
    need(
        out.suffix == ".zip" and not out.exists() and not out.is_symlink() and out.parent.is_dir(),
        "Choose a new .zip filename",
    )
    original = sha(source.read_bytes())
    # Prepare and validate on the output volume. The final name is never used as
    # a workspace. Atomic hard-link commit fails rather than replacing a file.
    with TemporaryDirectory(prefix=".axp-", dir=out.parent.resolve()) as tmp:
        d = Path(tmp)
        work = d / "payload"

        def command(op):
            p = subprocess.run(
                [
                    "node",
                    str(root / "tools/press.mjs"),
                    op,
                    str(source.resolve()),
                    "--out",
                    str(work),
                    "--select",
                    selection,
                    "--pin",
                    pin,
                ],
                capture_output=True,
                timeout=120,
                cwd=root,
            )
            need(p.returncode == 0, "Reproduction blocked: " + p.stderr.decode(errors="replace")[:84])
            r = json.loads(p.stdout)
            need(
                r["reproduced"]
                and r["sourcePinMatched"]
                and r["selection"] == selection
                and not r["digitalSignature"]
                and not r["externallyTestedByThisCommand"],
                "Missing or ambiguous replay",
            )
            return r

        made = command("make")
        record, xml = validate([work], exe)
        checked = command("check")
        validated = record["results"][0]
        need(
            made == checked
            and made["pdf"]["sha256"] == validated["sha256"]
            and validated["compliant"]
            and validated["failedChecks"] == 0,
            "Validated and rebuilt PDFs differ",
        )
        trace = json.loads((work / "trace.json").read_text("utf8"))
        need(
            trace["source"]["sha256"] == original == sha(source.read_bytes()),
            "Original changed during gate",
        )
        need((trace["source"]["financialLast"] or original) == pin, "Source pin changed")
        report = {
            "schema": "AXP-GATE/1",
            "trainingOnly": True,
            "selection": selection,
            "source": trace["source"],
            "pinMatched": True,
            "signature": False,
            "professionalApproval": False,
            "externalProfile": record["profile"],
            "validator": record["validator"],
            "version": record["version"],
            "pdf": validated,
        }
        members = {"payload/" + file.name: file.read_bytes() for file in sorted(work.iterdir())}
        members.update(
            {"validation.json": encode(record), "vera.xml": xml, "result.json": encode(report)}
        )
        members["SHA256SUMS"] = "".join(
            sha(members[k]) + "  " + k + "\n" for k in sorted(members)
        ).encode()
        artifact = d / "tested.zip"
        with ZipFile(artifact, "x", compression=ZIP_DEFLATED, compresslevel=6) as z:
            for k, b in members.items():
                z.writestr(k, b)
        with ZipFile(BytesIO(artifact.read_bytes())) as z:
            need(
                z.testzip() is None
                and z.namelist() == list(members)
                and all(z.read(k) == b for k, b in members.items()),
                "QA ZIP verification failed",
            )
        artifact.chmod(0o600)
        os.link(artifact, out)
        return report


def main():
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("source", type=Path)
    a.add_argument("--select", required=True)
    a.add_argument("--pin", required=True)
    a.add_argument(
        "--out",
        type=Path,
        required=True,
        help="NEW .zip filename on a filesystem supporting hard links",
    )
    a.add_argument("--verapdf", default="verapdf")
    p = a.parse_args()
    res = gate(p.source, p.select, p.pin, p.out, p.verapdf)
    sys.stdout.buffer.write(encode(res))


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        sys.exit("BLOCKED: " + str(e)[:180])
