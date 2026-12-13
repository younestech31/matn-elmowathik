#!/usr/bin/env python3
"""Rebuild font and third-party acknowledgements after npm ci."""

from pathlib import Path
import json

base = Path(__file__).resolve().parents[1]
known = {}
for kind in ("amiri", "ibmplexsansarabic"):
    known[(base / f"assets/fonts/{kind}-OFL.txt").read_text().strip()] = [
        kind + " / unmodified TTF files"
    ]
for kind in ("HarfBuzz", "Unicode"):
    known[(base / f"docs/{kind}-COPYING.txt").read_text().strip()] = [kind]
for rel, info in json.loads((base / "package-lock.json").read_text())["packages"].items():
    if not rel or info.get("dev") or info.get("optional"):
        continue
    names = [
        p
        for p in (base / rel).iterdir()
        if p.is_file()
        and p.name.lower()
        in {
            "license",
            "license.txt",
            "license.md",
            "license-mit",
            "licence",
            "copyright",
            "licence.txt",
        }
    ]
    if not names:
        raise ValueError("Check bundled license for " + rel)
    for p in sorted(names):
        known.setdefault(p.read_text().strip(), []).append(
            rel.split("node_modules/")[-1] + " " + info["version"] + " · " + info.get("license", "")
        )
(base / "docs/THIRD_PARTY.txt").write_text(
    "ActaNext Matn Press | Fonts and client runtime tree. Not every library is necessarily in the final bundle. The embedded sRGB profile was generated with Little CMS 2. Tools for external validation are not shipped.\n\n"
    + "\n\n".join(", ".join(lst) + "\n\n" + s for s, lst in known.items())
    + "\n"
)
