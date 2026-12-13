#!/usr/bin/env bash
# اختبار ذاتي لأدوات الحوكمة (seal · check-sync · src-unpack) على مستودع وهمي.
# لا يلمس مستودع المشروع، ولا يحتاج شبكة. يُشغَّل في CI.
set -uo pipefail

HERE=$(cd "$(dirname "$0")" && pwd)
SRC=$(cd "$HERE/.." && pwd)
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT

pass=0; fail=0
ok(){ printf '  \033[32m✔\033[0m %s\n' "$*"; pass=$((pass+1)); }
no(){ printf '  \033[31m✖\033[0m %s\n' "$*"; fail=$((fail+1)); }
check(){ # check <اسم> <رمز متوقع> <رمز فعلي>
  if [ "$2" = "$3" ]; then ok "$1 (exit $3)"; else no "$1 (متوقع $2، حصل $3)"; fi
}

R="$TMP/repo"
mkdir -p "$R/kits" "$R/tools"
printf '<!doctype html><title>x</title>\n' > "$R/artifact.html"
cp "$R/artifact.html" "$R/kits/artifact.html"
( cd "$R/kits" && zip -q "$R/kit.zip" artifact.html )
cp "$SRC/tools/seal.sh" "$SRC/tools/check-sync.py" "$SRC/tools/src-unpack.py" "$R/tools/"
git -C "$R" init -q
git -C "$R" add -A >/dev/null 2>&1
git -C "$R" -c user.name=t -c user.email=t@t commit -qm init >/dev/null 2>&1

echo "== seal.sh =="
( cd "$R" && bash tools/seal.sh >/dev/null 2>&1 ); check "إنشاء SHA256SUMS" 0 $?
( cd "$R" && bash tools/seal.sh --check >/dev/null 2>&1 ); check "تحقّق ناجح" 0 $?
printf 'x' >> "$R/artifact.html"
( cd "$R" && bash tools/seal.sh --check >/dev/null 2>&1 ); check "كشف تعديل المخرج" 1 $?
printf '<!doctype html><title>x</title>\n' > "$R/artifact.html"
( cd "$R" && bash tools/seal.sh --check >/dev/null 2>&1 ); check "العودة بعد الإصلاح" 0 $?

echo "== check-sync.py =="
( cd "$R" && python3 tools/check-sync.py >/dev/null 2>&1 ); check "مطابقة الجذر للحزمة" 0 $?
printf 'y' >> "$R/artifact.html"
( cd "$R" && python3 tools/check-sync.py >/dev/null 2>&1 ); check "كشف الانحراف" 1 $?
printf '<!doctype html><title>x</title>\n' > "$R/artifact.html"
( cd "$R" && python3 tools/check-sync.py >/dev/null 2>&1 ); check "العودة بعد الإصلاح" 0 $?

echo "== src-unpack.py =="
( cd "$R" && python3 tools/src-unpack.py --check >/dev/null 2>&1 ); check "غياب البيان ⇒ رمز 2" 2 $?

echo "== apply-patches.sh =="
if [ -f "$SRC/tools/apply-patches.sh" ]; then
  mkdir -p "$R/patches" "$R/src/ActaNext-Matn-Finance/app" "$R/src/ActaNext-Matn-Desk/overlay"
  cp "$SRC/tools/apply-patches.sh" "$R/tools/"
  ( cd "$R" && mkdir -p src && bash tools/apply-patches.sh --check >/dev/null 2>&1 )
  check "لا رقع ⇒ نجاح" 0 $?
fi

printf '\nالنتيجة: %d ناجح · %d فاشل\n' "$pass" "$fail"
[ "$fail" -eq 0 ]
