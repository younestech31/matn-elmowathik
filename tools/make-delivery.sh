#!/usr/bin/env bash
# بناء حزمة توزيع ويندوز للنسخة المحمولة: ملف واحد + فحص بصمة + سكربت تشغيل + دليل قصير.
# الاستعمال: tools/make-delivery.sh [--from-build]
#   افتراضيًا يستخدم الملف المنشور في الجذر (متطابق مع مخرج البناء).
#   --from-build يستخدم .work/desk-ui (أو /tmp/matn-build) بعد بنائه.
set -euo pipefail

cd "$(dirname "$0")/.."
ROOT=$(pwd)
WORK=${WORK:-${TMPDIR:-/tmp}/matn-build}
VERSION=${VERSION:-1.0}
NAME="Matn-Desk-Windows-v${VERSION}"
DIST="$ROOT/dist"
APP="$ROOT/ActaNext-Desk-AR.html"
EXPECTED="168a93639abb649cf44092def913df20c09d5596ad0c0f6bf20c6ae0cc070108"

for a in "$@"; do
  [ "$a" = "--from-build" ] && APP="$WORK/desk-ui/ActaNext-Desk-AR.html"
done

say(){ printf '\033[36m▸\033[0m %s\n' "$*"; }
ok(){  printf '\033[32m✔\033[0m %s\n' "$*"; }
die(){ printf '\033[31m✖\033[0m %s\n' "$*" >&2; exit 1; }

[ -f "$APP" ] || die "لا يوجد ملف تطبيق: $APP (ابنِ أولًا: tools/build.sh ui)"
GOT=$(sha256sum "$APP" | awk '{print $1}')
[ "$GOT" = "$EXPECTED" ] || die "بصمة الملف لا تطابق المنشور: $GOT"
SZ=$(stat -c%s "$APP")

STAGE="$DIST/$NAME"
say "تجهيز $STAGE"
rm -rf "$STAGE"; mkdir -p "$STAGE"
cp "$APP" "$STAGE/ActaNext-Desk-AR.html"
cp tools/windows/verify-and-open.ps1 tools/windows/START-AR.bat "$STAGE/"

cat > "$STAGE/README-AR.txt" <<'TXT'
مَتْن × ActaNext — النسخة المحمولة (ويندوز)
============================================

ما هذا؟
  برنامج مكتبي عربي (RTL) بملف واحد: ملفات البيع، تحرير العقود، المصاريف،
  التحصيل، الطباعة، مطابقة السجل. يعمل بلا تثبيت وبلا إنترنت.

البدء (خطوتان)
  1) انقر مزدوجًا على  START-AR.bat
  2) يتحقق السكربت من بصمة الملف ثم يفتحه في Chrome أو Edge.

  إن ظهر تحذير SmartScreen: "More info" ← "Run anyway". السبب أن السكربت
  غير موقّع بشهادة دفع، لا لأنه ضار. يمكنك بدلًا من ذلك فتح
  ActaNext-Desk-AR.html مباشرة، ثم التحقق من البصمة يدويًا:

    PowerShell> Get-FileHash .\ActaNext-Desk-AR.html -Algorithm SHA256

قواعد الاستخدام
  • بيانات تدريبية مصطنعة فقط: لا أسماء زبائن، لا أرقام هوية، لا صكوك حقيقية.
  • لا عقد نافذ، لا وصل قانوني، لا توقيع إلكتروني، لا أثر مالي.
  • الحالة في ذاكرة التبويب: إغلاقه يفقد الجلسة — صدّر ما تحتاجه قبل الإغلاق.
  • لا شبكة: سياسة CSP داخل الملف تمنع أي اتصال خارجي.

المتطلبات
  Windows 10/11 · Chrome أو Edge حديث · 4 غيغابايت ذاكرة أو أكثر.

التحديث
  استبدل الملف بآخر من المصدر الرسمي، وشغّل START-AR.bat ليتحقق من بصمات
  كل ملفات الحزمة مقابل SHA256.txt المرفق.
  في حال اختلاف البصمة: لا تشغّل الملف، واطلب نسخة جديدة.

الملفات
  ActaNext-Desk-AR.html   البرنامج (4.30 MiB)
  START-AR.bat            مشغّل بنقرة مزدوجة
  verify-and-open.ps1     فحص بصمات كل الملفات ثم الفتح (PowerShell)
  SHA256.txt              بصمات كل ملفات الحزمة (يفحصها المشغّل تلقائيًا)
  README-FR.txt           ملخص فرنسي
TXT

cat > "$STAGE/README-FR.txt" <<'TXT'
مَتْن × ActaNext — version portable (Windows)
=============================================

Application de bureau arabe (RTL) en un seul fichier : dossiers de vente,
rédaction d'actes, frais, encaissement, impression, rapprochement.
Fonctionne hors ligne, sans installation.

Démarrage
  1) Double-cliquez sur START-AR.bat
  2) Le script vérifie l'empreinte SHA-256 puis ouvre le fichier dans Chrome/Edge.

Règles
  • Données synthétiques d'entraînement uniquement.
  • Aucun acte valable, aucun reçu légal, aucune signature électronique.
  • L'état vit dans la mémoire de l'onglet : exportez avant de fermer.
  • Aucun accès réseau (CSP intégrée).

Vérification manuelle
  PowerShell> Get-FileHash .\ActaNext-Desk-AR.html -Algorithm SHA256
  Comparer avec SHA256.txt.
TXT

# بصمات كل ملفات الحزمة (عدا SHA256.txt نفسه) ليفحصها verify-and-open.ps1 كاملة
( cd "$STAGE" && find . -type f ! -name SHA256.txt -printf '%P\n' | sort | xargs -d '\n' sha256sum > SHA256.txt )
say "بصمات الحزمة: $(wc -l < "$STAGE/SHA256.txt") ملفًا"

say "ضغط الحزمة"
python3 - "$STAGE" "$DIST/$NAME.zip" <<'PY'
import os, sys, zipfile
stage, out = sys.argv[1], sys.argv[2]
base = os.path.dirname(stage)
with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
    for root, dirs, files in os.walk(stage):
        dirs.sort()
        for f in sorted(files):
            full = os.path.join(root, f)
            arc = os.path.relpath(full, base)
            z.write(full, arc)
print(out)
PY

ZIP="$DIST/$NAME.zip"
ok "الحزمة: $ZIP"
printf '  الحجم: %s بايت\n  SHA-256: %s\n' "$(stat -c%s "$ZIP")" "$(sha256sum "$ZIP" | awk '{print $1}')"
printf '  المحتوى:\n'
python3 -c "import zipfile,sys;[print('   ·',n) for n in zipfile.ZipFile(sys.argv[1]).namelist()]" "$ZIP"
printf '\n  التطبيق داخل الحزمة: %s بايت (بصمة %s)\n' "$SZ" "$GOT"
