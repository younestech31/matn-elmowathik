#!/usr/bin/env python3
"""Create a blank human-acceptance workbook from the frozen delivery evidence.
Optional tool; requires openpyxl 3.1.5. Does not edit an existing workbook.
"""

from pathlib import Path
from datetime import datetime
from io import BytesIO
from zipfile import ZipFile, ZIP_DEFLATED
import json, csv, re, argparse

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Border, Side, Font, PatternFill
from openpyxl.utils import get_column_letter as letter
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.worksheet.hyperlink import Hyperlink
from openpyxl.formatting.rule import FormulaRule
from openpyxl.worksheet.page import PageMargins

BASE = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("output", type=Path, help="Use a new .xlsx filename")
args = parser.parse_args()
if args.output.suffix.lower() != ".xlsx" or args.output.exists():
    parser.error("Use a new output filename with .xlsx extension.")

# These captions follow the assertions in the same order as the evidence.
labels = {
    "D": """ثلاثة نماذج مختلفة مع تثبيت مصدر كل نموذج
اسمان متطابقان بلا دمج هوية الدور أو نسخة الطرف أو الحصة
جمع الحصص بكسور صحيحة ورفض المجموع الخاطئ
تحويل الأرقام العربية والسنتيمات من دون حساب عشري عائم
حفظ القيم الناقصة مع حجب مراجعة الصفر والتواريخ غير الصالحة
قيمة واحدة تحدث المواضع الثلاثة ولا تغيّر البائع المشابه
رفض القيم المتعارضة في كلا الترتيبين بلا تطبيق جزئي
توحيد القيم الرقمية المتكافئة والمسح الصريح
منع تغيير حقل الموضع أو تكرار هويته والسماح بنقله
إدراج موضع جديد لقيمة قائمة دون تغيير هوية الطرف
منع حذف البند المحمي أو نقله أو تغيير اسمه أو فك قفله
ضبط هوية النموذج ومعلوماته وحقوله على الخادم
منع اعتماد نص فارغ وحقل إلزامي بلا موضع ورمز غير مربوط
إظهار نقل البند واختلاف القيمة في المقارنة
تطبيع الحروف وترتيب المفاتيح والحفاظ على ترتيب القوائم
ضوابط نصوص الوثيقة وحدود الحجم
استرجاع القيم وإسقاطها على بيانات الملف مع حفظ بصمة المحتوى
رفض بصمة خاطئة أو مصيّر مختلف وثبات بايتات Word للإصدار
إعادة حالات الربط أ، ب، ج على مثال بمفتاحين
قفل حصص البيع المشترك وربط العرض بهوية صاحب الحصة""",
    "H": """رفض الطلب دون جلسة وتكرار مفاتيح JSON والمحارف والأرقام الممنوعة
مكتبان وحسابات نشطة وعزل على مستوى الصفوف دون نطاق افتراضي
إعادة فتح ملف بالقصد نفسه ومنع اختلاف القصد وعبور النطاق
رفض جيل استقبال قديم ونموذج خاطئ وحصص خاطئة وعقد ثانٍ
بائعان متشابهان بحصتين مختلفتين وثلاث نسخ أطراف مستقلة
اشتراط وسم قوي، وعدم إنشاء إصدار عند قراءته أو حفظه بلا فرق
ردّ تغيير البند المحمي والثقة المصطنعة وتكرار معرّف الموضع
رفض دفعة متضاربة في كلا الاتجاهين دون تغيير الحقل المستقل
سحب الإثبات يمنع الإرسال وتنزيل النسخة المسحوبة
حفظ مع نقص سند ومطابقة الإسقاط وعدم تكرار أثر الطلب المعاد
سحب التكليف يمنع إيصالًا سابقًا والقراءة لا تمنح الكتابة
صورة PNG تجريبية وفحص النوع والصلاحية والبصمة والتعويض
تزامن كاتبين على قفل واحد: نجاح 200 ورفض 412
تزامن طلبين متكافئين: حفظ واحد وإيصال واحد
افتعال فشل الإيصال وإلغاء المعاملة بما فيها الحدث وصندوق الإرسال
إعادة التنفيذ ثم استرداد مراجعة أقدم دون محو التاريخ
قفل المراجعة وعدم اعتماد الكاتب لنفسه وتثبيت التعليق وحجب النسخة النهائية
توليد الإصدار 7 بعد بلوغ 8 ومطابقة الفقرات والتذييل واتجاه الكتابة
إعادة استعمال الناتج، وفحص التكليف عند التنفيذ وإعادة المحاولة
قرار مستقل وإعادة فتح معلّلة وأرشفة واسترجاع
ثبات المراجعات والقرارات والأحداث وربط كل حدث بسجل إرسال
إعادة مسارات النقص والتعارض والإبطال والمراجعة والإخراج في المكتب الثاني
إبطال الجلسة على الخادم عند الخروج""",
    "W": """البحث والتصفية والتنبيهات وحالة انعدام النتائج
الأطراف والنماذج والأرشيف والنشاط والفريق ودليل الاستخدام
استقبال بائعين بالاسم نفسه وحصتين مختلفتين وثمن ومساحة بأرقام عربية
حفظ تلقائي وتحديث ثلاثة مواضع ثم إعادة فتح الملف
حجب الدفعة واختيار القيمة الثانية وحفظ المرجع معها بإصدار واحد
كتابة عربية متعددة الأسطر وتغليظ وإدراج حقل عند المؤشر
نسخ بمعرّف جديد وقص بالمعرّف نفسه حتى بعد إعادة الفتح
لصق نص خارجي وإضافة بند ونقله والتراجع وإعادة التنفيذ وقفل الختام
الوصول إلى المانع وسحب عينة الإثبات وإعادتها والتحقق من الخادم
تنزيل Word بمحتوى مختلط ومطابقته بالمعاينة وطباعة PDF عادي
حجب الرد الأول المقبول وإعادة الطلب ذاته مع أثر واحد
حسابان ورفض حفظ قديم وتنزيل نسخة محلية ثم حفظ الاختيارات
مقارنة نسختين وإضافة استعادة منسوبة إلى مصدرها
إرسال وقفل وتعليق وإعادة للتعديل ثم اعتماد المراجعة المنقحة
تكليف القارئ وفحص سجل الحدث وانتقال نظيف إلى المكتب الآخر
اختيار الحقل وفتحه في لوحة الهاتف وحفظه وإعادة تحميله
ردّ تحديث متأخر لا يستبدل كتابةً بدأت أثناء انتظار القراءة
كتابة جديدة أثناء حفظ معلّق تصل بالترتيب، دون تكرار المراجعات
لا تنزيل متأخر لمسودة Word بمرجع ملف آخر بعد الانتقال إليه
ردّ قديم من وهران لا يعيد حسابها أو نتائجها بعد تبديل المكتب إلى تلمسان
فحص الطلبات الخارجية وأخطاء الصفحة والاستجابات غير المتوقعة""",
    "L": """ملف محلي وحسابات التدريب وعناصر الحقول المترابطة
الاحتفاظ بالتعديل في تخزين المتصفح بعد إعادة الفتح
مقارنة تعديل متأخر بين تبويبين دون استبدال صامت
مطابقة البصمة وملف Word بايتًا ببايت مع نواة Node
التبديل إلى المراجع وقفل الاعتماد في المحاكاة
استقبال كامل مع عينات الإثبات وإنشاء مسودة
تجربة إطار معزول والتصريح بالحفظ المؤقت في الذاكرة
عدم طلب موارد خارجية أو حدوث استثناءات صفحة""",
}
manual = [
    (
        "التهيئة",
        "كاتب 1",
        "افتح مكتب التجربة، وسجّل اسم المكتب ورمز نسخة البرنامج فقط.",
        "تظهر ملفات مكتبك التجريبية وحدها. لا تكتب أي بيانات عميل.",
        "H02",
    ),
    (
        "الاستقبال",
        "كاتب 1",
        "افتح ملف شقة جديدًا، وعبّئ المثال واحفظ وغادر. عُد إلى الملف وأكمل الاستقبال.",
        "له مرجع واحد، ويمكن استئناف الوارد قبل إنشاء العقد.",
        "H03 · W03",
    ),
    (
        "أ · الهوية",
        "كاتب 1",
        "أضف بائعًا بالاسم نفسه. جرّب ثلثًا لكل بائع ثم ثلثًا وثلثين.",
        "لا تُقبل الحصص الناقصة لإنشاء العقد. يبقى البائعان مستقلين.",
        "D02 · H05",
    ),
    (
        "أ · العقار",
        "كاتب 1",
        "أدخل مساحة ١٠٨٫٥ وثمن ٨٥٠٠٠٠٠ ومرجع سند اختباريًا، واختر نموذج الشقة.",
        "تعكس الورقة العنوان والقيم الصحيحة دون تحويل الثمن إلى رسم.",
        "D04 · W03",
    ),
    (
        "أ · الإثبات",
        "كاتب 1",
        "أرفق العينات المطلوبة وأنشئ المسودة، ثم اسحب عينة سند الملكية.",
        "يتاح حفظ المسودة ولا يمكن إرسالها للمراجعة. يظهر موضع المانع.",
        "H09 · W09",
    ),
    (
        "أ · الربط",
        "كاتب 1",
        "عدّل اسم البائع الأول وانتظر «محفوظ». أعد فتح الملف.",
        "تتغير المواضع الثلاثة ويبقى اسم الثاني وحصته دون تغيير.",
        "D06 · W04",
    ),
    (
        "أ · المقترحات",
        "كاتب 1",
        "أعط اسمين مختلفين في تعبئة المواضع وأدخل مرجعًا آخر. اعكس الترتيب ثم احسم الاختيار.",
        "لا تُطبّق الدفعة قبل الحسم ولا يفوز الترتيب. بعده تُكتب القيم دفعة واحدة.",
        "D07 · W05",
    ),
    (
        "أ · المتن",
        "كاتب 1",
        "أضف بندًا فارغًا، وسمّه واكتب سطرين. انسخ حقلًا ثم قصّه وانقله داخل العقد.",
        "يظل الربط حيًا. النسخ يولّد موضعًا والقص ينقله. لا يتغيّر الختام المحمي.",
        "D09 · W07",
    ),
    (
        "أ · الاكتمال",
        "كاتب 1",
        "عدّل ترتيب البند ثم تراجع وأعد التنفيذ. أعد عينة السند واطلب الفحص.",
        "الترقيم يتبع الترتيب. يختفي مانع الإثبات ويُفحص الإصدار المحفوظ.",
        "W08 · W09",
    ),
    (
        "ب · نافذتان",
        "الكاتبان",
        "استخدما نافذتين مستقلّتين بحسابين مختلفين. افتحا مرجع الملف والإصدار نفسه.",
        "افحصا تطابق المرجع ورقم الإصدار قبل البدء.",
        "H13 · W12",
    ),
    (
        "ب · تعارض",
        "الكاتبان",
        "احفظ اسم البائع في الأولى. غيّره في الثانية لقيمة أخرى وعدّل المشتري أيضًا.",
        "لا تُستبدل النسخة الأحدث. تظهر المقارنة وتبقى نسخة الكاتب الثاني قابلة للتنزيل.",
        "W11 · W12",
    ),
    (
        "ب · تسوية",
        "كاتب 2",
        "احتفظ باسم البائع المحفوظ وتعديل المشتري المحلي، ثم احفظ وأعد الفتح.",
        "تظهر القيمتان المختارتان كما حُسمتا ولا يُفقد التعديل المستقل.",
        "W12",
    ),
    (
        "ب · استعادة",
        "كاتب 1",
        "حدّث النافذة الأولى، وقارن إصدارين، واستعد نسخة مختلفة مع سبب.",
        "تنشأ مراجعة جديدة من مصدر معلوم. تبقى الإصدارات السابقة ظاهرة.",
        "H16 · W13",
    ),
    (
        "ج · قرار",
        "كاتب 1",
        "أرسل إصدارًا جاهزًا وسجّل رقمه في الملاحظة. افحص أزرار الكاتب بعد الإرسال.",
        "يُقفل المحرّر ولا يستطيع الكاتب اعتماد عمله.",
        "H17 · W14",
    ),
    (
        "ج · تعليق",
        "المراجع",
        "افتح الإصدار وأضف ملاحظة على بند. اطلب مسودة Word ثم أعد الملف بسبب واضح.",
        "يشير التعليق إلى الإصدار وتظهر ملاحظة الإعادة للكاتب.",
        "W14",
    ),
    (
        "ج · تثبيت",
        "كاتب 1",
        "عدّل رأس المسودة المحالة. من الإصدارات اطلب Word للنسخة السابقة.",
        "الرأس أحدث، لكن المرجع والرقم والنص في Word تخص الإصدار المطلوب. قارن في برنامج المكتب.",
        "H18 · W10",
    ),
    (
        "ج · اعتماد",
        "المراجع",
        "بعد إعادة الإرسال راجع الإصدار الجديد واعتمده داخليًا فقط.",
        "يُقفل التحرير. القرار مرتبط بالإصدار ولا تُعرض العملية كتوقيع.",
        "H20 · W14",
    ),
    (
        "التكليف",
        "المراجع والقارئ",
        "كلّف قارئًا بهذا الملف، ثم اسحب التكليف. حدّث جلسة القارئ وحاول فتحه مجددًا.",
        "لا صلاحية تعديل للقارئ. يمنع طلب جديد بعد السحب. لا تفترض محو ملف نُزّل سابقًا.",
        "H11 · W15",
    ),
    (
        "العزل",
        "المراجع",
        "ابحث عن اسم اصطناعي فريد مخصّص لأحد المكتبين. بدّل المكتب وابحث مرة أخرى.",
        "لا نتيجة من المكتب السابق. قد تتشابه أرقام الملفات لأن الترقيم مستقل.",
        "H22 · W20",
    ),
    (
        "الطباعة",
        "الموثّق",
        "افتح عينة Word تجريبية وعاين اتجاه النص والمبلغ والعنوان وفواصل الصفحات والتذييل.",
        "سجّل ملاحظات الجهاز والخط والتخطيط. هذه معاينة إنسانية وليست نتيجة آلية مسبقة.",
        "W10 · A07",
    ),
]
# Human decisions stay open even if a supporting check is green.
gateNotes = [
    (
        "مفتوحة",
        "لا توجد بيانات حقيقية؛ السيناريو تعليمي.",
        "تحديد المسؤول والمستضيف والصلاحيات وحقوق النصوص قبل أي بيانات فعلية.",
    ),
    (
        "جزئية",
        "مكتبان، جلسات تدريب وإبطال تكليف وفصل نتائج بحث ومخرجات. H02، H11، H22، W20.",
        "هوية فعلية ومصادقة متعددة وفحص الإبطال والأجهزة وتفويضات المكتب.",
    ),
    (
        "دليل مختبري",
        "تزامن فعلي وتكافؤ الطلبات وتراجع ذري واختبار استعادة. H13–H16 وملف restore.json.",
        "مراجعة مستقلة للبنية والتشغيل؛ لا موزّع خارجي للأحداث في هذا الإصدار.",
    ),
    (
        "جزئية",
        "ربط وقص وإدراج وتعارض ومهلات وحماية بنود في Chromium. D06–D13، W04–W08، W17–W18.",
        "اعتماد المتصفحات ولوحات المفاتيح وقارئ الشاشة وطرق الإدخال المستهدفة.",
    ),
    (
        "جزئية",
        "بيع كامل وبالأصالة، تشابه أسماء، كسور مقفلة وثلاثة أصناف عقار. H05 وD20.",
        "إجازة مهنية للصيغ والتمثيل والتذكير والتأنيث وتاريخ الحصص والإصدارات.",
    ),
    (
        "خارج النطاق",
        "الثمن حقل بالعقد. لا تحرير لنسب رسوم أو تحصيل أموال.",
        "مصادر سارية وحالات محاسبية مرجعية واعتماد مختص مستقل.",
    ),
    (
        "جزئية",
        "تثبيت Word عربي ومطابقة فقرات ومراجع وبصمات. H18 وW10 وW19.",
        "أجهزة حقيقية وطباعة وفحص التخطيط واللغة الثانية والأرشفة القياسية.",
    ),
    (
        "جزئية",
        "دورة عمل داخلية وجزء من البحث وأرشفة عمل قابلة للعكس. H20.",
        "لا آجال رسمية أو إيداع. توثيق البديل اليدوي والاستثناءات والآجال.",
    ),
    (
        "جزئية",
        "استعادة قاعدة منفصلة ومطابقة الأثر والمخرجات. لا إعادة للجلسات.",
        "حمل فعلي، تعافٍ على جهاز آخر، مفاتيح وتشفير ومراقبة وتدقيق مستقل.",
    ),
    (
        "لم تبدأ",
        "لا ترحيل ولا اتصال بقاعدة خارجية.",
        "الجرد المصرّح به، التجربة الجافّة، المطابقة والتراجع والتشغيل الموازي.",
    ),
    (
        "معطّلة",
        "لا قنوات رسمية أو توقيع. الاعتماد قرار داخلي.",
        "استشارة محلية ومواصفات واعتماد منفصل لكل قناة قبل أي تفعيل.",
    ),
    (
        "معطّلة مهنيًا",
        "ملف HTML محاكاة منفصلة ببيانات مصطنعة. لا OCR أو ذكاء اصطناعي.",
        "ضوابط الجهاز والخصوصية والمفاتيح والاسترجاع. لا تعديل رسمي محلي.",
    ),
]


def readjson(name):
    return json.loads((BASE / ("evidence/" + name + ".json")).read_text(encoding="utf8"))


log = (BASE / "evidence/run.log.txt").read_text(encoding="utf8")
reports = {x: readjson(x) for x in ["integration", "browser", "portable", "restore"]}
ntests = re.findall(r"^ok \d+ - (.+)$", log, flags=re.M)
proofs = [
    ("D", "نواة العقد", ntests, "run.log.txt"),
    ("H", "HTTP · PostgreSQL", reports["integration"]["tests"], "integration.json"),
    ("W", "واجهة المكتب", reports["browser"]["tests"], "browser.json"),
    ("L", "المحاكاة المحلية", reports["portable"]["tests"], "portable.json"),
]
assert "# fail 0" in log and "Acceptance complete." in log
assert [len(t) for _, _, t, _ in proofs] == [20, 23, 21, 8]
assert all(reports[g]["passed"] == n for g, n in [("integration", 23), ("browser", 21), ("portable", 8)])
with (BASE / "docs/decision-gates.csv").open(encoding="utf-8-sig") as f:
    gates = list(csv.reader(f))[1:]
assert len(gates) == len(gateNotes) == 12

wb = Workbook()
wb.remove(wb.active)
wb.properties.title = "ActaNext × مَتْن | محضر قبول مسار البيع العقاري"
wb.properties.creator = "ActaNext × مَتْن"
wb.properties.subject = "تجربة تدريبية ببيانات مصطنعة فقط · 0.2.0"
wb.properties.created = datetime(2026, 12, 12, 12)
ink = "193E43"
pine = "075B54"
teal = "087E6D"
gold = "9F6622"
gray = "455E69"
white = "FFFFFF"
pale = "EFF8F4"
frost = "F3F7F8"
rose = "FBE6E2"
blue = "1D5B8A"
sky = "EDF5FF"
sand = "FFF5E1"
light = "D9E7E5"
line = Side(style="thin", color=light)


def paint(c, text, fill=white, color=ink, sz=11, bold=False, align="right", ltr=False, edge=False):
    c.value = text
    c.fill = PatternFill("solid", fgColor=fill)
    c.font = Font(name="Arial", size=sz, bold=bold, color=color)
    c.alignment = Alignment(
        horizontal=align,
        vertical="center",
        readingOrder=1 if ltr else 2,
        wrap_text=True,
        indent=0 if align == "center" else 1,
    )
    if edge:
        c.border = Border(bottom=line)
    return c


def bar(s, r, a, b, txt, fill=pine, color=white, sz=11, bold=True, align="right", ltr=False):
    if a < b:
        s.merge_cells(start_row=r, end_row=r, start_column=a, end_column=b)
    return paint(s.cell(r, a), txt, fill, color, sz, bold, align, ltr)


def setup(name, title, note, widths, accent=teal, zoom=83):
    s = wb.create_sheet(name)
    s.sheet_view.rightToLeft = True
    s.sheet_view.showGridLines = False
    s.sheet_view.zoomScale = zoom
    s.sheet_properties.pageSetUpPr.fitToPage = True
    s.page_setup.fitToWidth = 1
    s.page_setup.fitToHeight = 0
    s.page_setup.orientation = "landscape"
    s.page_setup.paperSize = s.PAPERSIZE_A3
    s.page_margins = PageMargins(left=0.28, right=0.28, top=0.4, bottom=0.45, header=0.15, footer=0.22)
    s.sheet_properties.tabColor = accent
    s.oddFooter.center.text = "ActaNext × مَتْن   /   0.2.0   ·   &P  /  &N"
    s.oddFooter.center.size = 9
    s.row_dimensions[1].height = 37
    s.row_dimensions[2].height = 34
    s.row_dimensions[3].height = 7
    n = len(widths)
    for j, v in enumerate(widths, 1):
        s.column_dimensions[letter(j)].width = v
    bar(s, 1, 1, n, title, "123F42", white, 16)
    bar(s, 2, 1, n, note, pale, pine, 11, False)
    return s


def heading(s, cols, line4, rows, freeze="B6"):
    n = len(cols)
    s.row_dimensions[4].height = 27
    s.row_dimensions[5].height = 33
    bar(s, 4, 1, n, line4, sand, gold, 10)
    for j, label in enumerate(cols, 1):
        paint(s.cell(5, j), label, pine, white, 11, True, "center")
    s.freeze_panes = freeze
    s.auto_filter.ref = f"A5:{letter(n)}{5 + rows}"
    s.print_title_rows = "1:5"
    s.print_area = f"A1:{letter(n)}{5 + rows}"


def dropdown(s, rng, items):
    dv = DataValidation(type="list", formula1='"' + ",".join(items) + '"', allow_blank=True)
    dv.showErrorMessage = True
    dv.errorTitle = "قيمة غير مدرجة"
    dv.error = "اختر من القائمة المتاحة."
    s.add_data_validation(dv)
    dv.add(rng)


def heat(s, rng, cell, text, shade, fg):
    s.conditional_formatting.add(
        rng,
        FormulaRule(
            formula=[f'{cell}="{text}"'],
            font=Font(bold=True, color=fg),
            fill=PatternFill("solid", fgColor=shade),
        ),
    )


home = setup(
    "لوحة التجربة",
    "ActaNext × مَتْن     /     بيع عقاري    ·    محضر القبول التدريبي",
    "الإصدار 0.2.0    ·    12 ديسمبر 2026    |    الدليل الآلي مسجّل. أمّا حكم الموثّق والفريق فيبدأ فارغًا، ولا ينتج عن مجموع النقاط.",
    [15, 18, 15, 18, 15, 18, 15, 18],
    teal,
    93,
)
home.print_area = "A1:H24"
home.page_setup.fitToHeight = 1
bar(home, 4, 1, 8, "01   /   نتائج تشغيل معزول    ·    72 حالة أو مجموعة، وليست نسبة تغطية", pine)
home.row_dimensions[4].height = 29
for i, (label, n) in enumerate(
    [("نواة العقد", 20), ("الخادم والقاعدة", 23), ("واجهة المكتب", 21), ("الملف المحلي", 8)]
):
    j = 2 * i + 1
    bg = (pale, frost)[i % 2]
    bar(home, 5, j, j + 1, label, bg, gray, 11, True, "center")
    bar(home, 6, j, j + 1, n, bg, teal, 24, True, "center")
home.row_dimensions[5].height = 24
home.row_dimensions[6].height = 39
bar(
    home,
    7,
    1,
    8,
    "بالإضافة إلى 140 فحص أبعاد في Chromium، واستعادة قاعدة مستقلة مع مطابقة سجل 18 ملفًا و3 مخرجات دون إعادة جلسات الدخول.",
    frost,
    gray,
    11,
    False,
)
home.row_dimensions[7].height = 32
home.row_dimensions[8].height = 8
bar(
    home,
    9,
    1,
    8,
    "02   /   جلسة بشرية مستقلة    ·    20 خطوة في كل مكتب    /    القيم أدناه تُحدَّث عند ملء «جلسة المكتب»",
    pine,
)
home.row_dimensions[9].height = 27
for i, txt in enumerate(["المكتب التجريبي", "مطابق", "فرق أو تعذّر", "لم يُختبر"]):
    bar(home, 10, 1 + 2 * i, 2 + 2 * i, txt, teal, white, 11, True, "center")
home.row_dimensions[10].height = 25
for j, (title, col) in enumerate([("وهران", "E"), ("تلمسان", "F")], 11):
    home.row_dimensions[j].height = 32
    bar(home, j, 1, 2, title, frost, ink, 12, True, "center")
    rng = f"'جلسة المكتب'!{col}6:{col}25"
    for i, (expr, fg, bg) in enumerate(
        [
            (f'=COUNTIF({rng},"مطابق")', teal, pale),
            (f'=COUNTIF({rng},"فرق")+COUNTIF({rng},"متعذّر")', "A44439", rose),
            (f"=20-C{j}-E{j}", gold, sand),
        ]
    ):
        bar(home, j, 3 + 2 * i, 4 + 2 * i, expr, bg, fg, 14, True, "center", True)
home.row_dimensions[13].height = 8
bar(home, 14, 1, 8, "03   /   انتقل إلى ورقة العمل من العنوان الملوّن", pine)
home.row_dimensions[14].height = 27
for r, (title, txt) in enumerate(
    [
        (
            "جلسة المكتب",
            "جرّب في نافذتين كاتبين مختلفين ثم مراجعًا مستقلًا. دوّن النتيجة لكل مكتب في الأعمدة الزرقاء.",
        ),
        ("نتائج التشغيل", "طابق رموز D وH وW وL مع الاختبارات وسجلّ الأدلة المضمّن في الحزمة."),
        ("بوابات القرار", "اقرأ ما اختُبر وما لم يُختبر في البوابات العشر المانعة والبوابتين المشروطتين."),
        (
            "سجل الملاحظات",
            "سجّل الفرق مع رقم الخطوة والمكتب والدور دون إدخال بيانات شخصية أو مستندات عملاء.",
        ),
    ],
    15,
):
    c = bar(home, r, 1, 2, title + "  ←", sky, blue, 11, True, "center")
    c.hyperlink = Hyperlink(ref=c.coordinate, location=f"'{title}'!A1", display=title)
    bar(home, r, 3, 8, txt, (white, frost)[r % 2], ink, 11, False)
    home.row_dimensions[r].height = 34
home.row_dimensions[19].height = 8
bar(home, 20, 1, 8, "04   /   معايير التوقف", pine)
home.row_dimensions[20].height = 27
for r, txt in enumerate(
    [
        "توقّف فورًا عند ظهور ملف لغير المكلّف به، أو فقد تعديل، أو اختلاف الإصدار المطلوب عن Word. أحِل الحالة إلى سجل الملاحظات.",
        "ملف HTML محاكاة محلية لا يثبت العزل. اختبر سحب التكليف والتزامن على الخادم المشترك فقط، واحتفظ بنسخة منفصلة من الدفتر.",
        "لا أسماء عملاء ولا عقود أصلية. لا اعتماد مهني أو توقيع أو رسوم أو ربط رسمي. الأمثلة التدريبية غير صالحة للإمضاء.",
    ],
    21,
):
    bar(home, r, 1, 8, txt, rose if r == 21 else frost, "963E35" if r == 21 else gray, 11, r == 21)
    home.row_dimensions[r].height = 31
bar(
    home,
    24,
    1,
    8,
    "مصدر النتائج: evidence/   ·   شرح حدودها: docs/Acceptance-AR.md   ·   التشغيل: README-AR.md",
    pale,
    pine,
    10,
)
home.row_dimensions[24].height = 25

s = setup(
    "جلسة المكتب",
    "01     /    تنفيذ مسار البيع في مكتبين",
    "اعمل على الخادم المشترك. ابدأ من ملف جديد في كل مكتب. استخدم أسماء مصطنعة مختلفة بين المكتبين ولكن بائعين متشابهين داخل كل ملف.",
    [9, 19, 19, 48, 15, 15, 49, 18, 33],
    blue,
    76,
)
heading(
    s,
    [
        "خطوة",
        "المحور",
        "المنفّذ",
        "ما ينبغي تجربته",
        "وهران",
        "تلمسان",
        "معيار المطابقة",
        "دليل مرتبط",
        "ملاحظة أو رقم فرق",
    ],
    "الخانات الزرقاء لك. اختر «مطابق» أو «فرق» أو «متعذّر» لكل تشغيل؛ تَظهر في اللوحة. لا تضع «مطابق» استنادًا إلى الاختبار الآلي وحده.",
    len(manual),
    "C6",
)
for i, (cat, owner, task, goal, src) in enumerate(manual, 1):
    row = i + 5
    s.row_dimensions[row].height = 71
    for k, t in enumerate([f"S{i:02}", cat, owner, task, "لم يُختبر", "لم يُختبر", goal, src, ""], 1):
        bg = sky if k in (5, 6, 9) else (white, frost)[i % 2]
        paint(
            s.cell(row, k),
            t,
            bg,
            blue if k in (5, 6, 9) else (pine if k in (1, 2) else ink),
            10 if k == 8 else 11,
            k in (1, 2),
            "center" if k in (1, 2, 3, 5, 6, 8) else "right",
            k in (1, 8),
            True,
        )
dropdown(s, "E6:F25", ["لم يُختبر", "مطابق", "فرق", "متعذّر"])
for val, bg, fg in [("مطابق", pale, teal), ("فرق", rose, "A34538"), ("متعذّر", sand, gold)]:
    heat(s, "E6:F25", "E6", val, bg, fg)

s = setup(
    "نتائج التشغيل",
    "02     /    فهرس الدليل الآلي · 72 حالة أو مجموعة",
    "تشغيل على بيانات مصطنعة. الاسم الأصلي يطابق سجل الاختبار في evidence/. ناجح يعني نجاح هذا التشغيل فقط. فحوص العرض والاستعادة منفصلة عن العدد.",
    [11, 23, 13, 56, 71, 24],
    teal,
    78,
)
heading(
    s,
    ["الرمز", "المسار", "النتيجة", "الفحص بالعربية", "اسم الحالة كما شُغّلت", "مرجع الدليل"],
    "D: منطق الوثيقة    ·    H: خادم وقاعدة    ·    W: متصفح المكتب    ·    L: محاكاة مستقلة    |    التفاصيل: evidence/run.log.txt",
    72,
    "C6",
)
r = 5
for code, scope, originals, file in proofs:
    captions = labels[code].splitlines()
    assert len(captions) == len(originals)
    for i, (ar, name) in enumerate(zip(captions, originals), 1):
        r += 1
        s.row_dimensions[r].height = 49
        for j, t in enumerate([f"{code}{i:02}", scope, "ناجح", ar, name, file], 1):
            paint(
                s.cell(r, j),
                t,
                pale if j == 3 else (white, frost)[r % 2],
                teal if j in (1, 3) else ink,
                10 if j >= 5 else 11,
                j in (1, 3),
                "left" if j == 5 else "center" if j in (1, 2, 3, 6) else "right",
                j in (1, 5, 6) or (j == 2 and code == "H"),
                True,
            )

s = setup(
    "بوابات القرار",
    "03     /    شروط التوسّع · لا ترخيص تلقائي",
    "تُقرأ مع مرجع التصميم docs/decision-gates.csv. لا تنتقل أي بوابة إلى قرار بالموافقة من دون مراجعة صاحبها. لا تكفي النتائج الجزئية لتشغيل مكتب فعلي.",
    [11, 24, 19, 26, 42, 46, 47, 22],
    gold,
    72,
)
heading(
    s,
    [
        "البوابة",
        "موضوع القرار",
        "الوضع الآن",
        "المسؤول",
        "ما يغطيه هذا الإصدار",
        "ما يلزم بعده",
        "معيار الدليل الأصلي",
        "الصلة",
    ],
    "A01–A10 بوابات مانعة قبل التوسّع. A11 وA12 مرتبطتان بتفعيل قدرات غير مطروحة للعمل المهني.",
    len(gates),
    "C6",
)
for i, (g, c) in enumerate(zip(gates, gateNotes), 6):
    code, title, owner, _, goal, kind, link = g
    status, now, nextAction = c
    s.row_dimensions[i].height = 97
    for j, t in enumerate([code, title, status, owner, now, nextAction, goal, link.replace(";", " · ")], 1):
        paint(
            s.cell(i, j),
            t,
            sand if j == 3 else (white, frost)[i % 2],
            gold if j == 3 else pine if j in (1, 2) else ink,
            10 if j in (7, 8) else 11,
            j in (1, 2, 3),
            "center" if j in (1, 2, 3, 8) else "right",
            j in (1, 8),
            True,
        )

s = setup(
    "سجل الملاحظات",
    "04     /    متابعة الفروق وإعادة التجربة",
    "سجّل معرّف الخطوة والمكتب. صف الفرق وحدّد المسؤول ثم وثّق نتيجة إعادة الاختبار. لا تستخدم بيانات عميل أو رمز جلسة أو رقم سند حقيقيًا.",
    [10, 15, 13, 16, 16, 39, 36, 20, 18, 29],
    blue,
    78,
)
heading(
    s,
    [
        "الفرق",
        "المكتب",
        "الخطوة",
        "الدور",
        "الشدة",
        "ماذا ظهر؟",
        "ما المتوقع؟",
        "المسؤول",
        "الحالة",
        "إعادة الاختبار / الأثر",
    ],
    "الفرق المانع: أوقف التجربة حتى معالجته ومراجعة النتيجة مجددًا. هذه الورقة فارغة وليست سجلًّا لوقائع حقيقية.",
    24,
    "C6",
)
for r in range(6, 30):
    s.row_dimensions[r].height = 59
    for j in range(1, 11):
        paint(
            s.cell(r, j),
            f"X{r - 5:02}" if j == 1 else None,
            frost if j == 1 else ("F8FBFF", sky)[r % 2],
            pine if j == 1 else blue,
            11,
            j == 1,
            "center" if j in (1, 2, 3, 4, 5, 9) else "right",
            j in (1, 3),
            True,
        )
dropdown(s, "B6:B29", ["وهران", "تلمسان", "المكتبان"])
dropdown(s, "C6:C29", [f"S{n:02}" for n in range(1, 21)])
dropdown(s, "D6:D29", ["كاتب 1", "كاتب 2", "المراجع", "القارئ", "الموثّق", "التشغيل"])
dropdown(s, "E6:E29", ["مانع", "عالٍ", "متوسط", "منخفض"])
dropdown(s, "I6:I29", ["مفتوح", "قيد المعالجة", "بانتظار الفحص", "أعيد فتحه", "أغلق بعد فحص"])
heat(s, "E6:E29", "E6", "مانع", rose, "9A3733")
heat(s, "I6:I29", "I6", "أغلق بعد فحص", pale, teal)

# Seed the six summary formula caches so previewers without a calculation engine display 0, 0, 20.
wb.calculation.fullCalcOnLoad = True
out = BytesIO()
wb.save(out)
out.seek(0)
with ZipFile(out) as src, ZipFile(args.output, "x", compression=ZIP_DEFLATED) as dst:
    for f in src.namelist():
        data = src.read(f)
        if f == "xl/worksheets/sheet1.xml":
            caches = iter(["0", "0", "20"] * 2)
            text, num = re.subn(
                r"</f><v></v>", lambda m: "</f><v>" + next(caches) + "</v>", data.decode("utf8")
            )
            assert num == 6
            data = text.encode("utf8")
        dst.writestr(f, data)
check = load_workbook(args.output, data_only=True)
assert [check.worksheets[0][k].value for k in ["C11", "E11", "G11", "C12", "E12", "G12"]] == [
    0,
    0,
    20,
    0,
    0,
    20,
]
assert len(check.worksheets) == 5 and check.worksheets[2].max_row == 77
assert all(sh.sheet_view.rightToLeft for sh in check)
print(f"Created {args.output}: 5 RTL sheets, 20 steps x 2 offices, 72 automated checks, 12 decision gates.")
