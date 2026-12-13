#!/usr/bin/env python3
"""Real Chromium, disposable local test offices only. Never run against the demo."""

from pathlib import Path
from urllib.parse import urlparse
from hashlib import sha256
from zipfile import ZipFile
from io import BytesIO, StringIO
from datetime import date, timedelta
from playwright.sync_api import sync_playwright, expect
import csv, json, os, sys
from flow_frame import put

ROOT = Path(__file__).resolve().parents[1]
HTML = ROOT.parent / "ActaNext-Flow-AR.html"
WALL = '<style>html,body{margin:0;height:100%}iframe{width:100%;height:100%;border:0}</style><iframe id="view" sandbox="allow-scripts"></iframe>'
TIME = 18000
expect.set_options(timeout=TIME)


def need(q, why):
    if not q:
        raise ValueError(why)


def sha(data):
    return sha256(data).hexdigest()


def semantic(v):
    return sha(json.dumps(v, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf8"))


def write(f, obj):
    with f.open("x", encoding="utf8") as z:
        z.write(json.dumps(obj, ensure_ascii=False, indent=2) + "\n")


def base(mode):
    if mode not in ("server", "edge"):
        return HTML.as_uri()
    url = os.environ["AX_BROWSER_URL"]
    d = urlparse(url)
    need(
        d.scheme == "http"
        and d.hostname == "127.0.0.1"
        and d.port
        and d.path == "/"
        and not any([d.username, d.password, d.query, d.fragment])
        and os.environ["AX_DEMO"] == "1"
        and os.environ["AX_ALLOW_FILES"] == "0"
        and os.environ["AX_PG_DATABASE"] == "ax_" + mode + "_qa",
        "Disposable local QA lab required",
    )
    return url


class App:
    def __init__(self, b, mode, out):
        self.out = out
        out.mkdir(mode=0o700)
        self.files = out / "files"
        self.pics = out / "images"
        self.files.mkdir()
        self.pics.mkdir()
        self.mode = mode
        self.base = base(mode)
        self.b = b
        self.online = mode in ("server", "edge")
        self.ctx = b.new_context(
            locale="ar-DZ",
            timezone_id="Africa/Algiers",
            accept_downloads=True,
            offline=not self.online,
            viewport={"width": 1400, "height": 960},
        )
        if mode == "limited":
            self.ctx.add_init_script(
                "Object.defineProperty(globalThis,'WebAssembly',{value:undefined,configurable:false})"
            )
        self.ctx.set_default_timeout(TIME)
        self.p = self.ctx.new_page()
        self.groups = []
        self.errors = []
        self.foreign = []
        self.observed = 0
        self.saved = {}
        self.http = []
        self.shots = []
        self.monitor(self.p)
        self.seq = 0

    def monitor(self, page):
        def resource(req):
            addr = urlparse(req.url)
            if addr.scheme in ("http", "https", "ws", "wss") and (
                not self.online
                or addr.netloc != urlparse(self.base).netloc
                or req.frame.parent_frame is not None
                and req.resource_type != "document"
            ):
                self.foreign.append("network")

        def console(m):
            if m.type in ("warning", "error") and not (
                self.mode == "edge" and m.text.startswith("Failed to load resource:")
            ):
                self.errors.append(m.text[:240])

        page.on("pageerror", lambda e: self.errors.append(str(e)[:240]))
        page.on("console", console)
        page.on("websocket", lambda e: self.foreign.append("socket"))
        page.on("request", resource)
        page.on("response", lambda r: self.http.append(r.status) if r.status >= 400 else None)
        page.on("download", self.observe)

    def observe(self, _):
        self.observed += 1

    def start(self):
        if self.mode == "preview":
            self.p.set_content(WALL)
            put(self.p, HTML.read_text("utf8"))
            self.f = self.p.locator("#view").element_handle().content_frame()
        else:
            response = self.p.goto(self.base)
            need(response.ok, "load")
            self.f = self.p.main_frame
            if self.online:
                need("script-src 'self'" in response.headers["content-security-policy"], "server policy")
        self.l = self.f.locator
        if not self.online:
            need(
                "connect-src 'none'"
                in self.l("meta[http-equiv=Content-Security-Policy]").get_attribute("content"),
                "device policy",
            )
        self.board()
        self.origin = self.f.url
        self.reference = self.l("[data-state=ready]").first.get_attribute("data-case")
        need(self.reference.endswith("0002"), "seed")
        expect(self.l(".fl-stats .fl-qty")).to_contain_text("11")
        self.ok("Assigned contracts, training notice and correct delivery policy")

    def wait(self):
        self.l(".loadingline,main[inert],.veil").first.wait_for(state="detached")

    def c(self, x):
        self.l(x).first.click()

    def board(self):
        self.l(".fl-board").wait_for(timeout=38000)
        self.wait()

    def open(self):
        self.c(".fl-open-best")
        self.docket(0, "ready")

    def docket(self, n=None, stage=None):
        if n is not None:
            self.seq = n
        self.l(f'.fl-docket[data-seq="{self.seq}"]' + (f'[data-state="{stage}"]' if stage else "")).wait_for()
        self.wait()

    def switch(self, role, office="oran", record=True):
        self.c(".account-trigger")
        self.c(".profmenu button")
        self.l(".dialog .segmented button").nth(1 if office == "tlemcen" else 0).click()
        self.c(f'[data-login="{office}.{role}"]')
        self.wait()
        if record:
            self.docket()

    def shot(self, key, full=False, focus=None):
        if self.mode not in ("device", "server", "layout", "preview", "edge", "limited"):
            return
        self.f.evaluate("document.fonts.ready")
        self.p.wait_for_timeout(85)
        if focus:
            self.l(focus).first.screenshot(path=self.pics / (key + ".png"), animations="disabled")
        else:
            self.p.screenshot(path=self.pics / (key + ".png"), animations="disabled", full_page=full)
        self.shots.append(key)

    def ok(self, text):
        need(
            not self.errors and not self.foreign and (self.mode == "edge" or not self.http),
            (self.errors, self.foreign, self.http),
        )
        need(self.observed == len(self.saved), ("downloads", self.observed, len(self.saved)))
        self.groups.append(text)
        print(self.mode, "PASS", len(self.groups), text, flush=True)

    def getfile(self, sel, name):
        with self.p.expect_download(timeout=26000) as ev:
            self.c(sel)
        x = ev.value
        need(
            not x.failure() and Path(x.suggested_filename).suffix == Path(name).suffix,
            (name, x.suggested_filename),
        )
        raw = x.path().read_bytes()
        x.delete()
        need(raw and name not in self.saved, "download conflict")
        self.saved[name] = {"sha256": sha(raw), "bytes": len(raw), "label": x.suggested_filename}
        (self.files / name).write_bytes(raw)
        self.wait()
        return raw

    def jsonfile(self, label, stem):
        raw = self.getfile(f"[data-export={label}]", stem + ".json")
        x = json.loads(raw)
        need(raw == (json.dumps(x, ensure_ascii=False, indent=2) + "\n").encode("utf8"), "reversible file")
        return x

    def do(self, action, reason="", suggest=True, check=True):
        self.l(f".fl-act[data-do={action}]").wait_for()
        if reason:
            self.l("[name=reason]").fill(reason)
        if suggest and action in ("file", "record", "draft"):
            self.c(".fl-suggest")
        if action in ("draft", "verify", "open") and check:
            self.l("[name=checked]").check()
        self.c(".fl-commit")
        if action in ("verify", "withdraw"):
            self.c(".dialog footer " + (".solid" if action == "verify" else ".danger"))
        self.docket(self.seq + 1)

    def arrive(self):
        self.shot("board")
        self.c(".fl-intro")
        expect(self.l(".fl-help")).to_contain_text("0002")
        self.c(".dialog footer button")
        self.wait()
        self.c("[data-filter=archived]")
        expect(self.l(".fl-row")).to_have_count(1)
        self.c("[data-filter=active]")
        self.c(".fl-next")
        expect(self.l(".fl-row")).to_have_count(4)
        self.c("[data-phase=ready]")
        expect(self.l(".fl-row")).to_have_count(1)
        self.c("[data-phase=ready]")
        self.c("[data-filter=mine]")
        expect(self.l(".fl-row")).to_have_count(1)
        self.c("[data-filter=active]")
        self.l(".fl-search input").fill("0005")
        expect(self.l(".fl-row")).to_have_count(1)
        self.c(".fl-row")
        self.docket(0, "blocked")
        expect(self.l(".fl-commit")).to_have_count(0)
        expect(self.l("div.fl-blocked")).to_contain_text("حسم المعلّق")
        self.shot("blocked")
        self.c(".fl-cash")
        self.l(".book-body").wait_for()
        expect(self.l(".go-flow")).to_be_enabled()
        self.c(".go-flow")
        self.docket(0, "blocked")
        self.c(".fl-back")
        self.board()
        self.ok(
            "Guide, pagination, phase and role filters, search; blocked 0005 opens its ledger and round-trips"
        )
        self.open()
        expect(self.l("[name=chahr]")).to_be_disabled()
        self.c(".fl-commit")
        expect(self.l(".fl-error")).to_contain_text("التأكيد")
        self.l("[name=press]").check()
        self.l("[name=nrg]").check()
        self.c(".fl-back")
        self.c(".dialog footer .plain")
        self.wait()
        expect(self.l("[name=press]")).to_be_checked()
        self.c(".reload")
        self.c(".dialog footer .plain")
        self.wait()
        expect(self.l("[name=nrg]")).to_be_checked()
        self.today = self.l("[name=due]").input_value()
        self.l("[name=due]").fill(str(date.fromisoformat(self.today) - timedelta(days=1)))
        self.c(".fl-commit")
        expect(self.l(".fl-error")).to_contain_text("366")
        self.l("[name=due]").fill(self.today)
        self.shot("open")
        self.do("open")
        self.ok(
            "Manual date and consent checks, required chahr; cancelled leave and reload preserve unsaved choices"
        )
        self.c(".bell")
        self.l(".flow-bell-hit").first.wait_for()
        expect(self.l(".flow-bell")).to_contain_text(self.reference)
        self.c(".flow-bell-hit")
        self.docket(1, "registration")
        self.c(".fl-back")
        self.board()
        self.c("[data-filter=due]")
        expect(self.l(".fl-row")).to_have_count(1)
        self.c(".fl-agenda-item")
        self.docket()
        self.ok(
            "Role-specific reminders appear on the bell and the dated agenda and navigate back to the assigned contract"
        )
        self.c(".fl-suggest")
        d = self.l("[name=sim]").input_value()
        self.l("[name=sim]").fill("REAL-42")
        self.c(".fl-commit")
        expect(self.l(".fl-error")).to_contain_text("SIM")
        self.c(".fl-suggest")
        self.shot("deposit")
        self.do("file", suggest=False)
        self.c("[data-do-choice=returned]")
        self.c(".fl-commit")
        expect(self.l(".fl-error")).to_contain_text("سبب")
        self.do("returned", "استكمال رقم فهرس التدريب")
        expect(self.l(".fl-letter")).to_contain_text("استكمال")
        self.c(".fl-suggest")
        self.l("[name=sim]").fill(d)
        self.c(".fl-commit")
        expect(self.l(".fl-error")).to_contain_text("محجوز")
        self.shot("return")
        self.do("file")
        self.ok(
            "Invalid syntax, blank return reason and reuse rejected; the earlier deposit is retained on retry"
        )
        self.c(".fl-suggest")
        self.l("[name=index]").fill("0/1")
        self.c(".fl-commit")
        expect(self.l(".fl-error")).to_contain_text("الفهرس")
        self.l("[name=index]").fill("١٢/٦")
        self.do("record", suggest=False)
        expect(self.l(".fl-items")).to_contain_text("12/6")
        expect(self.l(".fl-commit")).to_have_count(0)
        self.switch("reviewer")
        self.shot("review")
        self.c("[data-do-choice=correct]")
        self.do("correct", "أعد التحقق من رقم الفهرس")
        self.switch("writer")
        self.docket(6)
        self.c(".fl-suggest")
        self.l("[name=index]").fill("12/9")
        self.do("record", suggest=False)
        self.switch("reviewer")
        self.l("[name=checked]").check()
        self.c(".fl-commit")
        self.c(".dialog footer .plain")
        self.docket()
        expect(self.l("[name=checked]")).to_be_checked()
        self.do("verify")
        self.docket(8, "publication")
        expect(self.l(".fl-wayitem")).to_have_count(5)
        self.ok(
            "Arabic digits, index validation, reviewer correction, new record and cancellable independent confirmation"
        )

    def multi(self):
        self.switch("writer2")
        expect(self.l(".fl-play")).to_have_attribute("data-track-current", "chahr")
        self.c(".fl-suggest")
        value = self.l("[name=sim]").input_value()
        self.c("[data-track=nrg]")
        self.c(".dialog footer .plain")
        self.wait()
        expect(self.l("[name=sim]")).to_have_value(value)
        self.c("[data-track=nrg]")
        self.c(".dialog footer .danger")
        self.wait()
        expect(self.l("[name=sim]")).to_have_value("")
        self.c("[data-track=chahr]")
        self.shot("parallel")
        for k in ["chahr", "nrg", "press"]:
            self.c("[data-track=" + k + "]")
            self.do("file")
            expect(self.l(".fl-play")).to_have_attribute("data-track-current", k)
            self.do("record")
            expect(self.l("[data-track=fiscal]")).to_be_disabled()
        self.docket(14)
        expect(self.l("[data-export=refs-docx]")).to_have_count(0)
        self.ok("Writer 2: channel-switch draft guard and parallel deposits without enabling early output")
        self.switch("reviewer")
        for i, k in enumerate(["chahr", "nrg", "press"]):
            expect(self.l(".fl-play")).to_have_attribute("data-track-current", k)
            expect(self.l("[name=due]")).to_have_count(1 if i == 2 else 0)
            self.do("verify")
        self.docket(17, "worksheet")
        expect(self.l("[data-export=work-docx]")).to_have_count(0)
        expect(self.l("[data-export=refs-docx]")).to_have_count(1)
        self.ok(
            "Only final publication review sets the work deadline and unlocks the confirmed reference copy"
        )
        self.switch("writer")
        self.shot("preparation", focus=".fl-sheet")
        self.do("draft")
        expect(self.l("[data-export=sheet]")).to_have_count(0)
        self.switch("reviewer")
        self.c("[data-do-choice=correct]")
        self.do("correct", "تصحيح مرجع الورقة التدريبية")
        self.switch("writer")
        self.do("draft")
        self.switch("reviewer")
        self.do("verify")
        self.docket(21, "done")
        expect(self.l(".fl-sheet [data-sum=total] bdi")).to_have_text("347 325,00")
        self.ok("Independent preparation, correction and final review of the worksheet; no early H export")

    def history(self):
        self.c(".fl-pins summary")
        self.pin = self.l("[data-pin=log]").inner_text()
        self.money = self.l("[data-pin=axf]").inner_text()
        self.c(".fl-more")
        expect(self.l(".fl-logline")).to_have_count(self.seq)
        self.l(".fl-history input").fill("استكمال")
        expect(self.l(".fl-logline")).to_have_count(1)
        self.c(".fl-logline summary")
        expect(self.l(".fl-logtext")).to_contain_text("استكمال")
        self.shot("trail", focus=".fl-history")
        self.l(".fl-history input").fill("")
        self.c(".fl-more")
        self.ok("Ledger and filing pins displayed; complete chronological history and Arabic reason search")

    def exports(self, limited=False):
        file = self.jsonfile("log", "case")
        book = self.jsonfile("axf", "case-axf")
        paper = self.jsonfile("sheet", "case-sheet")
        need(
            file["stage"] == "done"
            and file["last"] == paper["last"] == self.pin
            and file["seq"] == self.seq
            and file["paperReady"] == paper["paper"]
            and book["ledger"]["last"] == self.money == file["paperReady"]["tip"],
            "source",
        )
        need(file["source"]["ledger"]["paid"] == "34732500", "paid")
        self.ok("Downloaded AXL, AXF and reviewed worksheet carry the same tips and amounts")
        self.shot("copies", focus=".fl-outputs")
        for k in ["work", "refs"]:
            values = {}
            for ext in ["docx", "txt"] if limited else ["docx", "txt", "pdf", "zip"]:
                values[ext] = self.getfile("[data-export=" + k + "-" + ext + "]", f"{k}.{ext}")
            need(
                self.money in values["txt"].decode("utf8") and self.pin in values["txt"].decode("utf8"),
                "text pins",
            )
            if limited:
                expect(self.l("[data-export=" + k + "-pdf]")).to_have_count(0)
                expect(self.l("[data-export=" + k + "-zip]")).to_have_count(0)
            else:
                with ZipFile(BytesIO(values["zip"])) as z:
                    need(z.testzip() is None and len(z.namelist()) == 5, "package count")
                    trace = json.loads(z.read("trace.json"))
                    need(
                        trace["source"]["sha256"] == self.saved["case.json"]["sha256"]
                        and trace["documents"][0]["entrySha"] == self.pin,
                        "anchors",
                    )
                    for ext in ["docx", "pdf", "txt"]:
                        (member,) = [n for n in z.namelist() if n.endswith("." + ext)]
                        need(z.read(member) == values[ext], ext)
            self.ok(
                k
                + (
                    ": Word and UTF-8 fallback; no inexact PDF or ZIP without WebAssembly"
                    if limited
                    else ": separate downloads match the five-member package, byte for byte"
                )
            )

    def period(self):
        self.c(".fl-period-link")
        self.l('.fl-result[data-count="1"]').wait_for()
        self.wait()
        self.shot("period")
        self.l("[name=from]").fill("2020-01-01")
        expect(self.l(".fl-result")).to_have_count(0)
        self.c(".fl-run-report")
        expect(self.l(".fl-error")).to_contain_text("366")
        self.l("[name=from]").fill(self.today)
        self.c(".fl-run-report")
        self.l('.fl-result[data-count="1"]').wait_for()
        self.ok("A changed filter invalidates old totals; overlong periods stop before download")
        for k, n in [
            ("fiscal", 1),
            ("registration", 1),
            ("publication", 3),
            ("nrg", 1),
            ("press", 1),
            ("chahr", 1),
        ]:
            if k != "fiscal":
                self.c("[data-kind=" + k + "]")
            self.l(f'.fl-result[data-count="{n}"]').wait_for()
            expect(self.l(".fl-report-open")).to_have_count(n)
            raw = self.getfile("[data-report=json]", "period-" + k + ".json")
            r = json.loads(raw)
            s = r.pop("sha")
            need(
                s == semantic(r)
                and r["kind"] == k
                and r["count"] == n
                and r["from"] == r["to"] == self.today,
                "period scope",
            )
            if k == "fiscal":
                need(r["totals"]["total"] == "34732500", "once only")
                if self.mode == "device":
                    self.p.pdf(
                        path=self.out / "browser.pdf", print_background=True, prefer_css_page_size=True
                    )
            if k == "publication":
                self.shot("channels")
            if k in ("fiscal", "publication", "registration"):
                raw = self.getfile("[data-report=csv]", "period-" + k + ".csv")
                data = list(csv.reader(StringIO(raw.decode("utf-8-sig")), delimiter=";"))
                need(
                    len(data) == 1 + n
                    and data[0][0] == "training_only"
                    and not any(t.startswith(("=", "+", "-", "@")) for row in data for t in row),
                    "CSV",
                )
                raw = self.getfile("[data-report=xlsx]", "period-" + k + ".xlsx")
                with ZipFile(BytesIO(raw)) as z:
                    need(
                        len(z.namelist()) == 8
                        and z.testzip() is None
                        and s in z.read("xl/worksheets/sheet1.xml").decode("utf8"),
                        "XLSX",
                    )
        self.c(".fl-report-open")
        self.docket(21, "done")
        self.ok(
            "Six registers; publication rows per channel, once-only fiscal total; inspectable JSON, CSV and XLSX"
        )

    def archive(self):
        self.switch("writer")
        self.c(".fl-open-file")
        self.c('.file-inner button:has-text("أرشفة الملف")')
        self.c(".dialog footer .solid")
        self.wait()
        self.l('.navlink[title="الأرشيف"].active').wait_for()
        self.c('.navlink[title="التسجيل والنشر"]')
        self.board()
        self.c("[data-filter=archived]")
        self.c('[data-case="' + self.reference + '"]')
        self.docket(21, "done")
        expect(self.l(".fl-top")).to_contain_text("مؤرشف")
        expect(self.l(".fl-commit")).to_have_count(0)
        self.shot("archive")
        self.c(".fl-period-link")
        self.l('.fl-result[data-count="1"]').wait_for()
        expect(self.l(".fl-report-open")).to_contain_text("مؤرشف")
        self.c(".fl-report-open")
        self.docket()
        self.c(".fl-open-file")
        self.c('.file-inner button:has-text("استرجاع الملف")')
        self.c(".dialog footer .solid")
        self.wait()
        self.l('.navlink[title="الملفات"].active').wait_for()
        self.c('.navlink[title="التسجيل والنشر"]')
        self.board()
        self.l(".fl-search input").fill("0002")
        self.c(".fl-row")
        self.docket(21, "done")
        self.ok("Archive and restore from the dossier, same completed case and assigned archived reporting")

    def drift(self):
        self.switch("reviewer")
        self.c(".fl-cash")
        self.c(".reverse")
        self.l("[name=evidence]").fill("SIM-RV-02")
        self.l("[name=reason]").fill("مراجعة سداد التمرين")
        self.c(".commit-money")
        self.wait()
        expect(self.l("[data-balance=paid]")).to_have_text("0,00")
        self.c(".go-flow")
        self.docket(self.seq, "stale")
        expect(self.l("[data-pack],[data-export=sheet]")).to_have_count(0)
        expect(self.l(".fl-drift")).to_contain_text("الرصيد")
        self.shot("drift")
        self.jsonfile("log", "drift")
        self.jsonfile("axf", "drift-axf")
        self.c(".fl-period-link")
        self.l('.fl-result[data-count="0"]').wait_for()
        self.c("[data-kind=publication]")
        self.l('.fl-result[data-count="0"]').wait_for()
        self.c(".fl-back")
        self.board()
        self.c(".fl-open-best")
        self.docket(self.seq, "stale")
        self.ok(
            "Real reversal hides both reviewed exports and suppresses current ledger rows without deleting the earlier log"
        )
        self.c(".fl-withdraw-now")
        self.l("[name=reason]").fill("إيقاف دورة التدريب المتغيّرة")
        self.c(".fl-commit")
        self.c(".dialog footer .plain")
        self.docket()
        self.do("withdraw", "إيقاف دورة التدريب المتغيّرة")
        self.docket(self.seq, "blocked")
        self.ok("Explicit confirmation mandatory; reasoned withdrawal retained, unpaid reopening blocked")

    def roles(self):
        self.switch("reader", record=False)
        expect(
            self.l('.navlink[title="التسجيل والنشر"],.fl-docket,.fl-period-link,.fl-board,.fl-space')
        ).to_have_count(0)
        self.f.evaluate("location.hash='flow'")
        self.l('.navlink[title="الرئيسية"].active').wait_for()
        self.wait()
        expect(self.l(".fl-space")).to_have_count(0)
        self.ok("Reader loses the full view and cannot follow a direct route")
        self.switch("reviewer", "tlemcen", False)
        self.c('.navlink[title="التسجيل والنشر"]')
        self.board()
        expect(self.l(".fl-row")).to_have_count(2)
        expect(self.l(".fl-row[data-state=blocked]")).to_have_count(2)
        expect(self.l(".fl-agenda-item")).to_have_count(0)
        self.c(".fl-period-link")
        self.l('.fl-result[data-count="0"]').wait_for()
        self.ok("Second office: its own two contracts, no Oran reminders or reviewed rows")

    def short(self):
        self.open()
        self.today = self.l("[name=due]").input_value()
        self.do("open")
        self.do("file")
        self.do("record")
        self.switch("reviewer")
        self.do("verify")
        self.switch("writer")
        self.do("file")
        self.do("record")
        self.switch("reviewer")
        self.do("verify")
        self.switch("writer")
        self.do("draft")
        self.switch("reviewer")
        self.do("verify")
        self.docket(9, "done")
        expect(self.l(".fl-sheet")).to_contain_text("347 325,00")
        self.shot("short")
        self.ok("Single-publication nine-entry sequence with two roles to the confirmed work sheet")

    def special(self):
        self.short()
        if self.mode == "limited":
            self.c(".fl-pins summary")
            self.pin = self.l("[data-pin=log]").inner_text()
            self.money = self.l("[data-pin=axf]").inner_text()
            self.exports(True)
            self.getfile("[data-export=work-docx]", "limited-copy.docx")
            need(self.saved["limited-copy.docx"] == self.saved["work.docx"], "repeat")
            self.ok("Repeated Word output stable without the shaper")
        else:
            expect(self.l(".fl-notice")).to_contain_text("جلسة مؤقتة")
            need(
                self.f.evaluate(
                    """()=>{try{sessionStorage.getItem('x');return false}catch(e){return true}}"""
                ),
                "opaque",
            )
            self.c(".fl-period-link")
            self.l('.fl-result[data-count="1"]').wait_for()
            self.shot("opaque-period")
            self.ok("Restricted iframe uses RAM only, no storage or download required for the work sequence")
            self.c(".fl-back")
            self.board()
            self.l(".fl-search input").fill("0002")
            self.c(".fl-row")
            self.docket(9, "done")
            self.ok("Assigned history navigates without relying on URL writes in the sandbox")

    def suite(self):
        self.start()
        if self.mode in ("preview", "limited"):
            return self.special()
        self.arrive()
        self.multi()
        self.history()
        self.exports()
        self.period()
        self.archive()
        self.drift()
        if not self.online:
            self.p.reload()
            self.docket(self.seq, "blocked")
            self.ok("IndexedDB and same tab identity survive a real page reload")
        self.roles()

    def finish(self):
        need(
            not self.foreign and not self.errors and self.observed == len(self.saved),
            (self.foreign, self.errors),
        )
        write(
            self.out / "result.json",
            dict(
                trainingOnly=True,
                mode=self.mode,
                browser=self.b.version,
                groups=self.groups,
                passed=len(self.groups),
                downloads=self.observed,
                files=self.saved,
                images=self.shots,
                errors=self.errors,
                external=self.foreign,
                httpErrors=self.http,
            ),
        )
        print("DONE", self.mode, len(self.groups), self.observed, flush=True)

    def failed(self):
        print(self.errors, self.foreign, self.http)
        try:
            print(self.l("body").inner_text()[-990:])
            self.p.screenshot(path=self.out / "failed.png", animations="disabled")
        except Exception:
            pass


def drive(mode, out, cls=App):
    with sync_playwright() as w:
        b = w.chromium.launch(args=["--disable-dev-shm-usage"])
        client = cls(b, mode, out)
        try:
            client.suite()
            client.finish()
        except Exception:
            client.failed()
            raise
        finally:
            client.ctx.close()
            b.close()


if __name__ == "__main__":
    mode = sys.argv[1]
    out = Path(sys.argv[2]).resolve()
    if mode == "edge":
        from flow_edge import Edge

        drive(mode, out, Edge)
    else:
        need(mode in ("server", "device", "preview", "limited"), "mode")
        drive(mode, out)
