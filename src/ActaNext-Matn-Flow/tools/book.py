#!/usr/bin/env python3
"""Rebuild a NEW Arabic review workbook from the Flow evidence, not human answers.
Use openpyxl 3.1.5. No macros, external hyperlinks, identities or live connections.
The delivered evidence and the review of the exercise are deliberately separate.
"""

from pathlib import Path
from datetime import datetime
from io import BytesIO
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED
import argparse
import json
import re
from collections import defaultdict
from xml.sax.saxutils import escape
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Border, Side, Font, PatternFill
from openpyxl.utils import get_column_letter as col
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.worksheet.hyperlink import Hyperlink
from openpyxl.formatting.rule import FormulaRule
from openpyxl.worksheet.page import PageMargins
from review_ar import common, shared, local, review, gates

ROOT = Path(__file__).resolve().parents[1]


def read(key):
    return json.loads((ROOT / "reports" / (key + ".json")).read_text("utf8"))


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("output", type=Path)
out = parser.parse_args().output
if out.is_symlink() or out.exists() or out.suffix.lower() != ".xlsx":
    parser.error("Choose a NEW file name ending with .xlsx")
allqa = read("summary")
qa = allqa["summary"]
proof = read("evidence")
rp = read("replay")
groups = read("groups")
assets = read("validation")
info = {i["folder"]: i for i in assets["results"]}
packs = rp["outputs"]
tables = {t["label"]: t for t in read("tables")}
sources = {i["label"]: i for i in rp["sources"]}


def case(name):
    return read("captures/api/" + name)


opened = case("multi")
second = case("new-sale")
later = case("drift")
reopened = case("reopened")
before = case("two-period")
after = case("after-period")
assert (
    qa["groups"] == sum(qa["counts"].values()) == sum(map(len, groups.values())) == 211
    and qa["instances"] == 986
    and qa["totalDownloads"] == 200
)
assert (
    qa["sessionsRestored"] == 0
    and qa["exactRestore"]
    and qa["db"]["api"]["filings"] == 41
    and qa["db"]["api"]["files"] == 3
)
assert (
    len(packs) == len(info) == len({p["pdf"] for p in packs}) == 10
    and len(rp["periods"]) == 20
    and len(sources) == 9
    and len(tables) == 23
)
assert (
    proof["failedChecks"] == 0
    and proof["passedChecks"] == sum(j["passedChecks"] for j in info.values()) == 237869
    and assets["profile"] == "PDF/A-2u"
)
assert all(v["compliant"] and v["failedChecks"] == 0 for v in info.values()) and all(
    p["pdf"] == info[p["label"]]["sha256"] for p in packs
)
assert (
    before["totals"]["total"] == "66362500"
    and after["totals"]["total"] == "31630000"
    and len(before["rows"]) == 2
    and len(after["rows"]) == 1
)
assert (
    later["last"] == opened["last"]
    and later["drift"]
    and reopened["drift"]
    and reopened["log"][:21] == opened["log"]
    and second["archived"]
)
wb = Workbook()
wb.remove(wb.active)
wb.properties.creator = wb.properties.lastModifiedBy = "ActaNext × Matn"
wb.properties.title = "مَتْن | متابعة البيع ومطابقة ورقة العمل"
wb.properties.subject = "مراجعة بيانات مصطنعة فقط. لا موافقة مهنية."
wb.properties.created = datetime(2026, 12, 12)
wb.calculation.calcMode = "auto"
wb.calculation.fullCalcOnLoad = True
wb.calculation.forceFullCalc = True
(
    main,
    device,
    server,
    physical,
    story,
    timeline,
    archive,
    checks,
    periods,
    tests,
    widths,
    requirements,
    problems,
) = names = [
    "ابدأ هنا",
    "تجربة الجهاز",
    "تجربة الخادم",
    "المطابقة والطباعة",
    "قبل العكس وبعده",
    "قيود المعاملتين",
    "النسخ العشر",
    "أزواج السجلات",
    "كشوف الفترة",
    "الفحوص الآلية",
    "قياس العرض",
    "شروط المراجعة",
    "سجل الفروق",
]
ink = "17373D"
green = "0A655A"
navy = "0B4A4A"
light = "E6F4F0"
muted = "49676C"
line = "DBE8E6"
sky = "EBF5FF"
blue = "155985"
white = "FFFFFF"
beige = "FFF3D9"
gold = "895318"
wine = "933725"
rosy = "FEEBE5"
grey = "F6F9F9"
team = "1D5B77"
cache = defaultdict(dict)
menus = {}
lengths = {}
menus_found = []
fmt = "#,##0;[Red](#,##0);0"
cash = "#,##0.00;[Red](#,##0.00);0.00"


def fill(colour):
    return PatternFill("solid", fgColor="FF" + colour)


def cell(
    ws, r, c, v=None, bg=None, fg=ink, bold=False, size=11, align="center", ltr=False, mono=False, number=None
):
    x = ws.cell(r, c)
    x.value = v
    x.font = Font(name="Consolas" if mono else "Arial", size=size, bold=bold, color="FF" + fg)
    x.alignment = Alignment(
        horizontal=align,
        vertical="center",
        readingOrder=1 if ltr or mono else 2,
        wrap_text=True,
        indent=1 if align != "center" and not mono else 0,
    )
    x.fill = fill(bg or (grey if r % 2 else white))
    x.border = Border(bottom=Side(style="thin", color="FF" + line))
    if number:
        x.number_format = number
    return x


def height(ws, r, h):
    ws.row_dimensions[r].height = h


def span(ws, r, a, b, text, bg, fg, bold=True, size=11, align="right", ltr=False):
    if b > a:
        ws.merge_cells(start_row=r, end_row=r, start_column=a, end_column=b)
    return cell(ws, r, a, text, bg, fg, bold, size, align, ltr)


def internal(x, sheet, where="A1"):
    x.hyperlink = Hyperlink(ref=x.coordinate, location="'" + sheet + "'!" + where, display=str(x.value))
    menus_found.append(x)
    x.font = Font(name="Arial", size=x.font.sz, bold=True, underline="single", color=x.font.color.rgb)
    return x


def formula(ws, r, c, expr, val, **opts):
    x = cell(ws, r, c, "=" + expr, **opts)
    cache[ws.title][x.coordinate] = val
    return x


def navigation(ws, r, title, against, where="A1"):
    internal(cell(ws, r, 1, title, bg=light, fg=green, bold=True), against, where)


def hdr(ws, r, values):
    if isinstance(values, str):
        values = values.split("|")
    for k, t in enumerate(values, 1):
        cell(ws, r, k, t, bg=green, fg=white, bold=True, size=11)
    height(ws, r, 33)


def note(ws, r, text, shade=light, pen=green, h=36):
    span(ws, r, 1, menus[ws.title], text, shade, pen, True, 11)
    height(ws, r, h)


def page(name, title, sub, guide, sizes, head="", pin="C6", accent=green, zoom=83):
    s = wb.create_sheet(name)
    n = menus[name] = len(sizes)
    s.sheet_view.rightToLeft = True
    s.sheet_view.showGridLines = False
    s.sheet_view.zoomScale = zoom
    s.freeze_panes = pin
    s.sheet_properties.pageSetUpPr.fitToPage = True
    s.sheet_properties.tabColor = accent
    s.page_setup.orientation = "landscape"
    s.page_setup.paperSize = s.PAPERSIZE_A3 if sum(sizes) > 156 else s.PAPERSIZE_A4
    s.page_setup.fitToWidth = 1
    s.page_setup.fitToHeight = 0
    s.page_margins = PageMargins(left=0.22, right=0.22, top=0.35, bottom=0.4, header=0.1, footer=0.15)
    s.print_options.horizontalCentered = True
    s.print_title_rows = "1:4" if name == main else "1:5"
    s.oddFooter.left.text = "ActaNext × Matn   ·   Flow 01"
    s.oddFooter.center.text = "تدريب فقط · لا موافقة مهنية"
    s.oddFooter.right.text = "&P / &N"
    for i, w in enumerate(sizes, 1):
        s.column_dimensions[col(i)].width = w
    span(s, 1, 1, n, title, navy, white, True, 17)
    height(s, 1, 42)
    span(s, 2, 1, n, sub, light, green, True, 12)
    height(s, 2, 36)
    if name != main:
        internal(span(s, 3, 1, 2, "↩  ابدأ هنا", sky, blue, True, 11, "center"), main)
    else:
        span(s, 3, 1, 2, "FLOW   /   01", sky, blue, True, 11, "center", True)
    span(s, 3, 3, n, guide, beige, gold, True, 11)
    height(s, 3, 35)
    height(s, 4, 8)
    if head:
        hdr(s, 4 if name == main else 5, head)
    return s


def finish(s, stop=None):
    n = menus[s.title]
    s.print_area = f"A1:{col(n)}{s.max_row}"
    if s.title == story:
        s.page_setup.fitToHeight = 1
    if stop:
        s.auto_filter.ref = f"A5:{col(n)}{stop}"


def choose(ws, c, end, kinds):
    d = DataValidation(
        type="list",
        formula1='"' + ",".join(kinds) + '"',
        allow_blank=True,
        showErrorMessage=True,
        showInputMessage=True,
    )
    d.errorTitle = "قيمة غير متاحة"
    d.error = "اختر من القائمة. لا تستخدم بيانات حقيقية."
    d.promptTitle = "تسجيل التمرين"
    d.prompt = "غيّر الحالة بعد الاختبار، وسجّل النتيجة ومرجعها."
    d.errorStyle = "stop"
    d.showDropDown = False
    ws.add_data_validation(d)
    d.add(f"{c}6:{c}{end}")


def day(ws, c, end):
    d = DataValidation(
        type="date",
        operator="between",
        formula1="DATE(2020,1,1)",
        formula2="DATE(2039,12,31)",
        allow_blank=True,
        showErrorMessage=True,
    )
    d.errorTitle = "التاريخ"
    d.error = "أدخل تاريخًا صالحًا ضمن فترة تمرين 2020–2039."
    ws.add_data_validation(d)
    d.add(f"{c}6:{c}{end}")


def highlight(ws, area, condition, bg, fg):
    ws.conditional_formatting.add(
        area, FormulaRule(formula=[condition], fill=fill(bg), font=Font(color="FF" + fg, bold=True))
    )


def text(ws, r, c, x):
    return cell(ws, r, c, x, align="right")


def value(ws, r, c, x):
    return cell(ws, r, c, x, fg=green, bold=True, ltr=True, number=fmt)


def sha(ws, r, c, v):
    assert len(v) == 64 and all(ch in "0123456789abcdef" for ch in v)
    return cell(ws, r, c, v, mono=True, size=9, align="left", fg=muted)


def manual(name, title, explain, codes, colour, rows):
    sheet = page(
        name,
        title,
        explain,
        "الأزرق للإدخال فقط. تاريخ صالح وملاحظة فعلية ومرجع دليل ورمز مراجع مطلوبة لتوثيق الاجتياز. الاختبار المعطّل لا يُعدّ اجتيازًا.",
        [12, 16, 17, 40, 43, 9, 16, 26, 21, 14, 16, 17],
        "المعرّف|المحور|الدور|الإجراء|النتيجة المنتظرة|ص الدليل|القرار ▾|الملاحظة الفعلية|مرجع الدليل|رمز المراجع|تاريخ الفحص|حالة التوثيق",
        "C6",
        colour,
        76,
    )
    for pos, (topic, who, what, expect, ref) in enumerate(rows, 1):
        i = 5 + pos
        ident = f"{codes}{pos:02d}"
        cell(sheet, i, 1, ident, light, green, True, ltr=True)
        cell(sheet, i, 2, topic, fg=green, bold=True)
        cell(sheet, i, 3, who, fg=muted)
        text(sheet, i, 4, what)
        text(sheet, i, 5, expect)
        cell(sheet, i, 6, int(ref), fg=green, bold=True)
        for j in range(7, 12):
            cell(
                sheet,
                i,
                j,
                "لم يُختبر" if j == 7 else None,
                bg=sky,
                fg=blue,
                bold=j == 7,
                align="right" if j in [8, 9] else "center",
                number="yyyy-mm-dd" if j == 11 else "@",
                ltr=j == 11,
            )
        cond = f"AND(LEN(TRIM(H{i}))>=3,LEN(TRIM(I{i}))>=3,LEN(TRIM(J{i}))>=2,ISNUMBER(K{i}),K{i}>=DATE(2020,1,1),K{i}<DATE(2040,1,1))"
        state = f'IF(G{i}="أخفق","إخفاق",IF(G{i}="متعذّر","تعذّر",IF(G{i}="اجتاز",IF({cond},"موثّق","ينقص دليل"),IF(OR(G{i}="لم يُختبر",G{i}=""),"بانتظار","ينقص دليل"))))'
        formula(sheet, i, 12, state, "بانتظار", bg=grey, fg=muted, bold=True)
        height(sheet, i, 91 if name == requirements else 85)
    stop = 5 + len(rows)
    lengths[name] = len(rows)
    choose(sheet, "G", stop, ["لم يُختبر", "اجتاز", "أخفق", "متعذّر"])
    day(sheet, "K", stop)
    for word, c, d in [
        ("موثّق", light, green),
        ("إخفاق", rosy, wine),
        ("تعذّر", beige, gold),
        ("ينقص دليل", beige, gold),
    ]:
        highlight(sheet, f"L6:L{stop}", f'$L6="{word}"', c, d)
    finish(sheet, stop)
    return sheet


front = page(
    main,
    "مَتْن   ×   ActaNext    |    دفتر المتابعة والمطابقة",
    "هذه نسخة عمل فارغة من قرارات البشر. شغّل تجربة الجهاز وتدريب الخادم على بيانات مصطنعة منفصلة. لا يُعدّ نجاح الاختبارات موافقة مهنية.",
    "احفظ نسخة جديدة، ثم اتبع العناوين المسطّرة. أدخل النتائج في الخلايا الزرقاء. لا تسجّل كلمات مرور أو بيانات أشخاص أو أرقامًا حقيقية.",
    [23, 14, 14, 14, 14, 16, 15, 48],
    "المراجعة البشرية|المطلوب|موثّق|إخفاق|تعذّر|ينقص دليل|بانتظار|توجيه",
    pin="B5",
    accent=navy,
    zoom=86,
)
manual(
    device,
    "01   /   تجربة الجهاز    ·    ابدأ بملف محلي جديد",
    "افتح ActaNext-Flow-AR.html. طبّق المسار القصير قبل الحالات الإضافية، وفي بيئات تدريب مستقلة عند تكرار التشغيل.",
    "D-",
    team,
    common + local,
)
manual(
    server,
    "02   /   نسخة الخادم    ·    بيئة منفصلة عن ملف الجهاز",
    "تأكد من التثبيت المعزول أولًا. ابدأ بإجراء S-23. استخدم المختبر المحلي والملفات المصطنعة فقط. راجع نتائج القبول في ورقة الفحوص الآلية.",
    "S-",
    team,
    common + shared,
)
manual(
    physical,
    "03   /   مختبر المطابقة والطباعة",
    "افتح ActaNext-Flow-Check-AR.html خارج المعاينة. فكّ حزمة الأمثلة الخارجية مرة واحدة. دوّن نتائج طابعتك وقارئك على النسخ الخاصة بالتمرين.",
    "M-",
    team,
    review,
)

s = page(
    story,
    "04   /   ماذا تغيّر في كشف ورقات العمل؟",
    "المبلغ بالدينار الجزائري. المصدر: كشفان فعليان للتمرين نفسه من reports/captures/api، قبل عكس دفعة الملف 0002 وبعده.",
    "ثمن البيع ليس ضمن المصاريف. راجع المجاميع والتطابق مع البطاقات قبل العكس وبعده. اللون الأزرق هنا رابط إلى دليل، لا خانة إدخال.",
    [23, 17, 17, 17, 17, 17, 17, 18, 19],
    "البند|0002 قبل|0015 قبل|جمع البطاقتين|الكشف الأول|فارق|الكشف اللاحق|تغيّر الكشف|فرق الاستبعاد",
    "B6",
)


def dz(v):
    assert int(v) % 100 == 0
    return int(v) // 100


def amount(ws, r, c, z, expr=None, b=False):
    opts = dict(
        number=cash,
        bg=light if b else grey if r % 2 == 0 else white,
        fg=green if b else ink,
        bold=b,
        ltr=True,
    )
    if expr:
        return formula(ws, r, c, expr, z, **opts)
    return cell(ws, r, c, z, **opts)


m = opened["source"]["ledger"]["quote"]["amounts"]
k = second["source"]["ledger"]["quote"]["amounts"]
order = [
    "price",
    "fee",
    "unit",
    "officeTotal",
    "tva",
    "stamp",
    "registration",
    "publication",
    "thirdTotal",
    "total",
]
for i, (key, arabic) in enumerate(
    zip(
        order,
        [
            "ثمن البيع",
            "الأتعاب",
            "وحدات العمل",
            "حصة المكتب",
            "القيمة المضافة",
            "الطابع",
            "التسجيل",
            "الشهر العقاري",
            "حصة الغير",
            "مجموع البطاقة",
        ],
        strict=True,
    ),
    6,
):
    hi = i in (9, 14, 15)
    cell(s, i, 1, arabic, bg=navy if hi else grey, fg=white if hi else ink, bold=True)
    height(s, i, 32)
    a, b, first, end = (dz(v[key]) for v in (m, k, before["totals"], after["totals"]))
    assert a + b == first and end == b
    for j, num, letter in [(2, a, "B"), (3, b, "C")]:
        expr = {
            9: f"{letter}7+{letter}8",
            14: f"SUM({letter}10:{letter}13)",
            15: f"{letter}9+{letter}14",
        }.get(i)
        amount(s, i, j, num, expr, hi)
    amount(s, i, 4, first, f"B{i}+C{i}", hi)
    amount(s, i, 5, first, None, hi)
    amount(s, i, 6, 0, f"D{i}-E{i}", hi)
    amount(s, i, 7, end, None, hi)
    amount(s, i, 8, end - first, f"G{i}-E{i}", hi)
    amount(s, i, 9, 0, f"H{i}+B{i}", hi)
note(
    s,
    16,
    "انخفض المجموع من 663625 إلى 316300 دج. فرق الاستبعاد صفر لأن النقص يساوي بطاقة 0002 وحدها. لم يُحذف العقد ولم يتغيّر الكشف المحفوظ قبل العكس.",
    beige,
    gold,
    39,
)
height(s, 17, 9)
hdr(s, 18, "الحالة|قيد آخر متابعة|آخر حركة مالية|المسدّد|غير المسدّد|المعلّق|مبلغ البطاقة|فرق الرصيد|في الكشف؟")
for i, (label, d, why) in enumerate(
    [("0002 · قبل", opened, "نعم"), ("0002 · بعد", later, "لا"), ("0015 · مؤرشف", second, "نعم")], 19
):
    c = d["source"]["ledger"]
    cell(s, i, 1, label, bg=light, fg=green, bold=True)
    value(s, i, 2, d["seq"])
    value(s, i, 3, c["seq"])
    for j, key in enumerate(("paid", "outstanding", "pending"), 4):
        amount(s, i, j, dz(c[key]))
    amount(s, i, 7, dz(c["quote"]["amounts"]["total"]))
    amount(s, i, 8, 0, f"G{i}-D{i}-E{i}")
    cell(s, i, 9, why, bg=rosy if why == "لا" else light, fg=wine if why == "لا" else green, bold=True)
    height(s, i, 32)
note(
    s,
    22,
    "دراسة التمرين  ·  مقارنة مستقلة عن LAB-B. لا تُسوِّ الفرق بإضافة رسم أو إجراء تقريب أو افتراض وحدة بصفر.",
    light,
    green,
    33,
)
hdr(s, 23, "مرجع الدراسة|الأتعاب|القيمة المضافة|الطابع|التسجيل|الشهر|قبل الوحدات|مثال 5.3|الفارق")
cell(s, 24, 1, "الفقرتان 3.5 و5.3", bg=beige, fg=gold, bold=True)
for j, v in [(2, 127500), (3, 24225), (4, 200), (5, 85000), (6, 85000), (8, 312750)]:
    amount(s, 24, j, v)
amount(s, 24, 7, 321925, "SUM(B24:F24)", True)
formula(s, 24, 9, "G24-H24", 9175, bg=rosy, fg=wine, bold=True, number=cash)
height(s, 24, 35)
note(
    s,
    25,
    "الثمن 8500000 دج. قيمة الوحدات غير محدّدة في الدراسة؛ لا مجموع نهائيًا ولا ترحيل. القاعدة التجريبية LAB-B في الملف 0015 تعطي 316300 دج لوحدة واحدة وليست جوابًا عن الفارق.",
    beige,
    gold,
    38,
)
for z, u, v in [(1, timeline, 3), (4, periods, 6), (7, checks, 9)]:
    internal(span(s, 26, z, v, u, sky, blue, True, 11, "center"), u)
height(s, 26, 32)
finish(s)

track = {
    "registration": "التسجيل",
    "chahr": "الشهر العقاري",
    "press": "الجريدة",
    "nrg": "النشرة الرسمية",
    "fiscal": "ورقة العمل",
    "publication": "كل قنوات النشر",
}
kind = {
    "open": "فتح الدورة",
    "file": "إيداع",
    "returned": "إرجاع",
    "record": "رد وارد",
    "verify": "تأكيد المراجعة",
    "draft": "إحالة الورقة",
    "correct": "طلب تصحيح",
    "withdraw": "إيقاف الدورة",
}
user = {"writer": "الكاتب الأول", "writer2": "الكاتب الثاني", "reviewer": "المراجع"}
s = page(
    timeline,
    "05   /   قيود المعاملتين في مختبر الخادم",
    "0002: أول 21 قيدًا للنسخة المكتملة، ثم الإيقاف ففتح دورة أخرى. 0015: المسار القصير المؤرشف، تسعة قيود. لا تساوي هذه القائمة كل اختبار الخادم.",
    "يوم الإجراء من حقول الرد أو الإيداع، والموعد تذكير داخلي. القيم الناقصة لا تعني تاريخًا افتراضيًا. البصمة تخص القيد لا كامل ملف JSON.",
    [16, 10, 15, 17, 20, 24, 14, 16, 16, 32, 49],
    "الملف|قيد|الدور|المرحلة|الإجراء|مرجع الإجراء|الفهرس|يوم الإجراء|الموعد|الجهة أو السبب أو القنوات|بصمة القيد SHA-256",
    "C6",
    zoom=74,
)
i = 6
for d in (reopened, second):
    for e in d["log"]:
        t = e["data"]
        c = (
            light
            if e["action"] == "verify"
            else beige
            if e["action"] in ("correct", "withdraw", "returned")
            else grey
        )
        for j, x in enumerate(
            [
                d["source"]["ref"][-4:],
                e["seq"],
                user[e["by"]],
                track[e["track"]],
                kind[e["action"]],
                t.get("ref", "—"),
                t.get("index", "—"),
                t.get("day", "—"),
                t.get("due", "—"),
            ],
            1,
        ):
            cell(
                s,
                i,
                j,
                x,
                bg=c if j < 6 else None,
                fg=green if j <= 2 else ink,
                bold=j <= 2,
                ltr=j in (1, 2, 6, 7, 8, 9),
            )
        text(
            s,
            i,
            10,
            t.get("desk") or t.get("reason") or "، ".join(track[k] for k in t.get("channels", [])) or "—",
        )
        sha(s, i, 11, e["sha"])
        height(s, i, 56)
        i += 1
assert i == 38
finish(s, 37)

s = page(
    archive,
    "06   /   عشر نسخ PDF محدّدة بالبايت",
    "نتائج veraPDF 1.30.4 وفق PDF/A-2u. كل صف نسخة معاد توليدها. ثمانٍ طابقت حزمًا أصلية. آخر اثنتين أعيد بناؤهما من مدخلات خرج منها Word والنص فقط.",
    "اضغط المعرّف للانتقال إلى بصمات المصدر. لا يسري الحكم على مخرجات جديدة أو طباعة المتصفّح. أدلة المطابقة: validation.json وvera.xml وreplay.json.",
    [10, 24, 15, 13, 13, 11, 15, 13, 13, 42, 42, 42],
    "عيّنة|اسم الدليل|النسخة|حزمة أصلية|ملف 2u|صفحات|فحص ناجح|إخفاق|حقول|SHA-256 · PDF|SHA-256 · Word|SHA-256 · حزمة",
    "B6",
    zoom=70,
)
lookup = {k: i for i, k in enumerate(sources, 6)}
for j, q in enumerate(packs, 6):
    key = q["label"]
    ref = key.rsplit("-", 1)[0]
    v = info[key]
    internal(cell(s, j, 1, f"P{j - 5:02d}", light, green, True, ltr=True), checks, "A" + str(lookup[ref]))
    cell(s, j, 2, key, ltr=True, size=10)
    cell(s, j, 3, "ورقة العمل" if q["kind"] == "work" else "المراجع", bold=True)
    cell(
        s,
        j,
        4,
        "طابقت" if q["zip"] else "لا توجد",
        bg=light if q["zip"] else beige,
        fg=green if q["zip"] else gold,
    )
    cell(s, j, 5, "مطابق", bg=light, fg=green, bold=True)
    for c, k in enumerate(["pages", "passedChecks", "failedChecks", "fields"], 6):
        value(s, j, c, v[k])
    for c, k in enumerate(["pdf", "word", "zip"], 10):
        if q[k]:
            sha(s, j, c, q[k])
        else:
            cell(s, j, c, "غير متاح في الوضع المحدود", beige, gold)
    height(s, j, 63)
span(s, 17, 1, 5, "إجمالي العشرة فقط · وليس كل ما يصدره التطبيق", navy, white)
for c, k in enumerate(["pages", "passedChecks", "failedChecks", "fields"], 6):
    formula(s, 17, c, f"SUM({col(c)}6:{col(c)}15)", proof[k], bg=navy, fg=white, bold=True, number=fmt)
span(s, 17, 10, 12, "195701 فحصًا للثماني التي طابقت حزمها. لا توقيع أو إثبات إيداع.", navy, white)
height(s, 17, 38)
finish(s, 15)

s = page(
    checks,
    "07   /   تسعة أزواج من سجلّ المتابعة ودفتر التحصيل",
    "تغيّر الرصيد أو حالة العقد لا يمحو سجل المتابعة. افحص المعرّفات الداخلية دائمًا قبل جمع المصادر؛ رقم الملف الظاهر قد يتكرر في تجارب مختلفة.",
    "البصمات من ملفات التمرين وليست مصدر ثقة مستقلًا. البصمة الأخيرة لبايتات تنزيل سجل المتابعة، لا بصمة أساس الدورة.",
    [23, 13, 12, 11, 13, 12, 13, 13, 48, 48, 48],
    "مصدر الاختبار|ملف|ساري مكتمل|قيد|حركة مالية|دورات|أجزاء الدفتر|تغيّر|رأس المتابعة|رأس التحصيل|ملف المتابعة الأصلي",
    "B6",
    zoom=71,
)
for i, (n, q) in enumerate(sources.items(), 6):
    cell(s, i, 1, n, bg=sky, fg=blue, bold=True, size=10, ltr=True)
    cell(s, i, 2, q["ref"][-4:], ltr=True)
    cell(
        s,
        i,
        3,
        "نعم" if q["reviewed"] else "لا",
        bg=light if q["reviewed"] else beige,
        fg=green if q["reviewed"] else gold,
    )
    for j, k in enumerate(["seq", "ledgerSeq", "cycles", "financialPrefixes"], 4):
        value(s, i, j, q[k])
    cell(
        s,
        i,
        8,
        "نعم" if q["drift"] else "لا",
        bg=rosy if q["drift"] else grey,
        fg=wine if q["drift"] else muted,
    )
    for j, k in enumerate(["last", "cash", "snapshot"], 9):
        sha(s, i, j, q["pins"][k])
    height(s, i, 62)
note(
    s,
    16,
    "قارن api-multi وapi-drift: آخر قيد متابعة نفسه، حركة مالية إضافية وملف متابعة آخر. في api-reopened أُوقفت الدورة وعادت التسوية لكن تغيّر وضع العقد في الدورة التالية.",
    beige,
    gold,
    39,
)
finish(s, 14)

s = page(
    periods,
    "08   /   عشرون كشفًا فعليًا للنطاق المكلّف",
    "تتبع المبالغ تاريخ الردّ المؤكّد للتسجيل، ولا تُكرّر بحسب عدد القنوات. لا تنقل مبلغ السنتيم دون تحويل. لا تُعد حفظ الملفات المراد فحصها.",
    "مطابَق تعني وجود تنزيل جدولي مقارن؛ «بناء» يعني أن الجدول أعيد توليده دون ادعاء وجود تنزيل أصلي. أسماء السجلات الإنجليزية تطابق أدلة التقارير.",
    [24, 19, 10, 11, 18, 16, 18, 46, 46, 46],
    "اسم الدليل|نوع السجل|ملفات|سطور|المجموع · دج|CSV / Excel|خلايا نصية|بصمة كشف الفترة|بصمة CSV|بصمة Excel",
    "B6",
    zoom=72,
)
for i, q in enumerate(rp["periods"], 6):
    k = q["label"]
    u = tables[k]
    yes = bool(q["matched"])
    assert q["sha"] and u["csv"] == q["csv"] and u["xlsx"] == q["xlsx"]
    cell(
        s,
        i,
        1,
        k,
        bg=light if k in ["api-two", "api-after"] else grey,
        fg=green,
        bold=True,
        ltr=True,
        size=10,
    )
    cell(s, i, 2, track[q["kind"]])
    value(s, i, 3, q["files"])
    value(s, i, 4, q["rows"])
    if u["total"] is not None:
        amount(s, i, 5, dz(u["total"]))
    else:
        cell(s, i, 5, "لا ينطبق", fg=muted)
    cell(s, i, 6, "مطابَق" if yes else "بناء", bg=light if yes else grey, fg=green if yes else muted, bold=yes)
    value(s, i, 7, u["cells"])
    for j, z in enumerate(["sha", "csv", "xlsx"], 8):
        sha(s, i, j, q[z])
    height(s, i, 61)
note(
    s,
    27,
    "حالات قياس إضافية لا تمثل ملفات عملاء ولا تضاف إلى المجاميع: جدول فارغ، 100 قيمة كبيرة تجاوز مجموعها سعة الأعداد الآمنة، و300 سطر نشر. انظر tables.json.",
    beige,
    gold,
    42,
)
finish(s, 25)
s = page(
    tests,
    "09   /   سجل القبول الآلي    ·    211 مجموعة",
    "الأسماء الأصلية باللغة الإنجليزية من groups.json. الصفوف تصف التشغيل المثبّت ولا تتغذّى من نتائج المراجعة البشرية. مجموعة مختلفة عن فحص PDF فرعي.",
    "يُعاد تنفيذ الطريق نفسه على أكثر من نمط. اختبارات تجارب المجلّدات الستة الإضافية لا تُدرج هنا. لا تضاف أرقام الحزم السابقة.",
    [13, 21, 19, 15, 93, 20],
    "رمز|المسار|نمط التنفيذ|النتيجة|اسم الفحص الأصلي · للبحث والمتابعة|دليل في reports",
    "C6",
    zoom=82,
)
profile = [
    ("unit", "وحدات القواعد", "النواة", "unit"),
    ("api", "الواجهة البرمجية", "خادم", "restore"),
    ("server", "المتابعة", "خادم", "browsers"),
    ("device", "المتابعة", "الجهاز", "browsers"),
    ("edge", "التزامن والإذن", "خادم", "browsers"),
    ("preview", "نافذة معزولة", "المعاينة", "browsers"),
    ("limited", "إمكانات مقيّدة", "الجهاز", "browsers"),
    ("reader", "أداة المطابقة", "بلا اتصال", "browsers"),
    ("audit", "إعادة البناء", "أوامر", "replay"),
    ("bridge", "ربط الطباعة", "خادم", "browsers"),
    ("bridge-device", "ربط الطباعة", "الجهاز", "browsers"),
]
locations = {}
i = 6
for j, (tag, ar, location, source) in enumerate(profile, 1):
    locations[tag] = i
    assert len(groups[tag]) == qa["counts"][tag]
    for n, test in enumerate(groups[tag], 1):
        cell(s, i, 1, f"{j:02d}-{n:02d}", bg=light, fg=green, bold=True, ltr=True)
        cell(s, i, 2, ar)
        cell(s, i, 3, location, fg=muted)
        cell(s, i, 4, "اجتاز", light, green, True)
        cell(s, i, 5, test, size=10, align="left", ltr=True)
        cell(s, i, 6, source + ".json", fg=muted, size=10, ltr=True)
        height(s, i, 49 if len(test) < 130 else 61)
        i += 1
assert i == 217
finish(s, 216)

s = page(
    widths,
    "10   /   مصفوفة الشاشات",
    "تقاطع الحالة مع عرض النافذة. فحوص هندسية على Chromium وليست مصادقة هاتف أو طابعة أو قارئ شاشة حقيقي.",
    "19 حالة للمكتب × 38 عرضًا. 12 حالة للفاحص × 22 عرضًا. قياس مرئي يدوي إضافي مطلوب في البيئة المستهدفة.",
    [15, 18, 22, 14, 13, 13, 74, 25],
    "رمز|الواجهة|رمز الحالة|القياسات|الأدنى|الأعلى|العروض المفحوصة بالبكسل|الدليل",
    "C6",
    zoom=79,
)
i = 6
for k, lang in [("layout", "المتابعة"), ("reader", "الفاحص")]:
    data = qa["layouts"][k]
    w = data["widths"]
    for state in data["states"]:
        cell(s, i, 1, f"W{i - 5:02d}", light, green, True, ltr=True)
        text(s, i, 2, lang)
        cell(s, i, 3, state, ltr=True)
        for j, num in enumerate([len(w), min(w), max(w)], 4):
            value(s, i, j, num)
        cell(s, i, 7, ", ".join(map(str, w)), size=10, ltr=True, align="left")
        cell(s, i, 8, k + "-geometry.json", fg=muted, size=10, ltr=True)
        height(s, i, 62)
        i += 1
assert i == 37
span(s, 38, 1, 3, "الإجمالي المقاس", navy, white)
formula(s, 38, 4, "SUM(D6:D36)", 986, bg=navy, fg=white, bold=True, number=fmt)
span(s, 38, 5, 8, "720 و721 و1000 و1001 من نقاط التحوّل التي شملها قياس الواجهة.", navy, white)
height(s, 38, 32)
finish(s, 36)
manual(
    requirements,
    "11   /   أسئلة قبل التوسّع",
    "هذه قرارات بشرية. لا تحوّل حسابات التدريب إلى مصادر ثقة. أي نقص يستلزم قرارًا مستقلًا ومعالجة موثقة قبل الاستخدام الحقيقي.",
    "G-",
    "B37724",
    gates,
)
s = page(
    problems,
    "12   /   سجل الفروق والمتابعة",
    "أضف كل فرق عند رصده، دون بيانات شخصية. ضع مرجع الحالة في ورقة التجربة واستخدم رمزًا مستعارًا لصاحب الإجراء. لا يُغلق الفرق آليًا بتغيير نتيجة الاختبار.",
    "أي صف يبدأ فيه الإدخال يبقى قائمًا إلى أن تُسجّل متابعة مكتملة مع دليل إعادة اختبار. لا تعبّئ الحقول بمعلومات عملاء أو أدوات دفع.",
    [12, 15, 15, 18, 32, 32, 16, 15, 30, 26, 15, 17],
    "المعرّف|رمز الفحص|الأولوية ▾|المسار|خطوات مختصرة|النتيجة الفعلية|رمز المسؤول|فتح بتاريخ|التصحيح أو إعادة الفحص|دليل إعادة الاختبار|القرار ▾|المتابعة",
    "B6",
    accent="B37724",
    zoom=78,
)
for i in range(6, 36):
    cell(s, i, 1, f"X{i - 5:02d}", light, green, True, ltr=True)
    for j in range(2, 12):
        cell(
            s,
            i,
            j,
            None,
            sky,
            blue,
            number="yyyy-mm-dd" if j == 8 else "@",
            align="right" if j in (5, 6, 9, 10) else "center",
            ltr=j == 8,
        )
    cond = f'AND(K{i}="مغلق",LEN(TRIM(B{i}))>=2,OR(C{i}="حرج",C{i}="عادي"),LEN(TRIM(D{i}))>=2,LEN(TRIM(E{i}))>=3,LEN(TRIM(F{i}))>=3,LEN(TRIM(G{i}))>=2,ISNUMBER(H{i}),H{i}>=DATE(2020,1,1),H{i}<DATE(2040,1,1),LEN(TRIM(I{i}))>=3,LEN(TRIM(J{i}))>=3)'
    formula(
        s,
        i,
        12,
        f'IF(COUNTA(B{i}:K{i})=0,"فارغ",IF({cond},"مغلق","قائم"))',
        "فارغ",
        bg=grey,
        fg=muted,
        bold=True,
    )
    height(s, i, 65)
choose(s, "C", 35, ["حرج", "عادي"])
choose(s, "K", 35, ["مفتوح", "قيد المعالجة", "لإعادة الفحص", "مغلق"])
day(s, "H", 35)
highlight(s, "L6:L35", '$L6="قائم"', rosy, wine)
highlight(s, "L6:L35", '$L6="مغلق"', light, green)
finish(s, 35)

s = front
order = [device, server, physical, requirements]
assert [lengths[k] for k in order] == [32, 36, 20, 12]
for i, (route, desc) in enumerate(
    zip(
        order,
        [
            "ملف HTML مستقل؛ لا قاعدة مشتركة.",
            "مختبر جديد وحسابات منفصلة.",
            "قارن الشاشة والورق والأصول.",
            "إجراءات تتطلب قرار مسؤول.",
        ],
        strict=True,
    ),
    5,
):
    n = lengths[route]
    navigation(s, i, route, route)
    value(s, i, 2, n)
    for j, status in enumerate(["موثّق", "إخفاق", "تعذّر", "ينقص دليل", "بانتظار"], 3):
        formula(
            s,
            i,
            j,
            f'''COUNTIF('{route}'!$L$6:$L${5 + n},"{status}")''',
            n if j == 7 else 0,
            bg=grey,
            fg=[green, wine, gold, gold, muted][j - 3],
            bold=True,
            number=fmt,
        )
    text(s, i, 8, desc)
    height(s, i, 36)
cell(s, 9, 1, "مجموع البنود", navy, white, True)
for j in range(2, 8):
    formula(
        s,
        9,
        j,
        f"SUM({col(j)}5:{col(j)}8)",
        sum(lengths.values()) if j in (2, 7) else 0,
        bg=navy,
        fg=white,
        bold=True,
        number=fmt,
    )
cell(s, 9, 8, "المسؤولية عن القرار خارج المصنّف.", navy, white, True)
height(s, 9, 34)
internal(span(s, 10, 1, 2, "الفروق القائمة", sky, blue), problems)
formula(s, 10, 3, f"""COUNTIF('{problems}'!$L$6:$L$35,"قائم")""", 0, bg=sky, fg=blue, bold=True)
span(s, 10, 4, 8, None, beige, gold)
formula(
    s,
    10,
    4,
    'IF(OR(D9>0,E9>0,C10>0),"راجع الإخفاقات والتعذّر والفروق قبل المتابعة",IF(AND(C9=B9,F9=0,G9=0),"اكتمل توثيق التمرين · القرار مستقل وليس تصريحًا","بانتظار استكمال المراجعة البشرية"))',
    "بانتظار استكمال المراجعة البشرية",
    bg=beige,
    fg=gold,
    bold=True,
    size=12,
    align="right",
)
height(s, 10, 37)
note(
    s,
    11,
    "إذا أجبت «اجتاز»، أدخل ملاحظة فعلية ومرجع دليل (3 محارف على الأقل لكل منهما) ورمزًا من محرفين أو أكثر وتاريخًا صحيحًا؛ وإلا ظهرت «ينقص دليل». لا تُدخل العبارة السرية.",
    grey,
    muted,
    40,
)
height(s, 12, 8)
hdr(s, 13, "نتائج آلية ثابتة|المجموع|اجتاز|لم يجتز|العرض|تنزيلات|ملفات 2u|المرجع والحدود")
for i, (title, k, n, w, d, pdfs, txt) in enumerate(
    [
        ("القواعد والخادم", "unit", 60, 0, 0, 0, "32 للنواة و28 للبرمجة والاستعادة."),
        ("المتابعة", "server", 63, 722, 58, 0, "مكتب ومُحاكٍ وتعارض ومعاينة وقيود."),
        ("المطابقة", "reader", 46, 264, 4, 10, "15 للفاحص و31 للإعادة. منها 8 حزم أصلية."),
        ("مسارات الربط", "bridge", 42, 0, 138, 0, "سير المكتب السابق على الجهاز والخادم."),
    ],
    14,
):
    internal(cell(s, i, 1, title, light, green, True), tests, "A" + str(locations[k]))
    for j, v in enumerate([n, n, 0, w, d, pdfs], 2):
        cell(s, i, j, v, bg=grey, bold=True, number=fmt)
    text(s, i, 8, txt)
    height(s, i, 34)
cell(s, 18, 1, "إجمالي الجولة", navy, white, True)
for j, n in enumerate([211, 211, 0, 986, 200, 10], 2):
    formula(s, 18, j, f"SUM({col(j)}14:{col(j)}17)", n, bg=navy, fg=white, bold=True, number=fmt)
cell(s, 18, 8, "الأرقام تخص ملفات التمرين المحددة فقط.", navy, white, True, size=10)
height(s, 18, 34)
height(s, 19, 8)
note(
    s,
    20,
    "أدلة للقراءة لا للإدخال    /    اختر من الروابط الداخلية. مراجع الملفات داخل reports/ في الحزمة.",
    light,
    green,
    30,
)
for i, (name, why) in enumerate(
    [
        (story, "احتساب قبل العكس وبعده، واختبار فروق السداد. لماذا لا يُرحّل الفارق 9175 دج؟"),
        (timeline, "مسار ممتد لرقم 0002 ثم الإيقاف والدورة الثانية. مسار قصير من تسعة قيود لرقم 0015."),
        (archive, "نتائج veraPDF وبصمات Word والملف المضغوط وPDF. لا تشمل طباعة المتصفح."),
        (checks, "رأس كل من السجلّين وبصمة التنزيل. الاتساق لا يُثبت الهوية أو الاكتمال."),
        (periods, "الكشوف الجدولية والفرق بين الجدول المنزّل والجدول المعاد بناؤه فقط."),
        (tests, "211 اسمًا من القبول الآلي. التجارب الست ورفض ثلاثة بدائل لا تُجمَع معها."),
        (widths, "تفصيل 986 قياس عرض. لا يغني عن التجربة الفعلية على الهاتف والطابعة."),
        (problems, "حتى 30 فرقًا. لا تكفي عبارة مغلق وحدها: يجب توثيق التصحيح وإعادة الفحص."),
    ],
    21,
):
    internal(span(s, i, 1, 2, name, sky, blue, True, 11, "center"), name)
    span(s, i, 3, 8, why, grey, ink, False, 11)
    height(s, i, 33)
note(
    s,
    30,
    "تدريب فقط    ·    بيانات مصطنعة    ·    لا إيداع أو توقيع أو نموذج جبائي أو تعريفة معتمدة. سجّل رمزًا لا هوية حقيقية.",
    beige,
    gold,
    35,
)
finish(s)
s.page_setup.fitToHeight = 1
assert wb.sheetnames == names
# Cache values for non-calculating previewers and fix package metadata for exact reproduction.
buf = BytesIO()
wb.save(buf)
with ZipFile(buf) as src, ZipFile(out, "x", ZIP_DEFLATED, compresslevel=8) as dest:
    for name in sorted(src.namelist()):
        item = src.read(name)
        if name == "docProps/core.xml":
            item = re.sub(rb"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", b"2026-12-12T00:00:00Z", item)
        m = re.fullmatch(r"xl/worksheets/sheet(\d+)\.xml", name)
        if m:
            current = cache[wb.sheetnames[int(m.group(1)) - 1]]
            seen = set()

            def patch(z):
                cord = z[1].decode()
                seen.add(cord)
                default = current[cord]
                payload = z[0]
                if isinstance(default, str):
                    payload = payload.replace(b"><f>", b' t="str"><f>')
                return payload.replace(b"<v></v>", ("<v>" + escape(str(default)) + "</v>").encode("utf8"))

            item = re.sub(rb'<c r="([A-Z]+\d+)"[^>]*><f>[^<]+</f><v></v></c>', patch, item)
            assert seen == set(current)
        prop = ZipInfo(name, (2026, 12, 12, 0, 0, 0))
        prop.external_attr = 0o100644 << 16
        prop.compress_type = ZIP_DEFLATED
        dest.writestr(prop, item, compresslevel=8)
proof = load_workbook(out, data_only=True)
assert proof.sheetnames == names
assert proof[main]["A4"].value == "المراجعة البشرية" and proof[main]["D4"].value == "إخفاق"
refs = 0
for sh in proof:
    assert sh.sheet_view.rightToLeft and sh.freeze_panes
    for address, val in cache[sh.title].items():
        assert sh[address].value == val, (sh.title, address, sh[address].value, val)
    for row in sh:
        for x in row:
            if x.hyperlink:
                tab, where = x.hyperlink.location.split("!")
                t = proof[tab.strip("'")][where]
                assert t.value is not None and not x.hyperlink.target
                if re.fullmatch(r"[SD]\d\d", str(x.value)):
                    assert x.value == t.value
                refs += 1
assert refs == len(menus_found)
print(
    "Built",
    out,
    "· RTL",
    len(proof.sheetnames),
    "internal links",
    refs,
    "formulas",
    sum(map(len, cache.values())),
    "manual blank",
    sum(lengths.values()),
    "auto",
    len(list(proof[tests].rows)) - 5,
)
