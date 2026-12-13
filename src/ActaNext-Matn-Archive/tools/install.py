#!/usr/bin/env python3
"""Build an independent training installation. Never touch a running or older lab.
Linux / WSL2, Python 3.11+, non-root. A browser-only build needs neither base ZIP.
See README-AR.md for the prerequisites and pinned office inputs.
"""

from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory
from zipfile import ZipFile
import json, os, shutil, sys, hashlib, subprocess as sp, argparse

sys.dont_write_bytecode = True
from link_office import ROOT, link

FLOW = "ActaNext-Matn-Flow"
PINS = {
    "flow": (13780637, "de2d489c67c298e4754f05894dfc077bf7f36560e8797a2c3f79aabb731490f3"),
    "desk": (31451898, "1601defe433310d116a212bdd51c6529ea5688bb2a596546436761ada45a30c6"),
}
PAGE = "ActaNext-Archive-AR.html"
# Run in the base's own interpreter path, without importing any still-active lab.
BUILD_BASE = """
from pathlib import Path
import sys
sys.path.insert(0,str(Path('tools').resolve()))
import install
from support import embed,ROOT,PAGE,PRESS,BASIC,digest,need
target=Path(sys.argv[1]);install.prepare(target,Path(sys.argv[2]),sys.argv[3]=='1',False)
q=target/'office/public/desk-tools';q.mkdir(exist_ok=True)
pages=embed((ROOT/PAGE).read_bytes(),'desk-tools-embedded');need(set(pages)=={'press','check'},'Tools')
for key,ref in [('press',PRESS),('check',BASIC)]:
 p=q/(key+'.html');p.write_text(pages[key]['srcdoc'],encoding='utf-8');need(digest(p)==ref,'Tool checksum')
"""


def need(cond, why):
    if not cond:
        raise ValueError(why)


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def run(cwd, *cmd, offline=False, heap=0):
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
    if offline:
        env.update(COMPOSER_DISABLE_NETWORK="1", npm_config_offline="true")
    if heap:
        env["NODE_OPTIONS"] = "--max-old-space-size=" + str(heap)
    sp.run(list(map(str, cmd)), check=True, cwd=cwd, env=env)


def check_pin(f, k):
    n, h = PINS[k]
    need(
        f is not None and not f.is_symlink() and f.is_file() and f.stat().st_size == n and sha(f) == h,
        "Missing or changed " + k + " ZIP. Supply the original file, not another archive or a folder.",
    )


def assemble(target, flow, desk, offline):
    check_pin(flow, "flow")
    check_pin(desk, "desk")
    with TemporaryDirectory(prefix=".axr-flow-", dir=target.parent) as scratch:
        with ZipFile(flow) as z:
            need(
                len(z.infolist()) == 220
                and z.testzip() is None
                and all(
                    n.startswith(FLOW + "/") and ".." not in PurePosixPath(n).parts and not i.is_dir()
                    for i in z.infolist()
                    for n in [i.filename]
                ),
                "Flow layout",
            )
            z.extractall(scratch)
        base = Path(scratch) / FLOW
        run(base, sys.executable, "-B", "tools/verify.py", "--exact", "--zip", flow.absolute())
        run(
            base,
            sys.executable,
            "-B",
            "-c",
            BUILD_BASE,
            target,
            desk.absolute(),
            int(offline),
            offline=offline,
        )
    link(target / "office")


def copy_layer(dst):
    # Only the actual runtime, rebuild and QA inputs. Never import a database or downloaded samples from a prior run.
    dst.mkdir(mode=0o700)
    for folder in ("assets", "module", "samples", "core", "client", "tests", "support", "tools"):
        for f in sorted((ROOT / folder).rglob("*")):
            rel = f.relative_to(ROOT)
            if any(x.startswith(".") or x == "__pycache__" for x in rel.parts):
                continue
            if not f.is_file():
                continue
            need(not f.is_symlink(), "Unexpected symlink")
            (dst / rel).parent.mkdir(exist_ok=True, parents=True)
            shutil.copyfile(f, dst / rel)
    for k in (
        "package.json",
        "package-lock.json",
        "requirements.txt",
        "docs/NOTICE.txt",
        "reports/ocr.json",
        "reports/device-ocr.json",
    ):
        (dst / k).parent.mkdir(exist_ok=True, parents=True)
        shutil.copyfile(ROOT / k, dst / k)
    for k in (
        "reports/build.json",
        "reports/components.json",
        "docs/archive.openapi.json",
        "README-AR.md",
    ):
        if (ROOT / k).is_file():
            shutil.copyfile(ROOT / k, dst / k)


def build(target, offline=False, browser_only=False):
    layer = target / "archive"
    copy_layer(layer)
    run(layer, "npm", "ci", "--no-audit", "--no-fund", "--ignore-scripts", offline=offline)
    with TemporaryDirectory(dir=target, prefix=".axr-") as temp:
        run(layer, "node", "--max-old-space-size=245", "tools/build.mjs", temp)
        for key in (PAGE, "components.json"):
            shutil.copyfile(Path(temp) / key, target / key)
        files = [target / PAGE, target / "components.json"]
        need(
            b"ActaNext.Matn.Archive.1" in files[0].read_bytes()
            and b"/api/v1/" not in files[0].read_bytes(),
            "Missing local adapter",
        )
        if not browser_only:
            home = target / "office"
            public = home / "public"
            run(home, "npm", "run", "build", offline=offline, heap=300)
            for key in ("archive.html", "archive.js"):
                f = public / key
                shutil.copyfile(Path(temp) / key, f)
                files.append(f)
            files.extend(sorted((public / "desk-tools").glob("*.html")))
            files.extend(f for f in sorted((public / "desk").rglob("*")) if f.is_file())
            for k in (
                "app/Services/ScanGate.php",
                "app/Services/Archive.php",
                "app/Services/Office.php",
                "bin/scan.php",
                "bin/verify-archive.php",
                "bin/archive-seed.php",
                "routes/api.php",
                "public/router.php",
            ):
                run(home, "php", "-l", k)
            need(
                b"/api/v1/" in (public / "archive.js").read_bytes()
                and b"ActaNext.Matn.Archive.1" not in (public / "archive.js").read_bytes()
                and any(
                    b"scan-room" in f.read_bytes() for f in (public / "desk/assets").glob("index-*.js")
                ),
                "Check server adapters",
            )
    return {f.relative_to(target).as_posix(): sha(f) for f in sorted(files)}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("target", type=Path)
    ap.add_argument("--flow", type=Path)
    ap.add_argument("--desk", type=Path)
    ap.add_argument("--browser-only", action="store_true")
    ap.add_argument("--offline", action="store_true")
    ap.add_argument("--compare", action="store_true")
    a = ap.parse_args()
    need(
        sys.version_info >= (3, 11) and __debug__ and not os.geteuid() == 0,
        "Use Python 3.11+ without -O as an unprivileged account.",
    )
    need(
        not a.target.is_symlink()
        and not a.target.exists()
        and a.target.parent.is_dir()
        and not a.target.resolve().is_relative_to(ROOT),
        "Use a NEW path outside the release.",
    )
    target = a.target.resolve()
    os.umask(0o077)
    if a.browser_only:
        target.mkdir(mode=0o700)
    else:
        assemble(target, a.flow, a.desk, a.offline)
    report = build(target, a.offline, a.browser_only)
    (target / "build.json").write_text(json.dumps(report, indent=2) + "\n", "utf-8")
    if a.compare:
        pinned = json.loads((ROOT / "reports/build.json").read_text("utf8"))
        need(
            (a.browser_only or report.keys() == pinned.keys())
            and all(v == pinned.get(k) for k, v in report.items()),
            "Unmatched output. Compare build.json and the pinned environment.",
        )
    print(
        "Done:",
        len(report),
        "generated outputs.",
        PAGE,
        "SHA-256",
        report[PAGE],
        "MATCH" if a.compare else "(comparison not requested)",
    )


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, sp.CalledProcessError) as e:
        sys.exit("STOP: " + str(e)[:195])
