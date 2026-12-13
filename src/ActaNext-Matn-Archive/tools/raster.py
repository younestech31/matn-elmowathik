"""Bounded raster-only conversion. For local synthetic originals in a private directory."""

import sys, json, math, warnings, resource
from pathlib import Path
from PIL import Image, ImageOps


def fit(w, h, pdf=False):
    if not (36 <= min(w, h) and max(w, h) <= 6000 and max(w, h) / min(w, h) <= 12):
        raise ValueError("bounds")
    s = min(1800 / max(w, h), 2 if pdf else min(2, max(1, 1250 / max(w, h))))
    return math.floor(w * s + 0.5), math.floor(h * s + 0.5)


def raster(p, out):
    if not p.is_file() or p.is_symlink() or not 40 <= p.stat().st_size <= 4000000:
        raise ValueError("input")
    out.mkdir(mode=0o700)
    sizes = []

    def put(w, h, pix):
        if len(pix) != w * h or min(w, h) < 64 or max(w, h) > 1800:
            raise ValueError("pixels")
        (out / f"{len(sizes)}.gray").write_bytes(pix)
        sizes.append([w, h])

    b = p.read_bytes()
    if b.startswith(b"%PDF-"):
        import fitz

        fitz.TOOLS.mupdf_display_errors(False)
        fitz.TOOLS.mupdf_display_warnings(False)
        with fitz.open(filetype="pdf", stream=b) as doc:
            if doc.needs_pass or doc.is_encrypted or (doc.metadata or {}).get("encryption"):
                raise ValueError("protected")
            if not 1 <= doc.page_count <= 5:
                raise ValueError("pages")
            if doc.embfile_count():
                raise ValueError("protected")
            for page in doc:
                r = page.rect
                w, h = fit(r.width, r.height, True)
                if any(k[2] * k[3] > 12000000 for k in page.get_images()):
                    raise ValueError("bitmap")
                pm = page.get_pixmap(
                    matrix=fitz.Matrix(w / r.width, h / r.height),
                    colorspace=fitz.csGRAY,
                    alpha=False,
                    annots=False,
                )
                put(pm.width, pm.height, pm.samples)
    else:
        Image.MAX_IMAGE_PIXELS = 12000000
        warnings.simplefilter("error", Image.DecompressionBombWarning)
        with Image.open(p, formats=("PNG", "JPEG")) as original:
            if (
                getattr(original, "n_frames", 1) != 1
                or original.width * original.height > 12000000
                or min(original.size) < 80
            ):
                raise ValueError("image")
            v = ImageOps.exif_transpose(original).convert("RGBA")
            w, h = fit(*v.size)
            flat = Image.new("RGB", v.size, "white")
            flat.paste(v, mask=v.getchannel("A"))
            put(w, h, flat.resize((w, h), Image.Resampling.LANCZOS).convert("L").tobytes())
    (out / "sizes.json").write_text(json.dumps(sizes), encoding="ascii")


if __name__ == "__main__":
    try:
        resource.setrlimit(resource.RLIMIT_AS, (460 * 1024**2, 460 * 1024**2))
        resource.setrlimit(resource.RLIMIT_CPU, (15, 16))
        resource.setrlimit(resource.RLIMIT_FSIZE, (6000000, 6000000))
        raster(Path(sys.argv[1]), Path(sys.argv[2]))
    except Exception as e:
        sys.exit("STOP: " + (str(e) if type(e) is ValueError and len(str(e)) < 24 else "decode"))
