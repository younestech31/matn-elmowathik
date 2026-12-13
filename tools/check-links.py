#!/usr/bin/env python3
"""فحص الروابط الداخلية في وثائق المستودع.

يستخرج روابط Markdown النسبية من الملفّات الوثائقية ويتحقّق من وجود هدفها.
الروابط الخارجية (http/https/mailto) والمراسي (#…) تُتجاهَل.

الاستعمال:
    python3 tools/check-links.py            # تقرير كامل
    python3 tools/check-links.py --quiet    # سطر نتيجة واحد
    python3 tools/check-links.py --strict   # تحذيرات ⇒ رمز 1

الرمز: 0 سليم · 1 رابط مكسور (أو تحذير مع --strict)
"""

from __future__ import annotations

import argparse
import re
import sys
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKIP_DIRS = {".git", "node_modules", "src", ".subversion", "dist", "vendor"}
TEXT_EXT = {".md", ".markdown"}
# روابط داخل حواشي الكود لا تُفحَص هنا (قد تكون أمثلة).
FENCE = re.compile(r"^```")
LINK = re.compile(r"(?<!\!)\[[^\]]*\]\(\s*<?([^)\s>]+)>?(?:\s+\"[^\"]*\")?\s*\)")


def nfc(s: str) -> str:
    return unicodedata.normalize("NFC", s)


def doc_files() -> list[Path]:
    out: list[Path] = []
    for p in sorted(ROOT.rglob("*.md")):
        if any(part in SKIP_DIRS for part in p.relative_to(ROOT).parts):
            continue
        out.append(p)
    return out


def strip_code(text: str) -> str:
    """يحذف الحواشي الكودية حتى لا تُقرأ أمثلة الروابط كأنها حقيقية."""
    lines, keep = text.splitlines(), True
    for line in lines:
        if FENCE.match(line):
            keep = not keep
            yield ""
            continue
        yield line if keep else ""


def targets(path: Path) -> list[tuple[int, str]]:
    text = nfc(path.read_text(encoding="utf-8", errors="replace"))
    found: list[tuple[int, str]] = []
    for lineno, line in enumerate(strip_code(text), start=1):
        for m in LINK.finditer(line):
            found.append((lineno, m.group(1).strip()))
    return found


def check(path: Path) -> list[tuple[int, str, str]]:
    broken: list[tuple[int, str, str]] = []
    for lineno, raw in targets(path):
        target = raw.split("#", 1)[0]
        if not target:
            continue  # مرساة داخلية
        low = target.lower()
        if low.startswith(("http://", "https://", "mailto:", "tel:", "ftp://")):
            continue
        if target.startswith("/"):
            broken.append((lineno, raw, "مسار مطلق غير مسموح"))
            continue
        if "{" in target or "$" in target:
            continue  # قالب/متغيّر
        dest = (path.parent / target).resolve()
        try:
            dest.relative_to(ROOT)
        except ValueError:
            broken.append((lineno, raw, "يشير خارج المستودع"))
            continue
        if not dest.exists():
            broken.append((lineno, raw, "الهدف غير موجود"))
    return broken


def main() -> int:
    ap = argparse.ArgumentParser(description="فحص الروابط الداخلية في الوثائق")
    ap.add_argument("--quiet", action="store_true", help="سطر نتيجة واحد")
    ap.add_argument("--strict", action="store_true", help="اعتبر أي عطل فشلًا")
    args = ap.parse_args()

    files = doc_files()
    total_links = 0
    problems: list[tuple[Path, int, str, str]] = []
    for f in files:
        links = targets(f)
        total_links += len(links)
        for lineno, raw, why in check(f):
            problems.append((f, lineno, raw, why))

    if not args.quiet:
        for f, lineno, raw, why in problems:
            rel = f.relative_to(ROOT)
            print(f"  \u2717 {rel}:{lineno} → {raw} ({why})")
        print()

    print(
        f"النتيجة: {len(files)} ملفًا · {total_links} رابطًا · "
        f"{len(problems)} رابطًا مكسورًا"
    )
    if problems:
        return 1
    return 0 if not args.strict else 0


if __name__ == "__main__":
    sys.exit(main())
