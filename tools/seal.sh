#!/usr/bin/env bash
# ختم بصمات مخرجات التسليم في SHA256SUMS (طبقة النشر في جذر المستودع).
#   tools/seal.sh           # إنشاء/تحديث SHA256SUMS
#   tools/seal.sh --check   # التحقّق: هل الملف الحالي يطابق المخرجات الفعلية؟
# المخرجات = كل ملف تسليم في الجذر (html/pdf/zip/xlsx/docx) عدا ملفات الإدارة.
set -euo pipefail
cd "$(dirname "$0")/.."

SUMS=SHA256SUMS
list() {
  git ls-files 2>/dev/null | grep -v '/' \
    | grep -vE '^(SHA256SUMS|[A-Za-z0-9._-]+\.md|LICENSE[^/]*|NOTICE[^/]*|\.gitignore|\.gitattributes|.*-SHA256\.txt)$' \
    | sort
}
generate() { while IFS= read -r f; do printf '%s  %s\n' "$(sha256sum "$f" | awk '{print $1}')" "$f"; done; }

files=$(list)
[ -n "$files" ] || { echo "لا توجد مخرجات لختمها" >&2; exit 2; }

if [ "${1:-}" = "--check" ]; then
  [ -f "$SUMS" ] || { echo "✖ لا يوجد $SUMS — شغّل tools/seal.sh" >&2; exit 1; }
  want=$(mktemp); printf '%s\n' "$files" | generate > "$want"
  if diff -q "$SUMS" "$want" >/dev/null; then
    printf '✔ SHA256SUMS مطابق · %s مخرجًا\n' "$(wc -l < "$want")"
    rm -f "$want"; exit 0
  fi
  echo "✖ SHA256SUMS لا يطابق المخرجات الحالية:" >&2
  diff "$SUMS" "$want" | sed -n '1,20p' | sed 's/^/   /' >&2
  echo "   أصلح بـ: tools/seal.sh" >&2
  rm -f "$want"; exit 1
fi

printf '%s\n' "$files" | generate > "$SUMS"
printf '✔ كُتب %s · %s مخرجًا · %s بايت\n' "$SUMS" "$(wc -l < "$SUMS")" "$(stat -c%s "$SUMS")"
