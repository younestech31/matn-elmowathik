# `src/` — مرآة المصادر القابلة للمراجعة

هذا المجلد **ليس مدخل البناء**. مدخل البناء الرسمي هو حزم `ZIP` في جذر المستودع (بصماتها مثبّتة داخل `tools/assemble.py` و`tools/verify.py`). وظيفة `src/` أن تجعل الكود والوثائق **مقروءة وقابلة للمراجعة في Git** بدل أن تبقى محبوسة في أرشيفات ثنائية.

## القاعدة

| يُنسخ إلى `src/` | لا يُنسخ |
|---|---|
| كود `py · mjs · js · vue · php · css` | مخرجات مبنيّة: `*.html` في جذر الحزمة |
| مخططات `svg · mmd`، API `json/yaml/xml` | مستندات `pdf · docx · xlsx` |
| قواعد بيانات `sql`، إعدادات `json/toml/ini/lock` | صور وخطوط `png · jpg · woff2 · ttf` |
| وثائق `md · txt · csv` | `examples/ · samples/ · reports/ · captures/` |
| اختبارات وأدوات الحزمة | أرشيفات `zip`، وملفات أكبر من 512 KiB |

المبرّر: المراجعة تحتاج الكود لا نسخة ثانية من المخرجات. المستودع كان يحتوي أصلًا على 52 MiB مكرّرة بايتًا (انظر `docs/REVIEW-AR.md` P1-1)، وفكّ كل شيء كان سيضاعف ذلك.

**النتيجة الحالية:** 9 حزم · **744 ملفًا** · ≈ 12 MiB (بدل ≈ 101 MiB لفكّ كامل).

## الاستعمال

```bash
python3 tools/src-unpack.py            # توليد/تحديث src/ من الحزم
python3 tools/src-unpack.py --check    # التحقّق: لا تعديل ولا حذف ولا زيادة
python3 tools/src-unpack.py --list     # ما سيُفكّ دون كتابة
```

`--check` يقارن كل ملف ببصمته داخل الحزمة، ويكشف: ملفًا معدَّلًا، ناقصًا، أو زائدًا، أو حزمة تغيّرت بصمتها. وهو مدمج في `tools/verify-repo.sh`.

## قواعد العمل

1. **لا تعدّل `src/` يدويًا** — أي تعديل يُفقد عند إعادة التوليد، و`--check` سيفشل.
2. التعديل الحقيقي يكون في الحزمة/المصدر، ثم `tools/src-unpack.py` لتحديث المرآة.
3. عند تغيير أي حزمة: شغّل `tools/build.sh verify` أولًا، ثم `--check`، ثم أعد البناء للمقارنة.

## استعادة الشجرة الكاملة لحزمة

`src/` لا يكفي للبناء (الخطوط والصور والمخرجات مستثناة). للبناء أو الفحص البصري:

```bash
unzip -q ActaNext-Matn-Desk.zip -d /tmp/matn-full      # شجرة كاملة
tools/build.sh ui                                      # أو البناء الرسمي
```

## خريطة الكود المهم

| المجلد | ما تجده |
|---|---|
| `ActaNext-Matn-Desk/overlay/` | طبقة الدمج: `office/web/link/{pages,transfer}.js`, `Toolroom.vue`، `inbox.js` |
| `ActaNext-Matn-Desk/tools/` | سلسلة البناء: `assemble.py`, `verify.py`, `proof.py`, `replay.py`, `case_proof.py` |
| `ActaNext-Matn-Finance/` | خادم المكتب: `app/Services/*`, `db/00{1..5}-*.sql`, `routes/api.php`, `domain/*.mjs`, `web/` |
| `ActaNext-Matn-Press/` | الطباعة والخزانة: `src/`, `bridge/domain/*`, `web/`, `tools/` |
| `ActaNext-Matn-Flow/` | التسجيل والنشر: `module/` |
| `ActaNext-Matn-Archive/` | الأرشيف: `core/` (بحث، OCR، رفّ), `client/`, `module/office/db/007-archive.sql` |
| `ActaNext-Matn-Studio/`, `ActaNext-Matn-Office/` | نسختا استوديو/مكتب سابقتان — للمقارنة فقط |
| `ActaNext-Matn-Design-Kit/blueprint/` | المخططات الثلاثة (architecture, erd, lifecycle) |
| `Matn-Engineering/` | حزمة المحرّر: `service/` (engine, bridge, schema.sql), `specs/`, `src/` |

## حالة المزامنة

آخر توليد: `python3 tools/src-unpack.py` · التحقّق: `python3 tools/src-unpack.py --check` → `✔ src/ مطابق للحزم`.
