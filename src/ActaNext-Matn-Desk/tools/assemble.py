#!/usr/bin/env python3
"""Build a new synthetic Desk lab from the two packaged, verified baselines. Linux/WSL2.
Never point this at a running office or use an existing target. No network during use, only
during dependency installation. --offline requires the appropriate local installer caches.
"""

from pathlib import Path, PurePosixPath
from zipfile import ZipFile
from hashlib import sha256
import argparse
import json
import os
import shutil
import subprocess as sp
import sys

ROOT = Path(__file__).resolve().parents[1]
KITS = {
    "office": (
        "Finance",
        "e3116b19fa8f12fe394e1e1e7faad69d7540e6f1f7758cc71ca4b88e27bd225f",
    ),
    "press": (
        "Press",
        "724d1dde0ddb5508a8dbf2518f97e53f9cb6a4a87e6bc993f8251a069376b7c1",
    ),
}


def need(v, msg):
    if not v:
        raise ValueError(msg)


def sha(p):
    return sha256(p.read_bytes()).hexdigest()


def kit(name):
    return ROOT / "kits" / ("ActaNext-Matn-" + KITS[name][0] + ".zip")


def extract(target):
    for name, (label, digest) in KITS.items():
        src = kit(name)
        need(sha(src) == digest, "Wrong baseline: " + label)
        with ZipFile(src) as z:
            need(z.testzip() is None, "Archive integrity: " + label)
            for key in z.namelist():
                path = PurePosixPath(key)
                need(
                    not path.is_absolute()
                    and ".." not in path.parts
                    and len(path.parts) > 1
                    and path.parts[0] == src.stem
                    and key == str(path),
                    "Published path",
                )
                dest = target / name / str(PurePosixPath(*path.parts[1:]))
                dest.parent.mkdir(exist_ok=True, parents=True)
                with dest.open("xb") as out:
                    out.write(z.read(key))
                if dest.suffix == ".sh":
                    dest.chmod(0o700)
        argv = [sys.executable, "tools/verify.py", "--exact"]
        if name == "press":
            argv += ["--finance", str(kit("office"))]
        sp.run(argv, cwd=target / name, check=True)


def edit(path, old, new, count=1):
    t = path.read_text("utf8")
    need(t.count(old) == count, "Update the integration for " + path.name)
    path.write_text(t.replace(old, new), "utf8")


def apply(target):
    overlay = ROOT / "overlay"
    office = target / "office"
    press = target / "press"
    for name in KITS:
        for path in (overlay / name).rglob("*"):
            if path.is_file() and path.suffix in (
                ".js",
                ".vue",
                ".mjs",
                ".php",
                ".css",
                ".py",
            ):
                dest = target / name / path.relative_to(overlay / name)
                dest.parent.mkdir(exist_ok=True, parents=True)
                shutil.copyfile(path, dest)
    for test in (ROOT / "tests").glob("desk_*.py"):
        shutil.copyfile(test, office / "tests" / test.name)
    for p in [office / "web/check", press / "web"]:
        shutil.copyfile(overlay / "inbox.js", p / "inbox.js")
    for path in ["web/portable/adapter.js", "tests/portable.py", "tests/studio_ui.py"]:
        original = office / path
        if "ActaNext.Matn.Desk.1" not in original.read_text("utf8"):
            edit(original, "ActaNext.Matn.training.4", "ActaNext.Matn.Desk.1")
            if path.endswith(".js"):
                edit(original, "ax.local.v04.character", "ax.desk.v1.character", 2)
    # Only the memory-intensive Playwright transport changes. Each test still
    # opens the exact bundled page under sandbox=allow-scripts after completing
    # every standalone assertion. Release the obsolete editor before this phase.
    for file in ("portable.py", "studio_ui.py", "finance_ui.py"):
        test = office / "tests" / file
        if "from desk_frame import put" in test.read_text("utf8"):
            continue
        if file == "portable.py":
            old = """    f.locator("iframe").evaluate(
        "(e,html)=>e.srcdoc=html", app.read_text(encoding="utf-8")
    )"""
            new = """    from desk_frame import put
    put(f, app.read_text(encoding="utf-8"))"""
            start = "    f = ctx.new_page()"
        else:
            old = """        shell.locator("iframe").evaluate(
            "(f,h)=>f.srcdoc=h", (root / "ActaNext-Finance-AR.html").read_text()
        )"""
            new = """        from desk_frame import put
        put(shell, (root / "ActaNext-Finance-AR.html").read_text())"""
            start = "        shell = ctx.new_page()"
        edit(test, start, start[: len(start) - len(start.lstrip())] + 'p.goto("about:blank")\n' + start)
        edit(test, old, new)
    check = office / "tools/check-build.mjs"
    if "connect-src 'none'" not in check.read_text("utf8"):
        edit(
            check,
            "default-src 'none';img-src",
            "default-src 'none';connect-src 'none';object-src 'none';img-src",
        )
    # Switch to the compact press header *before* the 684-pixel natural width
    # of its contents. No clipping or horizontal scroll as an error workaround.
    css = press / "web/base.css"
    if "@media (max-width: 700px)" not in css.read_text("utf8"):
        edit(css, "@media (max-width: 678px)", "@media (max-width: 700px)")
    # These two files now describe the baseline, not the assembled, different UI.
    for d in (press, office):
        if (d / "SHA256SUMS").exists():
            (d / "SHA256SUMS").rename(d / "BASE-SHA256SUMS")
            (d / "tools/verify.py").rename(d / "tools/verify-baseline.py")
            (d / "README-AR.md").rename(d / "BASE-README-AR.md")
            (d / "README-AR.md").write_text(
                "مجلد بناء مولّد لا يُستعمل كإصدار مستقل. ملفات BASE للإصدار الأصلي قبل الربط فقط. استخدم تعليمات حزمة المكتب المتكامل واختبر على بيانات مصطنعة.\n",
                "utf8",
            )


def run(home, env, *cmd):
    sp.run(list(map(str, cmd)), cwd=home, check=True, env=env)


def install(target, offline, browser_only):
    env = os.environ.copy()
    if offline:
        env.update(COMPOSER_DISABLE_NETWORK="1", npm_config_offline="true")
    office = target / "office"
    for p in (target / "press", office):
        run(p, env, "npm", "ci", "--ignore-scripts", "--no-audit", "--no-fund")
    if not browser_only:
        run(
            office,
            env,
            "composer",
            "install",
            "--no-interaction",
            "--prefer-dist",
            "--no-dev",
            "--no-plugins",
            "--no-scripts",
            "--no-progress",
            "-o",
        )


def render(target):
    office = target / "office"
    press = target / "press"
    env = os.environ.copy()
    dest = office / "public/desk-tools"
    dest.mkdir(exist_ok=True, parents=True)
    run(press, env, "node", "tools/build.mjs", dest / "press.html")
    run(office, env, "node", "tools/check-build.mjs", dest / "check.html")
    shutil.copyfile(dest / "check.html", office / "ActaNext-Check-AR.html")
    shutil.copyfile(dest / "press.html", press / "ActaNext-Press-AR.html")
    run(office, env, "npm", "run", "build")
    run(office, env, "npm", "run", "portable")
    portable = office / "ActaNext-Finance-AR.html"
    copy = target / "ActaNext-Desk-AR.html"
    shutil.copyfile(portable, copy)
    js = next((office / "public/desk/assets").glob("index-*.js"))
    data = js.read_bytes()
    need(
        b"/desk-tools/" in data
        and len(data) < 1_600_000
        and b"/desk-tools/" not in copy.read_bytes()
        and 3_000_000 < copy.stat().st_size < 7_000_000,
        "Incorrect workspace build",
    )
    files = sorted(
        [
            copy,
            portable,
            press / "ActaNext-Press-AR.html",
            office / "ActaNext-Check-AR.html",
            *dest.glob("*.html"),
            *(p for p in (office / "public/desk").rglob("*") if p.is_file()),
        ]
    )
    report = {p.relative_to(target).as_posix(): sha(p) for p in files}
    (target / "outputs.json").write_text(json.dumps(report, indent=2) + "\n", "utf8")
    print("Built", copy, "SHA-256", sha(copy), flush=True)
    return report


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("target", type=Path, help="New lab directory outside the release")
    ap.add_argument("--offline", action="store_true")
    ap.add_argument(
        "--browser-only",
        action="store_true",
        help="Omit PHP packages; produce the standalone simulator, no shared server",
    )
    ap.add_argument("--compare", action="store_true", help="Require the byte-exact reference build")
    args = ap.parse_args()
    path = args.target.absolute()
    need(
        not path.exists() and not path.is_symlink() and path.parent.is_dir(),
        "Choose a new path with an existing parent",
    )
    target = path.resolve()
    need(not target.is_relative_to(ROOT), "Choose a path outside this release")
    os.umask(0o077)
    target.mkdir(mode=0o700)
    extract(target)
    apply(target)
    install(target, args.offline, args.browser_only)
    record = render(target)
    if args.compare:
        need(
            record == json.loads((ROOT / "reports/outputs.json").read_text("utf8"))
            and (target / "ActaNext-Desk-AR.html").read_bytes()
            == (ROOT / "ActaNext-Desk-AR.html").read_bytes(),
            "Build differs from published assets. Check tool versions.",
        )
        print("PASS all integrated release assets match")
    if not args.browser_only:
        print(
            "Next: cd into",
            target / "office",
            "and run python tools/lab.py demo --port 8092",
        )


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, sp.CalledProcessError) as exc:
        sys.exit("STOP: " + str(exc)[:320])
