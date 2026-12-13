#!/usr/bin/env python3
"""Assemble an independent Flow training lab from the exact Desk 01 ZIP (Linux, unprivileged account)."""

from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory
from hashlib import sha256
from zipfile import ZipFile
import json, os, sys, shutil, argparse, subprocess as sp, importlib.util
from link import ROOT, require, copy, patch
from support import CHECK, shells

DESK = "ActaNext-Matn-Desk"
ANCHOR = "1601defe433310d116a212bdd51c6529ea5688bb2a596546436761ada45a30c6"
PAGE = "ActaNext-Flow-AR.html"


def sha(p):
    return sha256(p.read_bytes()).hexdigest()


def load(base):
    spec = importlib.util.spec_from_file_location("desk", base / "tools/assemble.py")
    desk = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(desk)
    return desk


def prepare(target, kit, offline=False, device=False):
    require(
        not kit.is_symlink() and kit.is_file() and kit.stat().st_size == 31451898 and sha(kit) == ANCHOR,
        "Supply the original Desk 01 ZIP. See README-AR.md.",
    )
    require(
        not target.exists()
        and not target.is_symlink()
        and target.parent.is_dir()
        and not target.resolve().is_relative_to(ROOT),
        "Choose a fresh lab directory outside this project.",
    )
    target = target.resolve()
    os.umask(0o077)
    target.mkdir(mode=0o700)
    with TemporaryDirectory(dir=target, prefix="desk-base-") as temp:
        with ZipFile(kit) as z:
            require(
                z.testzip() is None
                and len(z.namelist()) == 241
                and all(
                    n.startswith(DESK + "/") and ".." not in PurePosixPath(n).parts for n in z.namelist()
                ),
                "Base ZIP",
            )
            z.extractall(temp)
        base = Path(temp) / DESK
        sp.run(
            [sys.executable, "-B", "tools/verify.py", "--exact", "--zip", str(kit.absolute())],
            cwd=base,
            check=True,
        )
        desk = load(base)
        desk.extract(target)
        desk.apply(target)
        copy(target)
        patch(target)
        desk.install(target, offline, device)


def render(target):
    home = target / "office"
    press = target / "press"
    dest = home / "public/desk-tools"
    dest.mkdir(exist_ok=True, parents=True)
    for title, root, script in [
        ("press", press, "tools/build.mjs"),
        ("check", home, "tools/check-build.mjs"),
    ]:
        sp.run(["node", script, str(dest / (title + ".html"))], cwd=root, check=True)
        shutil.copyfile(dest / (title + ".html"), root / ("ActaNext-" + title.title() + "-AR.html"))
    sp.run(["npm", "run", "build"], cwd=home, check=True)
    sp.run(["node", "--max-old-space-size=315", "tools/portable.mjs"], cwd=home, check=True)
    generated = home / "ActaNext-Finance-AR.html"
    copy = target / PAGE
    shutil.copyfile(generated, copy)
    data = copy.read_bytes()
    js = next((home / "public/desk/assets").glob("index-*.js")).read_bytes()
    require(
        b"/desk-tools/" in js
        and b"/desk-tools/" not in data
        and b"/api/v1/" not in data
        and b"ActaNext.Matn.Flow.1" in data
        and b"AXL-FILE/1" in data
        and b"AXL-FILE/1" in js,
        "Wrong shells",
    )
    # Do not select examples from a live lab. They are the fixed training
    # captures distributed with this edition, never an input from the user.
    with TemporaryDirectory(dir=target, prefix="view-") as temp:
        view = Path(temp) / CHECK
        sp.run(
            [
                "node",
                "--max-old-space-size=268",
                "tools/flow-review.mjs",
                str(ROOT / "reports/captures"),
                str(view),
            ],
            cwd=home,
            check=True,
        )
        shutil.copyfile(view, target / CHECK)
    files = [
        copy,
        target / CHECK,
        home / "ActaNext-Check-AR.html",
        press / "ActaNext-Press-AR.html",
        *dest.glob("*.html"),
        *(f for f in (home / "public/desk").rglob("*") if f.is_file()),
    ]
    r = {f.relative_to(target).as_posix(): sha(f) for f in sorted(files)}
    require(
        r["office/ActaNext-Check-AR.html"]
        == r["office/public/desk-tools/check.html"]
        == "022278e5317522d5eb76476e4f0b5d0cc461467f83b85c2a5fa8bf84b7b9511c"
        and r["press/ActaNext-Press-AR.html"]
        == r["office/public/desk-tools/press.html"]
        == "5353e932052d4532ad62c35c892b0c4b74aeb00a38d5d9ce4758c8d46f635e46",
        "Changed tool pages",
    )
    (target / "outputs.json").write_text(json.dumps(r, indent=2) + "\n", "utf8")
    shells(target, True)
    print("Flow portable SHA-256", r[PAGE])
    return r


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("target", type=Path)
    p.add_argument("--desk", type=Path, required=True)
    p.add_argument("--offline", action="store_true")
    p.add_argument("--browser-only", action="store_true")
    p.add_argument("--compare", action="store_true")
    a = p.parse_args()
    target = a.target.absolute()
    prepare(target, a.desk.absolute(), a.offline, a.browser_only)
    r = render(target.resolve())
    if a.compare:
        require(
            r == json.loads((ROOT / "reports/outputs.json").read_text())
            and sha(ROOT / PAGE) == r[PAGE]
            and sha(ROOT / CHECK) == r[CHECK],
            "Different integrated build",
        )
        print("PASS exact Flow build")
    if not a.browser_only:
        print("Next: cd", target / "office", "&& python3 tools/lab.py demo")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, sp.CalledProcessError) as e:
        sys.exit("STOP: " + str(e)[:300])
