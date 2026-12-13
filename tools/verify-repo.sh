#!/usr/bin/env bash
# فحص سلامة مستودع التسليم (مَتْن / ActaNext)
# الاستعمال:  ./tools/verify-repo.sh
# رمز الخروج: 0 إذا نجحت الفحوص الإلزامية · 1 إذا فشل أي منها.
# المتطلبات: bash · coreutils · unzip · python3
set -u

cd "$(dirname "$0")/.." || exit 2
fail=0
say()  { printf '\n%s\n' "$*"; }
pass() { printf '  \033[32m✔\033[0m %s\n' "$*"; }
warn() { printf '  \033[33m⚠\033[0m %s\n' "$*"; }
bad()  { printf '  \033[31m✖\033[0m %s\n' "$*"; fail=1; }

say "== 1) ملفات البصمات القديمة (*-SHA256.txt) =="
manifests=$(ls -- *-SHA256.txt 2>/dev/null || true)
if [ -z "$manifests" ]; then
  warn "لا توجد ملفات *-SHA256.txt"
else
  for m in $manifests; do
    out=$(sha256sum -c "$m" 2>&1)
    ok=$(printf '%s\n' "$out" | grep -c ': OK$')
    ko=$(printf '%s\n' "$out" | grep -vc ': OK$')
    if [ "$ko" -eq 0 ]; then pass "$m: $ok/$ok"; else
      bad "$m: $ok ناجح، $ko فاشل"; printf '%s\n' "$out" | grep -v ': OK$' | sed 's/^/      /'
    fi
  done
fi

say "== 2) سلامة الأرشيفات (zip/docx/xlsx) =="
for f in *.zip *.docx *.xlsx; do
  [ -e "$f" ] || continue
  if unzip -tqq "$f" >/dev/null 2>&1; then pass "$f"; else bad "$f: تالف"; fi
done

say "== 3) سلامة ملفات PDF =="
for f in *.pdf; do
  [ -e "$f" ] || continue
  if head -c 5 "$f" | grep -q '%PDF' && tail -c 2048 "$f" | grep -aq '%%EOF'; then
    pass "$f"
  else
    bad "$f: ترويسة أو نهاية مفقودة"
  fi
done

say "== 4) ختم بصمات المخرجات (SHA256SUMS) =="
if [ -x tools/seal.sh ] || [ -f tools/seal.sh ]; then
  if out=$(bash tools/seal.sh --check 2>&1); then pass "$out"; else
    bad "SHA256SUMS لا يطابق المخرجات"; printf '%s\n' "$out" | sed 's/^/      /' | head -12
  fi
else
  bad "tools/seal.sh مفقود"
fi

say "== 5) مزامنة مخرجات الجذر مع الحزم (انحراف) =="
if [ -f tools/check-sync.py ]; then
  if out=$(python3 tools/check-sync.py 2>&1); then
    printf '%s\n' "$out" | sed 's/^/  /'
    pass "لا انحراف بين الجذر والحزم"
  else
    bad "انحراف بين نسختي الملف نفسه"; printf '%s\n' "$out" | sed 's/^/      /' | head -14
  fi
else
  bad "tools/check-sync.py مفقود"
fi

say "== 6) مخلفات غير مرغوبة / أسرار =="
for junk in .DS_Store Thumbs.db; do
  [ -e "$junk" ] && bad "موجود: $junk" || pass "غائب: $junk"
done
if git rev-parse --git-dir >/dev/null 2>&1; then
  if git ls-files --error-unmatch .subversion >/dev/null 2>&1; then
    warn ".subversion/ ما زال متتبَّعًا في Git"
  else
    pass "‎.subversion/ غير متتبَّع"
  fi
fi
if grep -rIlE 'BEGIN (RSA|OPENSSH|EC) PRIVATE KEY|sk-[A-Za-z0-9]{20,}|ghp_[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16}' . \
     --exclude-dir=.git --exclude-dir=tools --exclude-dir=src 2>/dev/null | grep -q .; then
  bad "احتمال أسرار مضمّنة"
else
  pass "لا أسرار ظاهرة"
fi

say "== 7) اكتمال الحزم (README + SHA256SUMS داخلي) =="
for z in *.zip; do
  [ -e "$z" ] || continue
  list=$(unzip -Z1 "$z" 2>/dev/null)
  has_readme=$(printf '%s\n' "$list" | grep -icE '(^|/)readme')
  has_sums=$(printf '%s\n' "$list" | grep -icE '(^|/)sha256sums?$')
  if [ "$has_readme" -gt 0 ] && [ "$has_sums" -gt 0 ]; then
    pass "$z"
  elif [ "$has_sums" -gt 0 ]; then
    warn "$z: بصمات بلا README (حزمة عيّنة — مقبول، موثّق في REV-06)"
  else
    warn "$z: بلا بصمات داخلية"
  fi
done

say "== 8) مطابقة مرآة المصادر src/ للحزم =="
if [ -f tools/src-unpack.py ]; then
  if python3 tools/src-unpack.py --check >/tmp/verify-src.txt 2>&1; then
    pass "$(tail -1 /tmp/verify-src.txt)"
  else
    bad "src/ لا يطابق الحزم"; sed 's/^/      /' /tmp/verify-src.txt | head -12
  fi
else
  warn "tools/src-unpack.py غير موجود"
fi

say "== 9) صلاحية رقع التحصين (patches/) =="
if [ -f tools/apply-patches.sh ]; then
  if out=$(bash tools/apply-patches.sh --check 2>&1); then
    printf '%s\n' "$out" | sed 's/^/  /'
  else
    bad "رقعة لا تُطبَّق"; printf '%s\n' "$out" | sed 's/^/      /'
  fi
else
  warn "tools/apply-patches.sh غير موجود"
fi

say "== 10) بناء أداة الفحص نفسها (syntax) =="
for s in tools/*.sh tools/windows/*.ps1; do
  [ -e "$s" ] || continue
  case "$s" in
    *.sh)  bash -n "$s" && pass "$s" || bad "$s: خطأ صياغة" ;;
    *.ps1) pass "$s (فحص صياغة PowerShell يحتاج pwsh — غير متاح هنا)" ;;
  esac
done
if python3 -m py_compile tools/*.py 2>/dev/null; then pass "tools/*.py"; else bad "خطأ صياغة في tools/*.py"; fi

say "== 11) تدقيق أمني للأرشيفات (zip-slip/تشفير/روابط) =="
if [ -f tools/audit-zips.py ]; then
  if out=$(python3 tools/audit-zips.py --quiet 2>&1); then
    pass "$(printf '%s\n' "$out" | tail -1 | sed 's/^النتيجة: //')"
  else
    bad "عيب حرج في الأرشيفات"; printf '%s\n' "$out" | sed 's/^/      /' | tail -8
  fi
else
  warn "tools/audit-zips.py غير موجود"
fi

say "== 12) تدقيق تطبيقات HTML (CSP/شبكة/RTL) =="
if [ -f tools/audit-html.py ]; then
  if out=$(python3 tools/audit-html.py --quiet 2>&1); then
    pass "$(printf '%s\n' "$out" | tail -1 | sed 's/^النتيجة: //')"
  else
    bad "عيب حرج في تطبيق HTML"; printf '%s\n' "$out" | sed 's/^/      /' | tail -10
  fi
else
  warn "tools/audit-html.py غير موجود"
fi

say "== 13) اختبار ذاتي للأدوات =="
if [ -f tests/tools-selftest.sh ]; then
  if out=$(bash tests/tools-selftest.sh 2>&1); then
    pass "$(printf '%s\n' "$out" | tail -1)"
  else
    bad "اختبار الأدوات فشل"; printf '%s\n' "$out" | sed 's/^/      /' | tail -10
  fi
else
  warn "tests/tools-selftest.sh غير موجود"
fi

say "== 14) سلامة الروابط الداخلية في الوثائق =="
if [ -f tools/check-links.py ]; then
  if out=$(python3 tools/check-links.py --quiet 2>&1); then
    pass "$(printf '%s\n' "$out" | tail -1 | sed 's/^النتيجة: //')"
  else
    bad "رابط داخلي مكسور"; python3 tools/check-links.py 2>&1 | sed 's/^/      /' | head -12
  fi
else
  warn "tools/check-links.py غير موجود"
fi

say "== 15) فحص الأسرار في شجرة المصادر =="
if [ -f tools/audit-secrets.py ]; then
  if out=$(python3 tools/audit-secrets.py --quiet 2>&1); then
    pass "$(printf '%s\n' "$out" | tail -1 | sed 's/^النتيجة: //')"
  else
    bad "سرّ محتمل مضمّن"; python3 tools/audit-secrets.py 2>&1 | sed 's/^/      /' | head -12
  fi
else
  warn "tools/audit-secrets.py غير موجود"
fi

printf '\n'
if [ "$fail" -eq 0 ]; then
  printf '\033[32mالنتيجة: كل الفحوص الإلزامية ناجحة\033[0m\n'
else
  printf '\033[31mالنتيجة: توجد فحوص فاشلة\033[0m\n'
fi
exit "$fail"
