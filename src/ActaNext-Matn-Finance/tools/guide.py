"""Re-render the editable Arabic guide using local fonts and captured sample screens."""

from pathlib import Path
from playwright.sync_api import sync_playwright

root = Path(__file__).resolve().parents[1]
with sync_playwright() as w:
    b = w.chromium.launch(args=["--no-sandbox"])
    p = b.new_page()
    p.emulate_media(media="print")
    bad = []
    p.on("pageerror", lambda e: bad.append(str(e)))
    p.goto((root / "docs/guide/Guide-AR.html").as_uri(), wait_until="networkidle")
    p.evaluate("document.fonts.ready")
    assert not bad and p.evaluate("[...document.images].every(x=>x.complete&&x.naturalWidth)")
    gaps = p.locator(".sheet").evaluate_all(
        """els=>els.map(el=>{let t=el.querySelector('footer').getBoundingClientRect().top;return Math.round(t-Math.max(...[...el.children].filter(c=>c.tagName!=='FOOTER').map(x=>x.getBoundingClientRect().bottom)))})"""
    )
    print("Bottom clearances (CSS px)", gaps)
    p.pdf(
        path=root / "docs/ActaNext-Finance-Guide-AR.pdf",
        prefer_css_page_size=True,
        print_background=True,
        outline=True,
        tagged=True,
    )
    b.close()
    assert len(gaps) == 17 and min(gaps) > 7
