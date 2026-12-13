"""Build the synthetic scan set in a NEW directory. No extracted text layer or sidecar used by OCR."""

from pathlib import Path
from PIL import Image, ImageFont, ImageDraw, ImageFilter, ImageOps
import argparse, fitz, hashlib, io, json, re

ROOT = Path(__file__).resolve().parents[1]
P = argparse.ArgumentParser(description=__doc__)
P.add_argument("out", type=Path)
out = P.parse_args().out
out.mkdir(exist_ok=False)
A = "للتدريب فقط بلا أثر قانوني"
F = "Simulation sans valeur juridique"
# id, file, office, file number, name, type, language, skew CCW, initial stage, pages
rows = [
    (
        "jasmine",
        "png",
        "oran",
        2,
        "وصف الشقة بحي الياسمين",
        "property",
        "ara",
        0,
        "approved",
        [
            [
                "بطاقة وصف العقار",
                "ولاية وهران بلدية وهران",
                "نوع العقار شقة سكنية",
                "العنوان حي الياسمين عمارة 17",
                "رقم السند 921/2026",
                "المساحة 81,50 متر مربع",
                "الثمن المصرح به 9350000 دج",
                "بيان مخصص للمراجعة الداخلية",
                A,
            ]
        ],
    ),
    (
        "reglement",
        "pdf",
        "oran",
        2,
        "كشف التسوية باللغتين",
        "money",
        "ara+fra",
        0,
        "review",
        [
            [
                "بيان تسوية البطاقة",
                "مكتب وهران",
                "ملف بيع الشقة بحي الياسمين",
                "ثمن البيع 9350000 دج",
                "حصة المكتب 145600 دج",
                "حساب الغير 201725 دج",
                "المبلغ الإجمالي 347325 دج",
                "الرصيد المتبقي صفر",
                A,
            ],
            [
                "État de règlement",
                "Bureau de formation à Oran",
                "Dossier de vente en copropriété",
                "Prix déclaré : 9 350 000 DA",
                "Part de l’étude : 145 600 DA",
                "Pour les tiers : 201 725 DA",
                "Total de la fiche : 347 325 DA",
                "Solde restant : zéro",
                F,
            ],
        ],
    ),
    (
        "plan",
        "png",
        "oran",
        1,
        "مخطط القطعة 47",
        "property",
        "fra",
        0,
        "approved",
        [
            [
                "Plan de la parcelle",
                "Bureau de formation à Oran",
                "Commune de Bir El Djir",
                "Lotissement Les Palmiers",
                "Terrain identifié par le numéro 47",
                "Superficie : 252 mètres carrés",
                "Référence du titre : 920 / 2026",
                "Copie destinée au classement",
                F,
            ]
        ],
    ),
    (
        "lot",
        "png",
        "oran",
        4,
        "مذكرة إيداع قطعة أرض",
        "deposit",
        "ara",
        -2.25,
        "draft",
        [
            [
                "مذكرة إيداع وثيقة",
                "مكتب وهران",
                "تجزئة الصنوبر بلدية مسرغين",
                "نوع العقار قطعة أرض",
                "رقم القطعة 8",
                "المساحة 320 متر مربع",
                "أحيلت نسخة المخطط للمراجعة",
                "لم يتم التأكد من بيانات السند",
                A,
            ]
        ],
    ),
    (
        "delivery",
        "jpg",
        "oran",
        6,
        "إشعار تسليم النسخ",
        "notice",
        "fra",
        1.45,
        "returned",
        [
            [
                "Avis de remise",
                "Étude de formation",
                "Dossier de la maison individuelle",
                "Commune de Bir El Djir",
                "Superficie : 174 mètres carrés",
                "Deux copies remises pour lecture",
                "Vérifier le numéro du titre",
                "Date de contrôle : 12/12/2026",
                F,
            ]
        ],
    ),
    (
        "cedar",
        "png",
        "tlemcen",
        1,
        "قائمة وثائق الدار",
        "deposit",
        "ara",
        0,
        "approved",
        [
            [
                "قائمة وثائق المراجعة",
                "مكتب تلمسان",
                "العقار دار سكنية",
                "العنوان تجزئة النهار",
                "رقم الملف 1",
                "نسخة من سند الملكية",
                "نسخة من مخطط البناء",
                "يرجى مراجعة الأصول",
                A,
            ]
        ],
    ),
    (
        "receipt",
        "png",
        "oran",
        2,
        "إشعار استلام مائل",
        "notice",
        "ara",
        2.8,
        "",
        [
            [
                "إشعار باستلام نسخة",
                "مكتب وهران",
                "ملف بيع شقة حي الياسمين",
                "تم استلام نسخة من السند",
                "رقم المرجع 921/2026",
                "عدد الصفحات 3",
                "تاريخ الاستلام 12/12/2026",
                "يلزم فحص البيانات قبل الاعتماد",
                A,
            ]
        ],
    ),
    (
        "duo",
        "pdf",
        "oran",
        3,
        "مذكرة المراجعة بالعربية والفرنسية",
        "deposit",
        "ara+fra",
        0,
        "",
        [
            [
                "مذكرة مراجعة الملف",
                "مكتب وهران",
                "العنوان شارع الريحان السانيا",
                "العقار دار سكنية",
                "رقم المرجع 922/2026",
                "المساحة 193 متر مربع",
                "المطلوب مطابقة السند مع المخطط",
                "لا تعد هذه المذكرة سند ملكية",
                A,
            ],
            [
                "Note de contrôle",
                "Bureau de formation à Oran",
                "Maison à Es Sénia",
                "Adresse : rue du Basilic",
                "Référence : 922/2026",
                "Superficie : 193 mètres carrés",
                "Vérifier la conformité du plan",
                "Ne constitue pas un titre de propriété",
                F,
            ],
        ],
    ),
    (
        "avis",
        "jpg",
        "oran",
        5,
        "بطاقة التحقق من المساحة",
        "property",
        "fra",
        -1.9,
        "",
        [
            [
                "Vérification de surface",
                "Bureau de formation à Oran",
                "Appartement en copropriété",
                "Résidence El Wifak",
                "Numéro du dossier : 5",
                "Surface annoncée : 97 mètres carrés",
                "Prix indicatif : 11 600 000 DA",
                "Copie de travail à vérifier",
                F,
            ]
        ],
    ),
    (
        "mix",
        "png",
        "oran",
        2,
        "مراسلة بنص مختلط",
        "notice",
        "ara+fra",
        0,
        "",
        [
            [
                "مراسلة داخلية",
                "مكتب وهران",
                "Bureau de formation à Oran",
                "طلب نسخة من مخطط الشقة",
                "Copie du plan de propriété",
                "رقم المرجع 921/2026",
                "Montant : 347 325 DA",
                "نسخة للمطابقة الداخلية",
                F,
            ]
        ],
    ),
    (
        "garden",
        "png",
        "tlemcen",
        2,
        "بطاقة معاينة الشقة",
        "property",
        "ara",
        -1.35,
        "",
        [
            [
                "بيان المعاينة",
                "مكتب تلمسان",
                "العنوان إقامة الورود",
                "العقار شقة سكنية",
                "المساحة 80 متر مربع",
                "رقم السند 921/2026",
                "المعاينة لأغراض التدريب",
                "نسخة مخصصة للأرشيف",
                A,
            ]
        ],
    ),
]


def font(sz, bold=False):
    return ImageFont.truetype(
        str(
            ROOT / "assets/fonts" / ("IBMPlexSansArabic-" + ("SemiBold" if bold else "Regular") + ".ttf")
        ),
        sz,
    )


def image(lines, skew, kind):
    w, h = 1180, 1520
    im = Image.new("L", (w, h), 254)
    d = ImageDraw.Draw(im)
    # Five deliberately skewed cases. Layout retains comfortable margins for the crop.
    arab = bool(re.search("[\u0621-\u064a]", lines[0]))
    x = 1080 if arab else 100
    d.rectangle((93, 87, 1087, 96), fill=46)
    d.rectangle((93, 295, 1087, 298), fill=110)
    for pos, y in [(0, 144), (8, 1292)]:
        txt = lines[pos]
        f = font(67 if not pos else 36, not pos)
        d.text((x, y), txt, fill=(21 if not pos else 72), anchor="ra" if arab else "la", font=f)
    for i, txt in enumerate(lines[1:-1]):
        fs = 48
        while d.textlength(txt, font=font(fs)) > 965:
            fs -= 1
        y = 358 + 119 * i
        rtl = bool(re.search("[\u0621-\u064a]", txt))
        d.text((1080 if rtl else 100, y), txt, fill=24, anchor="ra" if rtl else "la", font=font(fs))
    d.line((93, 1249, 1087, 1249), fill=124, width=3)
    d.line((93, 1409, 1087, 1409), fill=65, width=5)
    if skew:
        im = im.rotate(skew, resample=Image.Resampling.BICUBIC, fillcolor=254)
    if kind == "jpg":
        im = ImageOps.autocontrast(im.filter(ImageFilter.GaussianBlur(0.55))).point(
            lambda v: 40 + int(v * 0.77)
        )
    w = io.BytesIO()
    if kind == "jpg":
        im.save(w, format="JPEG", quality=78, optimize=True, dpi=(220, 220))
    else:
        im.save(w, format="PNG", optimize=True, dpi=(220, 220))
    return w.getvalue()


catalog = []
truth = {}
for key, suffix, office, ref, title, kind, lang, angle, state, pages in rows:
    data = [image(lines, angle, suffix) for lines in pages]
    if suffix == "pdf":
        doc = fitz.open()
        for b in data:
            page = doc.new_page(width=590, height=760)
            page.insert_image(page.rect, stream=b)
            assert not page.get_text()
        raw = doc.tobytes(deflate=True, no_new_id=True, garbage=4)
        doc.close()
    else:
        raw = data[0]
    file = key + "." + suffix
    (out / file).write_bytes(raw)
    catalog.append(
        dict(
            key=key,
            file=file,
            office=office,
            slot=ref,
            title=title,
            kind=kind,
            lang=lang,
            initial=state,
            n=len(pages),
            sha=hashlib.sha256(raw).hexdigest(),
            size=len(raw),
        )
    )
    truth[key] = {"angle": angle, "pages": ["\n".join(lines) for lines in pages]}
for k, v in [("index", catalog), ("truth", truth)]:
    (out / (k + ".json")).write_text(json.dumps(v, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
print(
    "Synthetic raster documents:",
    len(catalog),
    sum(r["n"] for r in catalog),
    "pages",
    sum(r["size"] for r in catalog),
    "bytes",
)
