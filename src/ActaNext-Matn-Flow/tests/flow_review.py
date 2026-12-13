#!/usr/bin/env python3
"""Real offline review UI, actual journal pairs, changed copies and sandbox fallback."""

from pathlib import Path
from io import BytesIO
from zipfile import ZipFile
import json, sys
from playwright.sync_api import sync_playwright, expect
from flow_browser import need, sha, write, WALL, put

widths = [
    320,
    340,
    358,
    365,
    366,
    390,
    430,
    470,
    471,
    592,
    620,
    621,
    690,
    780,
    781,
    864,
    980,
    981,
    1100,
    1290,
    1440,
    1680,
]
js = """async()=>{
 await document.fonts.ready;
 await new Promise(k=>requestAnimationFrame(()=>requestAnimationFrame(k)));
 const all=q=>[...document.querySelectorAll(q)],vis=e=>e.offsetHeight>0&&e.offsetWidth>0&&getComputedStyle(e).visibility==='visible',tag=e=>e.className||e.nodeName;
 const bad=[];
 if(document.documentElement.dir!=='rtl'||document.documentElement.scrollWidth>innerWidth+1)bad.push(['root']);
 for(const x of all('.app *:not(svg):not(svg *):not(input)').filter(vis)){
 let r=x.getBoundingClientRect();if(x.clientWidth>0&&x.scrollWidth>x.clientWidth+2)bad.push(['x',tag(x),x.scrollWidth,x.clientWidth]);
 if(x.matches('button,nav,.drop,.pane,.tray')&&x.scrollHeight>x.clientHeight+2)bad.push(['y',tag(x),x.scrollHeight,x.clientHeight]);
 if(r.left< -1||r.right>innerWidth+1)bad.push(['edge',tag(x),r.left,r.right]);
 }
 for(const y of all('nav,.mainbar,.frame.lesson,.split,.drop,.resultHead,.entrance,.results,.periodRow,.guide,.thirds,.lesson,.sumline,.referenceRow,.dealList,.metrics,.event summary,.pick,footer').filter(vis)){
  const c=[...y.children].filter(e=>e.getBoundingClientRect().height>0);
  for(const [i,x]of c.entries()) for(const z of c.slice(i+1)){
   const r=x.getBoundingClientRect(),s=z.getBoundingClientRect();if(Math.min(r.right,s.right)-Math.max(r.left,s.left)>2&&Math.min(r.bottom,s.bottom)-Math.max(r.top,s.top)>1.6)bad.push(['overlap',tag(y),tag(x),tag(z)]);
  }
 }
 return bad.slice(0,8)
}"""


class Review:
    def __init__(self, b, html, cap, dest):
        self.b = b
        self.html = html
        self.cap = cap
        self.dest = dest
        dest.mkdir(mode=0o700)
        self.pics = dest / "images"
        self.pics.mkdir()
        (dest / "files").mkdir()
        self.errors = []
        self.external = []
        self.downloads = []
        self.files = {}
        self.groups = []
        self.bad = []
        self.scans = []
        self.ctx = None
        self.device = cap / "device/files"
        self.server = cap / "server/files"
        self.api = cap / "api"

    def start(self, mode="device"):
        if self.ctx:
            self.ctx.close()
        self.ctx = self.b.new_context(
            offline=True,
            accept_downloads=True,
            locale="ar-DZ",
            timezone_id="Africa/Algiers",
            viewport={"width": 1320, "height": 990},
        )
        self.ctx.set_default_timeout(17000)
        if mode == "limited":
            self.ctx.add_init_script(
                "Object.defineProperty(globalThis,'WebAssembly',{value:undefined,configurable:false})"
            )
        p = self.p = self.ctx.new_page()
        p.on("pageerror", lambda e: self.errors.append(str(e)[:210]))
        p.on(
            "console", lambda e: self.errors.append(e.text[:210]) if e.type in ["warning", "error"] else None
        )
        p.on("download", lambda d: self.downloads.append(d.suggested_filename))
        p.on("websocket", lambda e: self.external.append("websocket"))
        p.on(
            "request",
            lambda r: self.external.append("request")
            if r.url.startswith(("http:", "https:", "ws:", "wss:"))
            else None,
        )
        if mode == "opaque":
            p.set_content(WALL)
            put(p, self.html.read_text("utf8"), ".entrance")
            self.f = p.locator("iframe").element_handle().content_frame()
        else:
            need(p.goto(self.html.as_uri()).ok, "load")
            self.f = p.main_frame
        self.l = self.f.locator
        self.l(".entrance").wait_for()
        need(
            "connect-src 'none'"
            in self.l("meta[http-equiv=Content-Security-Policy]").get_attribute("content"),
            "disconnected",
        )

    def shot(self, k):
        self.f.evaluate("document.fonts.ready")
        self.p.screenshot(path=self.pics / (k + ".png"), animations="disabled", full_page=True)

    def scan(self, k):
        print("checking", k, flush=True)
        self.scans.append(k)
        self.p.evaluate("window.scrollTo(0,0)")
        for w in widths:
            self.p.set_viewport_size({"width": w, "height": 855})
            issues = self.p.evaluate(js)
            if issues:
                if not any(e[0] == k for e in self.bad):
                    print("geometry", k, w, issues[:4], flush=True)
                    self.shot("geometry-" + k)
                self.bad.append([k, w, issues])
            if w in [390, 1290] and k in (
                "home",
                "done",
                "stale",
                "two-period",
                "anchors",
                "history",
                "custom",
            ):
                self.shot(k + "-" + str(w))
        self.p.set_viewport_size({"width": 1320, "height": 990})

    def ok(self, q):
        need(not self.errors and not self.external, (self.errors, self.external))
        self.groups.append(q)
        print("reader PASS", len(self.groups), q, flush=True)

    def hit(self, x):
        self.l(x).first.click()

    def mark(self, state="match"):
        self.l("[data-state=" + state + "]").wait_for()

    def demo(self, k):
        self.hit("[data-demo=" + k + "]")
        self.mark("stale" if k == "stale" else "match")

    def tab(self, k):
        self.hit("[data-page=" + k + "]")
        self.l("[data-panel=" + k + "]").wait_for()

    def reset(self):
        self.hit(".again")
        self.l(".entrance").wait_for()
        expect(self.l("input[type=file]")).to_have_value("")
        expect(self.l(".resultHead,.pin,.pick,.error")).to_have_count(0)

    def give(self, files):
        self.l("input[type=file]").set_input_files(files)

    def load(self, files):
        self.give(files)
        self.hit(".run")
        self.mark()

    def reject(self, files, txt):
        self.give(files)
        self.hit(".run")
        expect(self.l(".error")).to_contain_text(txt)
        expect(self.l(".resultHead,.result-btn")).to_have_count(0)
        self.hit(".clear")

    def get(self, label, btn):
        with self.p.expect_download() as d:
            self.hit(btn)
        f = d.value
        buf = f.path().read_bytes()
        need(buf and f.suggested_filename.startswith("ActaNext-Flow-"), "Filename")
        self.files[label] = dict(sha256=sha(buf), label=f.suggested_filename, bytes=len(buf))
        (self.dest / "files" / label).write_bytes(buf)
        return buf

    def run(self):
        self.start()
        self.scan("home")
        self.hit(".help")
        self.scan("help")
        self.hit(".help")
        self.ok("Local-only shell, three exercises, keyboard-accessible guide and picker")
        self.demo("done")
        expect(self.l("[data-fund=total] bdi")).to_have_text("347 325,00")
        expect(self.l(".referenceRow")).to_have_count(5)
        self.scan("done")
        self.tab("log")
        expect(self.l(".event")).to_have_count(21)
        self.hit(".event summary")
        self.scan("history")
        self.l(".filter input").fill("استكمال")
        expect(self.l(".event")).to_have_count(1)
        self.ok("Original 21-step example, amounts and references; find one historical reason")
        self.tab("files")
        expect(self.l("[data-copy]")).to_have_count(7)
        self.hit("[data-copy=xlsx] summary")
        self.scan("copies")
        self.tab("pins")
        expect(self.l(".pin-note").first).to_have_attribute("data-checked", "absent")
        self.l("#pin-last").fill("0" * 64)
        self.mark("conflict")
        expect(self.l(".result-btn")).to_be_disabled()
        self.scan("conflict")
        pins = json.loads((self.cap / "anchors.json").read_text())
        want = pins["files"]["device-case"] | {"period": pins["periods"]["device-fiscal"]}
        for k, h in want.items():
            expect(self.l("[data-digest=" + k + "]")).to_have_text(h)
            self.l("#pin-" + k).fill(h.upper())
            self.mark()
            if k == "cash":
                expect(self.l(".pin-note").first).to_have_attribute("data-checked", "partial")
        expect(self.l(".pin-note").first).to_have_attribute("data-checked", "all")
        self.scan("anchors")
        v = json.loads(self.get("done.json", ".result-btn"))
        need(
            v["additionalComparison"] == dict(state="all", keys=list(want))
            and v["journals"][0]["workSheetCompared"]
            and not v["signatureVerified"]
            and not v["pdfaChecked"]
            and v["source"] == "embedded-training-done"
            and len(v["inputs"]) == 7,
            "Report",
        )
        self.ok("Absent, partial, incorrect and complete pins; differing input suppresses report")
        with ZipFile(BytesIO(self.get("inputs.zip", ".get"))) as z:
            need(
                len(z.namelist()) == 7
                and all("/" not in n and z.read(n) == (self.device / n).read_bytes() for n in z.namelist()),
                "Published exercise",
            )
        self.ok("Sample bundle contains exactly seven issued training inputs, not substitutes")
        self.reset()
        self.demo("stale")
        expect(self.l("[data-fund=outstanding] bdi")).to_have_text("347 325,00")
        expect(self.l(".referenceRow,[data-page=period]")).to_have_count(0)
        self.scan("stale")
        x = json.loads(self.get("stale.json", ".result-btn"))
        need(x["journals"][0]["drift"] and x["journals"][0]["financialPrefixes"] == 2, "After reversal")
        self.ok("Financial reversal: both prefixes replay, previous work paper no longer current")
        self.reset()
        self.demo("two")
        self.hit('[data-deal="1"]')
        expect(self.l(".reference")).to_contain_text("مؤرشف")
        expect(self.l(".metrics strong").first).to_have_text("9")
        self.tab("log")
        expect(self.l(".event")).to_have_count(9)
        self.hit('[data-deal="0"]')
        expect(self.l(".event")).to_have_count(21)
        self.tab("period")
        expect(self.l("[data-amount=total] bdi")).to_have_text("663 625,00")
        expect(self.l(".periodRow")).to_have_count(2)
        self.scan("two-period")
        self.tab("pins")
        expect(self.l(".pin input")).to_have_count(1)
        self.scan("two-anchors")
        self.ok("Combined period covers 0002 and archived 0015; no duplication by publication channel")
        self.reset()
        d = self.device
        a = self.api
        s = self.server
        originals = [d / "case.json", d / "case-axf.json"]
        copies = [d / f"{k}.{t}" for k in ["refs", "work"] for t in ["pdf", "txt", "docx", "zip"]]
        period = [d / f"period-publication.{t}" for t in ["xlsx", "json", "csv"]]
        sheet = d / "case-sheet.json"
        self.give(originals)
        self.give([sheet, *copies, *period])
        expect(self.l(".pick")).to_have_count(14)
        self.scan("custom")
        self.hit(".run")
        self.mark()
        self.tab("period")
        expect(self.l(".periodRow")).to_have_count(3)
        expect(self.l("[data-amount]")).to_have_count(0)
        self.tab("files")
        expect(self.l(".input-proof")).to_have_count(14)
        proof = json.loads(self.get("chosen.json", ".result-btn"))
        need(
            proof["source"] == "user-selected"
            and proof["additionalComparison"] == dict(state="absent", keys=[])
            and sorted(x["sha256"] for x in proof["inputs"])
            == sorted(sha(p.read_bytes()) for p in originals + copies + period + [sheet]),
            "Custom output",
        )
        self.ok(
            "Selected batch: both original print ZIPs, separate PDF/Word/text, source pair, sheet and publication JSON/CSV/Excel"
        )
        self.reset()
        self.load(
            [s / "case-axf.json", s / "case.json", s / "work.pdf", s / "refs.zip", s / "case-sheet.json"]
        )
        self.tab("files")
        expect(self.l(".input-proof")).to_have_count(5)
        self.ok("Distinct server projection and rendering match their own originals")
        self.reset()
        self.load(
            [
                a / (n + ".json")
                for n in [
                    "multi",
                    "new-sale-axf",
                    "multi-axf",
                    "new-sale",
                    "multi-sheet",
                    "new-sale-sheet",
                    "two-period",
                ]
            ]
        )
        self.tab("period")
        expect(self.l("[data-amount=price] bdi")).to_have_text("17 850 000,00")
        self.ok("Unordered pairs and both corresponding worksheets reconstruct the exact combined period")
        self.reset()
        self.reject(originals[:1], "زوجًا")
        self.reject(originals + [originals[0]], "مكرّر")
        self.reject([originals[0], s / "case-axf.json"], "معرّف")
        self.reject([originals[0], d / "drift-axf.json"], "تاريخ المتابعة")
        self.reject(originals + [s / "case-sheet.json"], "رأس السجل")
        self.ok("Missing, duplicate, cross-installation, older and mismatched paper rejected")
        self.reject([a / "multi.json", a / "multi-axf.json", a / "two-period.json"], "الكشف")
        self.reject(originals + [period[2]], "كشف الفترة")
        self.reject(originals + [period[1], d / "period-fiscal.xlsx"], "Excel")
        self.reject([d / "drift.json", d / "drift-axf.json", d / "work.pdf"], "سارية")
        self.ok(
            "No partial period success, no CSV without its source, no substituted spreadsheet or post-reversal PDF"
        )
        custom = lambda n, b: dict(name=n, mimeType="application/octet-stream", buffer=b)
        for suffix in ["docx", "pdf", "txt", "zip"]:
            v = bytearray((d / ("work." + suffix)).read_bytes())
            v[len(v) // 2] ^= 1
            self.give(originals)
            self.give(custom("changed." + suffix, bytes(v)))
            self.hit(".run")
            expect(self.l(".error")).to_contain_text("لا تطابق")
            self.hit(".clear")
        self.ok(
            "One-byte modifications rejected for all four print formats without opening the offered files"
        )
        self.give(custom("empty.json", b""))
        expect(self.l(".error")).to_contain_text("فارغ")
        self.give(custom("other.exe", b"not a file"))
        expect(self.l(".error")).to_contain_text("التعليمات")
        self.give(custom("X" * 160 + ".json", b"{}\n"))
        self.hit(".run")
        expect(self.l(".error")).to_contain_text("المتابعة المدعومة")
        self.scan("error")
        self.hit(".remove")
        self.give(custom("bad.json", b'{"t":0,"t":1}'))
        self.hit(".run")
        expect(self.l(".error")).to_contain_text("الأصلي")
        self.hit(".clear")
        self.ok(
            "Empty or unexpected files, very long label, invalid JSON profile and duplicate key fail closed"
        )
        self.start("limited")
        self.demo("done")
        self.reset()
        self.load(originals + [d / "work.docx", d / "refs.txt"])
        self.reset()
        self.reject(originals + [d / "work.pdf"], "تنضيد")
        self.ok("Without WebAssembly, no false PDF match; journal, table, text and Word checks remain usable")
        self.start("opaque")
        self.demo("two")
        self.tab("period")
        expect(self.l("[data-amount=total] bdi")).to_have_text("663 625,00")
        self.reset()
        self.demo("done")
        self.mark()
        self.ok("Sandbox without origin or storage: two examples run without a network, dialog or download")
        need(
            len(self.downloads) == len(self.files) == 4 and not self.errors and not self.external,
            (self.errors, self.external),
        )
        write(
            self.dest / "geometry.json",
            dict(widths=widths, states=self.scans, bad=self.bad, checks=len(widths) * len(self.scans)),
        )
        need(not self.bad, ("geometry", len(self.bad)))
        write(
            self.dest / "result.json",
            dict(
                trainingOnly=True,
                mode="reader",
                browser=self.b.version,
                groups=self.groups,
                passed=len(self.groups),
                files=self.files,
                downloads=len(self.downloads),
                errors=self.errors,
                external=self.external,
                html=sha(self.html.read_bytes()),
            ),
        )
        print("PASS reader", len(self.groups), "layouts", len(widths) * len(self.scans), flush=True)


if __name__ == "__main__":
    with sync_playwright() as w:
        b = w.chromium.launch(args=["--disable-dev-shm-usage"])
        test = Review(b, *[Path(f).resolve() for f in sys.argv[1:]])
        try:
            test.run()
        except Exception:
            print("Issues", test.errors, test.external)
            print(test.l("body").inner_text()[:500])
            test.shot("failed")
            raise
        finally:
            b.close()
