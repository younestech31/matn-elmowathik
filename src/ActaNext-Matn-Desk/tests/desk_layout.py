"""Geometry of the actual Desk bridge, not screenshots scaled after the fact."""

from pathlib import Path
from playwright.sync_api import sync_playwright, expect
import sys
import json

ROOT = Path(__file__).resolve().parents[1]
ART = Path(sys.argv[1]).resolve()
WIDTHS = [
    320,
    342,
    360,
    375,
    390,
    404,
    430,
    480,
    515,
    552,
    560,
    600,
    679,
    680,
    700,
    701,
    734,
    768,
    820,
    841,
    880,
    920,
    960,
    972,
    1024,
    1100,
    1140,
    1160,
    1240,
    1320,
    1440,
    1680,
]
JS = """async()=>{
  await document.fonts.ready;
  await new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)));
  const rooms=!!document.querySelector('.toolroom[open]');
  const inner=window!==parent;
  const info=[];
  const name=el=>el.className||el.nodeName;
  const q=sel=>[...document.querySelectorAll(sel)];
  const vis=el=>{const r=el.getBoundingClientRect();return r.width>1&&r.height>1&&getComputedStyle(el).visibility==='visible'};
  const clip=inner?'.studio,.workspace,.top,.stage,.toolbar,.mobile-title,.mobile-export,.pager,.dialog-inner,.v-form,.v-counts,.panel,.proof,.anchor, .feedback,.tick,.wrap, .head, .comparison,.inside,.desk, .alone,.file-pick,.bar,.intro,.opened-name,.primary,.save,.print,.actions,.v-title,.v-commit,.v-danger,.shelf-btn,.v-row, .v-hero,.v-action':rooms?'.room-bar,.room-tabs,.held,.room-edge,.room-bar button,.room-body, .room-body iframe,.room-serialized,.room-wait,.room-wait .btn, .room-help,.room-help button,.other-selection,.other-selection button':'.documentbar,.documentbar button,.documentbar .actions,.document-identity,.document-identity h1,.book-title,.book-title .actions,.book-title button,.comparison,.comparison button,.dialog, .dialog button,.money-paper,.finance-book .panel,.register-summary,.register-filters,.dialog footer,.desk-version';
  for(const a of q(clip).filter(vis)){
    const u=a.getBoundingClientRect();
    if(u.left< -1||u.right>innerWidth+1||a.scrollWidth>a.clientWidth+2)info.push(['horizontal',name(a),Math.round(u.left),Math.round(u.right),a.scrollWidth,a.clientWidth]);
    if((a.matches('button, .room-bar, .room-body, .room-body iframe')&&a.scrollHeight>a.clientHeight+2)||(rooms&&u.bottom>innerHeight+1))info.push(['vertical',name(a),a.scrollHeight,a.clientHeight,Math.round(u.bottom)]);
  }
  const groups=inner?'.top,.toolbar,.mobile-export,.tray-title,.dialog-actions,.v-actions,.actions,.bar':rooms?'.room-bar,.room-tabs,.room-edge,.other-selection':'.book-title,.documentbar,.documentbar .actions,.document-identity,.book-title .actions,.comparison .actions,.dialog footer,.register-filters';
  for(const a of q(groups).filter(vis)){
    const list=[...a.children].filter(vis);
    for(const [i,el] of list.entries())for(const sib of list.slice(i+1)){
      const u=el.getBoundingClientRect(),v=sib.getBoundingClientRect();
      if(Math.min(u.right,v.right)>Math.max(u.left,v.left)+1&&Math.min(u.bottom,v.bottom)>Math.max(u.top,v.top)+1)info.push(['overlap',name(a),name(el),name(sib)]);
    }
  }
  if(document.documentElement.scrollWidth>innerWidth+1)info.push(['document',document.documentElement.scrollWidth]);
  if(rooms&&q('.room-body iframe').filter(vis).length!==1) info.push(['frame count']);
  return info;
}"""


def need(v, msg):
    if not v:
        raise ValueError(msg)


def go():
    tests = {}
    errors = []
    bad = []
    network = []
    count = 0

    def group(key, app=None):
        nonlocal count
        print("geometry", key, flush=True)
        tests[key] = []
        f = None
        if app:
            f = find_ui(f"iframe[data-app={app}]").element_handle().content_frame()
            need(f is not None, "frame")
            find_ui(".room-wait").wait_for(state="detached")
        for width in WIDTHS:
            p.set_viewport_size({"width": width, "height": 832 if width > 650 else 767})
            issues = p.evaluate(JS)
            if f:
                issues += f.evaluate(JS)
            if issues:
                if not any(x[0] == key for x in bad):
                    print(key, width, issues[:5], flush=True)
                    p.screenshot(path=ART / (key + "-bad.png"), animations="disabled")
                bad.append([key, width, issues])
            if width == 390 and key in (
                "card",
                "single",
                "compare",
                "draft",
                "info",
                "versions",
                "changed",
                "blocked",
                "slip",
                "resume",
            ):
                p.screenshot(path=ART / (key + "-phone.png"), animations="disabled")
            tests[key].append(width)
            count += 1
        p.set_viewport_size({"width": 1400, "height": 928})
        if f:
            f.evaluate(JS)

    def click(q):
        find_ui(q).first.click()

    def wait():
        find_ui(".toolroom[open]").wait_for()
        find_ui(".room-wait").wait_for(state="detached")
        expect(find_ui(".room-body iframe:visible")).to_have_count(1)

    def back():
        click(".room-back")
        find_ui(".toolroom[open]").wait_for(state="detached")

    def close():
        click(".dialog>header .iconbtn")
        find_ui(".veil").wait_for(state="detached")

    def tab(t):
        click("[data-tab=" + t + "]")
        find_ui("[data-tab=" + t + "].on").wait_for()

    with sync_playwright() as w:
        br = w.chromium.launch(args=["--disable-dev-shm-usage"])
        p = br.new_page(
            offline=True,
            timezone_id="Africa/Algiers",
            locale="ar-DZ",
            viewport={"width": 1400, "height": 928},
        )
        p.set_default_timeout(26000)
        expect.set_options(timeout=26000)
        find_ui = p.locator
        p.on("pageerror", lambda err: errors.append(str(err)))
        p.on(
            "console",
            lambda m: errors.append(m.text[:180]) if m.type in ["warning", "error"] else None,
        )
        p.on(
            "request",
            lambda r: network.append(r.resource_type)
            if r.url.startswith(("http:", "https:", "ws:", "wss:"))
            else None,
        )
        try:
            p.goto((ROOT.parent / "ActaNext-Desk-AR.html").as_uri())
            find_ui(".receipt-row").first.wait_for()
            click(".due-item")
            find_ui(".desk-finance").wait_for()
            group("card")
            click(".view-slip")
            find_ui(".money-paper").wait_for()
            group("slip")
            click(".desk-slip")
            wait()
            group("single", "press")
            click(".room-info")
            group("info", "press")
            click(".room-info")
            press = find_ui("[data-app=press]").element_handle().content_frame()
            press.locator(".history select").select_option("card:2")
            find_ui(".other-selection").wait_for()
            group("changed", "press")
            click(".other-selection button")
            wait()
            click("[data-tool=check]")
            wait()
            group("compare", "check")
            back()
            click(".back-funds")
            click(".to-register")
            find_ui(".reg-slip").first.wait_for()
            group("period")
            click(".reg-slip")
            find_ui(".desk-slip").wait_for()
            group("period-entry")
            click(".desk-slip")
            wait()
            group("period-check", "check")
            back()
            find_ui(".reg-slip").first.wait_for()
            close()
            click(".start-quote")
            click('[data-choice$="-0014"]')
            find_ui(".commit-money").wait_for()
            close()
            find_ui(".quote-total").wait_for()
            group("estimate")
            click(".desk-finance")
            wait()
            group("blocked", "check")
            back()
            tab("edit")
            find_ui("#f-price").wait_for()
            group("draft")
            click(".desk-draft")
            wait()
            group("word", "press")
            press = find_ui("[data-app=press]").element_handle().content_frame()
            press.locator(".shelf-btn").click()
            press.locator(".v-add").click()
            press.locator(".v-form").wait_for()
            group("store", "press")
            press.locator(".choose-office").select_option("oran")
            press.locator(".v-commit").click()
            press.locator(".v-row").wait_for()
            press.locator(".close-dialog").click()
            find_ui(".held").wait_for()
            group("resume", "press")
            click(".room-info")
            click(".finish-room")
            group("clear", "press")
            click(".room-warning .danger")
            find_ui(".toolroom[open]").wait_for(state="detached")
            tab("versions")
            find_ui(".desk-version").wait_for()
            group("versions")
            out = {
                "browser": br.version,
                "widths": WIDTHS,
                "states": tests,
                "total": count,
                "issues": bad,
                "unexpectedRequests": network,
                "errors": errors,
            }
            (ART / "geometry.json").write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n")
            need(
                not (bad or network or errors),
                ("issues", len(bad), network, errors[:3]),
            )
            print("LAYOUT PASS", len(tests), len(WIDTHS), count, flush=True)
        except Exception:
            p.screenshot(path=ART / "interrupted.png")
            print("errors", errors[:4], flush=True)
            raise
        finally:
            br.close()


if __name__ == "__main__":
    ART.mkdir(mode=0o700)
    go()
