# حدود التنفيذ الفعلية · 0.2.0

المسارات تحت `/api/v1` كما في `routes/api.php`؛ **29 عملية**. هذه مجموعة محدّدة من دراسة التصميم مع عمليات إضافية للجلسة والملف والتكليف والعينات، وليست تطبيقًا لجميع مسارات الدراسة. لا تتعامل المحاكاة المحمولة مع HTTP.

## تبادل الجلسة والأوامر

- `GET session` يعلن `demo` و`allowFiles` والحسابات التدريبية. `POST session` مع `{"login":"oran.writer"}` في وضع التدريب يعيد رمزًا عشوائيًا صالحًا ساعتين. `DELETE session` يبطله. تُخزن بصمة الرمز في قاعدة المختبر؛ يرسل العميل `Authorization: Bearer …` دون ملفات تعريف ارتباط. لا تسجّل قيمة الرمز أو محتوى العقد في السجلات.
- `Content-Type: application/json` للأجسام. حد البوابة 2,200,000 بايت للأوامر المعتادة و2,950,000 لطلب الإثبات المحمّل Base64. فحص JSON بعمق 48، أسماء ASCII مقيدة بلا تكرار ولو بعد فكّ التهريب. الأرقام أعداد صحيحة آمنة فقط، بلا exponent أو كسور JSON؛ الثمن والمساحة والحصص سلاسل. لا ترسل مكتبًا أو فاعلًا أو صفته في الجسم.
- أرسل `Idempotency-Key` مستقلًا لكل **قصد** كتابة؛ لا يلزم للجلسة والتحقق القرائي. مثال مناسب UUID عشوائي. لا تُعد استعماله لقصد آخر. عند انقطاع الرد أعد الطلب بالكود والطريقة والعناوين والمسار والجسم نفسها. تكرار الإيصال لا يضمن استمرار الرأس على حاله. `X-Command-Id` ثابت لطلب أعمال ناجح مكرر، و`X-Trace-Id` لكل محاولة. إعادة طلب قديم لا تتجاوز فحص صلاحية الوصول.
- `PUT` و`PATCH` على `document` يحتاجان `If-Match` بوسم قوي واحد من قراءة الوثيقة. لا تستخدم `*` أو `W/` أو قائمة وسوم. التحكّم بالاستقبال والوثائق والأرشفة عبر `generation`. تثبيت إصدار العمل بإرسال `revisionId,contentSha256`، ويضاف `expectedStateVersion` للقرار. هذا الأخير يطابق `stateVersion` من رأس العقد، لا رتبة الإصدار.
- عند خطأ أعمال تقرأ `code,message,fields,trace`. لا يعاد الجسم الحساس تلقائيًا. حالات أساسية: `400` نقل أو وسم، `401` هوية، `403` منع، `404` غير متاح، `409` تعارض حالة/قصد، `412` رأس أحدث، `413` تجاوز الحجم، `422` قواعد، `428` شرط غائب، `429` حد دخول، `503` مكوّن غير متاح أو معاملة فاشلة. لا ترسل آخر تعديل بقوة بعد 412.

## العمليات

| الطريقة | المسار | الوظيفة / المدخل |
|---|---|---|
| GET / POST / DELETE | `session` | الإعلان / فتح الجلسة / إبطالها |
| GET | `workspace` | المستخدم والفريق والملفات المكلّف بها وآخر 160 حدثًا |
| GET | `act-types` | نوع البيع `sale.v1` |
| GET | `act-types/{typeId}/templates` | النماذج وإصداراتها وبصماتها |
| POST | `dossiers` | `form` → إنشاء مرجع وارد، 201 |
| GET | `dossiers/{dossier}` | حزمة الملف: generation، رأس العقد والوثيقة والمرفقات والتكليفات والإصدارات والتعليقات والمهام |
| PUT | `dossiers/{dossier}/intake` | `generation,form`، قبل إنشاء العقد |
| POST | `dossiers/{dossier}/archive` | `generation,archived`، أرشفة قابلة للعكس |
| POST | `dossiers/{dossier}/assignments` | `member,allow` بقرار مراجع؛ لا إزالة للمالك أو المراجع |
| POST | `dossiers/{dossier}/evidence` | `generation,key,sample:true` أو `name,content` بدل sample عند إتاحة الرفع، 201 |
| POST | `dossiers/{dossier}/evidence/withdraw` | `generation,key,id`، سحب من القائمة النشطة دون حذف سجل الإثبات |
| GET | `dossiers/{dossier}/evidence/{evidence}` | تنزيل نسخة نشطة فقط |
| POST | `dossiers/{dossier}/acts` | `generation,templateVersionId` → أول مراجعة ذرّية، 201 |
| GET | `acts/{act}` | حالة تحرير العقد ورقمها وبصمة الإصدار |
| GET | `acts/{act}/document` | CDM مباشرة مع `ETag, X-Revision-Id, X-Content-SHA256` |
| PUT | `acts/{act}/document` | جسم CDM كامل، لا HTML |
| PATCH | `acts/{act}/document` | `entries,clear`؛ اقتراحات الحقول كلها أو لا شيء |
| POST | `acts/{act}/document/validate` | تثبيت الرأس → `ready,errors,notes,counts` |
| GET | `acts/{act}/revisions` | قائمة مختصرة للأحدث أولًا |
| GET | `acts/{act}/revisions/{revision}` | محتوى مجمّد تحت `cdm` |
| POST | `acts/{act}/restorations` | تثبيت الرأس و`fromRevisionId,reason` |
| POST | `acts/{act}/reviews` | تثبيت الرأس، `expectedStateVersion,action` و`reason` للإعادة وإعادة الفتح |
| POST | `acts/{act}/comments` | تثبيت الرأس و`body,clauseId` أو بند فارغ `null`، 201 |
| POST | `acts/{act}/renders` | تثبيت إصدار مسموح به وطلب مسودة عربية، 202 |
| GET | `jobs/{job}` | الحالة، ثم `resultId,digest` عند النجاح |
| GET | `artifacts/{artifact}` | بايتات النتيجة مع `X-Bytes-SHA256` |
| GET | `acts/{act}/audit` | سلسلة أحداث ملف العقد |

## مثال مختصر

استخدم الملفين `tests/integration.py` و`tests/browser.py` لعرض تبادلات كاملة قابلة للتكرار. العبارات بين الأقواس أدناه وصفية وليست معرّفات صالحة جاهزة.

```json
{"form":{"type":"flat","city":"وهران","date":"2026-12-12","delivery":"2027-01-15","sellers":[{"kind":"person","name":"طرف تجريبي","share":"1/3"},{"kind":"person","name":"طرف تجريبي","share":"2/3"}],"buyer":{"kind":"person","name":"طرف ب"},"address":"إقامة التدريب، وهران","titleNo":"SIM-042","area":"103.50","price":"8500000"}}
```

مفاتيح الوثائق `sellerId,buyerId,title` إلزامية للإرسال و`plan` اختياري. استعمل رقم `generation` من آخر استجابة، والنموذج `sale.flat.v1_2` للشقة. اقرأ رأس الوثيقة قبل الربط:

```json
{"entries":[{"key":"seller","value":"قيمة صريحة"},{"key":"seller","value":""},{"key":"area","value":"١٠٣٫٥٠"}],"clear":[]}
```

`occurrenceId` عند إرساله يجب أن يعود إلى الحقل في مراجعة الأساس نفسها. عدم وجود قيمة لا يعني المسح. لطلب مسح التسليم أرسل `{"entries":[],"clear":["delivery"]}`. لا ترفع قيمةً مشتقة لحصة ثابتة.

مسار القرار: `draft → submit → review → approve → approved` أو `review → return → draft` أو `approved → reopen → draft` بذكر السبب. المراد **اعتماد داخلي لا توقيع**. وضع الإخراج الوحيد:

```json
{"revisionId":"<من النسخة المطلوبة>","contentSha256":"<بصمة تلك النسخة>","format":"docx","purpose":"review","locales":["ar"],"layoutVersionId":"review.ar.v1"}
```

الحالات: `pending → running → done | failed`. في حال تكرار طلب الإخراج نفسه بقصد جديد تُعاد المهمة المثبّتة نفسها إن وُجدت؛ بعد فشلها يمكن طلب استئنافها ضمن التفويض. يُعاد فحص الوصول عند التنزيل. لا تحاول استخدام مسار التوليد لإرسال ملف رسمي أو ضريبي.
