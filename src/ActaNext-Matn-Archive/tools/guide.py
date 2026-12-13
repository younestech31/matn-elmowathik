#!/usr/bin/env python3
"""Renders the editable local Arabic guide with interactive contents. Requires Playwright Chromium."""

from pathlib import Path
import argparse
from playwright.sync_api import sync_playwright

root = Path(__file__).resolve().parents[1]


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--draft", action="store_true", help="Render even if bottom clearance fails.")
    o = ap.parse_args()
    if o.out.exists() or o.out.is_symlink():
        raise ValueError("Choose a new output file")
    with sync_playwright() as w:
        b = w.chromium.launch(args=["--disable-dev-shm-usage"])
        p = b.new_page(offline=True, locale="ar-DZ", timezone_id="Africa/Algiers")
        issues = []
        p.on("pageerror", lambda e: issues.append(str(e)))
        p.on(
            "request",
            lambda r: issues.append("External resource") if not r.url.startswith("file:") else None,
        )
        p.emulate_media(media="print")
        p.goto((root / "docs/guide/Guide-AR.html").as_uri(), wait_until="networkidle")
        p.evaluate("document.fonts.ready")
        if issues or not p.evaluate("[...document.images].every(im=>im.complete&&im.naturalWidth)"):
            raise RuntimeError("Guide assets failed " + str(issues))
        gaps = p.locator(".sheet").evaluate_all(
            """items=>items.map(el=>{let footer=el.querySelector('footer').getBoundingClientRect(),rest=[...el.children].filter(x=>x.tagName!=='FOOTER');return Math.round(footer.top-Math.max(...rest.map(c=>c.getBoundingClientRect().bottom)))})"""
        )
        wide = p.locator(
            ".sheet, pre, .box, .step, .stripe, .data, .mono, .row, td, th, .step>div, .data, .hero>div, .hero p, .hero h1, .chapters, .metricbar, figcaption, .inset"
        ).evaluate_all(
            'els=>els.filter(x=>x.scrollWidth>x.clientWidth+1).map(x=>[x.closest(".sheet").id,x.className,x.scrollWidth-x.clientWidth])'
        )
        print("Clearance (CSS px):", gaps, "width problems:", wide)
        if not o.draft and (len(gaps) != 15 or min(gaps) < 14 or wide):
            raise RuntimeError("Guide reflow: check fonts and overflow")
        panels = p.evaluate(
            "()=>{const x=[...document.querySelectorAll('a')];return {links:x.length,wrong:x.some(a=>!a.hash||!document.getElementById(a.hash.slice(1))),images:document.images.length,pages:document.querySelectorAll('.sheet').length}}"
        )
        print(panels)
        if panels["wrong"] or panels["links"] < 28 or panels["images"] < 24:
            raise RuntimeError("Guide index or assets")
        p.pdf(path=o.out, prefer_css_page_size=True, print_background=True, outline=True, tagged=True)
        b.close()


if __name__ == "__main__":
    main()
