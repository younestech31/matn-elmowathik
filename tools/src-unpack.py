#!/usr/bin/env python3
"""فكّ مصادر حزم ActaNext/مَتْن إلى src/ لتصبح قابلة للمراجعة في Git.

المبدأ:
  • الحزم ZIP تبقى **مدخل البناء الرسمي** (بصماتها مثبّتة في assemble.py/verify.py).
  • src/ مرآة **نصّية** للمصادر: كود، مخططات، SQL، إعدادات، وثائق، اختبارات.
  • لا تُنسخ المخرجات المبنيّة (HTML/PDF/DOCX/XLSX/ZIP/الصور/الخطوط) ولا العيّنات.

الاستعمال:
  python3 tools/src-unpack.py            # إنشاء/تحديث src/
  python3 tools/src-unpack.py --check    # التحقّق من مطابقة src/ للحزم (بلا كتابة)
  python3 tools/src-unpack.py --list     # عرض الملفات التي ستُفكّ فقط
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
MANIFEST = SRC / "MANIFEST.json"

KITS = [
    "ActaNext-Matn-Desk.zip",
    "ActaNext-Matn-Finance.zip",
    "ActaNext-Matn-Press.zip",
    "ActaNext-Matn-Flow.zip",
    "ActaNext-Matn-Archive.zip",
    "ActaNext-Matn-Office.zip",
    "ActaNext-Matn-Studio.zip",
    "ActaNext-Matn-Design-Kit.zip",
    "Matn-Engineering-Kit.zip",
]

# امتدادات نصّية تُراجَع في Git
KEEP_EXT = {
    "py", "mjs", "cjs", "js", "ts", "mts", "vue", "php", "css", "scss",
    "html", "sql", "json", "jsonl", "md", "txt", "csv", "xml", "yml",
    "yaml", "sh", "ps1", "bat", "mmd", "svg", "toml", "ini", "lock",
    "gitignore", "prettierrc", "editorconfig", "htaccess",
}
# مسارات لا تُنسخ: عيّنات، تقارير، مخرجات بناء
DROP_PREFIX = (
    "examples/", "samples/", "reports/", "captures/",
    "public/desk/", "public/build/", "node_modules/", "vendor/",
)
MAX_BYTES = 512_000          # فوقه: ملف بيانات/أصل ثنائي لا يُراجَع في Git


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def keep(path: str, size: int) -> bool:
    low = path.lower()
    if not path or path.endswith("/"):
        return False
    if any(low.startswith(p) for p in DROP_PREFIX) or "/captures/" in low:
        return False
    if size > MAX_BYTES:
        return False
    name = low.rsplit("/", 1)[-1]
    ext = name.rsplit(".", 1)[-1] if "." in name else ""
    if low.count("/") == 0 and ext == "html":      # أغلفة مبنيّة في جذر الحزمة
        return False
    return ext in KEEP_EXT


def top_dir(kit_path: Path) -> str:
    """اسم المجلد الجذري داخل الحزمة (قد يختلف عن اسم الملف)."""
    with ZipFile(kit_path) as z:
        for info in z.infolist():
            if not info.is_dir():
                return info.filename.split("/")[0]
    raise SystemExit(f"حزمة فارغة: {kit_path.name}")


def scan(kit_path: Path):
    """يعيد {rel_path: (sha256, size)} لما يجب فكّه، وإحصاء ما استُثني."""
    out, dropped, drop_bytes = {}, 0, 0
    with ZipFile(kit_path) as z:
        top = top_dir(kit_path)
        for info in z.infolist():
            if info.is_dir():
                continue
            parts = info.filename.split("/")
            if len(parts) < 2 or parts[0] != top:
                raise SystemExit(f"بنية غير متوقّعة في {kit_path.name}: {info.filename}")
            rel = "/".join(parts[1:])
            if keep(rel, info.file_size):
                out[rel] = (digest(z.read(info)), info.file_size)
            else:
                dropped += 1
                drop_bytes += info.file_size
    return out, dropped, drop_bytes


def build() -> int:
    SRC.mkdir(exist_ok=True)
    manifest = {
        "note": "مرآة نصّية للمصادر. مدخل البناء الرسمي هو حزم ZIP في جذر المستودع.",
        "generator": "tools/src-unpack.py",
        "policy": {
            "keep_ext": sorted(KEEP_EXT),
            "drop_prefix": list(DROP_PREFIX),
            "max_bytes": MAX_BYTES,
        },
        "kits": [],
    }
    total = 0
    for name in KITS:
        path = ROOT / name
        if not path.exists():
            raise SystemExit(f"الحزمة مفقودة: {name}")
        entries, dropped, drop_bytes = scan(path)
        top = top_dir(path)
        target = SRC / top
        if target.exists():
            for old in sorted(target.rglob("*"), reverse=True):
                if old.is_file():
                    old.unlink()
                elif not any(old.iterdir()):
                    old.rmdir()
        with ZipFile(path) as z:
            for rel in sorted(entries):
                dest = target / rel
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(z.read(f"{top}/{rel}"))
                total += 1
        manifest["kits"].append({
            "file": name,
            "sha256": digest(path.read_bytes()),
            "root": top,
            "entries": {rel: {"sha256": sha, "size": size} for rel, (sha, size) in sorted(entries.items())},
            "entry_count": len(entries),
            "dropped_count": dropped,
            "dropped_bytes": drop_bytes,
        })
        print(f"  {top:28s} {len(entries):4d} ملفًا  (استُثني {dropped:4d} · {drop_bytes/2**20:5.1f} MiB)")
    MANIFEST.write_text(json.dumps(manifest, indent=1, ensure_ascii=False) + "\n", "utf8")
    print(f"OK src/ · {total} ملفًا · بيان: {MANIFEST.relative_to(ROOT)}")
    return 0


def tracked() -> set[str] | None:
    """ملفات src/ المتتبَّعة في Git (إن كان المجلد مستودعًا)."""
    try:
        import subprocess
        out = subprocess.run(
            ["git", "ls-files", "-z", "src"],
            cwd=ROOT, capture_output=True, check=True,
        ).stdout
    except Exception:
        return None
    return {p.decode("utf8", "replace") for p in out.split(b"\0") if p}


def check() -> int:
    if not MANIFEST.exists():
        print("لا يوجد src/MANIFEST.json — شغّل tools/src-unpack.py أولًا", file=sys.stderr)
        return 2
    manifest = json.loads(MANIFEST.read_text("utf8"))
    problems, n = [], 0
    listed = set()
    in_git = tracked()
    for kit in manifest["kits"]:
        kit_path = ROOT / kit["file"]
        if not kit_path.exists():
            problems.append(f"حزمة مفقودة: {kit['file']}")
            continue
        if digest(kit_path.read_bytes()) != kit["sha256"]:
            problems.append(f"بصمة الحزمة تغيّرت: {kit['file']}")
        fresh, _, _ = scan(kit_path)
        if set(fresh) != set(kit["entries"]):
            added = sorted(set(fresh) - set(kit["entries"]))[:5]
            gone = sorted(set(kit["entries"]) - set(fresh))[:5]
            problems.append(f"{kit['file']}: قائمة الملفات تغيّرت (+{added} −{gone})")
        root = kit.get("root", Path(kit["file"]).stem)
        base = SRC / root
        for rel, meta in kit["entries"].items():
            listed.add(f"{root}/{rel}")
            f = base / rel
            if not f.exists():
                problems.append(f"ناقص: {f.relative_to(ROOT)}")
                continue
            if in_git is not None and f.relative_to(ROOT).as_posix() not in in_git:
                problems.append(f"غير متتبَّع في Git (مُهمَل بـ.gitignore؟): {f.relative_to(ROOT)}")
            if digest(f.read_bytes()) != meta["sha256"]:
                problems.append(f"معدَّل: {f.relative_to(ROOT)}")
            elif kit_path.exists() and fresh.get(rel, (None,))[0] != meta["sha256"]:
                problems.append(f"مخالف للحزمة: {f.relative_to(ROOT)}")
            n += 1
    if SRC.exists():
        for f in sorted(SRC.rglob("*")):
            if not f.is_file():
                continue
            rel = f.relative_to(SRC).as_posix()
            if rel in ("MANIFEST.json", "README-AR.md"):
                continue
            if rel not in listed:
                problems.append(f"زائد عن الحزم: src/{rel}")
    if problems:
        print(f"✖ {len(problems)} مشكلة في src/:", file=sys.stderr)
        for p in problems[:40]:
            print("   " + p, file=sys.stderr)
        if len(problems) > 40:
            print(f"   … و{len(problems)-40} أخرى", file=sys.stderr)
        return 1
    print(f"✔ src/ مطابق للحزم · {n} ملفًا · {len(manifest['kits'])} حزمة")
    return 0


def listing() -> int:
    for name in KITS:
        path = ROOT / name
        entries, dropped, drop_bytes = scan(path)
        print(f"{name}: {len(entries)} ملفًا (استُثني {dropped} · {drop_bytes/2**20:.1f} MiB)")
        for rel in sorted(entries):
            print("   " + rel)
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--list", action="store_true")
    a = ap.parse_args()
    if a.list:
        return listing()
    if a.check:
        return check()
    return build()


if __name__ == "__main__":
    sys.exit(main())
