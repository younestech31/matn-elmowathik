#!/usr/bin/env python3
"""Rebuild a NEW Arabic review workbook from the Desk evidence, not human answers.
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
from review_ar import labels, practice, shared, local, gates, bridge

ROOT = Path(__file__).resolve().parents[1]


def read(key):
    return json.loads((ROOT / "reports" / (key + ".json")).read_text("utf8"))


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("output", type=Path)
out = parser.parse_args().output
if out.is_symlink() or out.exists() or out.suffix.lower() != ".xlsx":
    parser.error("Choose a NEW file name ending with .xlsx")
qa = read("summary")
office = read("office")
press = read("press")
case = read("case")
rp = read("replay")
trial = case["archive"]
packs = rp["packs"]
rr = rp["summary"]
info = read("validation")
ext = {v["folder"]: v for v in info["results"]}
snap = read("captures/server/files/check-netzero-book")
period = read("captures/server/files/check-netzero-period")
assert (
    qa["failed"] == 0
    and qa["passed"] == 396
    and qa["layouts"] == 1892
    and case["failed"] == 0
    and case["passed"] == 18
)
assert (
    len(packs) == len(ext) == 24
    and len({x["sha256"] for x in packs}) == 20
    and trial["last"] == snap["ledger"]["last"]
    and trial["period"] == period["sha"]
)
assert (
    info["validator"] == "veraPDF"
    and info["profile"] == "PDF/A-2u"
    and sum(v["failedChecks"] for v in ext.values()) == 0
)
assert sum(v["passedChecks"] for v in ext.values()) == rr["passedChecks"] == 626074
wb = Workbook()
wb.remove(wb.active)
wb.properties.creator = wb.properties.lastModifiedBy = "ActaNext × Matn"
wb.properties.title = "مَتْن | اختبارات ومراجعة المكتب المتكامل"
wb.properties.subject = "دفتر تدريب ببيانات مصطنعة. لا موافقة مهنية."
wb.properties.created = datetime(2026, 12, 12)
wb.calculation.calcMode = "auto"
wb.calculation.fullCalcOnLoad = True
wb.calculation.forceFullCalc = True
main, device, server, physical, story, archive, checks, tests, widths, requirements, problems = names = [
    "ابدأ هنا",
    "تجربة الجهاز",
    "تجربة الخادم",
    "مراجعة الطباعة",
    "ملف 0014",
    "الحزم 24",
    "المطابقة 16",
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
    s.oddFooter.left.text = "ActaNext × Matn   ·   Desk 01"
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
        span(s, 3, 1, 2, "DESK   /   01", sky, blue, True, 11, "center", True)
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
        if name == physical:
            ident = packs[pos - 1]["id"]
        x = cell(sheet, i, 1, ident, light, green, True, ltr=True)
        if name == physical:
            internal(x, archive, "A" + str(i))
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
        height(sheet, i, 86 if name == requirements else 78)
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
    "مَتْن   ×   ActaNext    |    دفتر المراجعة والتجربة",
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
    "01   /   محاكاة الجهاز الواحد",
    "افتح ActaNext-Desk-AR.html مستقلًا، دون اتصال. بيانات نظيفة. سجّل في مرجع الدليل رمز لقطة أو ملف تجربة لا اسم مستخدم.",
    "D-",
    team,
    practice + local,
)
manual(
    server,
    "02   /   خادم المختبر",
    "بعد تجميع نسخة مستقلة، افحص الأدوار من نوافذ منفصلة. الاختبارات المتزامنة في نهاية الورقة لها مسارات تشغيل موثّقة، ولا تتطلب بيانات حقيقية.",
    "S-",
    team,
    practice + shared,
)
print_rows = []
for entry in packs:
    key = entry["label"]
    tip = "العناوين والسطور والصفوف في Word والنص متفقة. لا قلب للأرقام أو اختفاء حروف أو اقتطاع على الورق."
    if key == "all":
        tip = "ثلاث وثائق: وصل ثم إشعار ثم بطاقة. الصافي صفر. الوصل محفوظ. قارن العناوين والمبالغ على الورق."
    if key in ("origin", "edit"):
        tip = "إصدار العقد والثمن والحروف واتجاه النص والختم التدريبي ظاهرة على الورق. ليس عقدًا معتمدًا."
    if key == "pending":
        tip = "بطاقة حجز، لا وصل تحويل. المعلّق لا يخفض المتبقّي. قارن النصوص في الورق وWord."
    if key in ("retained", "paid"):
        tip = "نفس الوصل قبل العكس وبعده، لا تغيير لرقمه أو قيمته. راجع النص والأرقام على الورق."
    if key == "void":
        tip = "إشعار سالب واضح، يشير إلى الوصل الأصلي ولا يمحوه؛ لا ضياع لإشارة السالب في الطباعة."
    print_rows.append(
        (
            labels[key],
            "مراجع طباعة",
            f"قارن العرض بالأصل والنص. اطبع الصفحات ({entry['pages']}) من حزمة {entry['id']} بالحجم الفعلي ودوّن رمز القارئ والطابعة.",
            tip,
            5 if key in ("origin", "edit") else 3 if key in ("card", "prior", "receipt") else 8,
        )
    )
manual(
    physical,
    "03   /   مراجعة الشاشة والورق",
    "الفحص المطلوب بشري، ويختلف عن تحقق PDF/A. اضغط المعرّف للوصول إلى الحزمة في قائمة البصمات. S للخادم وD للجهاز.",
    "P-",
    team,
    print_rows,
)

s = page(
    story,
    "04   /   حركات الملف   ACT-2026-0014   ·   وهران",
    "قصة العيّنة S11، بالدينار الجزائري. رقم الحركة في حقل منفصل عن رقم إصدار العقد. القيم الماليّة من السجل والكشف المنشورين، لا من ملف عمل حي.",
    "خانة التقدير تخصّ حسابًا سابقًا لا دينًا. التقدير الثاني مجموع جزئي غير قابل للترحيل. الدفعات والتحصيل يبدأ احتسابهما بعد الترحيل فقط.",
    [11, 31, 20, 17, 16, 16, 17, 16, 17, 16, 42],
    "حركة|البيان|تقدير أو جزء منه|استحقاق|تحصيل|عكس|صافي مسدّد|معلّق|متبقٍّ|متاح|بصمة الحركة SHA-256",
    "C6",
)
assert [x["kind"] for x in snap["entries"]] == ["quote", "quote", "quote", "post", "pay", "settle", "reverse"]
explain = [
    "تقدير سابق · الإصدار 2",
    "دراسة · جزئي قبل سعر الوحدة",
    "تدريب LAB-B · الإصدار 3",
    "ترحيل مرة واحدة",
    "حجز تحويل بلا وصل",
    "تسوية وصدور الوصل",
    "عكس التسوية دون حذف الأصل",
]
after = [0, 0, 0, 0, 6000, 0, 0]
amt = int(snap["ledger"]["balance"]["total"]["total"]) // 100
for j, entry in enumerate(snap["entries"]):
    i = 6 + j
    calc = entry["data"].get("calculation")
    delta = int(entry["data"].get("delta", "0")) // 100
    value(s, i, 1, j + 1)
    cell(s, i, 2, explain[j], beige if j == 1 else light, gold if j == 1 else green, True, align="right")
    if calc:
        cell(
            s,
            i,
            3,
            int(calc["subtotalMinor"]) // 100,
            fg=gold if j == 1 else ink,
            bold=True,
            ltr=True,
            number=cash,
        )
    if j > 2:
        for c, val in [(4, amt), (5, max(delta, 0)), (6, max(-delta, 0)), (8, after[j])]:
            cell(s, i, c, val, ltr=True, number=cash)
        for c, expr, val in [
            (7, f"SUM(E$9:E{i})-SUM(F$9:F{i})", 6000 if i == 11 else 0),
            (9, f"D{i}-G{i}", 310300 if i == 11 else 316300),
            (10, f"I{i}-H{i}", 310300 if i in (10, 11) else 316300),
        ]:
            formula(s, i, c, expr, val, bg=light, fg=green, bold=True, ltr=True, number=cash)
    sha(s, i, 11, entry["sha"])
    height(s, i, 49)
note(
    s,
    14,
    "الكشف: تحويل فقط. لا يجوز جمع مجمل الاستحقاق عبر السطور؛ يتكرر لمتابعة الرصيد وليس ديونًا جديدة.",
    beige,
    gold,
)
for i, entry in enumerate(sorted(period["rows"], key=lambda x: x["seq"]), 15):
    cell(s, i, 1, entry["seq"], light, green, True)
    span(s, i, 2, 4, entry["receiptNo"], light, green, True, 11, "left", True)
    span(s, i, 5, 7, entry["against"] or "وصل أصلي", grey, ink, False, 11, "center", bool(entry["against"]))
    cell(
        s, i, 8, int(entry["amount"]) // 100, fg=green if i == 15 else wine, bold=True, ltr=True, number=cash
    )
    span(s, i, 9, 10, entry["day"], grey, muted, False, 11, "center", True)
    sha(s, i, 11, entry["sha"])
    height(s, i, 48)
span(s, 17, 1, 7, "صافي سطري الكشف؛ يجب أن يساوي صافي المسدّد على البطاقة", navy, white)
formula(s, 17, 8, "SUM(H15:H16)", 0, bg=navy, fg=white, bold=True, number=cash)
span(s, 17, 9, 10, "فارق التسوية", navy, white)
formula(s, 17, 11, "H17-G12", 0, bg=navy, fg=white, bold=True, number=cash)
height(s, 17, 34)
note(
    s,
    19,
    "إعادة جمع الفقرات المتعارضة في الدراسة · قيمة البيع 8 500 000 دج · من دون إضافة سعر وحدة غير معروف",
)
for i, (name, num, tip) in enumerate(
    [
        ("الأتعاب", 127500, "نسبة المثال وليست تعريفة مصادقًا عليها."),
        ("الرسم", 24225, "19% من الأتعاب في المثال فقط."),
        ("الطابع", 200, "مبلغ المثال."),
        ("التسجيل", 85000, "1% من قيمة البيع في المثال."),
        ("الشهر", 85000, "1% من قيمة البيع في المثال."),
        ("المجموع الجزئي", 321925, "سعر الوحدة غير متوفر؛ لا إجمالي نهائي ولا ترحيل."),
        ("الرقم في الفقرة 5.3", 312750, "ليس أساس تسوية. يحتاج إلى مرجع مهني."),
        ("الفرق غير المحسوم", 9175, "المجموع الجزئي ناقص قيمة مثال الواجهة. لم يُعتبر سعرًا لأي وحدة."),
    ],
    20,
):
    shade, pen = (beige, gold) if i >= 25 else (grey, green)
    span(s, i, 1, 3, name, shade, pen)
    span(s, i, 4, 5, None, shade, pen)
    if i in (25, 27):
        formula(
            s,
            i,
            4,
            "SUM(D20:D24)" if i == 25 else "D25-D26",
            num,
            bg=shade,
            fg=pen,
            bold=True,
            ltr=True,
            number=cash,
        )
    else:
        cell(s, i, 4, num, bg=shade, fg=pen, ltr=True, number=cash)
    span(s, i, 6, 11, tip, shade, pen, False)
    height(s, i, 26)
for i, (title, key) in enumerate(
    [
        ("آخر حركة", trial["last"]),
        ("بصمة كشف التحويل", trial["period"]),
        ("بصمة ملف PDF", trial["pdfSha256"]),
        ("بصمة حافظة المراجعة ZIP", trial["archiveSha256"]),
    ],
    29,
):
    span(s, i, 1, 3, title, light, green)
    span(s, i, 4, 11, key, grey, ink, False, 10, "left", True)
    height(s, i, 25)
internal(span(s, 34, 1, 3, "بصمات S11", sky, blue), archive, "A16")
internal(span(s, 34, 4, 7, "مطابقة سطري التحويل", sky, blue), checks, "A12")
internal(span(s, 34, 8, 11, "مراجعة ورقية", sky, blue), physical, "A16")
height(s, 34, 30)
finish(s)

s = page(
    archive,
    "05   /   قائمة ملفات الطباعة · 24 عملية إخراج",
    "على الملفات المثبتة فقط: 20 بصمة PDF مختلفة، و30 صفحة و30 مستند Word. نجح الفحص الخارجي على البايتات المنشورة بين يديك، لا على ملفات جديدة.",
    "الجذر reports/captures/ ثم مجلد المسار وfiles/. معرف الحزمة يفتح سطر الفحص البشري. لا تخلط ZIP الأصلي مع حافظة المراجعة الإضافية.",
    [10, 14, 23, 19, 10, 10, 14, 13, 15, 31, 37, 37],
    "رقم|المسار|المستند|الاختيار|صفحات|Word|البايتات|نجح 2u|إخفاق|حزمة المتصفّح|SHA-256 · PDF|SHA-256 · ZIP",
    "C6",
    zoom=74,
)
for i, q in enumerate(packs, 6):
    proof = ext[q["id"]]
    assert (
        proof["sha256"] == q["sha256"]
        and proof["compliant"]
        and proof["wordFiles"] == len(q["word"])
        and proof["pages"] == q["pages"]
    )
    bg = beige if q["id"] == "S11" else light
    internal(cell(s, i, 1, q["id"], bg, green, True, ltr=True), physical, "A" + str(i))
    cell(s, i, 2, q["profile"], fg=muted, ltr=True)
    cell(s, i, 3, labels[q["label"]], bg=bg, fg=green, bold=True)
    cell(s, i, 4, q["pick"], mono=True, size=10)
    for c, n in enumerate(
        [q["pages"], len(q["word"]), q["bytes"], proof["passedChecks"], proof["failedChecks"]], 5
    ):
        value(s, i, c, n)
    cell(s, i, 10, "press-" + q["label"] + ".zip", mono=True, size=9)
    sha(s, i, 11, q["sha256"])
    sha(s, i, 12, q["zipSha256"])
    height(s, i, 50)
span(s, 31, 1, 4, "الإجمالي · لا تحذف التكرار المقصود", navy, white)
height(s, 31, 32)
for c, v in enumerate(
    [rr["pages"], rr["wordFiles"], sum(q["bytes"] for q in packs), rr["passedChecks"], rr["failedChecks"]], 5
):
    formula(s, 31, c, f"SUM({col(c)}6:{col(c)}29)", v, bg=navy, fg=white, bold=True, number=fmt)
span(s, 31, 10, 12, "اضغط على الرقم لتوثيق المراجعة البشرية.", navy, white)
note(
    s,
    33,
    "تكرار مقصود: S08/S09 ثم D08/D09 هما الوصل قبل العكس وبعده. تقارن اختبارات الاستبقاء ملف Word الأصلي، لا مجرد المرجع.",
)
finish(s, 29)

s = page(
    checks,
    "06   /   تقارير الفحص · 16 مطابقة واستعادة نسختين",
    "قورنت التقارير آليًا بأداة سطر الأوامر. لا توقيع ولا بصمة طرف مستقل مفترضة في التقارير الستة عشر. الكسور في الأعمدة المالية بالسنتيم لا بالدينار.",
    "عدد الصفوف المطابقة يخص الملف وحده. غياب وسيلة أو فترة يعني فحصًا بلا كشف. لا تستنتج اكتمال دفاتر ملفات أخرى.",
    [13, 23, 18, 12, 16, 11, 11, 19, 38, 38],
    "المسار|الاختبار|Word المطلوب|حركات|الوسيلة|طابق|من|صافي الملف بالسنتيم|SHA-256 · تقرير الفحص|SHA-256 · سجل المصدر",
    "C6",
    zoom=82,
)
for j, name in enumerate(("server", "device")):
    for i, review in enumerate(rp["comparisons"][name], 6 + 8 * j):
        cell(s, i, 1, name, light, green, True, ltr=True)
        cell(s, i, 2, labels[review["label"]], fg=green, bold=True)
        cell(s, i, 3, review["pick"] or "—", mono=True)
        value(s, i, 4, review["journalEntries"])
        per = review["period"]
        if per:
            x = per[0]
            cell(s, i, 5, "تحويل" if x["method"] == "transfer" else "نقد")
            value(s, i, 6, x["matched"])
            value(s, i, 7, x["statementRows"])
            value(s, i, 8, int(x["matchedNet"]))
        else:
            for c in range(5, 9):
                cell(s, i, c, "—", fg=muted)
        sha(s, i, 9, review["reportSha256"])
        sha(s, i, 10, review["sourceSha256"])
        height(s, i, 51)
note(
    s,
    23,
    "النسختان التدريبيتان في one.axv. بصمة الملف المشفّر تختلف عن بصمة سلسلة المحتوى. العبارة التجريبية منشورة للاختبار ولا يجوز استخدامها كسرّ.",
)
for i, (name, q) in enumerate(rp["shelves"].items(), 24):
    assert q["exactRestore"]
    cell(s, i, 1, name, light, green, True, ltr=True)
    span(s, i, 2, 8, "استعادة متطابقة   ←   بصمة ملف AXV    |    بصمة السلسلة", grey, green)
    sha(s, i, 9, q["encryptedSha256"])
    sha(s, i, 10, q["seal"])
    height(s, i, 52)
finish(s, 21)
s = page(
    tests,
    "07   /   سجل الفحوص الآلية المرجعي",
    "396 مجموعة للمكتب الموحّد، تليها 18 مجموعة إضافية لأداة الحافظة. أسماء الاختبارات الأصلية كما ظهرت في التقارير. هذه الورقة ليست تقييمًا بشريًا.",
    "دليل المصدر داخل مجلد reports. يفيد الترميز في تعيين اختبار بعينه عند الإبلاغ عن اختلاف. نجاح سيناريو رفضٍ يعني أنّ المنع المتوقّع عمل.",
    [12, 19, 21, 12, 38, 77, 15, 21],
    "رمز|النطاق|المسار|ترتيب|الوصف العربي|الاختبار كما سُجّل|النتيجة|ملف الدليل",
    "C6",
    accent=navy,
    zoom=80,
)
areas = {
    "node": "نواة الحساب والقواعد",
    "integration": "الواجهات والملفات والتزامن",
    "finance-http": "طلبات المال على الخادم",
    "browser": "المكتب المشترك",
    "portable": "ملف الجهاز دون اتصال",
    "studio-shared": "قوالب ونيابات الخادم",
    "studio-local": "قوالب ونيابات الجهاز",
    "finance-shared": "المالية على الخادم",
    "finance-local": "المالية على الجهاز",
    "inspector": "فحص السجل والمستندات",
    "command": "سطر الأوامر ورفض التغييرات",
    "vault": "الخزانة وحفظ النسخة",
}
sections = [
    ("O", "المكتب", "office", office["groups"]),
    ("P", "مركز الطباعة", "press", press["groups"]),
    ("B", "الربط", "summary", qa["bridge"]["groups"]),
    ("Z", "أداة الحافظة", "case", {"case": case["tests"]}),
]
locations = {}
i = 6
for tag, group, report, seq in sections:
    locations[tag] = i
    n = 0
    for section, items in seq.items():
        if tag in ("B", "Z"):
            assert len(items) == len(bridge[section])
        for j, line_test in enumerate(items):
            n += 1
            code = f"{tag}{n:03d}"
            caption = (
                bridge[section][j].strip()
                if tag in ("B", "Z")
                else {"node": "النواة والخطوط والحزم", "browser": "واجهة مركز الطباعة"}.get(
                    section, areas.get(section)
                )
                if tag == "P"
                else areas[section]
            )
            cell(s, i, 1, code, beige if tag == "Z" else light, green, True, ltr=True)
            cell(s, i, 2, group, bold=True)
            cell(s, i, 3, section, mono=True, size=10)
            cell(s, i, 4, j + 1, ltr=True)
            text(s, i, 5, caption)
            cell(s, i, 6, line_test, align="left", size=10, ltr=True)
            cell(s, i, 7, "اجتاز آليًا", light, green, True, size=10)
            cell(s, i, 8, report + ".json", fg=muted, mono=True, size=9)
            height(s, i, 48 if len(line_test) > 96 else 37)
            i += 1
    assert n == {"O": 240, "P": 91, "B": 65, "Z": 18}[tag]
assert i == 420
finish(s, 419)

s = page(
    widths,
    "08   /   حالات العرض وقياسات الاستجابة",
    "ما سُجّل هو فحص هندسة العرض دون تجاوز حدود الصفحة في المحرّك المختبَر وليس ضمان قراءة بشرية أو تغطية كل المتصفحات والأجهزة.",
    "109 حالات ضمن المكتب الموحّد. فهرس الحافظة في السطر الأخير منفصل عن مجموع 1 892. المقياس بكسل CSS وليس عدد الأجهزة.",
    [12, 24, 28, 15, 12, 12, 67, 38],
    "رقم|المجموعة|الحالة|القياسات|الأدنى|الأقصى|عروض الشاشة المختبرة|الدليل",
    "C6",
    accent=navy,
    zoom=82,
)
areasizes = []
for profile in ("browser", "studio-shared", "studio-local", "finance-shared", "finance-local", "inspector"):
    ref = "office-evidence/" + profile
    d = read(ref)
    if profile == "browser":
        q = d["layout"]["areas"]
        w = d["layout"]["widths"]
    else:
        q = d["layouts"]
        w = d["widths"]
    for key, cnt in q.items():
        assert cnt == len(w)
        areasizes.append((profile, key, w, ref))
for profile in ("browser", "vault"):
    ref = "press-evidence/" + profile
    d = read(ref)
    for key, w in d["layouts"].items():
        areasizes.append(("press-" + profile, key, w, ref))
for key, w in read("geometry")["states"].items():
    areasizes.append(("desk", key, w, "geometry"))
assert len(areasizes) == 109 and sum(len(x[2]) for x in areasizes) == 1892
areasizes.append(("case", "index.html", case["view"]["widths"], "case"))
for i, (profile, key, sizes, ref) in enumerate(areasizes, 6):
    cell(s, i, 1, f"W{i - 5:03d}", beige if profile == "case" else light, green, True, ltr=True)
    cell(s, i, 2, profile, mono=True, size=10)
    cell(s, i, 3, key, mono=True, size=10)
    for j, x in enumerate([len(sizes), min(sizes), max(sizes)], 4):
        value(s, i, j, x)
    cell(s, i, 7, ", ".join(map(str, sizes)), align="left", ltr=True, size=10)
    cell(s, i, 8, ref + ".json", mono=True, size=9, align="left", fg=muted)
    height(s, i, 59 if len(sizes) > 17 else 40)
span(s, 117, 1, 3, "المكتب · دون فهرس الحافظة", navy, white)
formula(s, 117, 4, "SUM(D6:D114)", 1892, bg=navy, fg=white, bold=True, number=fmt)
span(s, 117, 5, 8, "صفحة المراجعة المنفصلة: 16 عرضًا واختبار معاينة طباعة ورقة A4 واحدة.", navy, white)
height(s, 117, 32)
finish(s, 115)
manual(
    requirements,
    "09   /   ما يبقى للمراجعة خارج التطبيق",
    "كل بند يتطلب مسؤولًا ومرجعًا مستقلًا. «اجتاز» هنا يعني اكتمال فحص البند وفق سياسة المؤسسة لا توقيعًا أو تصريحًا بنشر منتج.",
    "G-",
    "B37724",
    gates,
)
s = page(
    problems,
    "10   /   سجل الفروق والمتابعة",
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
assert [lengths[k] for k in order] == [40, 44, 24, 15]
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
hdr(s, 13, "نتائج آلية ثابتة|المجموع|اجتاز|لم يجتز|العرض|ملفات 2u|صفحات|الدليل المرجعي")
for i, (title, k, a, n, z, pages, txt) in enumerate(
    [
        ("المكتب والمالية", "O", 240, 1008, "—", "—", "يشمل المحرّر والمطابقة والاستعادة."),
        ("الطباعة", "P", 91, 340, 82, 138, "82 بصمة مختلفة في اختبارات المحرّك."),
        ("الربط", "B", 65, 544, 24, 30, "24 مخرجًا منها 20 بصمة PDF مختلفة."),
        ("الحافظة · إضافي", "Z", 18, 16, "ضمن 24", 3, "مراجعة S11 نفسها، لا تُجمَع مرتين."),
    ],
    14,
):
    internal(cell(s, i, 1, title, bg=light, fg=green, bold=True), tests, "A" + str(locations[k]))
    for j, v in enumerate([a, a, 0, n, z, pages], 2):
        cell(
            s,
            i,
            j,
            v,
            bg=beige if i == 17 else grey,
            fg=ink,
            bold=True,
            number=fmt if isinstance(v, int) else None,
        )
    text(s, i, 8, txt)
    height(s, i, 32)
cell(s, 18, 1, "الأساس فقط", navy, white, True)
for j, datum in enumerate([396, 396, 0, 1892], 2):
    formula(s, 18, j, f"SUM({col(j)}14:{col(j)}16)", datum, bg=navy, fg=white, bold=True, number=fmt)
span(s, 18, 6, 8, "لا تتضمن نتائج البشر ولا إجراءات الحافظة الإضافية.", navy, white, True, 10)
height(s, 18, 32)
note(
    s,
    20,
    "خريطة الأدلة   /   اختر من الروابط الداخلية. الملفات الأصلية في reports/ داخل الحزمة التقنية.",
    light,
    green,
    30,
)
for i, (target, how) in enumerate(
    [
        (
            story,
            "7 حركات، تسويتان متقابلتان، فرق صفر بين صافي الفترة والبطاقة، وفارق 9 175 دج غير المحسوم في الدراسة.",
        ),
        (archive, "حزم المتصفّح ونتائج veraPDF 1.30.4 وفق PDF/A-2u. لا تشمل الطباعة العادية من المتصفّح."),
        (
            checks,
            "مصادر AXF وتقارير المطابقة، وعدد الصفوف التي تطابق سجلًا واحدًا. النسختان AXV في أسفل الورقة.",
        ),
        (tests, "الأسماء الأصلية للفحوص الآلية: O للمكتب، P للطباعة، B للربط، Z للحافظة الإضافية."),
        (widths, "أبعاد القياس حسب الحالة. لا يحلّ القياس الآلي محل اختبار جهاز حقيقي أو توافق قارئ الشاشة."),
        (problems, "30 موضعًا لملاحظات تجريبية. لا يُغلق الفرق إلا بعد إدخال دليل متابعة ومراجعة الحقول."),
    ],
    21,
):
    internal(span(s, i, 1, 2, target, sky, blue, True, 11, "center"), target)
    span(s, i, 3, 8, how, grey, ink, False, 11)
    height(s, i, 32)
note(
    s,
    28,
    "للتدريب فقط   ·   القواعد غير معتمدة. لا يُثبت هذا المصنّف هوية أو دفعًا أو توقيعًا أو امتثالًا. مسارات v0.4 ومركز الطباعة المستقل لها أدلّتها الخاصة.",
    beige,
    gold,
    36,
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
