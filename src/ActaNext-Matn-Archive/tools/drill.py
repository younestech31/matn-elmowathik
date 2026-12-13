#!/usr/bin/env python3
"""A cold recovery rehearsal in TWO empty code copies. Never opens your own database.
Use only the tested synthetic installation. Keys and temporary dumps are not retained.
For a real lab session use the interactive commands in README-AR.md instead.
"""

import os, sys, shutil, json, subprocess as sp, secrets, argparse, hashlib
from pathlib import Path
from tempfile import TemporaryDirectory


def need(ok, msg):
    if not ok:
        raise ValueError(msg)


def drill(lab, temp):
    office = lab / "office"
    need(
        not lab.is_symlink()
        and (lab / "archive/tools/custody.py").is_file()
        and (office / "tools/lab.py").is_file()
        and (office / "vendor/autoload.php").is_file(),
        "Expected a new, assembled training install",
    )
    need(
        not (office / "storage/office-pg17").exists()
        and not any(p.is_symlink() for p in [office, lab / "archive", lab / "press"]),
        "Use only an unused, clean build without a data directory",
    )
    good = []

    def ok(note):
        good.append(note)
        print("OK", len(good), note, flush=True)

    def copy(k):
        root = temp / k
        root.mkdir(mode=0o700)
        for n in ("archive", "press", "office"):

            def exclude(p, names):
                q = Path(p)
                if q == office:
                    return ["storage", "qa"]
                if q == office / "bootstrap":
                    return ["cache"]
                return [f for f in names if f in [".git", "__pycache__", ".env", ".npmrc"]]

            shutil.copytree(lab / n, root / n, symlinks=True, ignore=exclude)
        return root / "office"

    source = copy("source")
    restore = copy("restore")
    p = temp / "synthetic.axpdb"
    key = secrets.token_hex(28) + " تمرين مؤقت"

    def run(home, mode, secret=key, path=p, reject=None):
        argv = [sys.executable, "-B", "tools/lab.py", mode]
        if mode in ("protect", "recover"):
            argv += ["--vault", str(path)]
        v = sp.run(argv, input=(secret + "\n") * 2, text=True, cwd=home, capture_output=True, timeout=110)
        need(secret not in v.stderr and secret not in v.stdout, "Unexpected passphrase echo")
        if reject:
            need(v.returncode != 0 and reject in v.stderr, "Missing expected refusal: " + reject)
            return
        need(v.returncode == 0, "Failed " + mode + " in fresh copy: " + v.stderr[-235:])
        return [json.loads(t) for t in v.stdout.splitlines() if t.startswith("{")]

    run(source, "protect", reject="No existing lab")
    baseline = run(source, "check")
    arm = baseline[-1]
    need(
        arm["documents"] == 6 and arm["pending"] == 0 and arm["approved"] == 3 and arm["events"] == 21,
        "Base fixture",
    )
    ok(
        "Protect cannot accidentally create data. Source check boots an empty install with six synthetic originals"
    )
    a = run(source, "protect")[-1]
    need(
        a["proof"]["archive"] == arm
        and not a["containsSessions"]
        and a["fileSha256"] == hashlib.sha256(p.read_bytes()).hexdigest()
        and p.stat().st_mode & 0o077 == 0,
        "Sealed backup",
    )
    run(source, "protect", reject="cannot overwrite")
    ok("Cold protected dump verified independently; exclusive output, private permissions; no overwrite")
    run(restore, "recover", secret=key + "x", reject="STOP:")
    t = temp / "damaged.axpdb"
    data = p.read_bytes()
    t.write_bytes(data[:47] + bytes([data[47] ^ 8]) + data[48:])
    run(restore, "recover", path=t, reject="STOP:")
    ok("Wrong key and modified ciphertext refused in the new install before a database becomes available")
    b = run(restore, "recover")[-1]
    need(
        a["proof"] == b["proof"] and b["restoredSessions"] == 0 and a["fileSha256"] == b["fileSha256"],
        "Not identical",
    )
    ok("Clean second install: source, contract and tracking commitments equal, restored sessions zero")
    run(restore, "recover", reject="Recover only")
    r1 = run(restore, "check")
    need(r1 == baseline, "Reopen failed")
    ok("Existing installation protected against overwrite; cold reopen gives same audit")
    run(restore, "reindex")
    r2 = run(restore, "check")
    need(r1 == r2, "Reindex mismatch")
    ok("Separate CLI reindex and subsequent check leave the custody and ledger roots unchanged")
    return dict(suite="drill", ok=good, count=len(good), cold=b)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("lab", type=Path)
    ap.add_argument("report", type=Path)
    ns = ap.parse_args()
    os.umask(0o077)
    need(
        os.geteuid()
        and not ns.report.is_symlink()
        and not ns.report.exists()
        and not ns.report.resolve().is_relative_to(ns.lab.resolve()),
        "Use a new file outside the lab; unprivileged user only",
    )
    with TemporaryDirectory(dir=ns.report.parent, prefix=".axr-rehearsal-") as d:
        record = drill(ns.lab.absolute(), Path(d).absolute())
    with ns.report.open("x", encoding="utf8") as f:
        f.write(json.dumps(record, indent=2, ensure_ascii=False) + "\n")
    print("DONE drill", record["count"])


if __name__ == "__main__":
    main()
