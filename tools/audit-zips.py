#!/usr/bin/env python3
"""تدقيق أمني لأرشيفات التسليم (zip-slip، التشفير، الروابط الرمزية، القنابل المضغوطة).

يشغّل على كل *.zip في الجذر. رمز الخروج 1 عند أي عيب حرج.
  python3 tools/audit-zips.py          # تقرير
  python3 tools/audit-zips.py --quiet  # ملخّص فقط
"""
from __future__ import annotations

import argparse
import stat
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MAX_ENTRY = 100 * 2**20        # 100 MiB للملف الواحد
MAX_TOTAL = 2 * 2**30          # 2 GiB لمجموع الحزمة
MAX_RATIO = 200                # نسبة ضغط مشبوهة (قنبلة)
OK_METHODS = {0, 8, 12, 14}    # stored/deflate/bzip2/lzma


def audit(path: Path) -> tuple[list[str], list[str], dict]:
    errors: list[str] = []
    warnings: list[str] = []
    info = {"files": 0, "raw": 0, "packed": 0, "encrypted": 0, "links": 0}
    try:
        z = zipfile.ZipFile(path)
    except zipfile.BadZipFile:
        return [f"{path.name}: أرشيف تالف"], [], info

    seen: dict[str, str] = {}
    with z:
        for i in z.infolist():
            if i.is_dir():
                continue
            name = i.filename
            info["files"] += 1
            info["raw"] += i.file_size
            info["packed"] += i.compress_size

            low = name.lower()
            if name.startswith(("/", "\\")) or (len(name) > 1 and name[1] == ":"):
                errors.append(f"{path.name}: مسار مطلق {name!r}")
            if ".." in name.replace("\\", "/").split("/"):
                errors.append(f"{path.name}: zip-slip {name!r}")
            if "\\" in name:
                warnings.append(f"{path.name}: فاصل ويندوز {name!r}")
            if i.flag_bits & 0x1:
                info["encrypted"] += 1
                errors.append(f"{path.name}: عنصر مشفّر {name!r}")
            mode = (i.external_attr >> 16) & 0xFFFF
            if mode and stat.S_ISLNK(mode):
                info["links"] += 1
                errors.append(f"{path.name}: رابط رمزي {name!r}")
            if i.compress_type not in OK_METHODS:
                warnings.append(f"{path.name}: طريقة ضغط {i.compress_type} في {name!r}")
            if i.file_size > MAX_ENTRY:
                warnings.append(f"{path.name}: عنصر كبير {name!r} ({i.file_size/2**20:.0f} MiB)")
            if i.compress_size > 0 and i.file_size > 5 * 2**20 and i.file_size / i.compress_size > MAX_RATIO:
                warnings.append(f"{path.name}: نسبة ضغط مشبوهة {name!r} ({i.file_size / i.compress_size:.0f}×)")
            if low in seen:
                errors.append(f"{path.name}: اسم مكرّر {name!r}")
            seen[low] = name

    if info["raw"] > MAX_TOTAL:
        warnings.append(f"{path.name}: مجموع مفكوك كبير ({info['raw']/2**30:.1f} GiB)")
    if info["packed"] and info["raw"] > 20 * 2**20 and info["raw"] / info["packed"] > MAX_RATIO:
        warnings.append(f"{path.name}: الحزمة مضغوطة بشدة ({info['raw']/info['packed']:.0f}×)")
    return errors, warnings, info


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--quiet", action="store_true")
    a = ap.parse_args()

    zips = sorted(ROOT.glob("*.zip"))
    if not zips:
        print("لا توجد أرشيفات")
        return 0

    total_err = 0
    total_warn = 0
    rows = []
    for p in zips:
        err, warn, info = audit(p)
        total_err += len(err)
        total_warn += len(warn)
        rows.append((p.name, info, err, warn))
        if not a.quiet:
            flag = "✖" if err else ("⚠" if warn else "✔")
            print(f"  {flag} {p.name:38s} {info['files']:4d} ملفًا · "
                  f"{info['raw']/2**20:6.1f} MiB ← {info['packed']/2**20:5.1f} MiB")
            for e in err:
                print(f"      ✖ {e}")
            for w in warn:
                print(f"      ⚠ {w}")

    print(f"\nالنتيجة: {len(zips)} أرشيفًا · {sum(r[1]['files'] for r in rows)} ملفًا · "
          f"{total_err} عيبًا حرجًا · {total_warn} تنبيهًا")
    if total_err:
        print("  (حرج: مسارات مطلقة/zip-slip/تشفير/روابط رمزية/أسماء مكرّرة)", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
