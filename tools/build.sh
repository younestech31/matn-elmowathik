#!/usr/bin/env bash
# بناء «برنامج مَتْن المكتبي» من حزمة المكتب المتحقَّق منها.
# المصدر الوحيد للبناء هو ActaNext-Matn-Desk.zip — لا تُستخدم نسخ الجذر المكرّرة.
#
# الاستعمال:
#   tools/build.sh verify    # فحص سلامة الحزمة كما هي (بلا شبكة)
#   tools/build.sh ui        # بناء النسخة المحمولة (ملف HTML واحد) — يحتاج npm فقط
#   tools/build.sh all       # بناء نسخة الخادم الكاملة — يحتاج php+composer+psql
#   tools/build.sh test      # اختبارات الوحدة (domain) بعد البناء
#   tools/build.sh serve     # تقديم النسخة المحمولة على 127.0.0.1:8080
#
# خيارات: --clean (إعادة فكّ الأرشيف)، WORK=/path (مجلد العمل، افتراضيًا /tmp/matn-build)
set -euo pipefail

cd "$(dirname "$0")/.."
ROOT=$(pwd)
WORK=${WORK:-${TMPDIR:-/tmp}/matn-build}
KIT=${KIT:-$ROOT/ActaNext-Matn-Desk.zip}
MODE=${1:-ui}
CLEAN=0
for a in "$@"; do [ "$a" = "--clean" ] && CLEAN=1; done

say(){ printf '\033[36m▸\033[0m %s\n' "$*"; }
ok(){  printf '\033[32m✔\033[0m %s\n' "$*"; }
die(){ printf '\033[31m✖\033[0m %s\n' "$*" >&2; exit 1; }
need(){ command -v "$1" >/dev/null 2>&1 || die "الأمر «$1» مطلوب وغير موجود في PATH"; }

[ -f "$KIT" ] || die "لم أجد حزمة المكتب: $KIT"
need python3; need unzip
mkdir -p "$WORK"

SRC="$WORK/desk-src"
if [ "$CLEAN" = "1" ] || [ ! -d "$SRC/ActaNext-Matn-Desk" ]; then
  say "فكّ الحزمة إلى $SRC"
  rm -rf "$SRC"; mkdir -p "$SRC"
  unzip -q "$KIT" -d "$SRC"
fi
PKG="$SRC/ActaNext-Matn-Desk"
[ -d "$PKG" ] || die "بنية الحزمة غير متوقّعة: $PKG"

# npm بلا شبكة في مرحلة التشغيل، ومع الشبكة فقط عند التثبيت الأول
export npm_config_fund=false npm_config_audit=false
export npm_config_cache="${npm_config_cache:-$WORK/npm-cache}"

digest(){ sha256sum "$1" | awk '{print $1}'; }

case "$MODE" in
  verify)
    say "فحص سلامة الحزمة (بلا اتصال)"
    python3 -B "$PKG/tools/verify.py" --exact
    ;;

  ui)
    need npm
    TARGET="$WORK/desk-ui"
    say "بناء النسخة المحمولة في $TARGET"
    rm -rf "$TARGET"
    python3 -B "$PKG/tools/assemble.py" "$TARGET" --browser-only
    APP="$TARGET/ActaNext-Desk-AR.html"
    [ -f "$APP" ] || die "لم يُنتج ملف التطبيق"
    ok "المخرج: $APP"
    printf '  الحجم: %s بايت\n  SHA-256: %s\n' "$(stat -c%s "$APP")" "$(digest "$APP")"
    if [ -f "$ROOT/ActaNext-Desk-AR.html" ]; then
      if cmp -s "$APP" "$ROOT/ActaNext-Desk-AR.html"; then
        ok "مطابق بايتًا للملف المنشور في الجذر"
      else
        die "المخرج لا يطابق الملف المنشور — راجع إصدارات Node/npm قبل أي توزيع"
      fi
    fi
    ;;

  all)
    for t in npm php composer psql; do need "$t"; done
    TARGET="$WORK/desk-lab"
    say "بناء نسخة الخادم الكاملة في $TARGET"
    [ -d "$TARGET" ] && die "المجلد موجود: $TARGET — استعمل WORK=… أو احذفه يدويًا"
    python3 -B "$PKG/tools/assemble.py" "$TARGET" --compare
    ok "تمّ البناء. للتشغيل:"
    printf '  cd %s/office && python3 tools/lab.py demo --port 8092\n' "$TARGET"
    printf '  ثم افتح http://127.0.0.1:8092 من الجهاز نفسه\n'
    ;;

  test)
    need npm
    for d in "$WORK/desk-ui/office" "$WORK/desk-ui/press"; do
      [ -d "$d" ] || die "ابنِ أولًا: tools/build.sh ui"
      say "اختبارات $(basename "$d")"
      (cd "$d" && npm test)
    done
    ok "اختبارات الوحدة ناجحة"
    ;;

  serve)
    # يفضّل الملف المنشور في المستودع (يبقى مع الـsnapshot)، وإلا مخرج البناء.
    APP="$ROOT/ActaNext-Desk-AR.html"
    [ -f "$APP" ] || APP="$WORK/desk-ui/ActaNext-Desk-AR.html"
    [ -f "$APP" ] || die "لا يوجد ملف تطبيق. ابنِ أولًا: tools/build.sh ui"
    if [ -f "$WORK/desk-ui/ActaNext-Desk-AR.html" ] && ! cmp -s "$APP" "$WORK/desk-ui/ActaNext-Desk-AR.html"; then
      say "تنبيه: مخرج البناء يختلف عن الملف المنشور — تُقدَّم النسخة المنشورة"
    fi
    DIR="$ROOT/.preview"
    mkdir -p "$DIR"
    ln -sfn "$APP" "$DIR/index.html"     # رابط رمزي: لا نسخة ثانية من 4.3 MiB
    HOST=${HOST:-0.0.0.0}                # 0.0.0.0 مطلوب للمعاينة المستضافة
    PORT=${PORT:-8080}
    ok "الملف: $APP"
    printf '  SHA-256: %s\n' "$(digest "$APP")"
    say "تقديم على http://${HOST}:${PORT} — أوقف بـ Ctrl+C"
    exec python3 -m http.server "$PORT" --bind "$HOST" --directory "$DIR"
    ;;

  *)
    die "وضع غير معروف: $MODE (verify | ui | all | serve)"
    ;;
esac
