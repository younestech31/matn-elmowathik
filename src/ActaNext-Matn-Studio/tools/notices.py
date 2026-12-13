"""Bundle locally supplied font and runtime notices. Refresh when updating packages."""

from pathlib import Path
import json

root = Path(__file__).resolve().parents[1]
licenses = {}
for f in ["amiri-OFL.txt", "ibmplexsansarabic-OFL.txt"]:
    licenses[(root / "web/fonts" / f).read_text().strip()] = [f]
for path, info in json.loads((root / "package-lock.json").read_text())["packages"].items():
    if not path or info.get("dev") or info.get("optional"):
        continue
    package = root / path
    names = [
        f
        for f in package.glob("*")
        if f.name.lower()
        in [
            "license",
            "license.txt",
            "license.md",
            "license-mit",
            "licence",
            "copyright",
            "licence.txt",
        ]
    ]
    key = path.split("node_modules/")[-1] + " " + info["version"] + " · " + info.get("license", "")
    if not names:
        print("Check bundled notice:", key)
        continue
    for file in sorted(names):
        licenses.setdefault(file.read_text(errors="replace").strip(), []).append(key)
(root / "docs/THIRD_PARTY_NOTICES.txt").write_text(
    "Third-party notices | fonts and JavaScript runtime dependency tree. Not every library is used in every build.\n\n"
    + "\n\n".join(" — ".join(v) + "\n\n" + k for k, v in licenses.items())
    + "\n"
)
