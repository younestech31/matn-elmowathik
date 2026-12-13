# مَتْن × ActaNext — مستودع التسليم

برنامج مكتبي عربي (RTL) لتحرير العقود وإدارة الملفات والمصاريف والطباعة، يُبنى من حزم تُتحقّق سلامتها ببصمات SHA-256 ويعمل **بلا شبكة**.

## ابدأ من هنا

| أريد أن… | اذهب إلى |
|---|---|
| أجرّب البرنامج فورًا بلا تثبيت | `ActaNext-Desk-AR.html` (افتحه في متصفح حديث) |
| أبني البرنامج من المصدر | `tools/build.sh ui` ثم `tools/build.sh serve` |
| أركّب على ويندوز مكتب واحد | [`docs/WINDOWS-AR.md`](docs/WINDOWS-AR.md) — ثم `make delivery` (حزمة قابلة لإعادة الإنتاج) |
| أركّب نسخة خادم متعددة المستخدمين | [`docs/INSTALL-PLAN-AR.md`](docs/INSTALL-PLAN-AR.md) §7 |
| أفهم حالة المستودع ومشاكله | [`docs/REVIEW-AR.md`](docs/REVIEW-AR.md) |
| أقرأ الدراسة المعمارية التفصيلية | [`uploads/00-deep-study-and-architecture.md`](uploads/00-deep-study-and-architecture.md) — النسخة الأحدث المصححة |
| أتحقق من سلامة ما لديّ | `tools/verify-repo.sh` |
| أراجع الكود في Git | `src/` (مرآة نصّية للحزم) — [`src/README-AR.md`](src/README-AR.md) |
| أرى ما تغيّر ومتى | [`docs/CHANGELOG.md`](docs/CHANGELOG.md) |
| أتابع حالة التنفيذ والموانع | [`docs/STATUS.md`](docs/STATUS.md) |
| أراجع القرارات الهندسية | [`docs/DECISIONS.md`](docs/DECISIONS.md) |
| أراجع أدلة الاختبارات | [`docs/TEST-EVIDENCE.md`](docs/TEST-EVIDENCE.md) |
| أُدير إصدارًا أو أتراجع عنه | [`docs/MAINTENANCE-AR.md`](docs/MAINTENANCE-AR.md) |
| أعرف ما القادم في 0.3 | [`docs/ROADMAP-AR.md`](docs/ROADMAP-AR.md) |
| أُصدر نسخة لمكتب | [`docs/RELEASE-CHECKLIST-AR.md`](docs/RELEASE-CHECKLIST-AR.md) |
| أراجع جودة كود النواة | [`docs/CODE-REVIEW-AR.md`](docs/CODE-REVIEW-AR.md) |
| أعرف ما نحميه وممّن | [`docs/THREAT-MODEL-AR.md`](docs/THREAT-MODEL-AR.md) |
| أبلّغ عن ثغرة | [`SECURITY.md`](SECURITY.md) |

## البناء في ثلاثة أوامر

```bash
tools/build.sh verify   # فحص سلامة الحزمة وبصماتها
tools/build.sh ui       # بناء النسخة المحمولة (npm فقط)
tools/build.sh test     # اختبارات الوحدة بعد البناء (80 + 51)
tools/build.sh serve    # معاينة على 127.0.0.1:8080
```

### أو اختصارًا عبر `make`

```bash
make help              # قائمة الأهداف
make verify            # 15 فحصًا إلزاميًا
make build             # بناء مطابق بايتيًا ثم cmp
make delivery          # حزمة Windows القابلة للتوزيع (dist/)
make audits            # أرشيفات · HTML · أسرار · روابط
make clean             # حذف dist/ ومخرجات العمل المؤقتة
```

الناتج المتوقّع: `ActaNext-Desk-AR.html` بحجم 4,503,127 بايت وبصمة
`168a93639abb649cf44092def913df20c09d5596ad0c0f6bf20c6ae0cc070108`.

## تنبيه

حزمة التدريب **ببيانات مصطنعة فقط**: لا عقد نافذ، لا وصل قانوني، لا توقيع إلكتروني، لا أثر مالي، ولا تُدخل بيانات زبائن حقيقية. البرنامج لا يتصل بالشبكة: سياسة CSP تمنع ذلك.

تنبيه حول البصمات: SHA-256 هنا للتحقق من سلامة البايتات ومطابقتها لقيمة مرجعية موثوقة؛ ليس توقيعًا رقميًا ولا يثبت هوية الناشر. عند تنزيل نسخة، احصل على البصمة من قناة موثوقة مستقلة عن قناة تنزيل الملف.

تنبيه تشغيل: الأمر `npm start` (وكذلك `npm run dev`) يشغّل `server.js`، وهو خادم Express لملفات HTML التدريبية الثابتة فقط، ويستمع افتراضيًا على `127.0.0.1:3000` (أو قيمة `PORT`). يمكن تغيير الواجهة عبر `HOST` صراحةً، لكن لا تضبطها على `0.0.0.0` ولا تعرض هذا الخادم على شبكة المكتب. لا يشغّل Laravel أو PostgreSQL أو API إنتاجيًا ولا يوفّر مصادقة أو صلاحيات إنتاجية؛ لا تُدخل بيانات حقيقية.

## الرخصة

**خاصة — جميع الحقوق محفوظة** (2026 younestech31): التشغيل والنسخ الاحتياطي وإعادة البناء للتشغيل الداخلي مسموحة؛ البيع أو النشر العام ممنوعان. النصّ الكامل: [`LICENSE`](LICENSE) · المكوّنات الخارجية: [`NOTICE`](NOTICE).

## التحقّق

```bash
./tools/verify-repo.sh          # 15 فحصًا: بصمات، أرشيفات، PDF، ختم، انحراف، أسرار، حزم، src، صياغة، رقع، تدقيق، اختبار ذاتي، روابط، مفاتيح
./tools/seal.sh --check         # SHA256SUMS مقابل 62 ملفًا جذريًا مختومًا
python3 tools/check-sync.py     # لا انحراف بين الجذر والحزم
./tools/apply-patches.sh --check # رقع التحصين تُطبَّق على المصادر الحالية
python3 tools/audit-zips.py     # أمن الأرشيفات (zip-slip/تشفير/روابط)
python3 tools/audit-html.py     # CSP/شبكة/RTL في التطبيقات المحمولة
```
