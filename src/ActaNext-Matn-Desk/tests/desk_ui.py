#!/usr/bin/env python3
"""Exercise the actual integrated pages. Disposable office only; no real files.
Profiles: server (launched by tools/lab.py handoff), device (file:), preview
(nested allow-scripts, no storage), limited (without WebAssembly).
"""

from desk_frame import put
from hashlib import sha256
from pathlib import Path
from urllib.parse import urlparse
from zipfile import ZipFile
from playwright.sync_api import sync_playwright, expect
import json
import os
import sys
import io

OFFICE = Path(__file__).resolve().parents[1]
LAB = OFFICE.parent
HTML = LAB / "ActaNext-Desk-AR.html"
PRESS = LAB / "press"
WALL = """<style>html,body{margin:0;height:100%}iframe{width:100%;height:100%;border:0}</style><iframe id="view" sandbox="allow-scripts"></iframe>"""
# A known, throwaway test phrase used only on freshly generated synthetic fixtures.
TEST_PHRASE = "training/only/اختبار/Desk/092"
TIME = 25000
expect.set_options(timeout=TIME)


def sha(b):
    return sha256(b).hexdigest()


def need(v, why):
    if not v:
        raise ValueError(why)


def save(p, x):
    p.write_text(json.dumps(x, ensure_ascii=False, indent=2) + "\n", "utf8")


def approved_lab(mode):
    base = os.environ.get("AX_BROWSER_URL", "")
    u = urlparse(base)
    need(
        u.scheme == "http"
        and u.hostname == "127.0.0.1"
        and u.port
        and u.path == "/"
        and not (u.username or u.password or u.query or u.fragment)
        and os.environ.get("AX_DEMO") == "1"
        and os.environ.get("AX_PG_DATABASE") == ("handoff_" + mode + "_qa")
        and os.environ.get("AX_ALLOW_FILES") == "0",
        "Requires the local disposable handoff lab",
    )
    return base


def nested(loc):
    loc.wait_for(state="attached")
    f = loc.element_handle().content_frame()
    need(f is not None, "missing nested renderer")
    return f


class Office:
    def __init__(self, br, mode, out):
        self.out = out
        self.mode = mode
        self.online = mode in ("server", "edge")
        self.br = br
        out.mkdir(mode=0o700)
        self.pics = out / "images"
        self.files = out / "files"
        self.pics.mkdir()
        self.files.mkdir()
        self.base = approved_lab(mode) if self.online else HTML.as_uri()
        self.errors = []
        self.external = []
        self.http = []
        self.groups = []
        self.assets = []
        self.journal = []
        self.products = []
        self.saved = 0
        self.observed = 0
        self.seal = None
        self.ctx = br.new_context(
            viewport={"width": 1400, "height": 930},
            accept_downloads=True,
            locale="ar-DZ",
            timezone_id="Africa/Algiers",
            offline=not self.online,
        )
        if mode == "limited":
            self.ctx.add_init_script(
                "Object.defineProperty(globalThis, 'WebAssembly', {value:undefined,configurable:false});"
            )
        self.ctx.set_default_timeout(TIME)
        self.p = self.ctx.new_page()
        self.monitor(self.p)

    def monitor(self, page):
        page.on("pageerror", lambda e: self.errors.append(str(e)[:180]))
        page.on(
            "console",
            lambda m: self.errors.append(m.text[:180])
            if m.type in ["error", "warning"]
            and not (m.text.startswith("Failed to load resource:") and self.mode == "edge")
            else None,
        )
        page.on("request", self.request)
        page.on("response", lambda r: self.http.append(r.status) if r.status >= 400 else None)
        page.on("download", self.downloaded)
        page.on("websocket", lambda w: self.external.append("socket"))

    def downloaded(self, _):
        self.observed += 1

    def request(self, r):
        u = urlparse(r.url)
        if u.scheme not in ("https", "http", "ws", "wss"):
            return
        if not self.online or u.netloc != urlparse(self.base).netloc:
            self.external.append("third-party request")
            return
        if u.path.startswith("/desk-tools/"):
            h = r.all_headers()
            if (
                u.path not in ("/desk-tools/press.html", "/desk-tools/check.html")
                or r.resource_type != "document"
                or u.query
                or r.method != "GET"
                or any(x in h for x in ("referer", "authorization", "cookie"))
            ):
                self.errors.append("tool request scope")
            self.assets.append(u.path.rsplit("/", 1)[-1])
            return
        if r.resource_type != "document" and r.frame.parent_frame is not None:
            self.errors.append("network request from tool")

    def go(self):
        if self.mode == "preview":
            self.p.set_content(WALL)
            box = self.p.locator("#view")
            put(self.p, HTML.read_text("utf8"))
            frame = nested(box)
        else:
            response = self.p.goto(self.base)
            need(response and response.ok, "initial load")
            frame = self.p.main_frame
        self.f = frame
        self.find_ui = frame.locator
        self.board()
        self.find_ui(".docs-center").wait_for()
        self.origin = self.f.url
        if self.online:
            need("script-src 'self'" in response.headers["content-security-policy"], "server policy")
        else:
            need(
                "connect-src 'none'"
                in self.find_ui("meta[http-equiv=Content-Security-Policy]").get_attribute("content"),
                "offline policy",
            )
        expect(self.find_ui(".amount-hero bdi")).to_have_text("2 258 025,00")
        expect(self.find_ui(".reg-slip")).to_have_count(0)

    def wait(self):
        self.find_ui(".loadingline,main[inert]").first.wait_for(state="detached")
        self.find_ui(".veil").first.wait_for(state="detached")

    def board(self):
        self.find_ui(".receipt-row").first.wait_for()
        self.wait()

    def c(self, css):
        self.find_ui(css).first.click()

    def tab(self, t):
        self.c("[data-tab=" + t + "]")
        self.find_ui("[data-tab=" + t + "].on").wait_for()
        self.wait()

    def close(self):
        self.c(".dialog>header .iconbtn")
        self.wait()

    def desk(self):
        self.c(".back-funds")
        self.board()

    def login(self, duty, office="oran", confirm=False):
        self.c(".account-trigger")
        self.c(".profmenu button")
        if office == "tlemcen":
            self.find_ui(".dialog .segmented button").last.click()
        self.c('[data-login="' + office + "." + duty + '"]')
        if confirm:
            self.c(".dialog footer .danger")
        self.wait()

    def money(self):
        self.c(".commit-money")
        self.wait()

    def shot(self, key):
        self.f.evaluate("document.fonts.ready")
        self.p.wait_for_timeout(150)
        self.p.screenshot(path=self.pics / (key + ".png"), animations="disabled")

    def ok(self, text):
        need(
            not self.errors and not self.external and (self.mode == "edge" or not self.http),
            (self.errors, self.external, self.http),
        )
        need(self.observed == self.saved, ("Unrequested download", self.saved, self.observed))
        self.groups.append(text)
        print(self.mode, "OK", len(self.groups), text, flush=True)

    def down(self, item, ext=None):
        with self.p.expect_download(timeout=40000) as d:
            (item if not isinstance(item, str) else self.find_ui(item).first).click()
        x = d.value
        need(not x.failure() and (not ext or x.suggested_filename.lower().endswith(ext)), "failed download")
        raw = x.path().read_bytes()
        x.delete()
        need(raw, "empty download")
        self.saved += 1
        return raw

    def frame(self, which):
        loc = self.find_ui("[data-app=" + which + "]")
        loc.wait_for()
        frm = nested(loc)
        sandbox = set(loc.get_attribute("sandbox").split())
        need(
            sandbox
            == {"allow-scripts", "allow-downloads"} | ({"allow-modals"} if which == "check" else set()),
            sandbox,
        )
        if self.online:
            need(
                frm.url == self.base + "desk-tools/" + which + ".html"
                and loc.get_attribute("credentialless") is not None,
                frm.url[:80],
            )
        else:
            need(frm.url == "about:srcdoc", frm.url[:60])
        result = frm.evaluate(
            """()=>{let foreign=false,isolated=false;try{void parent.document}catch{foreign=true}try{void sessionStorage.length}catch{isolated=true}return [self.origin,foreign,isolated,location.hash,location.search]}"""
        )
        need(result == ["null", True, True, "", ""], ("frame isolation", result))
        return frm

    def loaded(self, which):
        self.find_ui(".toolroom[open]").wait_for()
        self.find_ui(".toolroom[open] .room-wait").wait_for(state="detached", timeout=40000)
        expect(self.find_ui(".room-body[inert]")).to_have_count(0)
        expect(self.find_ui(".room-body iframe:visible")).to_have_count(1)
        expect(self.find_ui(f"[data-tool={which}]")).to_have_attribute("aria-pressed", "true")
        need(self.f.url == self.origin, "handoff changed route")
        f = self.frame(which)
        if which == "press":
            f.locator(".studio:not(.busy) .paper").first.wait_for()
            expect(f.locator(".errorbar")).to_have_count(0)
        return f

    def open(self, button, which="press"):
        self.origin = self.f.url
        self.c(button)
        return self.loaded(which)

    def choose(self, which):
        self.c("[data-tool=" + which + "]")
        return self.loaded(which)

    def leave(self):
        self.c(".room-back")
        self.find_ui(".toolroom[open]").wait_for(state="detached")
        need(self.f.url == self.origin, "return changed route")

    def due(self):
        self.c(".due-item")
        self.find_ui(".desk-finance").wait_for()
        expect(self.find_ui("[data-balance=pending]")).to_have_text("135 000,00")

    def draft_case(self):
        self.c(".start-quote")
        self.c('[data-choice$="-0014"]')
        self.find_ui("[data-money-dialog=quote]").wait_for()
        self.close()
        expect(self.find_ui(".quote-total")).to_have_text("462 300,00")

    def file(self, key, suffix, raw):
        path = self.files / (key + suffix)
        need(not path.exists(), "duplicate reference")
        path.write_bytes(raw)
        return path.name

    def journal_check(self, key, f, book, word=None, pick=None, statement=None):
        data = json.loads(book)
        le = data["ledger"]
        find_ui = f.locator
        expect(find_ui(".ref")).to_have_text(data["ref"])
        expect(find_ui(".proof .last")).to_have_text(le["last"])
        expect(find_ui(".demo-label,.pinned,.error")).to_have_count(0)
        raw = self.down(find_ui(".proof .save"), ".json")
        report = json.loads(raw)
        expect(find_ui(".output")).to_have_count(1 if word else 0)
        if not word:
            expect(find_ui(".unposted")).to_be_visible()
        expected = {
            "trainingOnly": True,
            "schema": "AXF-CHECK/1",
            "example": False,
            "consistency": True,
            "signatureVerified": False,
            "pinMatched": False,
            "reference": data["ref"],
            "count": le["seq"],
            "last": le["last"],
            "bundle": data["sha"],
            "posted": bool(le["posted"]),
            "totalsMinor": le["balance"]["total"] if le["posted"] else None,
            "registers": [],
            "outputs": [{"sha256": sha(word), "type": pick}] if word else [],
        }
        if statement:
            st = json.loads(statement)
            rows = [x for x in st["rows"] if x["actId"] == data["actId"]]
            need(rows and pick in ["receipt:" + str(x["seq"]) for x in rows], "not in register")
            expected["registers"] = [
                {
                    "matched": len(rows),
                    "statementRows": len(st["rows"]),
                    "matchedNet": str(sum(int(x["amount"]) for x in rows)),
                    "from": st["from"],
                    "to": st["to"],
                    "method": st["method"],
                    "sha256": st["sha"],
                }
            ]
            expect(find_ui(".tick.register")).to_have_count(1)
        need(expected == report, "incorrect report " + key)
        title = "check-" + key
        self.journal.append(
            {
                "label": key,
                "pick": pick,
                "count": le["seq"],
                "book": self.file(title, "-book.json", book),
                "report": self.file(title, "-report.json", raw),
                "word": self.file(title, ".docx", word) if word else None,
                "period": self.file(title, "-period.json", statement) if statement else None,
            }
        )
        return raw

    def printed(self, key, f, source, pick, word=None):
        find_ui = f.locator
        finance = pick != "contract"
        raw = self.down(find_ui(".save-zip"), ".zip")
        pdf = self.down(find_ui(".exports .save-pdf"), ".pdf")
        with ZipFile(io.BytesIO(raw)) as z:
            trace = json.loads(z.read("trace.json"))
            q = trace["pdf"]
            docs = trace["documents"]
            need(
                z.testzip() is None and len(set(z.namelist())) == len(z.namelist()) == 3 + 2 * len(docs),
                "package",
            )
            need(
                trace["schema"] == "AXP-TRACE/1"
                and trace["signature"] is False
                and trace["trainingOnly"] is True
                and trace["selection"] == pick
                and trace["source"]["sha256"] == sha(source),
                ("origin", key, trace["selection"]),
            )
            need(
                pdf == z.read(q["name"]) and pdf.startswith(b"%PDF-") and sha(pdf) == q["sha256"],
                "different PDF",
            )
            if word:
                exact = self.down(find_ui(".save-word"), ".docx")
                need(
                    len(docs) == 1 and exact == word == z.read(docs[0]["word"]["name"]),
                    "different office Word: " + key,
                )
            if finance:
                ledger = json.loads(source)
                need(
                    trace["source"]["financialLast"] == ledger["ledger"]["last"]
                    and trace["source"]["ref"] == ledger["ref"],
                    "wrong head",
                )
                for row in docs:
                    need(
                        row["entrySha"] == ledger["entries"][row["seq"] - 1]["sha"],
                        "wrong historical entry",
                    )
            else:
                need(len(docs) == 1 and word == source, "wrong draft")
            if q["sha256"] not in {
                x["sha256"] for x in json.loads((PRESS / "samples/index.json").read_text())
            }:
                expect(find_ui(".tested.pending")).to_have_count(1)
            title = "press-" + key
            self.products.append(
                {
                    "label": key,
                    "pick": pick,
                    "pages": q["pages"],
                    "documents": len(docs),
                    "directWord": bool(word),
                    "sha256": sha(pdf),
                    "zipSha256": sha(raw),
                    "source": self.file(title, "-book.json" if finance else "-draft.docx", source),
                    "zip": self.file(title, ".zip", raw),
                }
            )
            return trace

    def pin_shelf(self, f):
        find_ui = f.locator
        find_ui(".shelf-btn").click()
        expect(self.find_ui(".room-back")).to_be_disabled()
        expect(self.find_ui("[data-tool=check]")).to_be_disabled()
        find_ui(".v-add").click()
        find_ui(".v-commit").click()
        find_ui(".v-row").wait_for()
        expect(self.find_ui(".held")).to_have_text("1")
        pin = find_ui(".v-digest code").text_content().strip()
        need(len(pin) == 64, "seal")
        self.shot("shelf")
        if self.mode != "preview":
            expect(find_ui(".v-save")).to_be_enabled()
            find_ui(".v-save").click()
            find_ui(".v-pass").fill(TEST_PHRASE)
            find_ui(".v-repeat").fill(TEST_PHRASE)
            raw = self.down(find_ui(".v-commit"), ".axv")
            need(b"ACT-" not in raw and TEST_PHRASE.encode("utf8") not in raw, "cleartext backup")
            self.file("one", ".axv", raw)
            find_ui(".v-clear").click()
            find_ui(".v-danger").click()
            find_ui(".v-demo").wait_for()
            expect(self.find_ui(".held")).to_have_count(0)
            find_ui(".v-load").click()
            find_ui(".v-file").set_input_files(self.files / "one.axv")
            find_ui(".v-pass").fill(TEST_PHRASE)
            find_ui(".v-pin").fill(pin)
            find_ui(".v-commit").click()
            find_ui(".v-row").wait_for(timeout=50000)
            expect(find_ui(".v-digest code")).to_have_text(pin)
            self.seal = pin
        find_ui(".close-dialog").click()
        expect(self.find_ui(".room-back")).to_be_enabled()

    def begin(self):
        self.go()
        self.shot("board")
        if self.mode == "device":
            scopes = self.f.evaluate(
                """async()=>[(await indexedDB.databases()).map(o=>o.name),Object.keys(sessionStorage)]"""
            )
            need(scopes == [["ActaNext.Matn.Desk.1"], ["ax.desk.v1.character"]], scopes)
        self.ok("Synthetic office, dedicated session and no connection outside this lab")
        self.due()
        self.shot("money")
        book = self.down(".book-export", ".json")
        data = json.loads(book)
        need(data["ledger"]["seq"] == 4 and data["ref"].endswith("-0006"), "seed")
        self.c(".show-card")
        word = self.down(".slip-word", ".docx")
        self.close()
        f = self.open(".desk-finance")
        self.shot("card")
        self.printed("card", f, book, "card:4", word)
        self.ok("Posted ledger + original card reach isolated Press; PDF, Word and ZIP agree")
        f.locator(".history select").select_option("card:2")
        self.find_ui(".other-selection").wait_for()
        self.printed("prior", f, book, "card:2")
        self.shot("other")
        self.c(".other-selection button")
        f = self.loaded("press")
        expect(self.find_ui(".other-selection")).to_have_count(0)
        need(self.down(f.locator(".save-word")) == word, "return from manual card")
        self.ok("Historical card differs visibly, explicit restore returns exact original Word")
        check = self.choose("check")
        report = self.journal_check("card", check, book, word, "card:4")
        self.shot("check")
        check.locator(".clear").click()
        self.find_ui(".other-selection").wait_for()
        check.locator(".demo").click()
        check.locator(".demo-label").wait_for()
        self.c(".room-info")
        self.c(".room-help > div:last-child>.btn")
        check = self.loaded("check")
        need(self.down(check.locator(".save")) == report, "changed comparison after restore")
        expect(self.find_ui(".other-selection")).to_have_count(0)
        self.ok("Check matches card with no PIN claim; demo/reset cannot masquerade as the transfer")
        f = self.choose("press")
        self.pin_shelf(f)
        self.leave()
        expect(self.find_ui(".docs-center .count")).to_have_text("1")
        expect(self.find_ui("[data-app=check]")).to_have_count(0)
        expect(self.find_ui(".desk-finance")).to_be_focused()
        self.ok("One-entry encrypted backup, explicit clear, pinned restore, modal lock and return focus")
        self.c(".view-slip")
        self.shot("slip")
        receipt = self.down(".slip-word", ".docx")
        f = self.open(".desk-slip")
        self.shot("receipt")
        self.printed("receipt", f, book, "receipt:3", receipt)
        f.locator("[data-key=collection]").click()
        self.find_ui(".other-selection").wait_for()
        self.printed("batch", f, book, "collection")
        check = self.choose("check")
        self.journal_check("receipt", check, book, receipt, "receipt:3")
        self.leave()
        self.ok("Receipt 3 stays linked to movement 3, even after selecting a collection at head 4")
        f = self.open(".docs-center")
        f.locator(".shelf-btn").click()
        expect(f.locator(".v-digest code")).to_have_text(self.seal)
        f.locator(".v-row").click()
        f.locator(".vault").wait_for(state="detached")
        need(self.down(f.locator(".save-word")) == word, "wrong reopened shelf item")
        self.leave()
        self.desk()
        self.ok("Session shelf survives a new handoff and can reopen the stored card")
        self.c(".to-register")
        self.find_ui(".reg-slip").first.wait_for()
        self.find_ui("[name=method]").select_option("cash")
        self.c(".register-query")
        self.find_ui(".reg-slip").first.wait_for()
        statement = self.down(".reg-json", ".json")
        self.shot("period")
        self.find_ui(".reg-row").filter(has_text="-0006").locator(".reg-slip").click()
        need(self.down(".slip-word") == receipt, "register receipt differs")
        check = self.open(".desk-slip", "check")
        self.shot("period-report")
        self.journal_check("cash", check, book, receipt, "receipt:3", statement)
        expect(self.find_ui("[data-app=press]")).to_be_hidden()
        f = self.choose("press")
        need(self.down(f.locator(".save-word")) == receipt, "period handoff changed receipt")
        self.leave()
        expect(self.find_ui("[name=method]")).to_have_value("cash")
        need(self.down(".reg-json") == statement, "lost filter state")
        self.close()
        self.ok(
            "Period opens in Check first: statement + exact receipt + matched case journal; filter survives"
        )

    def drafts(self):
        self.draft_case()
        self.tab("edit")
        self.find_ui("#f-price").wait_for()
        self.shot("editor")
        draft = self.down(".documentbar .word", ".docx")
        f = self.open(".desk-draft")
        expect(self.find_ui("[data-tool=check]")).to_be_hidden()
        trace = self.printed("origin", f, draft, "contract", draft)
        self.shot("draft")
        need(trace["documents"][0]["revision"] == 2, "original r2")
        self.leave()
        self.ok("Current contract uses an ordinary office Word render; Press preserves exact revision 2")
        self.find_ui("#f-price").fill("٨٥٠٠٠٠٠")
        f = self.open(".desk-draft")
        newest = self.down(f.locator(".save-word"), ".docx")
        trace = self.printed("edit", f, newest, "contract", newest)
        need(trace["documents"][0]["revision"] > 2 and newest != draft, "dirty Word")
        self.leave()
        need(self.down(".documentbar .word") == newest, "latest revision mismatch")
        self.ok("Unsaved Arabic-digit edit flushes before PDF; reopening Word proves the saved revision")
        self.tab("versions")
        self.c('[data-version="2"]')
        expect(self.find_ui(".desk-version")).to_contain_text("2")
        self.shot("versions")
        f = self.open(".desk-version")
        need(self.down(f.locator(".save-word")) == draft, "history mismatch")
        need(
            self.down(f.locator(".save-zip")) == (self.files / "press-origin.zip").read_bytes(),
            "history zip mismatch",
        )
        self.leave()
        expect(self.find_ui('[data-version="2"]')).to_have_class("picked")
        self.ok("Explicit r2 history transfer reproduces the original ZIP after later edits")
        self.tab("money")
        self.c(".new-calculation")
        self.c("[data-scheme=study]")
        self.money()
        expect(self.find_ui(".quote-total")).to_have_text("321 925,00")
        expect(self.find_ui(".post-quote")).to_be_disabled()
        expect(self.find_ui(".quote-blocked")).to_be_visible()
        self.shot("study")
        book = self.down(".book-export")
        data = json.loads(book)
        calc = data["entries"][-1]["data"]["calculation"]
        need(
            calc["totalMinor"] is None
            and calc["subtotalMinor"] == "32192500"
            and calc["missing"] == ["unit.price"],
            "invented unit",
        )
        f = self.open(".desk-finance", "check")
        expect(self.find_ui("[data-tool=press]")).to_be_hidden()
        expect(self.find_ui("[data-app=press]")).to_be_hidden()
        self.journal_check("estimate", f, book)
        self.shot("estimate")
        self.leave()
        self.ok(
            "Study rule 321925 subtotal, no posted debt or PDF; checker explicitly reports estimates only"
        )

    def transfer(self):
        self.c(".new-calculation")
        self.money()
        self.c(".post-quote")
        self.find_ui("[name=consent]").check()
        self.money()
        self.find_ui(".add-payment").wait_for()
        self.c(".add-payment")
        self.c("[data-pay=transfer]")
        self.find_ui("[name=amount]").fill("6000")
        self.find_ui("[name=instrument]").fill("SIM-092-TR")
        self.c(".commit-money")
        self.money()
        expect(self.find_ui("[data-balance=pending]")).to_have_text("6 000,00")
        expect(self.find_ui(".view-slip")).to_have_count(0)
        book = self.down(".book-export")
        self.c(".show-card")
        word = self.down(".slip-word")
        f = self.open(".desk-slip")
        self.printed("pending", f, book, "card:5", word)
        expect(f.locator('[data-key^="receipt:"]')).to_have_count(0)
        self.leave()
        self.ok("Pending transfer reserves funds, offers a card at movement 5 and no receipt")
        self.c(".settle")
        self.find_ui("[name=evidence]").fill("SIM-SET-092")
        self.money()
        expect(self.find_ui("[data-balance=paid]")).to_have_text("6 000,00")
        book = self.down(".book-export")
        self.c(".view-slip")
        word = self.down(".slip-word")
        f = self.open(".desk-slip")
        self.printed("paid", f, book, "receipt:6", word)
        self.leave()
        self.ok("Settlement makes a dated receipt for movement 6; exact bytes forwarded by the case view")
        self.c(".account-trigger")
        self.c(".profmenu button")
        self.c('[data-login="oran.reviewer"]')
        self.find_ui(".dialog footer .danger").wait_for()
        self.shot("confirm-switch")
        self.c(".dialog:has(.danger) footer .plain")
        expect(self.find_ui(".docs-center .count")).to_have_text("1")
        expect(self.find_ui('[data-login="oran.writer"]')).to_have_class("userrow picked")
        self.c('[data-login="oran.reviewer"]')
        self.c(".dialog footer .danger")
        self.wait()
        expect(self.find_ui(".docs-center .count,.room-body iframe")).to_have_count(0)
        self.find_ui(".reverse").first.wait_for()
        expect(self.find_ui(".add-payment")).to_have_count(0)
        self.ok("Cancel account change preserves shelf, confirmed role change destroys it")
        self.c(".reverse")
        self.find_ui("[name=evidence]").fill("SIM-RV-092")
        self.find_ui("[name=reason]").fill("تصحيح الدفعة التدريبية في المكتب")
        self.money()
        expect(self.find_ui("[data-balance=paid]")).to_have_text("0,00")
        book = self.down(".book-export")
        data = json.loads(book)
        need(data["ledger"]["seq"] == 7, "reversal head")
        self.c(".view-slip.cleared")
        need(self.down(".slip-word") == word, "lost original")
        f = self.open(".desk-slip")
        self.printed("retained", f, book, "receipt:6", word)
        self.journal_check("retained", self.choose("check"), book, word, "receipt:6")
        self.leave()
        self.ok("Reversal leaves original settlement intact when selected against a later ledger tip")
        self.c(".view-slip.reversed")
        rev = self.down(".slip-word")
        need(rev != word, "same reversal")
        f = self.open(".desk-slip")
        trace = self.printed("void", f, book, "receipt:7", rev)
        need(trace["documents"][0]["kind"] == "reversal", "type")
        self.shot("reversal")
        self.journal_check("void", self.choose("check"), book, rev, "receipt:7")
        self.leave()
        self.ok("Separate reversal notice, exact byte comparison and unambiguous movement 7")
        self.desk()
        self.c(".to-register")
        self.find_ui("[name=method]").select_option("transfer")
        self.c(".register-query")
        expect(self.find_ui(".reg-row")).to_have_count(2)
        report = self.down(".reg-json")
        self.c(".voided .reg-slip")
        check = self.open(".desk-slip", "check")
        self.journal_check("netzero", check, book, rev, "receipt:7", report)
        expect(check.locator(".tick.register")).to_contain_text("0,00")
        self.shot("netzero")
        f = self.choose("press")
        need(self.down(f.locator(".save-word")) == rev, "wrong register print")
        f.locator("[data-key=collection]").click()
        self.find_ui(".other-selection").wait_for()
        trace = self.printed("all", f, book, "collection")
        need([x["kind"] for x in trace["documents"]] == ["receipt", "reversal", "card"], "batch order")
        self.leave()
        expect(self.find_ui("[name=method]")).to_have_value("transfer")
        self.close()
        self.ok(
            "Transfer-only period: 2/2 matched, zero net; collection retains both movements and latest card"
        )

    def roles(self):
        self.due()
        self.tab("info")
        member = self.find_ui(".assignment .userrow").filter(has_text="قراءة فقط").get_by_role("button")
        expect(member).to_have_text("تكليف")
        member.click()
        self.c(".dialog footer .solid")
        self.wait()
        expect(member).to_have_text("سحب التكليف")
        self.login("reader")
        expect(
            self.find_ui(".docs-center,.desk-draft,.desk-version,.desk-finance,.room-body iframe")
        ).to_have_count(0)
        self.find_ui(".file-tabs").wait_for()
        expect(self.find_ui("[data-tab=money],.desk-draft")).to_have_count(0)
        self.tab("versions")
        self.find_ui(".comparison").wait_for()
        expect(self.find_ui(".desk-version")).to_have_count(0)
        self.ok("Reader has neither financial access nor current or historical print actions")
        self.login("writer", "tlemcen")
        self.c('.navlink[title="المصاريف والتحصيل"]')
        self.board()
        expect(self.find_ui(".receipt-row")).to_have_count(2)
        self.c('[data-ref$="-0001"]')
        expect(self.find_ui(".desk-finance")).to_be_disabled()
        self.c(".new-calculation")
        self.money()
        self.c(".post-quote")
        self.find_ui("[name=consent]").check()
        self.money()
        self.find_ui(".show-card").wait_for()
        book = self.down(".book-export")
        need(json.loads(book)["office"] == "tlemcen", "office switch")
        self.c(".show-card")
        word = self.down(".slip-word")
        self.close()
        f = self.open(".desk-finance")
        pick = "card:" + str(json.loads(book)["ledger"]["seq"])
        self.printed("second", f, book, pick, word)
        expect(f.locator(".opened-name")).to_contain_text("tlemcen")
        expect(f.locator(".shelf-btn b")).to_have_count(0)
        self.journal_check("second", self.choose("check"), book, word, pick)
        self.leave()
        self.ok("Second office: fresh renderer, independently identified card and no prior shelf")

    def suite(self):
        self.begin()
        self.drafts()
        self.transfer()
        self.roles()
        if self.online:
            need({"press.html", "check.html"} == set(self.assets), "both same-origin routes")
        self.ok(
            "Sandboxed opaque frames, no source in navigation, no unsolicited download or external request"
        )

    def end(self):
        report = {
            "profile": self.mode,
            "browser": self.br.version,
            "groups": self.groups,
            "passed": len(self.groups),
            "http": self.http,
            "errors": self.errors,
            "outbound": self.external,
            "staticTools": self.assets,
            "downloads": self.saved,
            "printed": self.products,
            "compared": self.journal,
            "shelf": self.seal,
        }
        save(self.out / "result.json", report)
        print(
            "PASS",
            self.mode,
            len(self.groups),
            "downloads",
            self.saved,
            "packages",
            len(self.products),
            "checks",
            len(self.journal),
            flush=True,
        )

    def failure(self):
        print(
            "FAILED after",
            len(self.groups),
            "errors",
            self.errors[:4],
            self.http[-4:],
            self.external[:3],
            flush=True,
        )
        try:
            self.p.screenshot(path=self.out / "stopped.png")
            print("status", self.find_ui(".toolroom").inner_text()[:160])
        except Exception:
            pass


def drive(mode, path, cls=Office):
    with sync_playwright() as w:
        b = w.chromium.launch(args=["--disable-dev-shm-usage"])
        d = cls(b, mode, path)
        try:
            d.suite()
            d.end()
        except Exception:
            d.failure()
            raise
        finally:
            d.ctx.close()
            b.close()


if __name__ == "__main__":
    mode = sys.argv[1]
    path = Path(sys.argv[2]).resolve()
    need(mode in ("device", "server"), "mode")
    drive(mode, path)
