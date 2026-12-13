#!/usr/bin/env python3
"""Build six offline exercises for Flow-Check. Requires an exact replay of the published inputs.
Only the outer archive is an exercise carrier. Nothing here imports into the office database.
"""

from pathlib import Path
from io import BytesIO
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED, ZIP_STORED
import argparse, os
from support import CHECK, REPORT, ROOT, raw, digest, parse, sha, need, create

EX = "ActaNext-Flow-Examples-AR.zip"
INDEX = "START-AR.txt"
PREFIX = "Matn-Flow"
PORT = {
    "ActaNext-Flow-H-AR-FR.pdf": "03-multi/work.pdf",
    "ActaNext-Flow-References-AR-FR.docx": "03-multi/refs.docx",
    "ActaNext-Flow-Two-AR.xlsx": "01-before/period.xlsx",
}
CASES = {
    "01-before": (("multi", "new-sale"), "two", False),
    "02-after": (("drift", "new-sale"), "after", False),
    "03-multi": (("multi",), "fiscal", True),
    "04-short": (("new-sale",), None, True),
    "05-channels": (("multi",), "publication", False),
    "06-reopened": (("reopened",), None, False),
}
NOTES = f"""مَتْن × ActaNext | ست تجارب على السجلّين | Flow 01
كل الأسماء والمراجع والمبالغ مصطنعة. لا أثر مالي ولا إيداع أو تصريح أو توقيع.

١. فكّ الحزمة الخارجية في مجلّد جديد. لا تمرّر الحزمة نفسها أو هذا النص أو قائمة البصمات إلى أداة الفحص.
٢. افتح {CHECK} منفردًا في متصفّح حديث؛ لا حاجة إلى تثبيت الخادم أو الاتصال. من «ملفاتي التدريبية» حدّد كل الملفات داخل مجلّد واحد فقط. في المجلّدين 03 و04 حدّد أيضًا حزمتَي الطباعة كما هما من دون فكّهما. اضغط زر المطابقة. عد للبداية بين تجربتين.
٣. من «كشف الفترة» راجع المجموع. ومن «النسخ والملفات» راجع البايتات التي قورنت. لا تعد حفظ الأصل في Excel أو Word. في غياب WebAssembly اترك PDF وحزم الطباعة ZIP خارج الاختيار. لا تدخل معلومات حقيقية.

01-before  | قبل العكس: ملفان، مجموع البطاقتين 663 625 دج. يشمل العقد المؤرشف 0015.
02-after   | الحالة اللاحقة: السجلان متّسقان ولكن تغيّر السداد للملف 0002. ما زال موجودًا في المدخلات، لا في صفوف الكشف الحالي. الباقي 316 300 دج. لا يجمع الكشف المبالغ المقبوضة.
03-multi   | الملف 0002 عند القيد 21؛ الإرجاع والتصحيح وثلاث قنوات. النسخ الثنائية من حزم الطباعة الأصلية. بند واحد في كشف ورقات العمل، مجموعه 347 325 دج.
04-short   | البيع الجديد 0015 بعد تسعة قيود والأرشفة، من دون كشف فترة. النسخ للقراءة ولا تعيد فتح العقد.
05-channels| ثلاث قنوات مؤكّدة للملف 0002 نفسه، ثلاثة قيود لا ثلاثة عقود. لا ملخّص مالي في هذا الكشف.
06-reopened| عُكس السداد وأوقِفت الدورة، ثم أُعيد السداد وفُتحت دورة ثانية. تغيّر وضع العقد وأعيد اعتماده؛ بقيت الدورة متوقّفة عن إصدار النسخ رغم تصفير الرصيد. راجع سجل القيود عند 22 و23.

اختبار يدوي عكسي: بدل كشف 02 بملف period.json من 01 في الاختيار فقط؛ يجب أن ترفض الأداة المقارنة. لا تعدّل الملفات الأصلية.
المثالان 01 و02 من تمرين الخادم نفسه؛ الأمثلة المضمّنة في الأداة ليست كلها من هذه الجلسة. لا تجمع بين ملفين لمجرد تشابه الرقم الظاهر.
ملفات JSON وحزم الطباعة أصلية لتجربة الخادم. استُخرجت النسخ المنفردة بعد مطابقة الحزم، وأعيد توليد CSV وExcel من الكشوف. المبالغ في CSV بالسنتيم؛ استورده كنص UTF-8 بفاصل منقوط. جدول الملخّص في Excel يعرض الدينار والسنتيم منفصلين.
المدخلات غير مشفّرة. البصمات في SHA256SUMS للتحقق من النقل وليست مصدر ثقة مستقلًا. فحص الاتّساق لا يثبت الهوية أو التاريخ أو اكتمال المكتب ولا يفحص مطابقة PDF/A. راجع دليل Flow.
"""


def inventory():
    api = REPORT / "captures/api"
    out = {}
    links = {}
    sources = {}
    packs = {x["label"]: x for x in parse(REPORT / "replay.json")["outputs"]}
    tables = {t["label"]: t for t in parse(REPORT / "tables.json")}

    def add(name, h, path=None):
        need(name not in out and len(h) == 64, "Sample name or digest")
        out[name] = h
        if path:
            sources[name] = path

    for folder, (pairs, kind, paper) in CASES.items():
        d = folder + "/"
        for base in pairs:
            for suffix in [".json", "-axf.json"] + (["-sheet.json"] if paper else []):
                f = api / (base + suffix)
                add(d + f.name, digest(f), f)
        if kind:
            t = tables["api-" + kind]
            name = {"fiscal": "multi-period", "publication": "period-publication"}.get(kind, kind + "-period")
            p = api / (name + ".json")
            add(d + "period.json", digest(p), p)
            for ext in ["xlsx", "csv"]:
                n = "period." + ext
                add(d + n, t[ext])
                links[d + n] = "tables/" + t["label"] + "/" + n
        if paper:
            for k in ["work", "refs"]:
                r = packs["api-" + pairs[0] + "-" + k]
                fn = api / (pairs[0] + "-" + k + ".zip")
                need(digest(fn) == r["zip"], "ZIP drift")
                add(d + k + ".zip", r["zip"], fn)
                for ext in ["pdf", "docx", "txt"]:
                    (member,) = (n for n in r["members"] if n.endswith("." + ext))
                    key = d + k + "." + ext
                    add(key, r["members"][member])
                    links[key] = "papers/" + r["label"] + "/" + member
    out[INDEX] = sha(NOTES.encode("utf8"))
    sums = "".join(h + "  " + k + "\n" for k, h in sorted(out.items())).encode("ascii")
    out["SHA256SUMS"] = sha(sums)
    return out, sources, links, sums


def check(path):
    inv, sources, links, sums = inventory()
    with ZipFile(path) as z:
        need(
            z.namelist() == [PREFIX + "/" + p for p in sorted(inv)]
            and all(
                a.file_size <= 5_000_000 and not a.flag_bits & 1 and a.external_attr >> 16 == 0o100644
                for a in z.infolist()
            )
            and z.testzip() is None,
            "Sample archive entries",
        )
        for k, h in inv.items():
            b = z.read(PREFIX + "/" + k)
            need(sha(b) == h, "Changed sample: " + k)
            if k.endswith(".zip"):
                with ZipFile(BytesIO(b)) as pack:
                    need(len(pack.namelist()) == 5 and not pack.testzip(), "Printed sample")
                    for suffix in ["pdf", "docx", "txt"]:
                        (item,) = (f for f in pack.namelist() if f.endswith("." + suffix))
                        need(
                            pack.read(item) == z.read(PREFIX + "/" + k[:-3] + suffix),
                            "Different extracted printout",
                        )
        need(
            z.read(PREFIX + "/" + INDEX) == NOTES.encode("utf8") and z.read(PREFIX + "/SHA256SUMS") == sums,
            "Exercise instructions",
        )
    return inv


def examples(trace, dest, compare=False):
    src = trace.resolve() / "new"
    out = create(dest)
    need(
        parse(src / "replay.json") == parse(REPORT / "replay.json"),
        "Use fixed, published replay, not a new office generation",
    )
    inv, sources, links, sums = inventory()
    data = {INDEX: NOTES.encode("utf8"), "SHA256SUMS": sums}
    for k, h in sources.items():
        data[k] = raw(h)
    for k, h in links.items():
        data[k] = raw(src / h)
    need({k: sha(v) for k, v in data.items()} == inv, "Not the published exercises")
    for k, (pairs, report, copy) in CASES.items():
        if report:
            need(
                data[k + "/period.json"] == raw(src / ("tables/api-" + report + "/source.json")),
                "Table source",
            )
    for name, key in PORT.items():
        (out / name).write_bytes(data[key])
    with ZipFile(out / EX, "x") as z:
        for name, b in sorted(data.items()):
            zi = ZipInfo(PREFIX + "/" + name, (2026, 12, 12, 12, 0, 0))
            zi.create_system = 3
            zi.external_attr = 0o100644 << 16
            zi.compress_type = ZIP_STORED if name.endswith((".zip", ".xlsx", ".docx")) else ZIP_DEFLATED
            z.writestr(zi, b, compresslevel=8)
    check(out / EX)
    if compare:
        for f in out.iterdir():
            need(raw(f) == raw(ROOT / "examples" / f.name), "Not the same exercise: " + f.name)
    print("Examples PASS", len(data), "entries,", len(CASES), "folders;", digest(out / EX))


if __name__ == "__main__":
    os.umask(0o077)
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("replay", type=Path)
    p.add_argument("--out", required=True, type=Path)
    p.add_argument("--compare", action="store_true")
    a = p.parse_args()
    examples(a.replay, a.out, a.compare)
