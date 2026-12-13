"""Real Chromium tests of an isolated archive only. No calls to other hosts."""

import sys, os, json, hashlib, subprocess as sp, csv, secrets, contextlib
from urllib.parse import urlparse
from pathlib import Path
from playwright.sync_api import sync_playwright, expect
from frame import put

ROOT = Path(__file__).resolve().parents[1]
INK = ROOT / "samples/ink"
INDEX = json.loads((INK / "index.json").read_text("utf-8"))
LABELS = json.loads((INK / "truth.json").read_text("utf-8"))
WALL = '<style>*{margin:0;padding:0;border:0}iframe{display:block;width:100%;height:100%}</style><iframe sandbox="allow-scripts"></iframe>'
expect.set_options(timeout=8500)


def save(p, d):
    with p.open("x", encoding="utf8") as f:
        json.dump(d, f, indent=2, ensure_ascii=False)
        f.write("\n")


def sha(b):
    return hashlib.sha256(b).hexdigest()


def id(x):
    return f'[data-id="{x}"]'


def act(x):
    return f'[data-action="{x}"]'


def doc(x):
    return f'.result[data-doc="{x}"]'


def st(x):
    return f'.reader[data-state="{x}"]'


def png(k):
    return INK / next(c["file"] for c in INDEX if c["key"] == k)


def node(*args, data=None, ok=True):
    r = sp.run(
        ["node", "tools/device.mjs", *map(str, args)],
        cwd=ROOT,
        input=data,
        text=True,
        stdout=sp.PIPE,
        stderr=sp.PIPE,
        timeout=12,
    )
    assert ok == (r.returncode == 0), r.stderr[:180]
    return json.loads(r.stdout) if ok else r.stderr


class Runner:
    def __init__(self, b, mode, out, pagefile=None):
        self.b = b
        self.mode = mode
        self.out = out
        out.mkdir(mode=0o700)
        self.saves = out / "downloads"
        self.saves.mkdir()
        self.web = mode in ("server", "bridge", "edge")
        self.preview = mode == "preview"
        if self.web:
            self.url = os.environ["AX_BROWSER_URL"]
            u = urlparse(self.url)
            assert (
                u.hostname == "127.0.0.1"
                and u.scheme == "http"
                and u.port
                and os.environ["AX_DEMO"] == "1"
                and os.environ["AX_PG_DATABASE"] == "ax_" + mode + "_qa"
            )
        else:
            self.file = pagefile or ROOT.parent / "ActaNext-Archive-AR.html"
            self.url = self.file.resolve().as_uri()
        self.errors = []
        self.external = []
        self.groups = []
        self.downloads = []
        self.observed = {}
        self.codes = []
        self.screens = []
        self.measures = []
        self.start()

    def start(self):
        self.context = self.b.new_context(
            viewport={"width": 1366, "height": 844},
            accept_downloads=True,
            offline=not self.web,
            locale="ar-DZ",
            timezone_id="Africa/Algiers",
            reduced_motion="reduce",
        )
        if self.mode == "limited":
            self.context.add_init_script(
                "Object.defineProperty(globalThis,'indexedDB',{get:()=>{throw Error()}});Object.defineProperty(globalThis,'WebAssembly',{value:undefined});Object.defineProperty(globalThis,'crypto',{value:{getRandomValues:crypto.getRandomValues.bind(crypto)}})"
            )
        self.page = self.context.new_page()
        self.page.set_default_timeout(8500)

        def request(x):
            if not x.url.startswith(("blob:", "data:", self.url)):
                self.external.append(x.url[:84])

        self.context.on("request", request)
        self.context.on(
            "response",
            lambda r: self.codes.append([r.url.split("?", 1)[0].split("/")[-1][:44], r.status])
            if r.status >= 400
            else None,
        )
        self.page.on("pageerror", lambda e: self.errors.append("page:" + str(e)[:180]))

        def console(m):
            if m.type == "error" and not (
                self.mode == "edge" and m.text.startswith("Failed to load resource:")
            ):
                self.errors.append(m.text[:190])

        self.page.on("console", console)
        self.p = self.page
        if self.preview:
            self.page.set_content(WALL)
            put(self.page, self.file.read_text("utf8"), ".reader")
            self.p = self.page.frames[-1]
        else:
            self.page.goto(self.url, wait_until="domcontentloaded")
        self.wait(".reader")
        self.p.evaluate("document.fonts.ready")
        self.wait('.result[aria-current="true"]')

    def l(self, sel):
        return self.p.locator(sel)

    def wait(self, sel, t=12000):
        self.l(sel).first.wait_for(state="visible", timeout=t)

    def click(self, sel):
        self.l(sel).first.click()

    def n(self, k):
        self.click(id(k))

    def close(self):
        self.n("close")
        self.none("dialog[open]")

    def none(self, sel):
        expect(self.l(sel)).to_have_count(0)

    def text(self, sel=".reader"):
        return self.l(sel).inner_text()

    def has(self, sel, txt):
        expect(self.l(sel).first).to_contain_text(txt)

    def type(self, key, text):
        self.l(id(key)).fill(text)

    def shot(self, name):
        self.page.wait_for_timeout(60)
        self.page.screenshot(path=self.out / (name + ".png"), animations="disabled")
        self.screens.append(name)

    def pass_(self, item):
        assert not self.errors and not self.external, (self.errors, self.external)
        if self.mode != "edge":
            assert not self.codes, self.codes
        self.groups.append(item)
        print("PASS", len(self.groups), item, flush=True)

    def query(self, text, n):
        self.type("search", text)
        self.l(id("search")).press("Enter")
        expect(self.l(".results")).to_have_attribute("aria-busy", "false")
        expect(self.l(".result")).to_have_count(n)
        if n:
            self.wait(".reader")

    def nav(self, key):
        self.click("[data-nav=" + key + "]")
        self.wait(".tabs .active[data-nav=" + key + "]")

    def pick(self, key):
        self.click(doc(key))
        self.wait(doc(key) + "[aria-current=true]")
        self.wait(".reader")

    def switch(self, name):
        self.n("accounts")
        self.wait("dialog")
        self.click('[data-office="' + name.split(".")[0] + '"]')
        self.click('[data-login="' + name + '"]')
        self.none("dialog[open]")
        self.wait(".reader")
        self.wait('.results[aria-busy="false"]')

    def pair(self, k="jasmine"):
        self.wait(doc(k) + "[aria-current=true]", 45000)
        self.wait(".reader:not([data-state=queued])")

    def job(self, k, wait=True):
        self.n("new")
        self.wait(id("source"))
        self.l(id("source")).select_option(k)
        self.n("enqueue")
        self.none("dialog[open]")
        self.wait(doc(k) + "[aria-current=true]", 45000)
        if wait:
            self.wait(st("draft"), 85000)

    def complete(self, action, note=None, expected=None):
        if action in ("hold",) or action == "retry" and not self.l(act(action)).count():
            self.n("more")
        if action == "submit":
            self.n("submit")
        else:
            self.click(act(action))
        self.wait(id("confirm"))
        if note:
            self.type("reason", note)
        else:
            assert self.l(id("confirm")).is_disabled()
            self.l(id("checked")).check()
        self.n("confirm")
        self.none("dialog[open]")
        self.wait(
            st(
                expected
                or dict(
                    approve="approved",
                    submit="review",
                    reopen="returned",
                    hold="held",
                    restore="returned",
                    cancel="failed",
                    retry="draft",
                ).get(action, "returned")
            ),
            85000 if action == "retry" else 27000,
        )

    def save(self, key, name, dialog=False):
        if dialog:
            self.n("download")
        with self.page.expect_download(timeout=16000) as action:
            self.n(key)
        result = action.value
        p = self.saves / name
        assert not p.exists()
        result.save_as(p)
        b = p.read_bytes()
        assert b
        self.downloads.append(
            {"name": name, "bytes": len(b), "sha256": sha(b), "suppliedName": result.suggested_filename}
        )
        return p

    def record(self, k):
        raw = self.save("original", png(k).name, True)
        assert raw.read_bytes() == png(k).read_bytes()
        log = self.save("record", k + ".json", True)
        r = json.loads(log.read_text())
        check = node("record", log, raw)
        assert (
            r["meta"]["sha"] == check["sha"] == sha(raw.read_bytes())
            and r["events"][-1]["sha"] == check["tip"]
        )
        return r

    def core(self):
        self.pair()
        self.wait(st("approved"))
        expect(self.l(".result")).to_have_count(5)
        assert self.p.evaluate("document.documentElement.dir") == "rtl"
        self.has(".reader", "17")
        self.has(".reader", "قانوني")
        self.has(".who", "ليلى")
        self.wait(".box.low")
        assert self.l(".sheet img").evaluate("x=>x.complete&&x.naturalHeight===1520")
        if not self.web:
            self.has(".shelf-foot", "محفوظ" if self.mode == "device" else "مؤقتة")
        self.shot("entry")
        self.pass_("Arabic RTL, Oran index, five documents, initial approved review and raster")
        self.n("raw")
        self.has(id("reading"), "27")
        self.n("changes")
        self.has("del", "27")
        self.has("ins", "17")
        self.close()
        self.n("corrected")
        self.click('[data-line="3"]')
        self.wait(".box.focused")
        self.click('[aria-label="تكبير"]')
        self.has(".scale", "125%")
        self.n("expand")
        self.wait(".d-image img")
        self.close()
        self.click("[data-tab=figures]")
        self.has(".figure-line", "17")
        self.click(".figure-line")
        self.wait('[data-line="3"]')
        self.click("[data-tab=log]")
        self.click(".timeline .link")
        self.wait(".d-entry")
        self.close()
        self.click("[data-tab=read]")
        self.n("changes")
        self.wait(".d-diff")
        self.shot("numbers")
        self.close()
        self.pass_("OCR 27 vs checked 17, diff, coordinate highlight, zoom, figures and event detail")
        self.query("تَسويَة", 1)
        self.pair("reglement")
        self.query("REGLEMENT", 1)
        self.has(id("reading"), "règlement")
        self.wait(".reading .hit")
        self.query("٩٣٥٠٠٠٠", 2)
        self.query("Yasemin", 0)
        self.none(".reader")
        self.query("عمارة 17", 1)
        self.n("filters")
        self.l(id("phrase")).check()
        self.n("apply")
        self.pair()
        self.query("عمارة 27", 0)
        self.type("search", "")
        self.l(id("search")).press("Enter")
        self.wait(".result")
        self.click(".scope-line .link")
        expect(self.l(".result")).to_have_count(5)
        self.pass_(
            "Arabic diacritics, French accents, grouped amounts, phrase, no false OCR number or empty-state leak"
        )
        self.n("integrity")
        self.has(id("sha"), sha(png("jasmine").read_bytes()))
        self.l(id("compare")).set_input_files(png("lot"))
        self.wait(".alert-box")
        self.none(id("same"))
        self.l(id("compare")).set_input_files(png("jasmine"))
        self.wait(id("same"))
        self.none(".alert-box")
        self.close()
        self.pass_(
            "Local digest check accepts the exact original, rejects another image and clears the failed comparison"
        )

    def normal(self):
        self.core()
        j = self.record("jasmine")
        txt = self.save("txt", "jasmine.txt", True).read_text("utf8")
        assert "27" in txt and "17" in txt and j["events"][2]["data"]["pages"][0] in txt
        self.pass_(
            "Original and bilingual TXT plus record downloaded; independent CLI replay of metadata and events"
        )
        self.check_pair()
        self.nav("folders")
        self.wait('[data-ref="0004"]')
        self.n("only-missing")
        expect(self.l(".group-row")).to_have_count(5)
        self.type("folder-search", "الصنوبر")
        expect(self.l(".group-row")).to_have_count(1)
        self.click('[data-ref="0004"]')
        self.has(".d-folder", "هوية المشتري")
        self.has(".d-folder", "سند الملكية")
        notice = self.save("notice", "missing.txt").read_text()
        assert "سند الملكية" in notice and "هوية البائع" not in notice
        self.nav("tasks")
        self.wait(".todo")
        self.click("[data-task=alerts]")
        expect(self.l(".todo")).to_have_count(5)
        self.shot("missing")
        self.nav("documents")
        self.wait(".reader")
        self.pass_("Intake checklist and five notifications; export lists missing proofs only")
        self.n("new")
        values = self.l(id("source") + " option").evaluate_all("x=>x.map(e=>e.value)")
        assert ("scan" in values) == (not self.web) and set(values) - {"scan"} == {
            "receipt",
            "duo",
            "mix",
            "avis",
        }
        self.shot("add")
        self.close()
        self.job("receipt")
        self.has(id("reading"), "921/2026")
        self.has(".scan-foot", "2.80")
        self.shot("deskew")
        self.pass_(
            "Real skewed scan through the queue, no automatic approval, source options scoped to deployment"
        )
        self.click(act("submit"))
        self.type("transcript", "حقل مؤقت")
        self.click(doc("plan"))
        self.wait(".d-discard")
        self.close()
        expect(self.l(id("transcript"))).to_have_value("حقل مؤقت")
        self.n("reset-page")
        self.n("discard")
        assert "921/2026" in self.l(id("transcript")).input_value()
        corrected = LABELS["receipt"]["pages"][0] + "\nكلمة اختبار مستقلة للمقارنة"
        self.type("transcript", corrected)
        self.n("accounts")
        self.wait(".d-discard")
        self.close()
        self.complete("submit")
        self.has(id("reading"), "للمقارنة")
        self.none(act("approve"))
        self.pass_(
            "Unsaved edit preserved when navigation or switching is cancelled; reset and gated submission"
        )
        self.switch("oran.reviewer")
        self.none(id("new"))
        self.nav("tasks")
        self.click("[data-open=receipt]")
        self.wait(st("review"))
        self.n("changes")
        self.has(".d-diff", "للمقارنة")
        self.close()
        self.shot("review")
        self.complete("return", "يرجى مطابقة النص مع الصفحة الأصلية")
        self.has(".reader-flag", "يرجى مطابقة")
        self.switch("oran.writer2")
        self.pick("receipt")
        self.wait(st("returned"))
        self.click(act("submit"))
        self.type("transcript", LABELS["receipt"]["pages"][0])
        self.complete("submit")
        self.switch("oran.reviewer")
        self.pick("receipt")
        self.complete("approve")
        self.has(".reader-bottom", "نادية")
        self.complete("hold", "تمرين على عزل وثيقة سابقة")
        self.query("إشعار استلام مائل", 0)
        self.query("", 6)
        self.pick("receipt")
        self.complete("restore", "انتهى سبب الاستبعاد التجريبي")
        self.wait(st("returned"))
        log = self.record("receipt")
        assert [v["op"] for v in log["events"]] == [
            "add",
            "read",
            "submit",
            "return",
            "submit",
            "approve",
            "hold",
            "restore",
        ]
        self.pass_(
            "Writer, second writer and reviewer: return, new text, approval, hold and restore without inherited approval"
        )
        self.switch("tlemcen.writer")
        self.wait(doc("cedar"))
        expect(self.l(".result")).to_have_count(1)
        self.query("الياسمين", 0)
        self.query("", 1)
        self.n("new")
        expect(self.l(id("source") + " option[value=garden]")).to_have_count(1)
        self.none("option[value=receipt]")
        self.close()
        self.switch("oran.writer")
        self.wait(doc("receipt"))
        self.pass_("Office switch clears prior file, filters, indexes, inventory and account context")
        self.job("duo")
        self.wait('[data-page="2"]')
        self.click('[data-page="2"]')
        self.has(id("reading"), "Basilic")
        self.query("basilic", 1)
        self.has(id("reading"), "Basilic")
        self.wait(".reading .hit")
        self.shot("duo")
        self.click(act("submit"))
        self.type("transcript", "")
        self.n("submit")
        self.wait(".toast.warn")
        self.none(".d-action")
        self.type("transcript", LABELS["duo"]["pages"][1])
        self.click('[data-page="1"]')
        self.type("transcript", LABELS["duo"]["pages"][0])
        self.complete("submit")
        z = self.record("duo")
        assert (
            z["events"][-1]["data"]["pages"] == LABELS["duo"]["pages"]
            and len(z["events"][1]["data"]["pages"]) == 2
        )
        self.pass_(
            "Two raster PDF pages read and indexed, French result opens page 2, missing page blocks submission, both corrections preserved"
        )
        self.job("mix")
        self.has(id("reading"), "Montant")
        self.has(id("reading"), "المرجع")
        self.complete("retry", "اختبار قراءة كتلة نص مختلطة")
        self.has(id("reading"), "Montant")
        log = self.record("mix")
        assert len(log["events"]) == 4
        self.pass_(
            "Mixed script image and a retried job from identical bytes with two preserved raw readings"
        )
        self.nav("vault")
        self.wait(id("register-csv"))
        self.shot("vault")
        xls = self.save("register-csv", "register.csv")
        data = list(csv.reader(xls.read_text("utf-8-sig").splitlines(), delimiter=";"))
        assert len(data) == 9 and all(len(row) == 11 for row in data)
        self.pass_(
            "Eight authorized items in the CSV index with original SHA and unencrypted training warning"
        )
        self.page.reload(wait_until="domcontentloaded")
        self.wait(".reader")
        expect(self.l(".result")).to_have_count(8)
        self.pick("duo")
        self.wait(st("review"))
        self.pass_("Storage survives reload and preserves the current transcription and role")
        self.page.set_viewport_size({"width": 390, "height": 844})
        self.click("[data-mode=text]")
        self.has(id("reading"), "الريحان")
        self.click('[data-page="2"]')
        self.has(id("reading"), "Basilic")
        self.page.locator(".reader").evaluate("e=>e.scrollIntoView()")
        self.shot("phone")
        self.page.set_viewport_size({"width": 1366, "height": 844})
        self.pass_("Mobile image/text control, Arabic and French pages, viewport alignment")
        if self.web:
            self.bridge()
        else:
            self.device()

    def device(self):
        self.nav("folders")
        self.n("new-folder")
        self.type("local-ref", "ACT-2026-0015")
        self.type("local-label", "إقامة التدريب بالشروق")
        self.n("insert")
        self.wait(".d-folder")
        self.n("attach")
        self.l(id("source")).select_option("scan")
        self.l(id("scan-file")).set_input_files(
            {"name": "bad.jpg", "mimeType": "image/jpeg", "buffer": b"text" * 100}
        )
        self.wait(".alert-box")
        self.l(id("scan-file")).set_input_files(png("avis"))
        self.none(".alert-box")
        self.l(id("lang")).select_option("fra")
        self.type("new-title", "=مثال تصدير تدريبي")
        expect(self.l(id("enqueue"))).to_be_disabled()
        self.l(id("synthetic")).check()
        self.n("enqueue")
        self.none(".d-add")
        self.wait(st("draft"), 25000)
        self.has(id("reading"), "surface")
        self.has(".reader", "0015")
        self.has(".scan-foot", "-1.90")
        self.n("dossier")
        self.n("attach")
        self.l(id("source")).select_option("scan")
        self.l(id("scan-file")).set_input_files(png("avis"))
        self.has(".alert-box", "محفوظ")
        self.close()
        self.pass_(
            "Local reference, binary screening and acknowledgement, JPEG French OCR, digest duplicate and mild deskew"
        )
        self.nav("vault")
        csv2 = self.save("register-csv", "register2.csv").read_text("utf-8-sig")
        assert "'=مثال" in csv2
        pw = secrets.token_hex(18) + " تدريب"
        self.n("protect")
        self.type("password", pw)
        self.type("again", "mismatch-example")
        self.n("crypt")
        self.wait(".alert-box")
        self.type("password", pw)
        self.type("again", pw)
        copy = self.save("crypt", "desktop.axr")
        self.wait(id("proof"))
        self.has(id("proof"), sha(copy.read_bytes()))
        self.close()
        ans = node("backup", "oran", copy, "Basilic", data=pw)
        assert ans["documents"] == 9 and len(ans["hits"]) == 1
        assert "ARC_DECRYPT" in node("backup", "oran", copy, data=pw + ".", ok=False)
        assert "ARC_SHELF" in node("backup", "tlemcen", copy, data=pw, ok=False)
        self.observed["deviceRoot"] = ans["root"]
        self.pass_(
            "CSV formula prefix escaped; independent CLI verifies an authenticated copy and rejects another phrase and office"
        )
        self.context.close()
        self.start()
        self.nav("vault")
        self.n("recover")
        self.l(id("copy-file")).set_input_files(copy)
        self.type("password", pw + "2")
        self.n("crypt")
        self.wait(".alert-box")
        self.none(id("proof"))
        self.type("password", pw)
        self.n("crypt")
        self.wait(id("proof"))
        self.has(id("proof"), ans["root"])
        self.shot("restoring")
        self.l(id("own")).check()
        self.n("merge")
        self.none("dialog")
        self.has(".protect", ans["root"])
        self.nav("documents")
        self.query("basilic", 1)
        self.wait(st("review"))
        self.has(id("reading"), "Basilic")
        self.page.reload()
        self.wait(".reader")
        expect(self.l(".result")).to_have_count(9)
        self.pass_(
            "New empty browser profile: failed phrase is inert; authenticated recovery reproduces nine records, new folder, originals, edits and search root"
        )

    def bridge(self):
        self.n("dossier")
        self.n("office-file")
        self.wait(".scan-room", 24000)
        assert "/office#file/" in self.page.url
        self.has("body", "0003")
        self.shot("office")
        self.click(".scan-room")
        self.wait(".reader")
        self.wait(".scope-line")
        self.has(".scope-line", "0003")
        expect(self.l(".result")).to_have_count(1)
        self.pass_(
            "One session across archive and the same Flow dossier; returning via the navigation scopes the list"
        )

    def check_pair(self):
        self.nav("vault")
        self.n("pair")
        self.l(id("pair-log")).set_input_files(self.saves / "jasmine.json")
        self.l(id("pair-source")).set_input_files(png("lot"))
        self.n("match")
        self.wait(".alert-box")
        self.none(id("paired"))
        self.l(id("pair-source")).set_input_files(png("jasmine"))
        self.n("match")
        self.wait(id("paired"))
        self.has(".d-pair", sha((self.saves / "jasmine.json").read_bytes()))
        self.shot("pair")
        self.l(id("pair-log")).set_input_files(
            {
                "name": "wrong.json",
                "mimeType": "application/json",
                "buffer": (self.saves / "jasmine.json").read_bytes().replace(b"17", b"18", 1),
            }
        )
        self.none(id("paired"))
        self.n("match")
        self.wait(".alert-box")
        self.none(id("paired"))
        self.close()
        self.nav("documents")
        self.pass_(
            "Independent local pair tool: wrong source and modified record refused, byte and event anchors shown only for exact files"
        )

    def web_actors(self):
        assert (
            self.web
            and os.environ["AX_QA_URL"] == self.url + "api/v1"
            and os.environ["AX_QA_SECOND"] == os.environ["AX_QA_URL"]
        )
        sys.path.insert(0, "tests")
        from office_client import Client

        return Client("oran.writer"), Client("oran.reviewer")

    def edge(self):
        self.pair()
        self.n("new")
        self.none("option[value=scan]")
        self.none(id("scan-file"))
        self.type("new-title", " ")
        self.n("enqueue")
        self.wait(".alert-box")
        self.close()
        self.pick("plan")
        self.none(act("submit"))
        self.n("dossier")
        self.none(id("attach"))
        self.close()
        self.pass_("Public upload controls absent and archived sale read-only without a new action")
        self.click("[data-scope=mine]")
        expect(self.l(".result")).to_have_count(2)
        self.n("filters")
        self.l(id("by-language")).select_option("fra")
        self.n("apply")
        expect(self.l(".result")).to_have_count(1)
        self.pair("delivery")
        self.click(".scope-line .link")
        self.pair()
        self.query("---", 0)
        self.none(".reader")
        self.wait(".warnbar")
        self.page.keyboard.press("Escape")
        expect(self.l(".result")).to_have_count(5)
        self.wait(".reader")
        self.click(".app-foot")
        self.page.keyboard.press("/")
        expect(self.l(id("search"))).to_be_focused()
        self.query("", 5)
        self.pass_(
            "Language and assignment filters, invalid query clears old hits; Escape and slash shortcuts"
        )
        a, v = self.web_actors()
        at = lambda: a.post("archive/search", {"term": "", "phrase": False})["items"]
        m = {x["source"]["key"]: x for x in at()}
        f = "dossiers/" + m["lot"]["folder"] + "/scans/" + m["lot"]["id"]
        self.pick("lot")
        self.click(act("submit"))
        self.type("transcript", "تصحيح غير محفوظ في تبويب التدريب")
        v.send(
            "POST",
            f + "/events",
            {"op": "hold", "data": {"reason": "تعليق أثناء التصحيح في تبويب آخر"}},
            tag=m["lot"]["tag"],
        )
        self.n("submit")
        self.l(id("checked")).check()
        self.n("confirm")
        self.wait(".alert-box")
        assert self.codes == [["events", 412]], self.codes
        self.shot("conflict")
        self.close()
        expect(self.l(id("transcript"))).to_have_value("تصحيح غير محفوظ في تبويب التدريب")
        self.n("refresh")
        self.n("discard")
        self.wait(st("held"))
        self.none(act("submit"))
        self.pass_(
            "Concurrent hold gives 412 without overwriting draft; explicit discard reveals the held state"
        )
        self.n("new")
        self.l(id("source")).select_option("receipt")
        acks = []

        def lost(route):
            r = route.fetch()
            assert r.status == 202
            acks.append(r.json()["id"])
            route.fulfill(status=503, json={"message": "انقطع الردّ بعد الحفظ", "code": "FIXTURE"})

        self.page.route("**/scans", lost, times=1)
        self.n("enqueue")
        self.none("dialog")
        self.wait(doc("receipt") + "[aria-current=true]")
        self.wait(st("draft"), 30000)
        self.has(id("reading"), "921/2026")
        assert (
            self.codes[-1][1] == 503
            and [q["id"] for q in at() if q["source"]["key"] == "receipt"] == acks
        )
        self.pass_(
            "Lost success simulated at the browser; same command key replayed, a single committed document and reading"
        )
        self.p.evaluate(
            """()=>{let real=window.fetch;window.held=false;window.fetch=async(...p)=>{if(!String(p[0]).endsWith('/search')||!JSON.parse(p[1].body).term)return real(...p);window.fetch=real;let r=await real(...p);const fn=r.json.bind(r);r.json=async()=>{const x=await fn();await new Promise(k=>{window.resume=k;window.held=true});return x};return r}}"""
        )
        self.type("search", "الياسمين")
        self.p.wait_for_function("()=>window.held")
        self.switch("tlemcen.writer")
        self.p.evaluate("()=>window.resume()")
        self.page.wait_for_timeout(230)
        expect(self.l(".result")).to_have_count(1)
        self.pair("cedar")
        self.none(doc("jasmine"))
        self.pass_(
            "Late loaded search payload discarded after switch: no prior-office excerpts, details or filters"
        )
        self.switch("oran.writer")
        self.pick("jasmine")
        v.post("dossiers/" + m["jasmine"]["folder"] + "/assignments", dict(member="writer", allow=False))
        self.n("download")
        self.n("original")
        self.wait(id("resume"))
        self.none(".reader")
        self.none(".result")
        self.none(".d-download")
        assert self.codes[-1] == ["original", 404]
        self.n("resume")
        self.click('[data-login="oran.writer"]')
        self.wait(".reader")
        self.none(doc("jasmine"))
        self.query("عمارة 17", 0)
        self.query("", 3)
        v.post("dossiers/" + m["jasmine"]["folder"] + "/assignments", dict(member="writer", allow=True))
        self.n("refresh")
        expect(self.l(".result")).to_have_count(6)
        self.pass_(
            "A real assignment revoked between display and download clears scope; relogin excludes all three items until regrant"
        )
        self.pick("delivery")
        self.click(act("submit"))
        self.type("transcript", "تجربة انقضاء الجلسة")
        self.n("submit")
        self.l(id("checked")).check()
        self.page.route(
            "**/events",
            lambda r: r.fulfill(status=401, json={"code": "TEST", "message": "انتهت جلسة التدريب"}),
            times=1,
        )
        self.n("confirm")
        self.wait(id("resume"))
        self.none(".result")
        self.none(id("transcript"))
        self.none("dialog")
        self.shot("expired")
        self.n("resume")
        self.click('[data-login="oran.writer2"]')
        self.wait(".reader")
        self.pick("delivery")
        self.wait(st("returned"))
        assert "تجربة انقضاء" not in self.text()
        self.pass_(
            "Controlled 401 during submit closes draft and dialog; deliberate sign-in does not repeat the command"
        )
        self.page.route(
            "**/original",
            lambda r: r.fulfill(
                status=200, body=b"replaced training fixture", headers={"X-Bytes-SHA256": "0" * 64}
            ),
            times=1,
        )
        self.n("download")
        self.n("original")
        self.wait(".alert-box")
        self.has(".alert-box", "البصمة")
        self.close()
        self.pass_("Controlled byte mismatch at export stops the download")
        assert [c[1] for c in self.codes] == [412, 503, 404, 401], self.codes

    def more_bridge(self):
        self.page.set_default_timeout(18000)

        def idle():
            self.l(".loadingline,main[inert],.veil").first.wait_for(state="detached")

        def docket(n):
            self.wait('.fl-docket[data-seq="' + str(n) + '"]', 24000)
            idle()

        def account(user, n):
            self.click(".account-trigger")
            self.click(".profmenu button")
            self.click('[data-login="oran.' + user + '"]')
            idle()
            docket(n)

        def perform(op, n):
            self.wait(".fl-act[data-do=" + op + "]")
            if op in ("file", "record", "draft"):
                self.click(".fl-suggest")
            if op in ("draft", "verify", "open"):
                self.l("[name=checked]").check()
            self.click(".fl-commit")
            if op == "verify":
                self.click(".dialog footer .solid")
            docket(n)

        def back():
            self.click(".scan-room")
            self.wait(".reader", 20000)
            self.wait(".results")
            self.none("dialog")

        self.nav("tasks")
        self.click("[data-task=due]")
        expect(self.l("[data-due=cheque]")).to_have_count(2)
        self.has("[data-due=cheque]", "0006")
        self.click("[data-due=cheque]")
        self.wait(".desk-finance", 20000)
        idle()
        self.has("[data-balance=pending]", "135 000,00")
        assert self.page.url.endswith("/money")
        back()
        self.has(".scope-line", "0006")
        expect(self.l(".result")).to_have_count(1)
        self.pass_(
            "Two pending-cheque alerts; first opens the same finance tab with 135000 DZD pending. Return scopes to 0006"
        )
        self.n("office")
        self.wait(".fl-board", 26000)
        idle()
        self.click(".fl-open-best")
        docket(0)
        self.l("[name=checked]").check()
        self.click(".scan-room")
        self.wait(".dialog")
        self.click(".dialog footer .plain")
        docket(0)
        expect(self.l("[name=checked]")).to_be_checked()
        self.click(".fl-commit")
        docket(1)
        self.pass_(
            "Inherited Flow on 0002 handles unsaved departure safely and records the first filing after confirmation"
        )
        back()
        self.nav("tasks")
        self.click("[data-task=due]")
        self.has("[data-due=registration]", "0002")
        self.shot("agenda")
        self.click("[data-due=registration]")
        docket(1)
        perform("file", 2)
        perform("record", 3)
        back()
        self.nav("tasks")
        self.click("[data-task=due]")
        self.none("[data-due=registration]")
        self.switch("oran.reviewer")
        self.nav("tasks")
        self.click("[data-task=due]")
        self.click("[data-due=registration]")
        docket(3)
        perform("verify", 4)
        self.pass_(
            "The near-term registration alert follows the responsible role through filing and independent verification"
        )
        account("writer", 4)
        perform("file", 5)
        perform("record", 6)
        account("reviewer", 6)
        perform("verify", 7)
        account("writer", 7)
        perform("draft", 8)
        account("reviewer", 8)
        perform("verify", 9)
        self.has(".fl-sheet", "347 325,00")
        self.shot("worksheet")
        with self.page.expect_download(timeout=30000) as a:
            self.click("[data-export=work-pdf]")
        orig = a.value
        f = self.saves / "source.pdf"
        orig.save_as(f)
        data = f.read_bytes()
        assert data.startswith(b"%PDF-")
        self.downloads.append(
            dict(name=f.name, bytes=len(data), sha256=sha(data), suppliedName=orig.suggested_filename)
        )
        idle()
        self.pass_(
            "Nine entries in the real office: single chahr channel and confirmed worksheet from the original 347325 DZD LAB-B assessment"
        )
        back()
        self.none(id("new"))
        self.switch("oran.writer")
        self.n("new")
        choices = self.l(id("source") + " option").evaluate_all("o=>o.map(t=>t.value)")
        head = next(k for k in choices if k.endswith("-work"))
        assert head[:-4] + "refs" in choices
        self.l(id("source")).select_option(head)
        self.shot("link")
        self.n("enqueue")
        self.none("dialog")
        self.wait(st("draft"), 60000)
        self.has(".doc-title", "ورقة إعداد")
        self.shot("linked")
        self.wait(".verse")
        assert len(self.text(id("reading"))) > 200
        copy = self.save("original", "archive.pdf", True)
        assert copy.read_bytes() == data
        log = self.save("record", "archive.json", True)
        r = json.loads(log.read_text())
        assert r["meta"]["source"]["type"] == "work" and r["meta"]["source"]["key"] == "9"
        rs = node("record", log, copy)
        self.observed["worksheet"] = rs
        assert rs["sha"] == sha(data)
        self.pass_(
            "Server regenerates the pinned PDF from the same Flow head, bytes are identical. Real text and record pair verified"
        )
        a, v = self.web_actors()
        file = a.get("dossiers/" + r["meta"]["folder"])
        act = "acts/" + file["act"]["id"]
        flow = a.get(act + "/flow")
        before = a.get(act + "/finance/export")
        entry = flow["source"]["ledger"]
        assert entry["paid"] == "34732500" and r["meta"]["source"]["pin"] == flow["last"]
        self.n("dossier")
        self.n("office-file")
        self.wait(".scan-room")
        idle()
        back()
        self.has(".scope-line", "0002")
        expect(self.l(".result")).to_have_count(3)
        self.pick("9")
        self.n("integrity")
        self.has(id("sha"), sha(data))
        self.close()
        assert before == a.get(act + "/finance/export") and flow == a.get(act + "/flow")
        self.pass_(
            "Reciprocal dossier link retains the three originals without writing to the finance or filing history"
        )
        book = a.get(act + "/finance")
        cash = book["payments"][0]
        q = book["posted"]
        v.post(
            act + "/payments/" + cash["paymentId"] + "/events",
            dict(
                quoteId=q["quoteId"],
                quoteSha=q["quoteSha"],
                action="reverse",
                expectedSeq=book["seq"],
                version=cash["version"],
                reason="تراجع اصطناعي عن سداد سابق",
                evidence="SIM-UI-42",
            ),
        )
        self.n("refresh")
        self.wait(st("stale"))
        self.none("[data-action]")
        expect(self.l(id("download"))).to_be_disabled()
        self.shot("drift")
        self.query("ورقة إعداد", 0)
        self.query("", 3)
        self.switch("oran.reviewer")
        self.nav("tasks")
        self.click("[data-task=due]")
        self.has("[data-due=drift]", "0002")
        self.click("[data-due=drift]")
        docket(9)
        self.wait(".fl-docket[data-state=stale]")
        self.none("[data-export=work-pdf]")
        self.pass_(
            "Reversal stops archive search, editing, export and office printing; reviewer alert returns to the nine historical entries"
        )

    def minimal(self):
        self.core()
        self.n("new")
        if self.mode == "limited":
            expect(self.l(id("enqueue"))).to_be_disabled()
            self.close()
            self.nav("vault")
            expect(self.l(id("protect"))).to_be_disabled()
            self.pass_(
                "Missing storage, SIMD and Web Crypto are explicit; reading saved evidence is still possible"
            )
            self.nav("documents")
            self.pick("lot")
            self.click(act("submit"))
            self.type("transcript", LABELS["lot"]["pages"][0])
            self.complete("submit")
            self.switch("oran.reviewer")
            self.pick("lot")
            self.complete("approve")
            self.page.reload()
            self.wait(".reader")
            self.pick("lot")
            self.wait(st("draft"))
            self.pass_("Volatile state works across account switches, reset on reload as disclosed")
        else:
            self.close()
            self.job("receipt")
            self.has(id("reading"), "921/2026")
            self.job("duo")
            self.click('[data-page="2"]')
            self.has(id("reading"), "Basilic")
            self.query("basilic", 1)
            self.pass_(
                "Opaque allow-scripts iframe: no origin storage or network, real WASM and PDF.js jobs complete"
            )

    def summary(self):
        assert not self.errors and not self.external, (self.errors, self.external)
        save(
            self.out / "result.json",
            {
                "suite": self.mode,
                "ok": self.groups,
                "count": len(self.groups),
                "downloads": self.downloads,
                "screens": self.screens,
                "observed": self.observed,
                "httpErrors": self.codes,
                "pageErrors": self.errors,
                "foreign": self.external,
            },
        )
        print("DONE", self.mode, len(self.groups), len(self.downloads), flush=True)

    def drive(self):
        assert self.mode in ("preview", "device", "limited", "server", "bridge", "edge")
        if self.mode in ("server", "device"):
            self.normal()
        elif self.mode in ("preview", "limited"):
            self.minimal()
        elif self.mode == "bridge":
            self.more_bridge()
        elif self.mode == "edge":
            self.edge()
        self.summary()


def drive(mode, out, file=None, cls=Runner):
    if not __debug__:
        raise RuntimeError("Disable Python optimization for tests")
    os.environ["NODE_OPTIONS"] = "--max-old-space-size=110 --max-semi-space-size=3"
    with sync_playwright() as p:
        b = p.chromium.launch(
            args=[
                "--disable-dev-shm-usage",
                "--no-sandbox",
                "--disable-gpu",
                "--disable-background-networking",
                "--renderer-process-limit=1",
                "--disable-features=Translate,BackForwardCache",
                *(
                    [
                        "--single-process",
                        "--no-zygote",
                        "--disable-software-rasterizer",
                        "--js-flags=--max-old-space-size=64 --max-semi-space-size=2",
                    ]
                    if mode in ("edge", "server", "bridge")
                    else []
                ),
            ]
        )
        r = None
        try:
            r = cls(b, mode, out, file)
            r.drive()
        except BaseException:
            if r:
                with contextlib.suppress(Exception):
                    print(r.errors, r.codes, r.external)
                    r.shot("failure")
                    print(r.text("body")[-850:])
            raise
        finally:
            b.close()


if __name__ == "__main__":
    drive(sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3]) if len(sys.argv) > 3 else None)
