#!/usr/bin/env python3
"""Validate a trusted AXpress output with the local veraPDF CLI (no online service).
Use only after local generation, or source replay. The checks below implement a
strict output grammar, not a general-purpose file parser or publisher verification.
"""

from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
import json, re, subprocess as sp, sys, xml.etree.ElementTree as ET, zlib
from zipfile import ZipFile, ZIP_STORED
from io import BytesIO
from collections import defaultdict

MAX_PDF = 36_000_000


def need(v, label):
    if not v:
        raise ValueError(label)


def sha(x):
    return sha256(x if isinstance(x, bytes) else x.encode("utf8")).hexdigest()


def data(d, name, cap=MAX_PDF):
    need(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{1,164}", name), "Filename")
    p = d / name
    need(not p.is_symlink() and p.is_file() and 0 < p.stat().st_size <= cap, "File/size: " + name)
    return p.read_bytes()


def keys(items):
    value = dict(items)
    need(len(value) == len(items), "Repeated key")
    return value


def hash_list(values):
    return sha(json.dumps(values, ensure_ascii=False, separators=(",", ":")))


def word(buf):
    with ZipFile(BytesIO(buf)) as z:
        need(
            z.namelist()
            == [
                "[Content_Types].xml",
                "_rels/.rels",
                "word/_rels/document.xml.rels",
                "word/styles.xml",
                "word/footer1.xml",
                "word/document.xml",
            ],
            "Word members",
        )
        need(
            all(
                e.compress_type == ZIP_STORED
                and not e.flag_bits & 1
                and e.file_size == e.compress_size
                and e.file_size < 6_000_000
                for e in z.infolist()
            )
            and z.testzip() is None,
            "Expected stored Word",
        )
        xml = z.read("word/document.xml")
        need(b"<!" not in xml, "Bad XML")
        ps = ET.fromstring(xml).findall("./{*}body/{*}p")
        need(4 <= len(ps) <= 202 and len(ps) % 2 == 0, "Paragraphs")
        lines = [
            "".join(
                (x.text or "") if x.tag.endswith("}t") else "\n" if x.tag.endswith("}br") else ""
                for x in p.iter()
            )
            for p in ps
        ]
        return lines


def read_spans(pdf):
    # Absolute xref offsets, a single object revision and the exact content stream
    # grammar from src/pdf.mjs. Do not scan arbitrary binary streams for text.
    need(pdf.startswith(b"%PDF-1.7\n%") and pdf.endswith(b"%%EOF\n"), "PDF envelope")
    start = re.search(rb"\nstartxref\n([0-9]{1,10})\n%%EOF\n\Z", pdf)
    need(start, "Trailer")
    xref = int(start[1])
    tail = pdf[xref:]
    rows = tail.split(b"\n")
    need(rows[0] == b"xref", "Xref")
    n = int(rows[1].removeprefix(b"0 "))
    need(8 < n < 300 and rows[2] == b"0000000000 65535 f ", "Xref count")
    offsets = [0, *[int(r[:10]) for r in rows[3 : n + 2]], xref]
    need(len(offsets) == n + 1 and sorted(set(offsets)) == offsets, "Offsets")

    def obj(k):
        need(0 < k < n, "Index")
        raw = pdf[offsets[k] : offsets[k + 1]]
        h = (str(k) + " 0 obj\n").encode()
        need(raw.startswith(h) and raw.endswith(b"\nendobj\n"), "Object boundary")
        return raw[len(h) : -8]

    need(b"/Type /Catalog" in obj(1) and b"/Pages 2 0 R" in obj(1), "Catalog")
    root = obj(2)
    kids = re.findall(rb"(\d+) 0 R", root)
    need(0 < len(kids) <= 80 and len(set(kids)) == len(kids), "Page tree")
    for k in kids:
        page = obj(int(k))
        need(b"/Type /Page " in page and b"/MediaBox [0 0 595.28 841.89]" in page, "Sheet")
        ref = re.search(rb"/Contents (\d+) 0 R", page)
        need(ref, "Page stream")
        stream = obj(int(ref[1]))
        head, blob = stream.split(b"\nstream\n", 1)
        need(b"/Filter /FlateDecode" in head and blob.endswith(b"\nendstream"), "Page encoding")
        inflater = zlib.decompressobj()
        expanded = inflater.decompress(blob[:-10], 6_000_000)
        need(inflater.eof and not inflater.unused_data, "Bounded content")
        a = re.findall(
            rb"/Span << /Alt <FEFF([0-9A-F]*)> /Lang \((?:ar-DZ|fr-FR)\) >> BDC\nBT\n", expanded
        )
        need(len(a) == expanded.count(b"EMC\n") == expanded.count(b"ET\n") and a, "Span structure")
        yield (
            [bytes.fromhex(b.decode("ascii")).decode("utf-16-be") for b in a],
            expanded.count(b" Tj\n"),
        )


def audit(d):
    need(d.is_dir() and not d.is_symlink(), "Expected one output directory")
    sums = {}
    for line in data(d, "SHA256SUMS", 60_000).decode("ascii").splitlines():
        h, name = line.split("  ")
        need(name not in sums and re.fullmatch("[a-f0-9]{64}", h), "Digest")
        sums[name] = h
    need(
        len(sums) <= 66 and set(sums) | {"SHA256SUMS"} == {p.name for p in d.iterdir()},
        "Unexpected or missing files",
    )
    need(all(sha(data(d, name)) == h for name, h in sums.items()), "File digest mismatch")
    trace = json.loads(data(d, "trace.json", 4_000_000), object_pairs_hook=keys)
    need(
        trace["schema"] == "AXP-TRACE/1"
        and trace["renderer"] == "AXpress/1.0"
        and trace["profileTarget"] == "PDF/A-2u"
        and trace["trainingOnly"] is True
        and trace["signature"] is False,
        "Profile",
    )
    seen = {"trace.json"}

    def load(info, ext):
        name = info["name"]
        need(name.endswith(ext) and name not in seen and sums[name] == info["sha256"], "Inventory")
        seen.add(name)
        buf = data(d, name)
        need(len(buf) == info["bytes"], "Length")
        return buf

    pdf = load(trace["pdf"], ".pdf")
    pages = list(read_spans(pdf))
    need(len(pages) == len(trace["pages"]) == trace["pdf"]["pages"], "Page count")
    docs = trace["documents"]
    need(1 <= len(docs) <= 32, "Output count")
    nextpage = 1
    for idx, doc in enumerate(docs):
        paragraphs = word(load(doc["word"], ".docx"))
        txt = load(doc["text"], ".txt").decode("utf8")
        need(doc["index"] == idx and nextpage == doc["first"] and doc["pages"] >= 1, "Document order")
        need(
            txt == "\n\n".join(paragraphs) + "\n"
            and doc["paragraphCount"] == len(paragraphs)
            and hash_list(paragraphs) == doc["paragraphsSha256"],
            "Word/text paragraphs",
        )
        capture = defaultdict(str)
        count = 0
        glyphs = 0
        for j in range(doc["pages"]):
            info = trace["pages"][nextpage - 1]
            spans, drawn = pages[nextpage - 1]
            need(
                info["page"] == nextpage
                and info["documentIndex"] == idx
                and info["withinDocument"] == j + 1,
                "Page order",
            )
            need(
                len(spans) == len(info["fields"]) == info["spans"]
                and hash_list(spans) == info["spanSha256"],
                "Span parity",
            )
            need(
                doc["word"]["sha256"] in spans
                and any("بلا أثر مالي" in t or "للتوقيع" in t for t in spans),
                "Notice or Word anchor",
            )
            for name, raw in zip(info["fields"], spans):
                if name:
                    capture[name] += raw
            count += len(spans)
            glyphs += drawn
            nextpage += 1
        need(
            count == doc["spans"]
            and glyphs == doc["glyphs"]
            and len(capture) == doc["fields"]
            and {k: sha(t) for k, t in capture.items()} == doc["fieldsSha256"],
            "Field projection",
        )
        # Rebuild the Word paragraphs independently from marked runs in the PDF.
        financial = doc["kind"] != "contract"
        f = dict(capture)
        front = "   •   ".join(f.pop(k) for k in ["notice", "ref", "revision"])
        title = f.pop("title") + (" · " + f.pop("subtitle") if financial else "")
        rebuilt = [front, title]
        for j in range((len(paragraphs) - 2) // 2):
            prefix = f"s{j}."
            rebuilt.append(f.pop(prefix + "head"))
            if not financial:
                rebuilt.append(f.pop(prefix + "body"))
                continue
            values = []
            while prefix + str(len(values)) + ".value" in f:
                r = prefix + str(len(values)) + "."
                label = " / ".join(x for x in (f.pop(r + "ar", ""), f.pop(r + "fr", "")) if x)
                values.append((label + " : " if label else "") + f.pop(r + "value"))
            rebuilt.append("\n".join(values))
        need(not f and rebuilt == paragraphs, "PDF logical fields != Word")
    need(seen == set(sums) and nextpage == len(pages) + 1, "Coverage")
    return {
        "file": trace["pdf"]["name"],
        "size": len(pdf),
        "pages": len(pages),
        "sha256": sha(pdf),
        "wordFiles": len(docs),
        "paragraphs": sum(k["paragraphCount"] for k in docs),
        "fields": sum(k["fields"] for k in docs),
        "glyphs": sum(k["glyphs"] for k in docs),
    }


def validate(dirs, exe="verapdf"):
    # Call a locally installed program explicitly; never send a document outside.
    need(0 < len(dirs) <= 60, "Choose 1–60 outputs")
    results = [audit(d) for d in dirs]
    paths = [str((d / q["file"]).resolve()) for d, q in zip(dirs, results)]
    need(len(paths) == len(set(paths)), "Duplicate PDF")
    proc = sp.run(
        [exe, "--format", "xml", "--flavour", "2u", "--maxfailuresdisplayed", "8", *paths],
        capture_output=True,
        timeout=180,
    )
    need(proc.returncode == 0 and b"<!" not in proc.stdout, "veraPDF process failed")
    root = ET.fromstring(proc.stdout)
    jobs = root.findall("jobs/job")
    need(len(jobs) == len(paths), "Incomplete veraPDF report")
    version = root.find('buildInformation/releaseDetails[@id="apps"]').get("version")
    processed = set()
    for job in jobs:
        item = job.find("item")
        p = item.findtext("name")
        need(p in paths and p not in processed, "Unexpected job")
        processed.add(p)
        i = paths.index(p)
        q = results[i]
        report = job.find("validationReport")
        need(
            int(item.get("size")) == q["size"]
            and report is not None
            and report.get("profileName") == "PDF/A-2u validation profile"
            and report.get("isCompliant") == "true"
            and report.get("jobEndStatus") == "normal",
            "Failed PDF/A-2u: " + q["file"],
        )
        detail = report.find("details")
        counts = {
            k: int(detail.get(k))
            for k in ("failedChecks", "failedRules", "passedChecks", "passedRules")
        }
        need(
            counts["failedChecks"] == counts["failedRules"] == 0
            and counts["passedRules"] > 0
            and counts["passedChecks"] > 0,
            "veraPDF failures",
        )
        need(sha(data(dirs[i], q["file"])) == q["sha256"], "File changed during validation")
        q.update(counts, folder=dirs[i].name, compliant=True)
        item.find("name").text = dirs[i].name + "/" + q["file"]
    summary = root.find("batchSummary")
    need(
        int(summary.get("totalJobs")) == len(jobs)
        and all(
            int(summary.get(k)) == 0
            for k in ("failedToParse", "encrypted", "outOfMemory", "veraExceptions")
        ),
        "Incomplete batch",
    )
    return {
        "validator": "veraPDF",
        "version": version,
        "profile": "PDF/A-2u",
        "results": results,
    }, ET.tostring(root, encoding="utf-8", xml_declaration=True)


def main():
    arg = ArgumentParser(description=__doc__)
    arg.add_argument("folders", nargs="+", type=Path)
    arg.add_argument(
        "--record",
        type=Path,
        help="Optional NEW directory for validation.json and vera.xml (relative paths in place of absolute ones)",
    )
    arg.add_argument("--verapdf", default="verapdf", help="Installed local CLI path")
    opt = arg.parse_args()
    dest = opt.record
    if dest:
        need(not dest.exists(), "Choose a new report directory")
    info, xml = validate(opt.folders, opt.verapdf)
    if dest:
        dest.mkdir(mode=0o700)
        (dest / "validation.json").write_text(
            json.dumps(info, indent=2, ensure_ascii=False) + "\n", encoding="utf8"
        )
        (dest / "vera.xml").write_bytes(xml)
    rows = info["results"]
    print("veraPDF", info["version"], info["profile"], len(rows), "compliant files")
    print(
        {
            k: sum(q[k] for q in rows)
            for k in [
                "pages",
                "wordFiles",
                "paragraphs",
                "fields",
                "glyphs",
                "passedChecks",
                "failedChecks",
            ]
        }
    )


if __name__ == "__main__":
    try:
        main()
    except FileNotFoundError as e:
        sys.exit("Missing local file, folder or veraPDF CLI: " + str(e.filename))
    except Exception as exc:
        sys.exit("FAIL: " + str(exc)[:250])
