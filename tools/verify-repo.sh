#!/usr/bin/env bash
# فحص سلامة تسليمات مَتْن / ActaNext
# الاستعمال:  ./tools/verify-repo.sh        (من جذر المستودع)
# المخرجات:   تقرير مختصر + رمز خروج 0 إذا نجحت كل الفحوص، 1 إذا فشل أي فحص.
# المتطلبات: bash, coreutils (sha256sum), unzip, python3
set -u

cd "$(dirname "$0")/.." || exit 2
fail=0
say()  { printf '%s\n' "$*"; }
pass() { printf '  \033[32m✔\033[0m %s\n' "$*"; }
bad()  { printf '  \033[31m✘\033[0m %s\n' "$*"; fail=1; }

say "== 1) ملفات SHA256 في الجذر =="
manifests=$(ls -- *-SHA256.txt 2>/dev/null || true)
if [ -z "$manifests" ]; then
  bad "لا توجد ملفات *-SHA256.txt"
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

say "== 4) تغطية ملفات SHA256 مقابل الملفات المتتبَّعة =="
if git rev-parse --git-dir >/dev/null 2>&1; then
  cat -- *-SHA256.txt 2>/dev/null | awk '{print $2}' | sort -u > /tmp/verify-manifest.txt
  git ls-files | grep -vE '(^\.subversion/|^\.gitignore$|^docs/|^tools/|^src/|^README\.md$|^uploads/|-SHA256\.txt$)' | sort > /tmp/verify-tracked.txt
  uncovered=$(comm -23 /tmp/verify-tracked.txt /tmp/verify-manifest.txt)
  n_uncovered=$(printf '%s\n' "$uncovered" | grep -c . || true)
  n_total=$(wc -l < /tmp/verify-tracked.txt)
  n_cov=$(comm -12 /tmp/verify-tracked.txt /tmp/verify-manifest.txt | wc -l)
  if [ "$n_uncovered" -eq 0 ]; then
    pass "كل الملفات مغطاة ($n_cov/$n_total)"
  else
    bad "غير مغطاة: $n_uncovered من $n_total (المغطاة فعليًا: $(comm -12 /tmp/verify-tracked.txt /tmp/verify-manifest.txt | wc -l))"
    printf '%s\n' "$uncovered" | sed 's/^/      /'
  fi
else
  say "  (تخطّي: ليس مستودع git)"
fi

say "== 5) تكرار الجذر مقابل محتوى الحزم =="
python3 - <<'PY'
import zipfile, glob, hashlib, os, sys
loose = {}
for f in glob.glob('*'):
    if os.path.isfile(f):
        loose.setdefault(hashlib.sha256(open(f, 'rb').read()).hexdigest(), []).append(f)
pairs, dupbytes = [], 0
for z in glob.glob('*.zip'):
    try:
        zf = zipfile.ZipFile(z)
    except Exception:
        continue
    for n in zf.namelist():
        if n.endswith('/'):
            continue
        h = hashlib.sha256(zf.read(n)).hexdigest()
        if h in loose:
            pairs.append((loose[h][0], z, n))
seen = set()
for root, z, n in pairs:
    if root not in seen:
        seen.add(root)
        dupbytes += os.path.getsize(root)
print(f"  نسخ مطابقة بايتًا: {len(pairs)} زوجًا عبر {len(seen)} ملفًا في الجذر")
print(f"  حجم مكرّر في الجذر: {dupbytes/2**20:.1f} MiB")
if pairs:
    sys.exit(1)
PY
[ $? -eq 0 ] && pass "لا تكرار" || bad "توجد نسخ مكرّرة (انظر الأرقام أعلاه)"

say "== 6) مخلفات غير مرغوبة / أسرار =="
for junk in .subversion .DS_Store Thumbs.db; do
  [ -e "$junk" ] && bad "موجود: $junk" || pass "غائب: $junk"
done
if grep -rIlE 'BEGIN (RSA|OPENSSH|EC) PRIVATE KEY|sk-[A-Za-z0-9]{20,}|ghp_[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16}' . \
     --exclude-dir=.git --exclude-dir=tools 2>/dev/null | grep -q .; then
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
  nested=$(printf '%s\n' "$list" | grep -cE '\.zip$')
  if [ "$has_readme" -gt 0 ] && [ "$has_sums" -gt 0 ]; then
    pass "$z (readme:$has_readme, sums:$has_sums, مضغوطات داخلية:$nested)"
  else
    bad "$z: readme=$has_readme sums=$has_sums (حزمة عيّنة أو ناقصة التوثيق)"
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
  say "  (تخطّي: tools/src-unpack.py غير موجود)"
fi

say ""
if [ "$fail" -eq 0 ]; then say "النتيجة: كل الفحوص ناجحة"; else say "النتيجة: توجد فحوص فاشلة"; fi
exit "$fail"
