#!/usr/bin/env python3
"""Create a NEW, unfilled Arabic evaluation workbook from published training records.
Requires openpyxl 3.1.5. Run from the root: python tools/book.py my-review.xlsx
"""

from pathlib import Path
from datetime import datetime
from io import BytesIO
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED
import argparse, re
from collections import OrderedDict, defaultdict
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Border, Side, Font, PatternFill
from openpyxl.utils import get_column_letter as letter
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.worksheet.hyperlink import Hyperlink
from openpyxl.formatting.rule import FormulaRule
from openpyxl.worksheet.page import PageMargins
from records import read, report, demo, ROOT
from review_ar import labels, practice, checkpoints, forms

ap = argparse.ArgumentParser(description=__doc__)
ap.add_argument("output", type=Path)
o = ap.parse_args().output
if o.suffix.lower() != ".xlsx" or o.exists() or o.is_symlink():
    ap.error("Choose a new .xlsx output path")
summary = report("summary")
cases = report("render-index")
checked = report("validation")["results"]
pics = report("probes")
samples = read(ROOT / "samples/index.json")
shelf = demo()
assert (
    summary["passed"],
    summary["failed"],
    summary["pdfFiles"],
    summary["distinctPdfHashes"],
    summary["validation"]["pages"],
    summary["layouts"],
) == (91, 0, 82, 82, 138, 340)
assert [x["id"] for x in cases] == report("browser")["cases"]["normal"]
assert (
    len(shelf) == 6
    and len(checked) == len(cases) == 82
    and len(forms) == len(samples) == 13
    and len(pics["rasterChecks"]) == 35
)
qa_groups = {
    "N": report("node")["tests"],
    "C": report("commands"),
    "B": report("browser")["groups"],
    "V": report("vault")["groups"],
}
engines = {
    "N": ("نواة التوليد والخزانة", "node.json"),
    "C": ("أوامر وضوابط", "commands.json"),
    "B": ("متصفح الطباعة", "browser.json"),
    "V": ("متصفح الخزانة", "vault.json"),
}
trials = [line.split("|") for line in practice.splitlines()]
policies = [line.split("|") for line in checkpoints.splitlines()]
assert len(trials) == 48 and len(policies) == 14
files = OrderedDict()
for case in cases:
    files.setdefault(case["source"], []).append(case)
assert len(files) == 25

dark = "123F42"
pine = "095B52"
green = "087261"
ink = "17353C"
dim = "48616D"
pale = "E6F5EF"
ice = "F1F6F8"
warm = "FFF4DC"
amber = "854F07"
rule = "D4E5E4"
mint = "ECF8F5"
snow = "FFFFFF"
sky = "E9F4FF"
blue = "164F80"
rose = "FCE6DF"
rust = "973B2D"
line = Side(style="thin", color=rule)
wb = Workbook()
wb.remove(wb.active)
wb.properties.title = "ActaNext × مَتْن | دفتر التحقق من الطباعة والخزانة"
wb.properties.subject = "Press 0.1.0 · Training only · PDF/A-2u · AXV/1"
wb.properties.creator = "ActaNext × Matn"
wb.properties.created = datetime(2026, 12, 12)
wb.properties.lastModifiedBy = "ActaNext × Matn"
wb.calculation.fullCalcOnLoad = True


def cell(
    c, txt=None, bg=snow, fg=ink, sz=11, bold=False, pos="right", ltr=False, border=True, font="Arial"
):
    c.value = txt
    c.font = Font(name=font, size=sz, b=True if bold else False, color=fg)
    c.fill = PatternFill("solid", fgColor=bg)
    c.alignment = Alignment(
        horizontal=pos,
        vertical="center",
        readingOrder=1 if ltr else 2,
        wrap_text=True,
        indent=0 if pos == "center" else 1,
    )
    if border:
        c.border = Border(bottom=line)
    return c


def merge(s, r, a, b, txt, bg=pine, fg=snow, sz=11, bold=True, pos="right", ltr=False):
    if a < b:
        s.merge_cells(start_row=r, start_column=a, end_row=r, end_column=b)
    return cell(s.cell(r, a), txt, bg, fg, sz, bold, pos, ltr, False)


def link(c, name, key="A1"):
    c.hyperlink = Hyperlink(ref=c.coordinate, location=f"'{name}'!{key}", tooltip="انتقل إلى " + name)
    return c


def height(s, r, n):
    s.row_dimensions[r].height = n


def new(title, label, desc, widths, tab=green, zoom=83):
    s = wb.create_sheet(title)
    v = s.sheet_view
    v.rightToLeft = True
    v.showGridLines = False
    v.zoomScale = zoom
    s.sheet_properties.pageSetUpPr.fitToPage = True
    s.sheet_properties.tabColor = tab
    s.page_setup.fitToWidth = 1
    s.page_setup.fitToHeight = 0
    s.page_setup.orientation = "landscape"
    s.page_setup.paperSize = s.PAPERSIZE_A3
    s.page_margins = PageMargins(left=0.31, right=0.31, top=0.38, bottom=0.47, header=0.15, footer=0.2)
    s.print_options.horizontalCentered = True
    s.oddFooter.center.text = "ActaNext × مَتْن    /    Press 0.1.0     ·     &A     ·     &P  /  &N"
    s.oddFooter.center.size = 9
    for n, w in enumerate(widths, 1):
        s.column_dimensions[letter(n)].width = w
    for r, h in enumerate([36, 34, 6], 1):
        height(s, r, h)
    merge(s, 1, 1, len(widths), label, dark, snow, 16)
    merge(s, 2, 1, len(widths), desc, pale, pine, 11, False)
    return s


def head(s, labels, tip, rows, freeze="B6"):
    n = len(labels)
    height(s, 4, 29)
    height(s, 5, 35)
    link(merge(s, 4, 1, 2, "عودة إلى الدليل", sky, blue, 10, True, "center"), "الدليل")
    merge(s, 4, 3, n, tip, warm, amber, 10, True)
    for j, text in enumerate(labels, 1):
        cell(s.cell(5, j), text, pine, snow, 11, True, "center")
    s.freeze_panes = freeze
    s.auto_filter.ref = f"A5:{letter(n)}{rows + 5}"
    s.print_area = f"A1:{letter(n)}{rows + 5}"
    s.print_title_rows = "1:5"


def data(s, r, values, wide=(), lat=(), manual=(), h=47, code=(), first=True):
    height(s, r, h)
    for j, v in enumerate(values, 1):
        ltr = j in lat or j in code or isinstance(v, (float, int))
        pos = ("left" if ltr else "right") if j in wide else "center"
        focus = j == 1 and first
        c = cell(
            s.cell(r, j),
            v,
            sky if j in manual else (pale if focus else (snow if r % 2 == 0 else ice)),
            blue if j in manual else pine if focus else ink,
            9.5 if j in code else (10 if ltr and j in wide else 11),
            focus or j in manual and v is not None,
            pos,
            ltr,
            True,
            "Consolas" if j in code else "Arial",
        )
        if j in manual:
            c.number_format = "@"
        if isinstance(v, int) and v > 999:
            c.number_format = "#,##0"
    if len(values) != s.max_column:
        raise ValueError(s.title + " " + str(len(values)))


def status(s, cols, end):
    for col in cols:
        rng = f"{col}6:{col}{end}"
        dv = DataValidation(type="list", formula1='"لم يُختبر,مطابق,فرق,متعذّر"', allow_blank=True)
        dv.showErrorMessage = True
        dv.errorTitle = "قيمة غير صحيحة"
        dv.error = "اختر حالة من القائمة."
        dv.promptTitle = "رأي المراجع"
        dv.prompt = "تُسجّل ملاحظتك أنت، لا نتيجة الأداة."
        dv.showInputMessage = True
        s.add_data_validation(dv)
        dv.add(rng)
        for k, shade, fg in [("مطابق", pale, green), ("فرق", rose, rust), ("متعذّر", warm, amber)]:
            s.conditional_formatting.add(
                rng,
                FormulaRule(
                    formula=[f'{col}6="{k}"'],
                    font=Font(bold=True, color=fg),
                    fill=PatternFill("solid", fgColor=shade),
                ),
            )


def nav(s, r, j, dest, row):
    c = s.cell(r, j)
    cell(c, c.value, sky, blue, 10, True, "center", True)
    link(c, dest, "A" + str(row))


cache = defaultdict(dict)


def cached(c, v):
    cache[c.parent.title][c.coordinate] = str(v)
    return c


home = new(
    "الدليل",
    "مَتْن    /    مركز الطباعة وخزانة المراجعة    ·    دفتر التحقّق",
    "ActaNext Press 0.1.0     |     ملحق تدريب لمكتب 0.4.0   •   شغّل نسخة عمل من الدفتر. لا تسجّل أسماء أشخاص حقيقيين أو عبارات مرور.",
    [17, 18, 17, 18, 17, 18, 17, 18],
    green,
    91,
)
home.print_area = "A1:H30"
home.page_setup.fitToHeight = 1
home.page_setup.paperSize = home.PAPERSIZE_A4
home.freeze_panes = "A4"
height(home, 4, 28)
merge(
    home,
    4,
    1,
    8,
    "01   /   النتائج الفنية المسجّلة      ·      بيانات تجريبية وليست موافقة على نموذج أو وثيقة",
)
for i, (title, value) in enumerate(
    [
        ("مجموعات ناجحة", summary["passed"]),
        ("ملفات PDF/A-2u", len(cases)),
        ("صفحات", summary["validation"]["pages"]),
        ("حالات عرض", summary["layouts"]),
    ]
):
    j = i * 2 + 1
    shade = (mint, ice)[i % 2]
    merge(home, 5, j, j + 1, title, shade, dim, 11, True, "center")
    merge(home, 6, j, j + 1, value, shade, pine, 22, True, "center", True)
height(home, 5, 24)
height(home, 6, 36)
height(home, 7, 29)
merge(
    home,
    7,
    1,
    8,
    "شملت الملفات 13 عيّنة مدمجة.    •    فحص 2 942 599 شرطًا جزئيًا في veraPDF بلا إخفاق.    •    35 مقارنة صور، لا مقارنة مع نموذج رسمي.",
    ice,
    dim,
    10,
    False,
)
height(home, 8, 6)
height(home, 9, 26)
merge(
    home,
    9,
    1,
    8,
    "02   /   عمل الفريق      ·      تتغيّر الأعداد التالية عند تحديث القوائم الزرقاء. الجولتان مستقلتان.",
)
height(home, 10, 24)
for i, title in enumerate(["نطاق المراجعة", "مطابق", "فرق أو تعذّر", "بلا نتيجة"]):
    merge(home, 10, 1 + 2 * i, 2 + 2 * i, title, green, snow, 11, True, "center")
for r, (name, tab, col, count) in enumerate(
    [
        ("التجربة   /   1", "جلسة المراجعة", "E", 48),
        ("التجربة   /   2", "جلسة المراجعة", "F", 48),
        ("عينات الشاشة", "العينات", "F", 13),
        ("عينات الطباعة", "العينات", "G", 13),
        ("ضوابط المكتب", "الضوابط", "F", 14),
    ],
    11,
):
    height(home, r, 25)
    link(merge(home, r, 1, 2, name, sky, blue, 11, True, "center"), tab, col + "6")
    area = f"'{tab}'!{col}6:{col}{5 + count}"
    for i, (expr, v, shade, fg) in enumerate(
        [
            (f'=COUNTIF({area},"مطابق")', 0, pale, green),
            (f'=COUNTIF({area},"فرق")+COUNTIF({area},"متعذّر")', 0, rose, rust),
            (f"={count}-C{r}-E{r}", count, warm, amber),
        ]
    ):
        cached(merge(home, r, 3 + i * 2, 4 + i * 2, expr, shade, fg, 13, True, "center", True), v)
height(home, 16, 6)
height(home, 17, 27)
merge(home, 17, 1, 8, "03   /   افتح إحدى الأوراق من اسمها      ·      للعودة اضغط «عودة إلى الدليل»")
for r, (name, desc) in enumerate(
    [
        ("جلسة المراجعة", "48 خطوة في كل جولة. اضغط معرّف الفحص الأزرق للرجوع إلى نتيجة فنيّة مرتبطة."),
        (
            "العينات",
            "13 ورقة أو حافظة. قارن الشاشة والنسخة الورقية كلًّا على حدة، ثم دوّن القارئ والطابعة.",
        ),
        ("الملفات", "كل بصمة PDF مع عدد الصفحات والحقول والفقرات والفحوص. انقر رقم المصدر لتتبّعه."),
        ("المصادر", "25 ملفًا. بصمة المستند لا تساوي عادة بصمة آخر قيد مالي. لكل مصدر صف واحد."),
        ("الخزانة", "ترتيب الحزم الستّ وبصمات النهاية. لا تُسجّل كلمة السرّ في هذا الدفتر."),
        ("الاختبارات", "المجموعات الـ91 مع وصف عربي وعنوان التشغيل الأصلي ومسار التقرير."),
        ("الصورة", "مقارنة بين المعاينة وملف PDF، ومثال مُزاح يوضّح متى ينبغي رفض المقارنة."),
        ("الضوابط", "14 نقطة تنتظر الدليل ورأي المختص قبل أي استخدام مهني. لا اعتماد تلقائيًا."),
    ],
    18,
):
    height(home, r, 26)
    link(merge(home, r, 1, 2, name, sky, blue, 11, True, "center"), name)
    merge(home, r, 3, 8, desc, ice if r % 2 else snow, ink, 10.5, False)
height(home, 26, 6)
height(home, 27, 25)
merge(home, 27, 1, 8, "04   /   بيانات تمرينك      ·      احتفظ بنسخة فارغة قبل تعبئة الخانات")
for r, k in [(28, "الجولة 1"), (29, "الجولة 2")]:
    height(home, r, 25)
    merge(home, r, 1, 1, k, ice, pine, 10)
    merge(home, r, 2, 2, "التاريخ", ice, dim, 10, False, "center")
    merge(home, r, 3, 4, None, sky, blue, 11, False)
    merge(home, r, 5, 5, "الجهاز والفريق", ice, dim, 10, False, "center")
    merge(home, r, 6, 8, None, sky, blue, 11, False)
height(home, 30, 28)
merge(
    home,
    30,
    1,
    8,
    "التصفية تحافظ على وجهات الروابط. لا تعِد فرز الصفوف أو تغيّر معرّفاتها في النسخة المرجعية. نتيجة «مطابق» ملاحظة مراجعة فقط.",
    warm,
    amber,
    10,
)

run = new(
    "جلسة المراجعة",
    "01    /    جولتان للتجربة الميدانية",
    "العبارات تنطبق على عيّنات الإصدار. سجّل الجولة الأولى على الجهاز المستهدف والثانية لإعادة الاختبار. البيانات المصطنعة وحدها مسموحة.",
    [9, 15, 42, 52, 15, 15, 28, 12, 9],
    blue,
    80,
)
head(
    run,
    [
        "رقم",
        "الجانب",
        "ما الذي تجرّبه؟",
        "النتيجة التي تبحث عنها",
        "الجولة 1",
        "الجولة 2",
        "فرق أو مرجع الدليل",
        "اختبار",
        "ص.",
    ],
    "تحتاج بعض الخطوات الحزمة المفكوكة. «ص.» صفحة الدليل المصوّر. الاختبار المرتبط قرينة تقنية، وليس نفس قرار المراجع.",
    48,
    "C6",
)
# Map links without assuming an output file exists.
index = {
    f"{k}{i:02}": j
    for j, (k, i) in enumerate(
        ((key, n) for key, items in qa_groups.items() for n in range(1, len(items) + 1)), 6
    )
}
for r, (page, family, act, target, test) in enumerate(trials, 6):
    data(
        run,
        r,
        [f"M{r - 5:02}", family, act, target, "لم يُختبر", "لم يُختبر", None, test, int(page)],
        (3, 4, 7),
        (1, 8),
        (5, 6, 7),
        57,
    )
    nav(run, r, 8, "الاختبارات", index[test])
status(run, "EF", 53)

model = new(
    "العينات",
    "02    /    مقارنة العينات المدمجة على الشاشة والورق",
    "افتح مجلد العيّنة داخل samples. راجع العرض في قارئ مستقل ثم اطبع الورقة نفسها على A4. تشابه رقم الملف بين عقد وبطاقة لا يربطهما.",
    [10, 21, 19, 10, 59, 15, 15, 29, 13],
    blue,
    82,
)
head(
    model,
    [
        "العينة",
        "المستند",
        "الاختيار",
        "صفحات",
        "نقطة المراجعة • المبالغ بالدينار",
        "الشاشة",
        "الورق",
        "الجهاز أو أثر الفرق",
        "نتيجة PDF",
    ],
    "تحقّق من الحواف، الأرقام السالبة والمراجع، التشكيل، تذييل التدريب وبصمة Word. لا تتوقع التفافًا واحدًا في Word وPDF.",
    13,
    "C6",
)
for i, (a, (name, expect), case) in enumerate(zip(samples, forms, cases[:13], strict=True)):
    r = i + 6
    assert a["sha256"] == case["sha256"] and a["file"] == case["pdf"]
    data(
        model,
        r,
        [a["dir"], name, a["choice"], a["pages"], expect, "لم يُختبر", "لم يُختبر", None, case["id"]],
        (5, 8),
        (1, 3, 9),
        (6, 7, 8),
        53,
    )
    nav(model, r, 9, "الملفات", r)
status(model, "FG", 18)

pdf = new(
    "الملفات",
    "03    /    82 بصمة مستقلة لملفات PDF",
    "الملفات الـ13 الأولى في samples. الباقي تعيد بناءه أدوات الاختبار. اختُبرت الخيارات بالتتابع في Chromium دون شبكة، وطابقت حزم المتصفح سطر الأوامر.",
    [12, 11, 20, 18, 10, 10, 10, 10, 14, 12, 16, 48],
    green,
    77,
)
head(
    pdf,
    [
        "المعرّف",
        "المصدر",
        "المرجع",
        "الاختيار",
        "صفحات",
        "Word",
        "فقرات",
        "حقول",
        "فحص ناجح",
        "إخفاق",
        "المطابقة",
        "SHA-256   /   PDF",
    ],
    "ملف نتيجة الأداة: reports/release/validation.json    ·    عمود Word يعدّ مرات التضمين. الفحص لخيار محدّد لا لأي نسخة لاحقة.",
    82,
    "C6",
)
source_order = {h: i for i, h in enumerate(files, 1)}
for r, (q, t) in enumerate(zip(cases, checked, strict=True), 6):
    assert (
        q["id"] == t["folder"]
        and q["sha256"] == t["sha256"]
        and t["compliant"] is True
        and t["failedChecks"] == t["failedRules"] == 0
    )
    i = source_order[q["source"]]
    data(
        pdf,
        r,
        [
            q["id"],
            f"I{i:02}",
            q["ref"],
            q["selection"],
            t["pages"],
            t["wordFiles"],
            t["paragraphs"],
            t["fields"],
            t["passedChecks"],
            t["failedChecks"],
            "PDF/A-2u",
            t["sha256"],
        ],
        (12,),
        (1, 2, 3, 4, 11),
        (),
        40,
        (12,),
    )
    nav(pdf, r, 2, "المصادر", i + 5)
    cell(pdf.cell(r, 11), "PDF/A-2u", pale, green, 10, True, "center", True)

orig = new(
    "المصادر",
    "04    /    25 مدخلًا من 4 مجموعات",
    "قارن بصمة الملف كاملة، لا مقتطفًا منها. للمصدر المالي ثبّت نهاية قيود السجل؛ لمسودة العقد ثبّت بصمة الملف. هذه مراجع تدريب محلية لا قناة ثقة.",
    [9, 17, 34, 10, 13, 48, 48, 14],
    green,
    80,
)
head(
    orig,
    [
        "رقم",
        "المجموعة",
        "اسم المصدر",
        "نتائج",
        "أول ملف",
        "بصمة بايتات المصدر",
        "البصمة المطلوبة للمثال",
        "مرجعها",
    ],
    "عيّنة: examples    •    مسودة أو تنزيل: tests/data/office    •    ضغط: من tests/factory.mjs    •    يعرض «أول ملف» أول اختيار فُحص لهذا المصدر.",
    25,
    "B6",
)
kind = {"demo": "عيّنة مدمجة", "drafts": "مسودة مكتب", "downloads": "تنزيل مالي", "stress": "ضغط"}
for i, (h, lines) in enumerate(files.items(), 1):
    q = lines[0]
    r = i + 5
    is_ledger = q["name"].endswith(".json")
    assert all(a["pin"] == q["pin"] and a["name"] == q["name"] for a in lines)
    data(
        orig,
        r,
        [
            f"I{i:02}",
            kind[q["group"]],
            q["name"],
            len(lines),
            q["id"],
            h,
            q["pin"],
            "آخر قيد" if is_ledger else "Word",
        ],
        (3, 6, 7),
        (1, 3, 5),
        (),
        47,
        (6, 7),
    )
    nav(orig, r, 5, "الملفات", int(q["id"][2:]) + 5)

cab = new(
    "الخزانة",
    "05    /    بصمات متسلسلة لحزم مثال الخزانة",
    "تُعرض الحزم هنا حسب ترتيب الإضافة، لا ترتيب العرض. البصمة في نهاية الصف السادس للكشف عن استعادة نسخة أقدم من هذا المثال. ليست توقيعًا أو بصمة ملف AXV.",
    [9, 13, 13, 22, 13, 11, 53, 53],
    green,
    80,
)
head(
    cab,
    [
        "الترتيب",
        "العيّنة",
        "الملف",
        "تعيين العنصر",
        "مستندات",
        "صفحات",
        "بصمة حزمة ZIP غير المشفّرة",
        "بصمة آخر إضافة حتى هذا الصف",
    ],
    "ست حزم     •     9 مستندات     •     10 صفحات     •     المكتب التدريبي: وهران     •     الأصل: examples/plan.json     •     إعادة البناء: tools/records.py",
    6,
    "C6",
)
for r, rec in enumerate(shelf, 6):
    x = rec["record"]
    data(
        cab,
        r,
        [
            x["no"],
            rec["sample"],
            rec["id"],
            x["identity"],
            x["documents"],
            x["pages"],
            x["zip"],
            x["hash"],
        ],
        (7, 8),
        (2, 3, 4),
        (),
        57,
        (7, 8),
    )
    nav(cab, r, 2, "العينات", int(rec["sample"][2:]) + 5)
    nav(cab, r, 3, "الملفات", int(rec["id"][2:]) + 5)
for r, title, desc in [
    (
        13,
        "01    /    مرجع الاستعادة",
        "احتفظ ببصمة آخر إضافة خارج الخزانة. يتغيّر ملف AXV عند كل حفظ، ولا تتغيّر هذه البصمة ما دام المحتوى والترتيب ثابتين.",
    ),
    (
        15,
        "02    /    خاصية البحث",
        "ابحث عن ٦٠٠٠ فتجد أربع حزم. كلمة Contrepassation تُظهر حُزمتين؛ في الحافظة يفتح المستند المقصود على الصفحة الثالثة.",
    ),
    (
        17,
        "03    /    حدود الحماية",
        "تحمل كل إضافة السجل الأصلي كاملًا حتى عند حفظ وصل تاريخي. ليست ملفات PDF وZIP المستخرجة مشفّرة. لا تحفظ عبارة المرور في المصنف.",
    ),
]:
    height(cab, r, 29)
    merge(cab, r, 1, 8, title)
    height(cab, r + 1, 34)
    merge(cab, r + 1, 1, 8, desc, ice, ink, 11, False)
height(cab, 12, 9)
height(cab, 19, 30)
merge(cab, 19, 1, 8, summary["lastSeal"], pale, green, 12, True, "center", True)
cab.print_area = "A1:H19"
cab.page_setup.fitToHeight = 1

tests = new(
    "الاختبارات",
    "06    /    91 مجموعة اختبار منفّذة",
    "البطاقات N للنواة، C لضوابط الأوامر، B لمتصفح الطباعة، V لمتصفح الخزانة. النتائج ليست عدد عبارات التحقّق ولا نسبة تغطية.",
    [10, 21, 58, 68, 13, 22],
    green,
    78,
)
head(
    tests,
    ["الرمز", "المسار", "ما اختُبر", "عنوان التشغيل كما حُفظ", "النتيجة", "ملف التقرير"],
    "ملفات JSON في reports/release. رُحّلت العناوين كما هي، لا تُحوّل نتيجة آلية ناجحة إلى اعتماد بشري. تخطيط الشاشات داخل B15 وV11.",
    91,
    "C6",
)
for code, group in qa_groups.items():
    for i, (ar, en) in enumerate(zip(labels[code], group, strict=True), 1):
        key = code + f"{i:02}"
        r = index[key]
        path, filename = engines[code]
        data(tests, r, [key, path, ar, en, "ناجح", filename], (3, 4), (1, 4, 6), (), 48)
        cell(tests.cell(r, 5), "ناجح", pale, green, 11, True, "center")

viz = new(
    "الصورة",
    "07    /    35 مقارنة تصيير عند 144 نقطة في البوصة",
    "تطابق المعاينة المتجهية مع تصيير ملف PDF في MuPDF ضمن عتبات هندسية. لا تقارن الصور بنموذج رسمي. الحبر عدد بكسلات داكنة.",
    [14, 11, 15, 18, 18, 16, 16, 19, 18, 15, 23],
    green,
    82,
)
head(
    viz,
    [
        "الملف",
        "الصفحة",
        "النوع",
        "حبر المعاينة",
        "حبر PDF",
        "فقط في المعاينة",
        "فقط في PDF",
        "متوسط فرق الرمادي",
        "نسبة غير متطابقة",
        "داخل الحدود",
        "المتوقّع",
    ],
    "الحدود: متوسط مطلق ≤ 6 على 255 ونسبة حبر غير متطابق < 2% مع سماح ببكسل واحد. صف الإزاحة المتعمّدة خارج عدد المقارنات الناجحة.",
    36,
    "C6",
)
for r, v in enumerate([*pics["rasterChecks"], pics["negativeControlShift7px"]], 6):
    shifted = r == 41
    source = v.get("id", "ضبط")
    bucket = "إزاحة 7" if shifted else ("عيّنة" if int(source[2:]) < 14 else "ضغط")
    good = v["grayMAE"] <= 6 and v["unmatchedPct"] < 2
    assert good != shifted
    data(
        viz,
        r,
        [
            source,
            v.get("page", "—"),
            bucket,
            v["svgInk"],
            v["pdfInk"],
            v["onlySvg"],
            v["onlyPdf"],
            v["grayMAE"],
            v["unmatchedPct"] / 100,
            None,
            "يجب الرفض" if shifted else "ضمن الحدود",
        ],
        (),
        (),
        (),
        32,
    )
    if not shifted:
        nav(viz, r, 1, "الملفات", int(source[2:]) + 5)
    viz[f"H{r}"].number_format = "0.0000"
    viz[f"I{r}"].number_format = "0.0000%"
    f = cached(
        cell(
            viz[f"J{r}"],
            f"=IF(AND(H{r}<=6,I{r}<2%),1,0)",
            pale if good else warm,
            green if good else amber,
            11,
            True,
            "center",
            True,
        ),
        int(good),
    )
    f.number_format = '[=1]"نعم";[=0]"لا";General'

gate = new(
    "الضوابط",
    "08    /    ضوابط ما قبل الاستخدام المهني",
    "ما يلي متطلبات مفتوحة لاختصاصات مختلفة، لا تقييمًا للمكتب. اترك النتيجة دون اختبار إن لم يوجد دليل قابل للمراجعة. لا تكفي تعبئة الورقة لإثبات الاعتماد.",
    [10, 19, 45, 53, 20, 16, 28],
    amber,
    80,
)
head(
    gate,
    [
        "مرجع",
        "الضابط",
        "سبب المراجعة",
        "الدليل المطلوب قبل القرار",
        "الدور المقترح",
        "نتيجة بشرية",
        "مرجع وتاريخ أو عائق",
    ],
    "احتفظ بالدليل الفعلي وفق سياسة المكتب، لا بالبيانات الحسّاسة هنا. سجّل نتيجة محددة ومصدرها أو سبب تعذّر المراجعة.",
    len(policies),
    "C6",
)
for r, (title, reason, evidence, role) in enumerate(policies, 6):
    data(
        gate,
        r,
        [f"G{r - 5:02}", title, reason, evidence, role, "لم يُختبر", None],
        (3, 4, 7),
        (1,),
        (6, 7),
        56,
    )
status(gate, "F", 19)
# Provide preview cache values and stable OOXML and ZIP metadata. No macros or external data links.
tmp = BytesIO()
wb.save(tmp)
fixed = "2026-12-12T00:00:00Z"
with ZipFile(tmp) as src, ZipFile(o, "x", ZIP_DEFLATED, compresslevel=8) as dst:
    for name in sorted(src.namelist()):
        b = src.read(name)
        if name == "docProps/core.xml":
            b = re.sub(rb"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", fixed.encode(), b)
        m = re.fullmatch(r"xl/worksheets/sheet(\d+)\.xml", name)
        if m:
            store = cache[wb.sheetnames[int(m.group(1)) - 1]]
            hits = set()

            def patch(m):
                k = m[1].decode("ascii")
                hits.add(k)
                return m[0].replace(b"<v></v>", b"<v>" + store[k].encode() + b"</v>")

            b = re.sub(rb'<c r="([A-Z]+\d+)"[^>]*><f>[^<]+</f><v></v></c>', patch, b)
            assert set(store) == hits
        info = ZipInfo(name, (2026, 12, 12, 0, 0, 0))
        info.compress_type = ZIP_DEFLATED
        info.external_attr = 0o100644 << 16
        dst.writestr(info, b, compresslevel=8)
check = load_workbook(o, data_only=True)
assert [s.max_row for s in check] == [30, 53, 18, 87, 30, 19, 96, 41, 19]
links = 0
for s in check:
    assert s.sheet_view.rightToLeft and s.freeze_panes
    for a, b in cache[s.title].items():
        assert s[a].value == int(b)
    for row in s.rows:
        for c in row:
            if c.hyperlink:
                tab, key = c.hyperlink.location.split("!")
                rowtarget = check[tab.strip("'")][key]
                assert rowtarget.value is not None
                if re.fullmatch(r"(?:QA|AX|I|N|B|V|C)\d+", str(c.value)):
                    assert c.value == rowtarget.value
                links += 1
assert sum(map(len, cache.values())) == 51
print(
    f"Created {o}: {len(check.sheetnames)} RTL sheets, {links} internal links, 51 formula caches, 48 steps x 2 runs, 13 on-screen & print reviews, 14 gates. No human results."
)
