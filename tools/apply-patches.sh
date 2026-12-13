#!/usr/bin/env bash
# تحقّق من صلاحية رقع patches/*.patch على نسخة مؤقتة — دون لمس المستودع.
#   tools/apply-patches.sh          # تحقّق + تطبيق تسلسلي في مجلد مؤقت
#   tools/apply-patches.sh --check  # تحقّق فقط (الوضع المستخدم في CI)
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT=$(pwd)
CHECK=0
[ "${1:-}" = "--check" ] && CHECK=1

shopt -s nullglob
patches=(patches/*.patch)
if [ ${#patches[@]} -eq 0 ]; then
  echo "لا توجد رقع في patches/"
  exit 0
fi

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT

# نُعِدّ شجرة تحمل المسارات نفسها التي تستهدفها الرقع
[ -d src/ActaNext-Matn-Finance/app ] && cp -a src/ActaNext-Matn-Finance/app "$tmp/"
[ -d src/ActaNext-Matn-Desk/overlay ] && cp -a src/ActaNext-Matn-Desk/overlay "$tmp/"
git -C "$tmp" init -q

fail=0
for p in "${patches[@]}"; do
  if git -C "$tmp" apply --check "$ROOT/$p" 2>/dev/null; then
    printf '  \033[32m✔\033[0m %s\n' "$p"
  else
    printf '  \033[31m✖\033[0m %s (لا تُطبَّق على الشجرة الحالية)\n' "$p"
    fail=1
    continue
  fi
  [ "$CHECK" -eq 1 ] || git -C "$tmp" apply "$ROOT/$p"
done

if [ "$fail" -eq 0 ]; then
  printf 'النتيجة: %s رقعة صالحة%s\n' "${#patches[@]}" "$([ "$CHECK" -eq 1 ] && echo ' (تحقّق فقط)' || echo ' · طُبِّقت مؤقتًا')"
fi
exit "$fail"
