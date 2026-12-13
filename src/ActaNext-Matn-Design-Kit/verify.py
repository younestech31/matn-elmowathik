"""Local, reproducible checks for the proposed design. No production DB, HTTP or credentials."""

from pathlib import Path, PurePosixPath
from argparse import ArgumentParser
import sys, os, hashlib, subprocess, json

R = Path(__file__).resolve().parent


def check_manifest():
    keys = set()
    for line in (R / "SHA256SUMS").read_text("utf-8").splitlines():
        expected, rel = line.split("  ", 1)
        key = PurePosixPath(rel)
        if key.is_absolute() or ".." in key.parts or rel in keys:
            raise ValueError("Bad manifest path")
        keys.add(rel)
        p = R / rel
        if (
            p.is_symlink()
            or not p.is_file()
            or p.resolve().parent != R
            and R not in p.resolve().parents
        ):
            raise FileNotFoundError(rel)
        actual = hashlib.sha256(p.read_bytes()).hexdigest()
        if expected != actual:
            raise ValueError("Checksum mismatch: " + rel)
    print(
        f"OK: SHA-256 matches {len(keys)} listed files. Extra files are not checked.",
        flush=True,
    )


def run(*args):
    print(">", str(args[0]).split(os.sep)[-1], *args[1:], flush=True)
    subprocess.run(
        args,
        cwd=R,
        check=True,
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONUTF8": "1"},
    )


def main():
    ap = ArgumentParser()
    ap.add_argument(
        "--manifest",
        action="store_true",
        help="compare all distributed files to the manifest",
    )
    ap.add_argument(
        "--full",
        action="store_true",
        help="also run schema, workbook, mapping, arithmetic, trace and embedded DB checks",
    )
    opt = ap.parse_args()
    if opt.manifest or not opt.full:
        check_manifest()
    if opt.full:
        run(sys.executable, "tests/check_contracts.py")
        run("node", "--test", "tests/mapping.test.cjs", "tests/database.test.mjs")
        for js, out in [
            ("tests/make-trace.cjs", "fixtures/http-flow.json"),
            ("reference/fees.cjs", "results/arithmetic.json"),
        ]:
            data = subprocess.check_output(["node", js], cwd=R)
            if json.loads(data) != json.loads((R / out).read_text(encoding="utf-8")):
                raise ValueError("Result differs: " + out)
        print(
            "OK: reproducible transcript and fee fixture. All local design checks passed."
        )


if __name__ == "__main__":
    main()
