# أدلة الاختبارات والتحقق — Matn × ActaNext

**آخر تحديث:** 13 ديسمبر 2026 (UTC)  
**حدود هذا السجل:** يوثق نتائج GitHub Actions الفعلية التي أمكن التحقق من حالتها؛ لا يدّعي تشغيل بيئة الخادم الكاملة أو نشر Release عام.

## تشغيلات main بعد الدمج

| Commit على main | Run ID | الحدث | النتيجة | ما يثبته |
|---|---:|---|---|---|
| `036d60a662191b7e04c959a2bde1cca7962bf8ec` | [49152129371](https://github.com/younestech31/matn-elmowathik/actions/runs/49152129371) | push | ✅ success | فحص المستودع، الختم، مرآة src، تزامن الجذر والحزم، الرقع، حزم التوزيع، البناء واختبارات Office/Press |
| `2003b5541ef9f625731d6f512641e22b250296fd` | [49152894502](https://github.com/younestech31/matn-elmowathik/actions/runs/49152894502) | push | ✅ success | إعادة نجاح الفحص والبناء والاختبارات بعد تحديثات الوثائق |
| `da058d97f7018308bd57d81c64695893989d239b` | [49153448279](https://github.com/younestech31/matn-elmowathik/actions/runs/49153448279) | push | ✅ success | إعادة نجاح الفحص والبناء والاختبارات بعد ربط الدراسة المعمارية |
| `239852c361d04d415aeae2d56ca455234ed39b0b` | [49153818869](https://github.com/younestech31/matn-elmowathik/actions/runs/49153818869) | push | ✅ success | نجاح الفحص والبناء والاختبارات بعد إضافة سجلات الحالة والقرارات والأدلة |
| `4dcc88f84d5ce6e9fbdeb21797e340f344e1d179` | [49154196141](https://github.com/younestech31/matn-elmowathik/actions/runs/49154196141) | push | ✅ success | نجاح الفحص والبناء والاختبارات بعد تحديث سجلات الحالة والأدلة |
| `da20ba1ee31804adec6a820c63a97e5e9ada401e` | [49154858350](https://github.com/younestech31/matn-elmowathik/actions/runs/49154858350) | push | ✅ success | نجاح فحص المستودع والبصمات و`npm run lint` والبناء واختبارات Office/Press بعد ربط خادم التدريب محليًا |

## الوظائف والأوامر التي ينفذها CI

### سلامة المستودع والبصمات

- `./tools/verify-repo.sh`
- `bash tools/seal.sh --check`
- `python3 tools/src-unpack.py --check`
- `python3 tools/check-sync.py`
- `bash tools/apply-patches.sh --check`
- التحقق من ملفات `*-SHA256.txt` القديمة.
- `tools/make-delivery.sh` مرتين ومقارنة SHA-256 لحزمة ZIP لإثبات قابلية إعادة الإنتاج.
- `sha256sum --check --strict SHA256.txt` داخل مجلد حزمة Windows.
- `unzip -tqq` لحزمة ZIP الناتجة.

### البناء والاختبارات

- `./tools/build.sh ui --clean` — بناء النسخة المحمولة ومطابقتها بايتيًا مع الملف المنشور.
- `./tools/build.sh test` — تشغيل اختبارات Office وPress بعد البناء.
- وظيفة `verify.yml` الحالية لا تتجاوز الأخطاء باستخدام `continue-on-error`.

### فحوص صيغة الإصدار

اختبار `tools/validate-release-version.sh` ضمن `tests/tools-selftest.sh`:
- يقبل `1.0` و`1.0.3`.
- يرفض `v1.0`، `1`، `1.0.0.0)، الأصفار البادئة، الإصدار الفارغ، ومدخل shell injection.

## ما لم يثبت بعد

- لم يُنفّذ مسار النشر العام من `release.yml` عبر tag أو GitHub Release.
- لم يكتمل قبول خادم Laravel/PostgreSQL الكامل، بما فيه اختبارات HTTP وRLS والعزل متعددة المكاتب في بيئة تشغيل كاملة ضمن هذه الجولة.
- لم يكتمل تمرين القبول المستقل الكامل لمستند DOCX في جولة التدقيق الأصلية.
- لم يثبت اختبار استعادة نسخة احتياطية على جهاز آخر، أو UAT مهني موقع، أو اختبار اختراق مستقل.
- لا توجد نتائج تسمح بوصف المنتج بأنه إنتاجي أو معتمد.

## تفسير النتائج

نجاح CI يثبت نجاح الأوامر التي نفذها هذا workflow على النسخة المعنية. لا يثبت صحة كل قاعدة قانونية أو تعريفة، ولا يكافئ توقيعًا رقميًا، ولا يغني عن اختبار بيئة الخادم أو مراجعة المهنة والخصوصية.
