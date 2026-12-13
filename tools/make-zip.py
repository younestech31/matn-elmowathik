#!/usr/bin/env python3
"""بناء أرشيف zip قابل لإعادة الإنتاج (بايتًا ببايت).

الاختلاف عن `zip` أو `zipfile.write`: يُثبِّت زمن كل مُدخل وأذوناته وترتيبه،
فلا تتغيّر بصمة الأرشيف بتغيّر وقت البناء أو الجهاز.

الاستعمال:
    python3 tools/make-zip.py <مجلد> <out.zip>

الرمز: 0 نجاح · 1 خطأ
"""

from __future__ import annotations

import sys
import zipfile
from pathlib import Path

EPOCH = (1980, 1, 1, 0, 0, 0)  # أصغر زمن يقبله صيغة zip
MODE_FILE = 0o100644 << 16
MODE_EXEC = 0o100755 << 16
EXEC_EXT = {".sh", ".bat", ".ps1", ".cmd", ".py"}


def build(src: Path, out: Path) -> int:
    if not src.is_dir():
        print(f"✖ ليس مجلدًا: {src}", file=sys.stderr)
        return 1
    base = src.parent
    files = sorted(p for p in src.rglob("*") if p.is_file())
    if not files:
        print("✖ المجلد فارغ", file=sys.stderr)
        return 1
    out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for p in files:
            info = zipfile.ZipInfo(str(p.relative_to(base)).replace("\\", "/"), EPOCH)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = MODE_EXEC if p.suffix.lower() in EXEC_EXT else MODE_FILE
            info.create_system = 3  # Unix — يحفظ الأذونات أعلاه
            z.writestr(info, p.read_bytes(), compresslevel=9)
    return 0


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print("الاستعمال: make-zip.py <مجلد> <out.zip>", file=sys.stderr)
        return 1
    return build(Path(argv[1]), Path(argv[2]))


if __name__ == "__main__":
    sys.exit(main(sys.argv))
