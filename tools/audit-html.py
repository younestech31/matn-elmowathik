#!/usr/bin/env python3
"""تدقيق تطبيقات HTML المحمولة: CSP، الاتصال الشبكي، RTL، العنوان، معرّفات مكرّرة.

يفحص ملفات *.html في الجذر (مخرجات التسليم). لا يعدّل شيئًا.
  python3 tools/audit-html.py           # تقرير مفصّل
  python3 tools/audit-html.py --quiet   # جدول فقط
رمز الخروج 1 عند أي عيب حرج (CSP مفقود/غير صارم، مورد شبكي، لا lang/dir، لا title).
"""
from __future__ import annotations

import argparse
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

RE_CSP = re.compile(r'<meta[^>]+http-equiv=["\']Content-Security-Policy["\'][^>]*>', re.I)
RE_CSP_CONTENT = re.compile(r'content="([^"]*)"|content=\'([^\']*)\'', re.I)
RE_LANG = re.compile(r'<html[^>]*\blang=["\']([^"\']+)["\']', re.I)
RE_DIR = re.compile(r'<html[^>]*\bdir=["\']([^"\']+)["\']', re.I)
RE_TITLE = re.compile(r'<title[^>]*>(.*?)</title>', re.I | re.S)
RE_DESC = re.compile(r'<meta[^>]+name=["\']description["\'][^>]*content=["\']([^"\']*)["\']', re.I)
RE_VIEWPORT = re.compile(r'<meta[^>]+name=["\']viewport["\']', re.I)
RE_ID = re.compile(r'\sid="([^"]+)"')
RE_ARIA = re.compile(r'\saria-[a-z]+="')
RE_INLINE_HANDLER = re.compile(r'\son(?:click|change|input|submit|load|error|focus|blur)\s*=', re.I)
RE_NET_TAG = re.compile(
    r'<(?:script|img|link|iframe|source|video|audio|embed|object)\b[^>]*?\b(?:src|href)\s*=\s*["\']\s*(?:https?:)?//',
    re.I,
)
RE_NET_OTHER = [
    (re.compile(r'@import\s+(?:url\()?\s*["\']?\s*(?:https?:)?//', re.I), "CSS @import خارجي"),
    (re.compile(r'url\(\s*["\']?\s*(?:https?:)?//', re.I), "CSS url() خارجي"),
    (re.compile(r'fetch\(\s*["\'](?:https?:)?//', re.I), "fetch مطلق"),
    (re.compile(r'XMLHttpRequest[^;]{0,80}open\(\s*["\'](?:GET|POST)["\']\s*,\s*["\'](?:https?:)?//', re.I), "XHR مطلق"),
    (re.compile(r'<meta[^>]+http-equiv=["\']refresh["\']', re.I), "meta refresh"),
]
RE_TARGET_BLANK = re.compile(r'<a\b[^>]*target=["\']_blank["\'][^>]*>', re.I)
RE_NOOPENER = re.compile(r'rel=["\'][^"\']*noopener', re.I)
RE_IFRAME = re.compile(r'<iframe\b[^>]*>', re.I)
RE_SANDBOX = re.compile(r'\bsandbox\s*=', re.I)

SIZE_WARN = 6 * 2**20
DUP_ID_WARN = 1


def audit(path: Path) -> tuple[list[str], list[str], dict]:
    text = path.read_text("utf8", errors="replace")
    size = path.stat().st_size
    hard: list[str] = []
    soft: list[str] = []

    m = RE_CSP.search(text)
    if not m:
        hard.append("لا توجد سياسة CSP")
        csp = ""
    else:
        c = RE_CSP_CONTENT.search(m.group(0))
        csp = (c.group(1) or c.group(2)) if c else ""
        if "default-src 'none'" not in csp:
            hard.append("CSP لا تبدأ بـ default-src 'none'")
        if "connect-src 'none'" not in csp:
            # يسقط على default-src 'none' ⇒ آمن، لكن التصريح الصريح أوضح للمراجع
            soft.append("connect-src غير مصرَّح به صراحةً (يسقط على default-src 'none')")

    lang = RE_LANG.search(text)
    d = RE_DIR.search(text)
    if not lang or not lang.group(1).strip():
        hard.append("لا يوجد lang على <html>")
    if not d or d.group(1).lower() not in ("rtl", "ltr"):
        hard.append("لا يوجد dir صالح على <html>")

    title = RE_TITLE.search(text)
    if not title or not title.group(1).strip():
        hard.append("لا يوجد <title>")
    desc = RE_DESC.search(text)
    if not desc or not desc.group(1).strip():
        soft.append("لا يوجد meta description")
    if not RE_VIEWPORT.search(text):
        soft.append("لا يوجد meta viewport")

    if RE_NET_TAG.search(text):
        hard.append("مرجع شبكي في وسم (script/img/link/iframe…)")
    for rx, label in RE_NET_OTHER:
        if rx.search(text):
            hard.append(label)

    ids = RE_ID.findall(text)
    dups = [k for k, v in Counter(ids).items() if v > 1]
    if len(dups) > DUP_ID_WARN:
        soft.append(f"{len(dups)} معرّفًا مكرّرًا (أولها: {', '.join(dups[:3])})")

    handlers = len(RE_INLINE_HANDLER.findall(text))
    if handlers > 200:
        soft.append(f"{handlers} معالج حدث مضمّن")

    blanks = RE_TARGET_BLANK.findall(text)
    if blanks:
        without = [b for b in blanks if not RE_NOOPENER.search(b)]
        if without:
            soft.append(f"{len(without)} رابط _blank بلا rel=noopener")

    frames = RE_IFRAME.findall(text)
    if frames:
        unsafe = [f for f in frames if not RE_SANDBOX.search(f)]
        if unsafe:
            soft.append(f"{len(unsafe)} إطارًا بلا sandbox")

    if size > SIZE_WARN:
        soft.append(f"حجم كبير {size / 2**20:.1f} MiB")

    info = {
        "size": size,
        "csp": "نعم" if csp else "لا",
        "lang": lang.group(1) if lang else "-",
        "dir": d.group(1) if d else "-",
        "aria": len(RE_ARIA.findall(text)),
        "ids": len(ids),
        "dups": len(dups),
        "desc": (desc.group(1)[:40] if desc else ""),
    }
    return hard, soft, info


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--quiet", action="store_true")
    ap.add_argument("--strict", action="store_true", help="عدّ التنبيهات فشلًا (لإصدار جديد)")
    a = ap.parse_args()

    files = sorted(ROOT.glob("*.html"))
    if not files:
        print("لا توجد ملفات HTML")
        return 0

    hard_total = soft_total = 0
    descriptions = Counter()
    for f in files:
        hard, soft, info = audit(f)
        hard_total += len(hard)
        soft_total += len(soft)
        descriptions[info["desc"]] += 1
        if not a.quiet:
            flag = "✖" if hard else ("⚠" if soft else "✔")
            print(f"  {flag} {f.name:32s} {info['size']/2**20:5.2f} MiB · CSP {info['csp']} · "
                  f"{info['lang']}/{info['dir']} · aria {info['aria']:3d} · ids {info['ids']:4d} (مكرّر {info['dups']})")
            for x in hard:
                print(f"      ✖ {x}")
            for x in soft:
                print(f"      ⚠ {x}")

    shared = [(d, n) for d, n in descriptions.items() if d and n > 1]
    if shared:
        print(f"\n  ⚠ {len(shared)} وصف meta مشترك بين عدة تطبيقات (مثال: «{shared[0][0]}» ×{shared[0][1]})")

    print(f"\nالنتيجة: {len(files)} ملفًا · {hard_total} عيبًا حرجًا · {soft_total} تنبيهًا")
    if hard_total:
        return 1
    return 1 if (a.strict and soft_total) else 0


if __name__ == "__main__":
    sys.exit(main())
