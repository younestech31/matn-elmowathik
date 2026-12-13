#!/usr/bin/env python3
"""فحص الأسرار والمفاتيح المضمّنة في شجرة المصادر.

يغطّي ما لا يغطّيه الفحص السريع في verify-repo.sh: مرآة `src/` كاملة
(741 ملفًا) مع قواعد أدقّ وقائمة استثناءات صريحة.

الاستعمال:
    python3 tools/audit-secrets.py            # تقرير مفصّل
    python3 tools/audit-secrets.py --quiet    # سطر نتيجة واحد

الرمز: 0 سليم · 1 وُجد سرّ محتمل
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

SKIP_DIRS = {
    ".git", "node_modules", "vendor", "dist", ".preview", "__pycache__",
    ".venv", ".mypy_cache", ".pytest_cache",
}
SKIP_EXT = {
    ".zip", ".docx", ".xlsx", ".pptx", ".pdf", ".png", ".jpg", ".jpeg", ".gif",
    ".webp", ".ico", ".svg", ".woff", ".woff2", ".ttf", ".otf", ".eot", ".mp4",
    ".mp3", ".wav", ".wasm", ".gz", ".tgz", ".jar", ".class", ".so", ".dll",
    ".exe", ".bin", ".sqlite", ".db", ".map",
}
MAX_BYTES = 3_000_000
# سطر يتضمّن أحد هذه العلامات يُستثنى صراحةً (تعليق مراجَع).
ALLOW_MARK = re.compile(r"(nosec|allow-secret|سرّ-تجريبي)", re.I)
# قيم نائبة شائعة لا تُعدّ سرًّا.
PLACEHOLDER = re.compile(
    r"^(?:x{3,}|\*{3,}|\.{3,}|changeme|change-me|placeholder|todo|tbd|none|null|"
    r"true|false|example|sample|dummy|test|secret|password|your[-_ ]?(?:key|token|secret)|"
    r"<[^>]*>|\$\{[^}]*\}|\{\{[^}]*\}\})$",
    re.I,
)

RULES: list[tuple[str, str, re.Pattern[str]]] = [
    ("private-key", "مفتاح خاص",
     re.compile(r"-----BEGIN (?:RSA |OPENSSH |EC |PGP |DSA )?PRIVATE KEY-----")),
    ("aws-key", "مفتاح AWS",
     re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("github-token", "رمز GitHub",
     re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})\b")),
    ("slack-token", "رمز Slack",
     re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}")),
    ("google-key", "مفتاح Google",
     re.compile(r"\bAIza[0-9A-Za-z_\-]{30,}\b")),
    ("stripe-key", "مفتاح Stripe",
     re.compile(r"\bsk_(?:live|test)_[A-Za-z0-9]{16,}")),
    ("openai-key", "مفتاح OpenAI/Anthropic",
     re.compile(r"\b(?:sk-ant-|sk-proj-)?[A-Za-z0-9_\-]{0,8}sk-[A-Za-z0-9]{32,}\b")),
    ("laravel-appkey", "APP_KEY غير نائب",
     re.compile(r"^\s*APP_KEY\s*=\s*base64:[A-Za-z0-9+/=]{40,}", re.M)),
    ("db-url", "رابط قاعدة بيانات بكلمة مرور",
     re.compile(r"\b(?:postgres(?:ql)?|mysql|mongodb(?:\+srv)?|redis)://[^\s:@/]+:[^\s:@/]{6,}@")),
    ("assign", "تخصيص سرّ بقيمة حرفية",
     re.compile(r"""(?ix)
        \b(?:password|passwd|pwd|secret|api[_-]?key|apikey|access[_-]?token|
           auth[_-]?token|client[_-]?secret|private[_-]?key)\b
        \s*[:=]\s*
        (["'`])([^"'`\s]{8,})\1
     """)),
    ("php-secret", "سرّ في PHP/JSON",
     re.compile(r"""(?ix)["'](?:password|secret|token|api_key)["']\s*=>\s*["'][^"']{10,}["']""")),
]

# ملفات/مسارات تُستثنى بحكم طبيعتها (وثائق وأمثلة وقوالب بيئة).
SKIP_PATHS = re.compile(
    r"(?:^|/)(?:\.env\.example|\.env\.sample|\.env\.dist|phpunit\.xml|"
    r"docs/|patches/|tests/|\.github/|README[^/]*\.md$)", re.I
)


def tracked_files() -> list[Path]:
    try:
        out = subprocess.run(
            ["git", "-C", str(ROOT), "ls-files", "-z"],
            capture_output=True, check=True,
        ).stdout.decode("utf-8", "replace")
        return [ROOT / p for p in out.split("\0") if p]
    except (subprocess.CalledProcessError, FileNotFoundError):
        return [p for p in ROOT.rglob("*") if p.is_file()]


def candidates() -> list[Path]:
    out: list[Path] = []
    for p in tracked_files():
        try:
            rel = p.relative_to(ROOT)
        except ValueError:
            continue
        if any(part in SKIP_DIRS for part in rel.parts):
            continue
        if p.suffix.lower() in SKIP_EXT:
            continue
        if not p.exists() or p.stat().st_size > MAX_BYTES:
            continue
        out.append(p)
    return out


def scan(path: Path) -> list[tuple[int, str, str, str]]:
    rel = path.relative_to(ROOT).as_posix()
    allow_path = bool(SKIP_PATHS.search(rel))
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    hits: list[tuple[int, str, str, str]] = []
    for lineno, line in enumerate(text.splitlines(), start=1):
        if not line or len(line) > 4000:
            continue
        if ALLOW_MARK.search(line):
            continue
        for rule, label, rx in RULES:
            m = rx.search(line)
            if not m:
                continue
            value = ""
            for g in reversed(m.groups()):
                if g and g is not m.group(0):
                    value = g
                    break
            value = value or m.group(0)
            if PLACEHOLDER.match(value.strip()):
                continue
            # استثناء عام: المدخلات في الوثائق/الأمثلة تُذكر للتوعية لا للاستخدام.
            if allow_path:
                continue
            hits.append((lineno, rule, label, line.strip()[:160]))
            break
    return hits


def main() -> int:
    ap = argparse.ArgumentParser(description="فحص الأسرار في شجرة المصادر")
    ap.add_argument("--quiet", action="store_true", help="سطر نتيجة واحد")
    args = ap.parse_args()

    files = candidates()
    findings: list[tuple[Path, int, str, str, str]] = []
    for f in files:
        for lineno, rule, label, snippet in scan(f):
            findings.append((f, lineno, rule, label, snippet))

    if not args.quiet:
        for f, lineno, rule, label, snippet in findings[:40]:
            print(f"  \u2717 {f.relative_to(ROOT)}:{lineno} [{rule}] {label}")
            print(f"      {snippet}")

    scanned_mb = sum(f.stat().st_size for f in files) / (1024 * 1024)
    print(
        f"النتيجة: {len(files)} ملفًا ({scanned_mb:.1f} MiB) · "
        f"{len(RULES)} قاعدة · {len(findings)} سرّ محتمل"
    )
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
