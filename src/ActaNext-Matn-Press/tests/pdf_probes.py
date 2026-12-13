#!/usr/bin/env python3
"""Additional independent output checks. Required: PyMuPDF, Pillow, a browser test run.
Checks the rendered positions of dark ink. This is not a legal template comparison,
an accessibility certification, or a claim about every reader's extraction order.
"""

from pathlib import Path
from hashlib import sha256
import json, sys, argparse, zipfile
import xml.etree.ElementTree as ET
import fitz
from PIL import Image, ImageChops, ImageStat, ImageFilter, __version__ as pillow

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "tools"))
from validate import audit, need, word


def read(p):
    return json.loads(p.read_text("utf8"))


def digest(b):
    return sha256(b).hexdigest()


def distance(a, b):
    # Ignore antialiasing/hinting differences. Count thresholded dark pixels that
    # have no nearby dark counterpart within 1 pixel in either rendering (144 dpi).
    def dark(img):
        return img.point([255 if i < 163 else 0 for i in range(256)])

    def count(img):
        return img.histogram()[255]

    def away(x, y):
        return count(ImageChops.subtract(x, y.filter(ImageFilter.MaxFilter(3))))

    diff = ImageChops.difference(a, b)
    mae = ImageStat.Stat(diff).mean[0]
    x = dark(a)
    y = dark(b)
    n = count(x)
    m = count(y)
    need(min(n, m) > 4000, "Insufficient ink")
    fp = away(x, y)
    fn = away(y, x)
    return {
        "grayMAE": round(mae, 4),
        "svgInk": n,
        "pdfInk": m,
        "onlySvg": fp,
        "onlyPdf": fn,
        "unmatchedPct": round(100 * (fp + fn) / (n + m), 4),
    }


def check(stage, shots, output):
    cases = read(stage / "index.json")
    ui = read(shots / "results.json")
    images = {tuple(t) for t in ui["rasters"]}
    pictures = []
    checked = []
    need(
        len(images) >= 17 and len(cases) == 82 and ui["cases"]["normal"] == [a["id"] for a in cases],
        "Run the browser parity suite first",
    )
    fonts = {p.stem: digest(p.read_bytes()) for p in (root / "assets/fonts").glob("*.ttf")}
    rgb = (root / "assets/srgb.icc").read_bytes()
    for r in cases:
        d = stage / r["id"]
        rec = audit(d)
        need(rec["sha256"] == r["sha256"], "PDF hash")
        trace = read(d / "trace.json")
        need(
            trace["source"]["sha256"] == r["source"] == digest((stage / r["name"]).read_bytes()),
            "Source binding",
        )
        zb = stage / (r["id"] + ".zip")
        need(digest(zb.read_bytes()) == r["zip"], "Container hash")
        with zipfile.ZipFile(zb) as z:
            need(
                sorted(z.namelist()) == sorted(p.name for p in d.iterdir()) and z.testzip() is None,
                "ZIP inventory",
            )
            need(all(z.read(e) == (d / e).read_bytes() for e in z.namelist()), "ZIP member bytes")
        with fitz.open(d / rec["file"]) as pdf:
            need(
                not pdf.needs_pass
                and not pdf.is_repaired
                and not pdf.is_form_pdf
                and not pdf.embfile_count()
                and pdf.page_count == r["pages"],
                "Container",
            )
            meta = ET.fromstring(pdf.get_xml_metadata())
            need(
                meta.findtext(".//{*}part") == "2" and meta.findtext(".//{*}conformance") == "U",
                "Metadata",
            )
            need(pdf.xref_stream(4) == rgb, "ICC data")
            catalog = pdf.xref_object(pdf.pdf_catalog())
            need(
                "/Lang (ar-DZ)" in catalog
                and "/OutputIntents" in catalog
                and "/Direction /R2L" in catalog,
                "Catalog",
            )
            rows = pdf.get_toc()
            need(
                rows and all(level == 1 and 1 <= p <= pdf.page_count for level, label, p in rows),
                "Bookmark range",
            )
            docs = trace["documents"]
            if r["selection"] == "contract":
                lines = word((d / docs[0]["word"]["name"]).read_bytes())
                need([v[1] for v in rows] == lines[2::2], "Bookmark headings")
                for i, (_, _, p) in enumerate(rows):
                    need(f"s{i}.head" in trace["pages"][p - 1]["fields"], "Heading page")
            else:
                expected = []
                for m in docs:
                    lines = word((d / m["word"]["name"]).read_bytes())
                    expected.append([1, lines[1] + " · " + Path(m["word"]["name"]).stem, m["first"]])
                need(rows == expected, "Slips and destinations")
            types = pdf[0].get_fonts()
            need(2 <= len(types) <= 4, "Font count")
            for x, ext, kind, base, tag, enc in types:
                need(
                    kind == "Type0"
                    and ext == "ttf"
                    and enc == "Identity-H"
                    and "/ToUnicode" in pdf.xref_object(x),
                    "Unicode font",
                )
                need(digest(pdf.extract_font(x)[3]) == fonts[base], "Full font bytes")
            for i, page in enumerate(pdf):
                need(
                    abs(page.rect.width - 595.28) < 0.01 and abs(page.rect.height - 841.89) < 0.01,
                    "Sheet size",
                )
                need(
                    not page.get_images() and not page.get_links() and not list(page.annots()),
                    "Unexpected content",
                )
                text = page.get_text()
                need(
                    "ActaNext" in text and "SHA-256" in text and "\ufffd" not in text,
                    "Unexpected text extraction",
                )
                key = (r["id"], i + 1)
                if key not in images:
                    # Decode even the outputs that have no reference raster.
                    pix = page.get_pixmap(
                        matrix=fitz.Matrix(0.6, 0.6), alpha=False, colorspace=fitz.csGRAY
                    )
                    need(pix.width >= 350, "Page render")
                    continue
                svg = Image.open(shots / f"{key[0]}-{key[1]}.svg.png").convert("L")
                pix = page.get_pixmap(matrix=fitz.Matrix(2, 2), alpha=False)
                need(svg.size == (pix.width, pix.height), "Raster size")
                image = Image.frombytes("RGB", svg.size, pix.samples).convert("L")
                delta = distance(svg, image)
                pictures.append({"id": key[0], "page": key[1], **delta})
                need(delta["grayMAE"] <= 6 and delta["unmatchedPct"] < 2.0, (key, delta))
            checked.append(
                {
                    "id": r["id"],
                    "bookmarks": len(rows),
                    "fonts": len(types),
                    "members": 2 * len(docs) + 3,
                    **rec,
                }
            )
    need(len(pictures) == len(images), "Missing previews")
    # Negative control: a visible baseline offset should cross the same threshold.
    offset = distance(svg, ImageChops.offset(image, 0, 7))
    need(offset["unmatchedPct"] >= 2, "Shift not detected")
    summary = {
        k: sum(a[k] for a in checked)
        for k in (
            "bookmarks",
            "members",
            "size",
            "pages",
            "wordFiles",
            "paragraphs",
            "fields",
            "glyphs",
        )
    }
    result = {
        "mupdf": fitz.VersionBind,
        "pillow": pillow,
        "dpi": 144,
        "maxGrayMAE": max(p["grayMAE"] for p in pictures),
        "maxUnmatchedPct": max(p["unmatchedPct"] for p in pictures),
        "negativeControlShift7px": offset,
        "totals": summary,
        "files": checked,
        "rasterChecks": pictures,
    }
    output.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", "utf8")
    print(
        len(cases),
        "containers;",
        len(pictures),
        "preview comparisons; max grayscale MAE and unmatched %",
        result["maxGrayMAE"],
        result["maxUnmatchedPct"],
    )
    print(summary)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", type=Path)
    parser.add_argument("shots", type=Path)
    parser.add_argument("output", type=Path)
    a = parser.parse_args()
    check(a.stage, a.shots, a.output)
