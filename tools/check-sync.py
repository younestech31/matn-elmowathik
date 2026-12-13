#!/usr/bin/env python3
"""فحص انحراف بين مخرجات جذر المستودع ونسخها داخل الحزم.

الجذر = سطح توزيع (ما ينزّله المستخدم مباشرة)، والحزم = المصدر.
أي اختلاف في البايتات بين الاثنين يعني نسختين متعارضتين من نفس الملف — أخطر
مشكلة في هذا المستودع (docs/REVIEW-AR.md P1-1).

المخرجات:
  0  كل ما له نظير داخل الحزم مطابق بايتًا
  1  يوجد اختلاف (انحراف) — يجب إعادة البناء أو توضيح المصدر الصحيح
"""
from __future__ import annotations

import hashlib
import os
import sys
import zipfile
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXTS = (".html", ".pdf", ".zip", ".xlsx", ".docx")
# ملفات إدارة/بيانات وصفية لا تُقارن بالحزم
SKIP = {"README.md", ".gitignore", "SHA256SUMS"}


def digest_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def index_kits():
    """يعيد (sha → موقع، basename → [sha]) لكل ما في الحزم."""
    by_sha: dict[str, str] = {}
    by_name: dict[str, set[str]] = defaultdict(set)
    for kit in sorted(ROOT.glob("*.zip")):
        try:
            zf = zipfile.ZipFile(kit)
        except zipfile.BadZipFile:
            print(f"✖ حزمة تالفة: {kit.name}", file=sys.stderr)
            continue
        for name in zf.namelist():
            if name.endswith("/"):
                continue
            base = name.rsplit("/", 1)[-1]
            if base.endswith(".zip") and base.startswith(kit.stem[:12]):
                continue  # الحزم لا تحتوي نفسها
            try:
                sha = digest_bytes(zf.read(name))
            except (RuntimeError, zipfile.BadZipFile):
                continue
            by_sha.setdefault(sha, f"{kit.name}::{name}")
            by_name[base].add(sha)
    return by_sha, by_name


def main() -> int:
    by_sha, by_name = index_kits()
    root_files = sorted(
        p for p in ROOT.iterdir()
        if p.is_file() and p.suffix.lower() in EXTS and p.name not in SKIP
    )
    match, drift, absent = [], [], []
    for f in root_files:
        if f.suffix == ".zip":           # الحزم نفسها مدخلات لا مخرجات
            continue
        sha = digest_bytes(f.read_bytes())
        if sha in by_sha:
            match.append((f.name, by_sha[sha]))
            continue
        same_name = by_name.get(f.name, set())
        if same_name:
            drift.append((f.name, sha[:12], sorted(s[:12] for s in same_name)))
        else:
            absent.append(f.name)

    print(f"فحص المزامنة: {len(match)+len(drift)+len(absent)} مخرجًا في الجذر")
    print(f"  ✔ مطابق داخل الحزم: {len(match)}")
    print(f"  • بلا نظير (تسليم مستقل): {len(absent)}")
    for n in absent:
        print(f"      {n}")
    if drift:
        print(f"  ✖ انحراف: {len(drift)}")
        for name, sha, cand in drift:
            print(f"      {name}  (sha {sha}…)")
            for csha in cand:
                print(f"         نسخة الحزمة: sha {csha}…")
        print("  أعد البناء أو وحّد النسختين قبل التسليم.")
        return 1
    print("  ✔ لا انحراف بين الجذر والحزم")
    return 0


if __name__ == "__main__":
    sys.exit(main())
