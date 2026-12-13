#!/usr/bin/env python3
"""Make a set of plain training pairs exclusively from proof.py's private synthetic run."""

from pathlib import Path
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED
from tempfile import TemporaryDirectory
import os, sys, json

sys.dont_write_bytecode = True
from checks import need, read, check_pair, sha, load, digest, evidence

SAMPLES = [
    ("01-jasmine", "device", "jasmine.png"),
    ("02-receipt", "device", "receipt.png"),
    ("03-duo", "device", "duo.pdf"),
    ("04-worksheet", "bridge", "archive.pdf"),
]
PACK = "ActaNext-Archive-Pairs-AR.zip"
DOC = """مَتْن × ActaNext • أربعة أزواج مصطنعة غير مشفّرة

للتدريب المحلي حصرًا. لا تُحمّل هذه الملفات إلى خدمة عامة. لا تُعد حفظ JSON أو الصور قبل الاختبار.

1. فكّ الحزمة وافتح صفحة ActaNext-Archive-AR.html على الجهاز.
2. اختر «الحفظ والتصدير»، ثم «مطابقة سجل بأصله». لا تستعمل «فحص واسترجاع»؛ هذه ليست نسخة احتياطية.
3. من المجلد نفسه اختر JSON للسجل وPNG أو PDF للأصل. قارن بصمة الأصل وآخر قيد مع قائمة المجلدات في pairs.json.
4. في فحص جديد اختر سجل المجلد 01 وأصل المجلد 02 معًا. يجب رفضهما، رغم انتمائهما إلى ملف العقد نفسه.

01  • الياسمين، 0002: رقم العمارة في الصورة 17 وفي استخراج المحرّك 27. سجل يتضمن تصحيح التدريب وقرار المراجعة.
02  • إشعار في 0002: أصل مائل، ثم إحالة وإعادة واعتماد واستبعاد ورفع استبعاد. لا يعود الاعتماد تلقائيًا.
03  • مذكرة في 0003: صفحتان، عربية وفرنسية، بعد إحالة النصين للمراجعة. للاستعمال كمسح جديد في ملف جهاز نظيف اختر الأصل فقط.
04  • ورقة إعداد من الخادم: ملف PDF من رأس المتابعة التاسع قبل العكس، مع سجل قراءة آلية وليس نصًا معتمدًا. ظل هذا الزوج متسقًا بعد تغيّر أساس الدفتر في تمرين الخادم، لكنّه لا يثبت أن المصدر ما زال ساريًا.

التوافق لا يثبت الهوية أو التاريخ أو الاكتمال أو الحجّية. قد يكون لملفّين رقم ظاهر واحد دون أن تكون لهما نفس قاعدة البيانات. قارن أيضًا بقيمة من مرجع مستقل.
"""


def produce(run, dest):
    ev = run / "evidence"
    evidence(ev)
    proof = load(ev / "pairs.json")
    lst = {}
    files = {"START-AR.txt": DOC.encode("utf8")}
    for k, s, name in SAMPLES:
        base = (run / "bridge/bridge" if s == "bridge" else run / s) / "downloads"
        src = base / name
        rec = src.with_suffix(".json")
        v = check_pair(rec, src)
        need(v == proof[s][name], "Download changed")
        lst[k] = v
        for f in (rec, src):
            files[k + "/" + f.name] = read(f)
    files["pairs.json"] = (json.dumps(lst, ensure_ascii=False, indent=2) + "\n").encode()
    files["SHA256SUMS"] = "".join(
        sha(data) + "  " + name + "\n" for name, data in sorted(files.items())
    ).encode()
    with ZipFile(dest, "x") as z:
        for name, data in sorted(files.items()):
            i = ZipInfo("Matn-AXR/" + name, (2026, 12, 12, 12, 0, 0))
            i.create_system = 3
            i.external_attr = 0o100644 << 16
            i.compress_type = ZIP_DEFLATED
            z.writestr(i, data, compresslevel=8)
    verify(dest, ev)


def verify(path, ev):
    wanted = load(ev / "pairs.json")
    names = {"pairs.json", "SHA256SUMS", "START-AR.txt"}
    for k, s, n in SAMPLES:
        names.update([k + "/" + n, k + "/" + Path(n).stem + ".json"])
    with ZipFile(path) as z, TemporaryDirectory() as tmp:
        prefix = "Matn-AXR/"
        need(
            len(z.infolist()) == 11
            and set(z.namelist()) == {prefix + n for n in names}
            and sum(x.file_size for x in z.infolist()) < 1500000,
            "Examples inventory",
        )
        data = {name: z.read(prefix + name) for name in names}
        need(
            data.pop("SHA256SUMS")
            == "".join(sha(b) + "  " + k + "\n" for k, b in sorted(data.items())).encode(),
            "Examples digest",
        )
        pairs = json.loads(data["pairs.json"])
        need(data["START-AR.txt"] == DOC.encode(), "Examples instructions")
        for k, s, name in SAMPLES:
            src = Path(tmp) / name
            rec = src.with_suffix(".json")
            src.write_bytes(data[k + "/" + name])
            rec.write_bytes(data[k + "/" + rec.name])
            need(check_pair(rec, src) == pairs[k] == wanted[s][name], "Pair match")
        need(
            [x["operation"] for x in pairs.values()] == ["approve", "restore", "submit", "read"],
            "Evidence chronology",
        )
        return pairs


if __name__ == "__main__":
    os.umask(0o077)
    out = Path(sys.argv[2])
    produce(Path(sys.argv[1]), out)
    print("PASS 4 real browser pairs / 11 members", digest(out))
