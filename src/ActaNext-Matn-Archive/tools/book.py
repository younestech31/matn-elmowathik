#!/usr/bin/env python3
"""Build a macro-free RTL workbook from the synthetic, recorded reports. No live data."""

from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZIP_DEFLATED
from datetime import datetime, timezone
import os, sys, re
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.formatting.rule import CellIsRule
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.utils import get_column_letter as L
from openpyxl.worksheet.hyperlink import Hyperlink
from openpyxl.worksheet.page import PageMargins
from openpyxl.workbook.properties import CalcProperties

sys.dont_write_bytecode = True
from checks import ROOT, load, need, evidence, COUNTS
from review_ar import ROWS, GROUPS, TITLES, SUITES

q = ROOT / "reports/qa"
summary = evidence(q)
index = load(ROOT / "samples/ink/index.json")
cases = {x["key"]: x for x in index}
truth = load(ROOT / "samples/ink/truth.json")
ocr = load(ROOT / "reports/ocr.json")
paired = load(q / "pairs.json")
wb = Workbook()
wb.remove(wb.active)
wb.properties.title = "مراجعة الأرشيف الرقمي | مَتْن × ActaNext"
wb.properties.creator = "ActaNext · مختبر مَتْن"
wb.properties.created = datetime(2026, 12, 12, 12, tzinfo=timezone.utc)
wb.calculation = CalcProperties(calcId=191029, fullCalcOnLoad=True, calcMode="auto")
cache = {}
ink = "153942"
teal = "085D51"
sea = "0A7563"
small = "435E66"
cream = "FFF6DF"
gold = "865000"
dark = "0B4045"
green = "E2F4EB"
light = "F1F6F7"
sky = "E8F3FA"
blue = "22557A"
red = "FDECE9"
rust = "9A342A"
white = "FFFFFF"
faint = "D6E8E5"
num = "#,##0"
pct = "0.00%"
hue = [teal, "2D6280", "6F5388", "9A5229", "275D6C", "356957"]
days = "yyyy-mm-dd"


def fill(col):
    return PatternFill("solid", fgColor="FF" + col)


def cell(s, r, c, x=None, *, bg=None, fg=ink, b=False, align=None, sz=11, fmt=None, ltr=None, mono=False):
    a = s.cell(r, c)
    a.value = x
    isnum = type(x) in (float, int) or isinstance(x, str) and x.startswith("=")
    if ltr is None:
        ltr = isnum or mono
    a.font = Font(name="DejaVu Sans Mono" if mono else "DejaVu Sans", size=sz, bold=b, color="FF" + fg)
    a.alignment = Alignment(
        horizontal=align or ("center" if isnum else "left" if ltr else "right"),
        vertical="center",
        wrap_text=True,
        readingOrder=1 if ltr else 2,
        indent=0 if mono or isnum or align == "center" else 1,
    )
    a.fill = fill(bg or (white if r % 2 else light))
    a.border = Border(bottom=Side(style="hair", color=faint))
    if fmt:
        a.number_format = fmt
    return a


def merge(s, r, a, last, text, **style):
    if a < last:
        s.merge_cells(start_row=r, start_column=a, end_row=r, end_column=last)
    return cell(s, r, a, text, **style)


def fx(s, r, c, expr, ans, **opts):
    a = cell(s, r, c, "=" + expr, **opts)
    cache[s.title, a.coordinate] = str(ans)
    return a


def link(a, name, pos="A1"):
    a.hyperlink = Hyperlink(ref=a.coordinate, location="'" + name + "'!" + pos, display=str(a.value))
    a.font = Font(name="DejaVu Sans", size=a.font.sz, underline="single", bold=True, color="FF14556D")
    return a


def sheet(name, top, sub, note, labels, widths, pin="C6", t=teal):
    need(len(labels) == len(widths), "Sheet width")
    s = wb.create_sheet(name)
    n = len(widths)
    s.sheet_view.rightToLeft = True
    s.sheet_view.showGridLines = False
    s.sheet_view.zoomScale = 83
    s.sheet_properties.pageSetUpPr.fitToPage = True
    s.sheet_properties.tabColor = t
    for i, w in enumerate(widths, 1):
        s.column_dimensions[L(i)].width = w
    s.page_setup.orientation = "landscape"
    s.page_setup.paperSize = "9"
    s.page_setup.fitToWidth = 1
    s.page_setup.fitToHeight = 0 if name in ("المراجعة", "مقابلة النص", "الفروق") else 1
    s.page_margins = PageMargins(left=0.28, right=0.28, top=0.48, bottom=0.45, header=0.15, footer=0.17)
    s.print_title_rows = "1:5"
    s.freeze_panes = pin
    s.oddFooter.left.text = "ActaNext × MATN    /    AXR 01"
    s.oddFooter.center.text = "بيانات مصطنعة • اعتماد النص ليس توقيعًا"
    s.oddFooter.right.text = "&P / &N"
    merge(s, 1, 1, n - 1, top, bg=dark, fg=white, sz=17, b=True)
    a = cell(
        s,
        1,
        n,
        "الفهرس" if len(wb.worksheets) > 1 else "AXR 01",
        align="center",
        bg=sky if name != "البداية" else sea,
        fg=teal if name != "البداية" else white,
        b=True,
        sz=11,
    )
    if name != "البداية":
        link(a, "البداية")
    merge(s, 2, 1, n, sub, bg=green, fg=teal, b=True, sz=11.5)
    merge(s, 3, 1, n, note, bg=cream, fg=gold, sz=11)
    merge(s, 4, 1, n, "", bg=white)
    for i, h in enumerate((39, 32, 31, 7, 33), 1):
        s.row_dimensions[i].height = h
    for j, z in enumerate(labels, 1):
        cell(s, 5, j, z, bg=t, fg=white, b=True, sz=10.5, align="center")
    return s


def finish(s, r, filter=True):
    stop = L(s.max_column) + str(r)
    if filter:
        s.auto_filter.ref = "A5:" + stop
    s.print_area = "A1:" + L(s.max_column) + str(s.max_row)


def row(s, r, data, h=36, **options):
    for j, x in enumerate(data, 1):
        cell(s, r, j, x, **options)
    s.row_dimensions[r].height = h


def note(s, r, text, color=sky, fg=blue, h=32):
    merge(s, r, 1, s.max_column, text, bg=color, fg=fg, b=True)
    s.row_dimensions[r].height = h


def select(s, target, options):
    rule = DataValidation(
        type="list",
        formula1='"' + ",".join(options) + '"',
        allow_blank=True,
        showErrorMessage=True,
        showInputMessage=True,
    )
    rule.errorTitle = "قيمة غير صالحة"
    rule.error = "اختر من القائمة فقط."
    rule.prompt = "اختر نتيجة ما قمت به، أو اترك الخانة فارغة."
    s.add_data_validation(rule)
    rule.add(target)
    for x, bg, fg in zip(options, [green, red, cream, sky], [teal, rust, gold, blue]):
        s.conditional_formatting.add(
            target,
            CellIsRule(
                operator="equal", formula=['"' + x + '"'], fill=fill(bg), font=Font(color=fg, bold=True)
            ),
        )


def day(s, target):
    rule = DataValidation(
        type="date",
        operator="between",
        formula1="DATE(2000,1,1)",
        formula2="DATE(2099,12,31)",
        allow_blank=True,
        showErrorMessage=True,
    )
    rule.error = "اكتب تاريخًا صالحًا."
    s.add_data_validation(rule)
    rule.add(target)


def ident(s, r, c, x):
    return cell(s, r, c, x, fg=teal, mono=True, sz=10.5)


def build():
    need(len(ROWS) == 60 and len(GROUPS) == 6, "Cases")
    a = sheet(
        "البداية",
        "مَتْن  /  مراجعة الأرشيف الرقمي",
        "سجل عملي لستة محاور • القيم هنا تتغيّر فقط عند إدخال قراراتك في «المراجعة». لا تعبّر الاختبارات الآلية عن موافقة بشرية.",
        "اعمل على نسخة. الخلايا الصفراء للإدخال. لا تكتب أسماء أشخاص أو أسرارًا أو بيانات زبائن. اختر عنوانًا من الفهرس للتنقّل.",
        [
            "محور المراجعة",
            "البنود",
            "مطابق",
            "مخالف",
            "متعذّر",
            "بلا قرار صالح",
            "موثّق",
            "ناقص التوثيق",
            "نسبة التوثيق",
        ],
        [25, 12, 13, 13, 14, 19, 14, 19, 19],
        pin="B6",
    )

    def count(r, c, formula, current, **sty):
        return fx(a, r, c, formula, current, b=True, **sty)

    for i, g in enumerate(GROUPS):
        r = i + 6
        first = i * 10 + 6
        end = first + 9
        rg = "'المراجعة'!E%d:E%d" % (first, end)
        link(
            cell(a, r, 1, g, fg=hue[i], b=True, bg=sky if i % 2 else green), "المراجعة", "C" + str(first)
        )
        a.row_dimensions[r].height = 35
        count(r, 2, "ROWS(" + rg + ")", 10)
        for c, val in enumerate(["مطابق", "مخالف", "متعذّر"], 3):
            count(r, c, f'COUNTIF({rg},"{val}")', 0, fg=[teal, rust, gold][c - 3])
        count(r, 6, f"B{r}-SUM(C{r}:E{r})", 10)
        count(r, 7, f"SUM('المراجعة'!J{first}:J{end})", 0)
        count(r, 8, f"B{r}-G{r}", 10, fg=gold)
        count(r, 9, f"G{r}/B{r}", 0, fmt=pct, fg=teal, bg=green)
    cell(a, 12, 1, "مجموع التمرين", b=True, bg=dark, fg=white)
    for c in range(2, 9):
        count(12, c, f"SUM({L(c)}6:{L(c)}11)", 60 if c in (2, 6, 8) else 0, bg=dark, fg=white)
    count(12, 9, "G12/B12", 0, fmt=pct, bg=dark, fg=white)
    a.row_dimensions[12].height = 38
    note(
        a,
        13,
        "«موثّق» = قرار من القائمة + رمز المراجع + تاريخ + أثر يمكن الرجوع إليه. قد تكون النتيجة موثّقة ومخالفة. لا تعني نسبة 100٪ النجاح.",
        cream,
        gold,
    )
    tabs = [
        ("المراجعة", "60 تجربة بقرارات بشرية فارغة. دوّن نتيجة فعلية مستقلة لكل بند."),
        ("الصفحات", "أخطاء كل صفحة وثقة المحرّك ومقدار تعديل الميل. معدل الخطأ الكلي موزون بطول المرجع."),
        ("مقابلة النص", "السطر الآلي مقابل النص المصطنع الصحيح للصفحات الثلاث عشرة. لا تغيّر النصين."),
        ("الأصول", "أسماء المسوح ومكتب كل عيّنة ومرجعها وبصمة SHA-256 الكاملة."),
        ("الأزواج", "أربعة أمثلة من التنزيلات. قارن البصمة وآخر قيد مع أداة المطابقة."),
        ("البيع", "بيانات دورة 0015 المُعاد إنشاؤها من الصفر، منفصلة عن شقة الياسمين."),
        ("المسارات", "نتائج تشغيل آلية مسجّلة لا تدخل في عدّ قرارات الأشخاص."),
        ("الاسترجاع", "أدلة استرداد القواعد المنفصلة وإعادة فحصها ومقاييس البحث المحلي."),
        ("الفروق", "مساحة للتفاوتات، وإجراءات المعالجة وإعادة الاختبار."),
    ]
    for i, (title, tip) in enumerate(tabs, 15):
        link(merge(a, i, 1, 2, title, bg=sky, fg=blue, b=True), "%s" % title)
        merge(a, i, 3, 9, tip, bg=light if i % 2 else white)
        a.row_dimensions[i].height = 28
    note(
        a,
        25,
        "للتدريب فقط • الأرشيف لا يثبت صحة نص OCR أو هوية مُصدر أو آخر إصدار متاح في جهة خارجية.",
        green,
        teal,
    )
    finish(a, 25, False)
    s = sheet(
        "المراجعة",
        "01   /   جولة مراجعة مستقلة",
        "ابدأ في مساحة نظيفة. الأعمدة هـ إلى ط للمراجع. دوّن رمزًا تدريبيًا وتاريخًا وأثرًا مختصرًا بدل أي بيانات حقيقية.",
        "إذا تعذّر الاختبار حدد «متعذّر» ودوّن المانع. لا تساوِ بين وجود قرار واكتمال التوثيق أو بين اكتماله والنجاح.",
        [
            "الرمز",
            "المحور",
            "نفّذ",
            "ما الذي ينبغي ملاحظته؟",
            "القرار",
            "رمز المراجع",
            "التاريخ",
            "الأثر / مرجع الملف",
            "ملاحظة",
            "موثّق 1/0",
        ],
        [12, 17, 39, 43, 15, 15, 15, 24, 22, 13],
        t=teal,
    )
    for i, (grp, task, expect) in enumerate(ROWS):
        r = 6 + i
        need(GROUPS[i // 10] == grp, "Order")
        row(s, r, ["R-%02d" % (i + 1), grp, task, expect], 58)
        cell(s, r, 1, "R-%02d" % (i + 1), b=True, fg=white, bg=hue[i // 10], ltr=True, align="center")
        for c in range(5, 10):
            cell(
                s,
                r,
                c,
                bg=cream,
                fmt=days if c == 7 else "@",
                align="center" if c < 8 else "right",
                ltr=c == 7,
            )
        fx(
            s,
            r,
            10,
            f'IF(AND(OR(E{r}="مطابق",E{r}="مخالف",E{r}="متعذّر"),LEN(TRIM(F{r}))>0,ISNUMBER(G{r}),G{r}>=DATE(2000,1,1),G{r}<=DATE(2099,12,31),LEN(TRIM(H{r}))>0),1,0)',
            0,
            fg=teal,
            bg=green,
            b=True,
        )
    select(s, "E6:E65", ["مطابق", "مخالف", "متعذّر"])
    day(s, "G6:G65")
    finish(s, 65)
    s = sheet(
        "الصفحات",
        "02   /   جودة القراءة قبل أي تصحيح",
        "المصدر: reports/ocr.json   ·   الصفحة من عيّنة اصطناعية. تُقارن قراءة الجهاز وقراءة الخادم بالنص نفسه بعد الاستخراج.",
        "CER = عدد عمليات التحرير ÷ محارف المرجع. WER بالطريقة نفسها للكلمات. الثقة تقدير للمحرّك وليست نسبة صحة. الزاوية بوحدة الدرجة.",
        [
            "العينة",
            "ص",
            "اللغة",
            "محارف",
            "خطأ حرف",
            "CER",
            "كلمات",
            "خطأ كلمة",
            "WER",
            "الثقة",
            "الزاوية",
        ],
        [22, 9, 17, 12, 13, 12, 12, 14, 12, 13, 14],
        t=blue,
    )
    for r, x in enumerate(ocr["results"], 6):
        k = x["id"]
        z = x["strict"]
        row(
            s,
            r,
            [
                TITLES[k],
                x["page"],
                cases[k]["lang"],
                z["characters"],
                z["errors"],
                None,
                z["words"],
                z["wrong"],
                None,
                x["score"] / 100,
                x["correctionCW"] / 100,
            ],
            30,
        )
        link(s.cell(r, 1), "مقابلة النص", "C" + str(r))
        s.cell(r, 10).number_format = "0%"
        s.cell(r, 11).number_format = "+0.00;-0.00;0.00"
        fx(s, r, 6, f"E{r}/D{r}", z["errors"] / z["characters"], fmt=pct, fg=teal, b=True, bg=green)
        fx(s, r, 9, f"H{r}/G{r}", z["wrong"] / z["words"], fmt=pct, bg=sky, fg=blue, b=True)
    merge(s, 19, 1, 3, "المجموع الموزون • قبل الطيّ", bg=dark, fg=white, b=True)
    s.row_dimensions[19].height = 34
    for c, n in [(4, 2766), (5, 29), (7, 482), (8, 23)]:
        fx(s, 19, c, f"SUM({L(c)}6:{L(c)}18)", n, bg=dark, fg=white, b=True)
    fx(s, 19, 6, "E19/D19", 29 / 2766, bg=dark, fg=white, b=True, fmt=pct)
    fx(s, 19, 9, "H19/G19", 23 / 482, bg=dark, fg=white, b=True, fmt=pct)
    merge(s, 19, 10, 11, "13 صفحة", fg=white, bg=dark)
    note(
        s,
        21,
        "بعد طيّ علامات البحث: 29 خطأ من 2732 محرفًا (1.06٪) و20 خطأ من 477 كلمة (4.19٪). في الجدول استُعمل توحيد المسافات وNFC فقط.",
    )
    note(
        s,
        22,
        "في الياسمين قُرئ 27 بدل 17. صفحة «المعاينة» وحدها ساهمت بـ14 عملية من 29؛ لا تعمّم المتوسط على مسوح المكاتب.",
        cream,
        gold,
    )
    finish(s, 18)
    s = sheet(
        "مقابلة النص",
        "03   /   ارجع إلى الصورة أولًا",
        "النص المرجعي مُعدّ لقياس الخطأ ولا يدخل إلى المحرّك. هذا تمرين لا يمثّل تصحيح وثيقة في البرنامج.",
        "قد يختلف موضع الأرقام في النص ثنائي الاتجاه. طابق من ملف الصورة أو PDF نفسه. اكتب ما يحتاج إلى تصحيح فقط في العمود الأخير.",
        ["العينة", "ص", "القراءة الآلية قبل التصحيح", "المرجع المصطنع", "موضع يحتاج إلى مراجعة"],
        [18, 7, 53, 53, 27],
        t=blue,
    )
    for r, x in enumerate(ocr["results"], 6):
        k = x["id"]
        langleft = cases[k]["lang"] == "fra" or x["page"] == 2
        row(s, r, [TITLES[k], x["page"]], 227)
        for c, txt in enumerate([x["raw"], truth[k]["pages"][x["page"] - 1]], 3):
            cell(s, r, c, txt, ltr=langleft, bg=light if c == 3 else green, sz=11)
        cell(s, r, 5, bg=cream, fmt="@")
        link(s.cell(r, 1), "الصفحات", "A" + str(r))
    finish(s, 18)
    s = sheet(
        "الأصول",
        "04   /   قائمة المسوح الاصطناعية",
        "المسار في حزمة المصدر: samples/ink/   ·   بصمة البايتات قبل أي تصحيح أو تدوير. كل الملفات تدريبية.",
        "يمكن لمسحين لنفس الورقة أن يختلفا في البصمة. احصل على مرجع المقارنة عبر قناة موثوقة.",
        ["اسم الأصل", "العينة", "المكتب", "ملف العقد", "صفحات", "بايت", "SHA-256  /  الأصل"],
        [23, 18, 15, 23, 10, 14, 58],
        t=teal,
    )
    for i, x in enumerate(index, 6):
        row(
            s,
            i,
            [
                x["file"],
                TITLES[x["key"]],
                "وهران" if x["office"] == "oran" else "تلمسان",
                "ACT-2026-%04d" % x["slot"],
                x["n"],
                x["size"],
            ],
            43,
        )
        ident(s, i, 1, x["file"])
        ident(s, i, 4, "ACT-2026-%04d" % x["slot"])
        ident(s, i, 7, x["sha"])
        s.cell(i, 6).number_format = num
    merge(s, 17, 1, 4, "الحجم والأوراق • 11 أصلًا", bg=green, b=True, fg=teal)
    fx(s, 17, 5, "SUM(E6:E16)", 13, b=True)
    fx(s, 17, 6, "SUM(F6:F16)", 638999, b=True, fmt=num)
    cell(s, 17, 7, "طابق مع الملف كما هو، دون تحرير أو إعادة حفظ.", bg=green, fg=teal)
    s.row_dimensions[17].height = 36
    finish(s, 16)
    s = sheet(
        "الأزواج",
        "05   /   أربع لقطات من تنزيلات الاختبار",
        "قارن هذه القيم بنتائج أداة «مطابقة سجل بأصله» لملفات حزمة الأمثلة فقط. سجلات إعادة التمرين لها بصمات وتواريخ أخرى.",
        "بصمة السجل بايتات JSON كاملة. آخر قيد بصمة الحدث الأخير. لا يمثل أي منهما توقيعًا أو دليلًا على السريان اليوم.",
        ["المجلد", "المرجع", "القيود", "آخر فعل", "بصمة الأصل", "بصمة آخر قيد", "بصمة JSON"],
        [23, 22, 10, 19, 38, 38, 38],
        t=teal,
    )
    for r, (title, k, name, act) in enumerate(
        [
            ("01-jasmine", "device", "jasmine.png", "اعتماد النص"),
            ("02-receipt", "device", "receipt.png", "رفع الاستبعاد"),
            ("03-duo", "device", "duo.pdf", "إحالة للمراجعة"),
            ("04-worksheet", "bridge", "archive.pdf", "قراءة آلية"),
        ],
        6,
    ):
        x = paired[k][name]
        row(s, r, [title, x["ref"], x["n"], act], 91)
        ident(s, r, 1, title)
        ident(s, r, 2, x["ref"])
        for c, l in enumerate(["sha", "tip", "recordSha"], 5):
            ident(s, r, c, x[l])
    note(
        s,
        11,
        "جرّب تبديل الأصلين 01 و02. لا يكفي تطابق المرجع. الزوج 04 من الخادم يسبق العكس وليس مصدرًا ساريًا بعده.",
        cream,
        gold,
    )
    finish(s, 9)
    s = sheet(
        "البيع",
        "06   /   البيع التجريبي 0015",
        "على قاعدة اختبار فقط: الإيداع ثم الاعتماد الداخلي والتحصيل والتسجيل والشهر والورقة وصولًا إلى الإقفال والبحث والاسترجاع.",
        "قيمة LAB-B ليست تعريفة رسمية. حُوكي تصحيح النص من النسخة الموازية بعد القراءة فقط. لا تُعدّ هذه النتيجة مراجعة بشرية.",
        ["المرحلة", "القيمة المسجّلة", "الوحدة أو المعنى", "مرجع الفحص"],
        [28, 69, 38, 29],
        pin="B6",
        t=blue,
    )
    sale = load(q / "sale.json")
    for r, (label, x, u) in enumerate(
        [
            ("الملف", sale["ref"], "عقد جديد غير موجود في بيانات البداية"),
            ("الثمن", sale["priceDZD"], "دج"),
            ("السداد", int(sale["paidMinor"]), "سنتيم"),
            ("السداد بالدينار", None, "دج · قاعدة تدريبية"),
            ("التسجيل والشهر", sale["filings"], "قيود متتابعة"),
            ("كلمات القراءة", sale["ocrWords"], "قبل إحالة النص"),
            ("الأصل", sale["fileSha256"], "بصمة PDF المخزّن"),
            ("نص الإحالة", sale["submittedTextSha"], "بصمة النص بعد محاكاة التصحيح"),
            ("سجل التحصيل", sale["ledgerTip"], "آخر قيد"),
            ("رأس المتابعة", sale["flowTip"], "مرجع التوليد"),
            ("وسم الأرشيف", sale["scanTip"], "ETag بعد قرار المراجع"),
            ("ملف العقد", "مغلق" if sale["closed"] else "مفتوح", "البحث متاح والتعديل موقوف"),
        ],
        6,
    ):
        row(s, r, [label, x, u, "qa/sale.json"], 43)
        if isinstance(x, int):
            s.cell(r, 2).number_format = num
        if r == 9:
            fx(s, r, 2, "B8/100", 316300, b=True, bg=green, fg=teal, fmt=num)
        if 12 <= r <= 16:
            ident(s, r, 2, x)
    note(
        s,
        19,
        "الشقة 0002 في تمرين ربط آخر: ثمن 9 350 000 دج ومجموع بطاقة 347 325 دج. لا تجمع مبالغ التمرينين.",
        cream,
        gold,
    )
    finish(s, 17, False)
    s = sheet(
        "المسارات",
        "07   /   نتائج التنفيذ الآلي",
        "عنوان كل تقرير تحت reports/qa/. الأعداد مجموعات اختبار مكتملة لا نسبة تغطية ولا موافقة بشرية.",
        "تضم اختبارات الحواف أخطاء HTTP مقصودة. اختبارات الواجهات لا تثبت التوافق مع كل المتصفحات أو إتاحة الاستخدام كاملة.",
        ["التقرير", "المسار", "مجموعات ناجحة", "تنزيلات", "البيئة", "دلالة النجاح"],
        [22, 44, 17, 15, 24, 40],
        t=teal,
    )
    for i, k in enumerate(COUNTS, 6):
        x = load(q / (k + ".json"))
        row(
            s,
            i,
            [
                k + ".json",
                SUITES[k],
                x["count"],
                len(x.get("downloads", [])),
                (
                    "خادم تجريبي"
                    if k in ("api", "files", "chain", "server", "bridge", "edge", "drill")
                    else "نواة مشتركة"
                    if k == "unit"
                    else "متصفح بلا اتصال"
                ),
                (
                    "30 مشهدًا × 43 عرضًا"
                    if k == "layout"
                    else "تطابقت 13 صفحة"
                    if k == "bench"
                    else "تعافٍ في تثبيت فارغ"
                    if k == "drill"
                    else "وفق حدود الاختبار المسجّل"
                ),
            ],
            33,
        )
        ident(s, i, 1, k + ".json")
    merge(s, 21, 1, 2, "النتيجة • اختبارات الأرشيف", bg=dark, b=True, fg=white)
    fx(s, 21, 3, "SUM(C6:C20)", summary["passed"], bg=dark, fg=white, b=True)
    fx(s, 21, 4, "SUM(D6:D20)", summary["downloads"], bg=dark, fg=white, b=True)
    merge(s, 21, 5, 6, "لا تدخل نتائجها في ورقة المراجعة", bg=dark, fg=white)
    s.row_dimensions[21].height = 33
    note(
        s,
        23,
        "بالإضافة إلى ذلك: 112 اختبارًا موروثًا و24 تحققًا من مسارات الواجهة وأشكال البيانات. لا تضاف القياسات الفردية إلى مجموع الحالات.",
    )
    finish(s, 20)
    s = sheet(
        "الاسترجاع",
        "08   /   التحقق من قواعد التدريب",
        "كل سطر قاعدة مستقلة بعد الاسترجاع. لا تجمع المكاتب أو أعداد الوثائق بين الأسطر. جرت مقارنة الجذور قبل الاستعادة وبعدها.",
        "يُستبعد سجل جلسات الدخول وقيود تقييد المحاولات. لا يُتاح ملف النسخة السرية أو أي سرّ داخل هذا المصنّف.",
        [
            "المسار",
            "وثائق",
            "بايت أصلي",
            "قيود",
            "قراءات",
            "صفحات مخزّنة",
            "مُعتمد",
            "معلّق",
            "جلسات معادة",
            "SHA-256  /  جذر الأرشيف",
        ],
        [21, 9, 16, 10, 11, 14, 10, 10, 13, 49],
        t=blue,
    )
    for i, (k, a0) in enumerate(
        [("api", "الواجهة"), ("files", "ملفات خاصة"), ("chain", "البيع"), ("drill", "بداية جديدة")], 6
    ):
        v = load(q / "drill.json")["cold"] if k == "drill" else load(q / (k + "-restore.json"))
        x = v["proof"]["archive"]
        row(
            s,
            i,
            [
                a0,
                *[
                    x[t]
                    for t in [
                        "documents",
                        "originalBytes",
                        "events",
                        "readings",
                        "storedPages",
                        "approved",
                        "pending",
                    ]
                ],
                v["restoredSessions"],
            ],
            55,
        )
        ident(s, i, 10, x["sha256OrderedLeaves"])
        s.cell(i, 3).number_format = num
    t = load(q / "latency.json")
    note(
        s,
        11,
        "زمن بحث تجريبي • 24 طلب HTTP متتابعًا على وصلة الجهاز نفسه، 9 وثائق فقط في مكتب البحث. ليس قياس حمل أو هدف خدمة.",
        green,
        teal,
    )
    for r in range(3):
        cell(s, r + 12, 1, "مللي ثانية", fg=teal, b=True)
        for i, z in enumerate(t["values"][r * 8 : r * 8 + 8], 2):
            cell(s, r + 12, i, z, fmt="0.00")
        cell(s, r + 12, 10, "الطلبات من %02d إلى %02d" % (r * 8 + 1, r * 8 + 8), align="center")
        s.row_dimensions[r + 12].height = 31
    cell(s, 16, 1, "الوسيط", fg=teal, b=True)
    fx(s, 16, 2, "MEDIAN(B12:I14)", t["median"], fmt="0.00", b=True, bg=green)
    merge(s, 16, 3, 5, "المئين 95 • الرتبة 23", fg=teal, b=True)
    fx(s, 16, 6, "SMALL(B12:I14,23)", t["p95nearest"], fmt="0.00", b=True, bg=green)
    merge(s, 16, 7, 10, "دون زمن عرض المتصفح أو معالجة OCR", fg=small)
    s.row_dimensions[16].height = 35
    note(
        s,
        18,
        "التوافق في هذه التجربة لا يثبت التوافر ولا يمثّل سياسة نسخ يومي أو استرداد مؤسسية.",
        cream,
        gold,
    )
    finish(s, 9)
    s = sheet(
        "الفروق",
        "09   /   سجل الملاحظات وإعادة الاختبار",
        "احتفظ بالأثر الأول حتى بعد نجاح إعادة الفحص. اربط فرقين ببند واحد عند تعدد الأسباب بدل دمجهما في قرار عام.",
        "سمِّ الأدوار والملفات بأكواد تدريبية. لا تنسخ نص وثيقة خارجية أو سرًا. اترك الخانات خالية إن لم تُسجّل فرقًا.",
        [
            "رقم",
            "رمز البند",
            "الملاحظة",
            "الأثر",
            "ما سنغيّره",
            "رمز المسؤول",
            "الحالة",
            "تاريخ الفحص",
            "نتيجة الإعادة",
        ],
        [10, 13, 34, 24, 35, 15, 18, 16, 32],
        t=hue[3],
    )
    for i in range(6, 36):
        s.row_dimensions[i].height = 54
        cell(s, i, 1, "D-%02d" % (i - 5), ltr=True, fg=teal, b=True)
        for j in range(2, 10):
            cell(
                s,
                i,
                j,
                None,
                bg=cream if i % 2 == 0 else "FFFCF2",
                fmt=days if j == 8 else "@",
                ltr=j in (2, 8),
            )
    select(s, "G6:G35", ["أُغلق", "مفتوح", "مؤجل", "قيد الفحص"])
    day(s, "H6:H35")
    finish(s, 35)


def export(out):
    need(not out.exists() and not out.is_symlink(), "Choose a new file")
    os.umask(0o077)
    build()
    with TemporaryDirectory(dir=out.parent) as d:
        tmp = Path(d) / "book.xlsx"
        wb.save(tmp)
        done = set()
        with ZipFile(tmp) as src, ZipFile(out, "x", ZIP_DEFLATED, compresslevel=8) as z:
            for member in src.namelist():
                raw = src.read(member)
                m = re.fullmatch("xl/worksheets/sheet([0-9]+)\\.xml", member)
                if m:
                    name = wb.sheetnames[int(m[1]) - 1]

                    def inject(m):
                        key = (name, m[2].decode())
                        done.add(key)
                        return m[1] + cache[key].encode() + b"</v>"

                    raw = re.sub(rb'(<c r="([A-Z]+[0-9]+)"[^>]*><f>[^<]+</f><v>)</v>', inject, raw)
                z.writestr(member, raw)
        need(len(done) == len(cache), "Missing formula cache")
    r = load_workbook(out, data_only=True)
    need(
        r["البداية"]["G12"].value == 0
        and r["البداية"]["F12"].value == 60
        and r["الصفحات"]["E19"].value == 29
        and r["البيع"]["B9"].value == 316300,
        "Workbook cache",
    )
    print("PASS", len(wb.sheetnames), "RTL /", len(cache), "formulas /", len(ROWS), "open cases")


if __name__ == "__main__":
    export(Path(sys.argv[1]))
