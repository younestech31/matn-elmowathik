#!/usr/bin/env bash
# اختبار ذاتي لأدوات الحوكمة على مستودعات وهمية:
#   seal.sh · check-sync.py · src-unpack.py · apply-patches.sh · audit-zips.py · audit-html.py · check-links.py · audit-secrets.py · make-zip.py
# لا يلمس مستودع المشروع، ولا يحتاج شبكة. يعمل في CI.
set -uo pipefail

HERE=$(cd "$(dirname "$0")" && pwd)
SRC=$(cd "$HERE/.." && pwd)
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT

pass=0; fail=0
ok(){ printf '  \033[32m✔\033[0m %s\n' "$*"; pass=$((pass+1)); }
no(){ printf '  \033[31m✖\033[0m %s\n' "$*"; fail=$((fail+1)); }
check(){ # check <وصف> <رمز متوقع> <رمز فعلي>
  if [ "$2" = "$3" ]; then ok "$1 (exit $3)"; else no "$1 (متوقع $2، حصل $3)"; fi
}
need(){ command -v "$1" >/dev/null 2>&1 || { echo "الأمر $1 مطلوب" >&2; exit 2; }; }
need git; need python3; need zip

echo "== validate-release-version.sh =="
VALIDATOR="$SRC/tools/validate-release-version.sh"
"$VALIDATOR" "1.0" >/dev/null 2>&1; check "قبول major.minor" 0 $?
"$VALIDATOR" "1.0.3" >/dev/null 2>&1; check "قبول major.minor.patch" 0 $?
for bad_version in "v1.0" "1" "1.0.0.0" "01.0" "1.00" '1.0"; touch /tmp/matn-release-injection; #'; do
  "$VALIDATOR" "$bad_version" >/dev/null 2>&1
  check "رفض إصدار غير صالح" 1 $?
done
"$VALIDATOR" "" >/dev/null 2>&1; check "رفض الإصدار الفارغ" 1 $?

# ---------------------------------------------------------------- مستودع وهمي
R="$TMP/repo"
mkdir -p "$R/kits" "$R/tools"
printf '<!doctype html><title>x</title>\n' > "$R/artifact.html"
cp "$R/artifact.html" "$R/kits/artifact.html"
( cd "$R/kits" && zip -q "$R/kit.zip" artifact.html )
cp "$SRC"/tools/seal.sh "$SRC"/tools/check-sync.py "$SRC"/tools/src-unpack.py \
   "$SRC"/tools/audit-zips.py "$SRC"/tools/audit-html.py "$SRC"/tools/check-links.py "$SRC"/tools/audit-secrets.py "$SRC"/tools/make-zip.py "$R/tools/"
cp "$SRC"/tools/apply-patches.sh "$R/tools/" 2>/dev/null || true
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
mkdir -p "$R/patches" "$R/src/ActaNext-Matn-Finance/app" "$R/src/ActaNext-Matn-Desk/overlay"
( cd "$R" && bash tools/apply-patches.sh --check >/dev/null 2>&1 ); check "لا رقع ⇒ نجاح" 0 $?

# ---------------------------------------------------------------- أرشيفات خبيثة
echo "== audit-zips.py =="
Z="$TMP/zips"; mkdir -p "$Z/tools"; cp "$SRC/tools/audit-zips.py" "$Z/tools/"
python3 - "$Z/evil.zip" <<'PY'
import sys, zipfile
z = zipfile.ZipFile(sys.argv[1], "w")
z.writestr("../escape.txt", "x")        # zip-slip
z.writestr("/absolute.txt", "x")        # مسار مطلق
z.writestr("dup.txt", "1")              # اسم مكرّر
z.writestr("dup.txt", "2")
info = zipfile.ZipInfo("link")          # رابط رمزي
info.external_attr = (0o120777 << 16)
z.writestr(info, "")
z.close()
PY
( cd "$Z" && python3 tools/audit-zips.py --quiet >/dev/null 2>&1 ); check "كشف zip-slip/مطلق/تكرار/رابط" 1 $?
rm -f "$Z/evil.zip"
python3 - "$Z/clean.zip" <<'PY'
import sys, zipfile
z = zipfile.ZipFile(sys.argv[1], "w")
z.writestr("pkg/a.txt", "a")
z.writestr("pkg/b.txt", "b")
z.close()
PY
( cd "$Z" && python3 tools/audit-zips.py --quiet >/dev/null 2>&1 ); check "أرشيف سليم ⇒ نجاح" 0 $?

# ---------------------------------------------------------------- تطبيقات HTML
echo "== audit-html.py =="
H="$TMP/html"; mkdir -p "$H/tools"; cp "$SRC/tools/audit-html.py" "$H/tools/"
cat > "$H/good.html" <<'HTML'
<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; connect-src 'none'; script-src 'unsafe-inline'">
<title>t</title></head><body><p>ok</p></body></html>
HTML
( cd "$H" && python3 tools/audit-html.py --quiet >/dev/null 2>&1 ); check "تطبيق سليم ⇒ نجاح" 0 $?
cat > "$H/bad.html" <<'HTML'
<!doctype html><html><head><title>t</title><script src="https://evil.example/x.js"></script></head><body></body></html>
HTML
( cd "$H" && python3 tools/audit-html.py --quiet >/dev/null 2>&1 ); check "كشف غياب CSP والمورد الشبكي" 1 $?

# ---------------------------------------------------------------- روابط الوثائق
echo "== check-links.py =="
L="$TMP/links"; mkdir -p "$L/tools" "$L/docs"; cp "$SRC/tools/check-links.py" "$L/tools/"
printf '# د\n\n[ملف](docs/موجود.md) · [خارجي](https://example.org/x) · [مرساة](#قسم)\n' > "$L/README.md"
printf '# موجود\n' > "$L/docs/موجود.md"
( cd "$L" && python3 tools/check-links.py --quiet >/dev/null 2>&1 ); check "روابط سليمة ⇒ نجاح" 0 $?
printf '# د\n\n[مفقود](docs/غائب.md)\n' > "$L/README.md"
( cd "$L" && python3 tools/check-links.py --quiet >/dev/null 2>&1 ); check "كشف رابط داخلي مكسور" 1 $?
printf '# د\n\n[هروب](../../etc/passwd)\n' > "$L/README.md"
( cd "$L" && python3 tools/check-links.py --quiet >/dev/null 2>&1 ); check "كشف رابط خارج المستودع" 1 $?

# ---------------------------------------------------------------- أسرار مضمّنة
echo "== audit-secrets.py =="
S="$TMP/secrets"; mkdir -p "$S/tools"; cp "$SRC/tools/audit-secrets.py" "$S/tools/"
printf 'export APP_ENV=production\n' > "$S/clean.env"
git -C "$S" init -q; git -C "$S" add -A >/dev/null 2>&1
git -C "$S" -c user.name=t -c user.email=t@t commit -qm init >/dev/null 2>&1
( cd "$S" && python3 tools/audit-secrets.py --quiet >/dev/null 2>&1 ); check "شجرة نظيفة ⇒ نجاح" 0 $?
printf 'db: postgres://user:SuperSecret123@host/db\n' > "$S/compose.yml"
git -C "$S" add -A >/dev/null 2>&1; git -C "$S" -c user.name=t -c user.email=t@t commit -qm add >/dev/null 2>&1
( cd "$S" && python3 tools/audit-secrets.py --quiet >/dev/null 2>&1 ); check "كشف رابط قاعدة بيانات بكلمة مرور" 1 $?

# ---------------------------------------------------------------- أرشيف قابل للتكرار
echo "== make-zip.py =="
P="$TMP/pack"; mkdir -p "$P/src/sub" "$P/tools"; cp "$SRC/tools/make-zip.py" "$P/tools/"
printf 'a' > "$P/src/a.txt"; printf 'b' > "$P/src/sub/b.txt"
( cd "$P" && python3 tools/make-zip.py src one.zip >/dev/null 2>&1 ); check "إنشاء أرشيف" 0 $?
sleep 1; touch "$P/src/a.txt"
( cd "$P" && python3 tools/make-zip.py src two.zip >/dev/null 2>&1 )
if cmp -s "$P/one.zip" "$P/two.zip"; then ok "بصمة متطابقة بعد تغيير الزمن (exit 0)"; else no "الأرشيف غير قابل لإعادة الإنتاج"; fi
python3 - "$P/one.zip" <<'PY'
import sys, zipfile
z = zipfile.ZipFile(sys.argv[1])
assert z.testzip() is None, "أرشيف تالف"
assert z.namelist() == ["src/a.txt", "src/sub/b.txt"], z.namelist()
PY
check "ترتيب المُدخلات وخلوّها من التلف" 0 $?

printf '\nالنتيجة: %d ناجح · %d فاشل\n' "$pass" "$fail"
[ "$fail" -eq 0 ]
