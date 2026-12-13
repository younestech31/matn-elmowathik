#!/usr/bin/env python3
"""Refresh the guide's illustrations ONLY from the synthetic proof run and original sample PDFs."""

from pathlib import Path
from PIL import Image
import argparse, fitz, hashlib, json

root = Path(__file__).resolve().parents[1]
dest = root / "docs/guide/img"
dest.mkdir(exist_ok=True, parents=True)
opt = argparse.ArgumentParser(description=__doc__)
opt.add_argument("proof_run", type=Path)
opt.add_argument("--stage", choices=["browser", "vault", "all"], default="all")
a = opt.parse_args()


def save(pic, name):
    pic = pic.convert("RGB")
    pic.save(dest / (name + ".png"), compress_level=8)
    print(name, pic.size)


def crop(group, name, box=None):
    folder = a.proof_run / group
    if not hasattr(crop, group):
        h = hashlib.sha256((root / "ActaNext-Press-AR.html").read_bytes()).hexdigest()
        if json.loads((folder / "results.json").read_text("utf8"))["html"] != h:
            raise ValueError("Run the browser tests on the current build")
        setattr(crop, group, True)
    pic = Image.open(folder / (name + ".png"))
    if box == "modal":
        box = pic.convert("L").point([255 if i > 225 else 0 for i in range(256)]).getbbox()
    if box:
        pic = pic.crop(box)
    save(pic, name)


def pdf(code, num, box, name, scale=2):
    with fitz.open(next((root / "samples" / code).glob("*.pdf"))) as doc:
        pix = doc[num].get_pixmap(
            matrix=fitz.Matrix(scale, scale), clip=fitz.Rect(box) if box else None, alpha=False
        )
        save(Image.frombytes("RGB", (pix.width, pix.height), pix.samples), name)


if a.stage in ["all", "browser"]:
    for n in ["desk", "home-390", "chooser-phone", "export-phone"]:
        crop("browser", n)
    for n in ["source", "proof"]:
        crop("browser", n, "modal")
    crop("browser", "reading", (330, 134, 1125, 476))
    crop("browser", "match", (0, 71, 316, 930))
    pdf("AX03", 0, None, "cover", 1.32)
    pdf("AX05", 2, (24, 49, 572, 318), "reversal")
    pdf("AX06", 0, (27, 330, 570, 536), "article")
if a.stage in ["all", "vault"]:
    for n in ["shelf", "save", "load"]:
        crop("vault", n, "modal")
