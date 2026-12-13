"""End-to-end acceptance for the synthetic UI. Dedicated local *_qa database and a running worker required."""

from pathlib import Path
import os, io, json, hashlib, zipfile, datetime
from urllib.parse import urlparse
from docx import Document
from playwright.sync_api import sync_playwright, expect

expect.set_options(timeout=16000)
root = Path(__file__).resolve().parents[1]
os.chdir(root)
base = os.environ["AX_BROWSER_URL"]
assert (
    urlparse(base).hostname in ("127.0.0.1", "localhost")
    and os.environ["AX_DEMO"] == "1"
    and os.environ["AX_PG_DATABASE"].endswith("_qa")
)
qa = root / "qa"
qa.mkdir(exist_ok=True)
tmp = Path(os.environ.get("AX_SCREENSHOTS", str(qa / "screens")))
tmp.mkdir(exist_ok=True, parents=True)
play = sync_playwright().start()
br = play.chromium.launch(args=["--no-sandbox", "--disable-dev-shm-usage"])
external = []
errors = []
console = []
http = []
cases = []
shots = []
wordReport = {}
widths = [320, 360, 390, 430, 560, 680, 768, 820, 960, 1024, 1160, 1280, 1440, 1680]
sized = {}
requests = []


def done(name):
    cases.append(name)
    print("PASS %02d" % len(cases), name, flush=True)


def network(r):
    u = urlparse(r.url)
    if u.scheme in ("http", "https") and u.netloc != urlparse(base).netloc:
        external.append(u.netloc)
    if r.method in ("PUT", "PATCH"):
        requests.append(
            (
                r.method,
                r.headers.get("idempotency-key"),
                r.headers.get("if-match"),
                hashlib.sha256(r.post_data.encode()).hexdigest(),
            )
        )


def page(w=1440, h=940):
    c = br.new_context(
        viewport={"width": w, "height": h},
        locale="ar-DZ",
        timezone_id="Africa/Algiers",
        permissions=["clipboard-read", "clipboard-write"],
        accept_downloads=True,
    )
    p = c.new_page()
    p.set_default_timeout(16000)
    p.on("request", network)
    p.on("pageerror", lambda e: errors.append(str(e)))
    p.on(
        "response",
        lambda r: http.append([r.status, urlparse(r.url).path.split("/")[-1]])
        if r.status >= 400
        else None,
    )
    p.on(
        "console",
        lambda m: console.append(m.text[:360])
        if m.type in ("error", "warning") and "Failed to load resource" not in m.text
        else None,
    )
    p.goto(base + "#home", wait_until="networkidle")
    p.wait_for_selector(".hero")
    fonts(p)
    return p


def fonts(p):
    p.evaluate("document.fonts.ready")


def shot(p, name):
    fonts(p)
    p.screenshot(path=tmp / (name + ".png"), animations="disabled")
    shots.append(name)


def widths_check(p, area):
    old = p.viewport_size
    for w in widths:
        p.set_viewport_size({"width": w, "height": 836})
        p.evaluate("document.body.offsetHeight")
        info = p.evaluate(
            """()=>({w:document.documentElement.scrollWidth,h:innerWidth,over:[...document.querySelectorAll('button,input,.panel,.file-row,.toolbar,.paper')].filter(x=>{let r=x.getBoundingClientRect(),st=getComputedStyle(x);return r.width>0&&st.visibility==='visible'&&(r.left<-1||r.right>innerWidth+1)&&!x.closest('.editor-side,.version-list-scroll,.file-tabs,.filter-tabs,.rail,.segmented')}).map(e=>e.className).slice(0,8)})"""
        )
        assert info["w"] <= w + 1 and not info["over"], (area, w, info)
    sized[area] = len(widths)
    p.set_viewport_size(old)


def tab(p, x):
    p.locator(f'[data-tab="{x}"]').click()
    p.wait_for_url("**/" + x)
    p.locator(f'[data-tab="{x}"].on').wait_for()


def nav(p, x):
    p.locator(
        '.navgroups .navlink[title="' + x + '"],.navfoot .navlink[title="' + x + '"]'
    ).first.click()


def login(p, k, w="oran"):
    p.locator(".account-trigger").click()
    p.locator(".profmenu button").first.click()
    if w == "tlemcen":
        p.locator(".dialog .segmented button").last.click()
    p.locator(f'[data-login="{w}.{k}"]').click()
    p.locator(".veil").wait_for(state="detached")
    p.locator(".loadingline").wait_for(state="detached")
    p.wait_for_load_state("domcontentloaded")


def clicktext(p, t):
    p.get_by_text(t, exact=True).first.click()


def confirm(p, why=""):
    if why:
        p.locator(".dialog textarea").fill(why)
    p.locator(".dialog footer .btn").first.click()
    p.locator(".dialog").wait_for(state="detached")
    p.locator(".loadingline").wait_for(state="detached")


def until(p, x):
    p.locator(x).first.wait_for()


def save(p):
    p.keyboard.press("Control+s")
    expect(p.locator(".savebtn")).to_have_text("محفوظ")
    p.locator(".loadingline").wait_for(state="detached")


def revision(p, n):
    expect(p.locator(".document-identity .version")).to_have_text("إصدار " + str(n))


def find(p, ref):
    p.keyboard.press("Control+k")
    p.locator(".dialog input[type=search]").fill(ref)
    p.keyboard.press("Enter")
    until(p, ".file-tabs")
    p.locator(".loadingline").wait_for(state="detached")


def step(p, n):
    p.locator(".step-panel button[type=submit]").click()
    if n <= 4:
        expect(p.locator(".step-panel .block-title span")).to_have_text(
            f"الخطوة {n} من 4"
        )
        p.locator("fieldset:not(:disabled)").wait_for()
    else:
        until(p, ".token")
        p.locator(".loadingline").wait_for(state="detached")


def rdoc(p):
    return p.evaluate(
        """async()=>{let id=location.hash.split('/')[1];let res=await fetch('/api/v1/dossiers/'+id,{headers:{Authorization:'Bearer '+sessionStorage.getItem('ax.session')}});return res.json()}"""
    )


def wait_branch(p, q):
    p.wait_for_function("()=>" + q)


def plain(p):
    return p.locator(".preview-paper").first.evaluate(
        "el=>[...el.querySelectorAll('h1,h2,p')].map(x=>x.textContent)"
    )


def as_download(p, selector):
    with p.expect_download(timeout=18000) as obj:
        p.locator(selector).first.click()
    download = obj.value
    data = download.path().read_bytes()
    return download.suggested_filename, data


def editEnd(p, selector):
    p.locator(selector).focus()
    p.keyboard.press("Control+End")


def hold_body(p, path, method="GET", body="json"):
    # Delay only UI consumption of ONE actual response. PostgreSQL and HTTP run normally.
    p.evaluate(
        """([suffix, verb, body])=>{
      const old = window.fetch;
      window.waitingForTest = false;
      window.fetch = async function(url, init={}) {
        if(!(String(url).includes(suffix) && (init.method||'GET')===verb)) return old.call(this,url,init);
        window.fetch = old;
        const result = await old.call(this,url,init);
        const read = result[body].bind(result);
        result[body] = async () => {
          const bytes = await read();
          await new Promise(resolve => {window.releaseTest=resolve;window.waitingForTest=true});
          return bytes;
        };
        return result;
      };
    }""",
        [path, method, body],
    )


def arrived(p):
    p.wait_for_function("()=>window.waitingForTest===true", timeout=15000)


def release(p):
    p.evaluate(
        """async()=>{window.releaseTest();await new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)));}"""
    )


def late_responses(p):
    p.set_viewport_size({"width": 1300, "height": 865})
    year = str(datetime.date.today().year)
    current = "ACT-" + year + "-0014"
    other = "ACT-" + year + "-0013"
    find(p, current)
    expect(p.locator(".document-identity .ref-code")).to_have_text(current)
    until(p, "#f-seller")
    hold_body(p, "/dossiers/")
    p.locator(".topbar .reload").click()
    arrived(p)
    p.locator("#f-seller").fill("تعديل بدأ أثناء التحديث")
    release(p)
    p.locator(".loadingline").wait_for(state="detached")
    expect(p.locator("#f-seller")).to_have_value("تعديل بدأ أثناء التحديث")
    save(p)
    saved = rdoc(p)
    assert saved["form"]["sellers"][0]["name"] == "تعديل بدأ أثناء التحديث"
    done(
        "A delayed refresh cannot replace typing made while the document GET was pending"
    )

    hold_body(p, "/document", "PUT")
    p.locator("#f-seller").fill("حفظ معلق")
    p.keyboard.press("Control+s")
    arrived(p)
    p.locator("#f-seller").fill("التعديل الأحدث قيد الحفظ")
    p.locator("#f-buyer").fill("تحديث طرف ثان")
    release(p)
    expect(p.locator(".savebtn")).to_have_text("محفوظ")
    latest = rdoc(p)
    assert len(latest["versions"]) == len(saved["versions"]) + 2
    assert latest["form"]["sellers"][0]["name"] == "التعديل الأحدث قيد الحفظ"
    assert latest["form"]["buyer"]["name"] == "تحديث طرف ثان"
    assert (
        p.locator("[data-field=seller]").all_text_contents()
        == ["التعديل الأحدث قيد الحفظ"] * 3
    )
    done(
        "New typing during an acknowledged-but-held PUT is saved in order with both fields and no duplication"
    )

    p.evaluate(
        """()=>{window.wrongDownloads=[];document.addEventListener('click',e=>{if(e.target.matches('a[download]')) window.wrongDownloads.push(e.target.download)},true)}"""
    )
    hold_body(p, "/artifacts/", "GET", "blob")
    p.locator(".documentbar .word").click()
    arrived(p)
    find(p, other)
    expect(p.locator(".document-identity .ref-code")).to_have_text(other)
    release(p)
    expect(p.locator(".documentbar .word")).to_be_enabled()
    assert p.evaluate("window.wrongDownloads") == []
    done(
        "A late Word download cannot be dispatched with the reference of a different dossier"
    )

    hold_body(p, "/workspace")
    p.locator(".bell").click()
    arrived(p)
    login(p, "writer", "tlemcen")
    until(p, ".hero")
    name = p.locator(".account-trigger b").inner_text()
    expect(p.locator(".office-switch")).to_contain_text("تلمسان")
    release(p)
    expect(p.locator(".office-switch")).to_contain_text("تلمسان")
    expect(p.locator(".account-trigger b")).to_have_text(name)
    p.keyboard.press("Control+k")
    p.locator(".dialog input[type=search]").fill(current)
    expect(p.locator(".dialog .hit")).to_have_count(0)
    assert p.evaluate("window.wrongDownloads") == []
    p.keyboard.press("Escape")
    done(
        "An Oran workspace response arriving after the switch to Tlemcen cannot repopulate account or search"
    )


def test(p):
    widths_check(p, "dashboard")
    shot(p, "home")
    p.set_viewport_size({"width": 390, "height": 844})
    shot(p, "phone")
    p.set_viewport_size({"width": 1440, "height": 940})
    assert p.locator(".file-row.entry").count() > 0
    assert p.evaluate("document.fonts.check('14px \"IBM Plex Sans Arabic\"','وهران')")
    p.locator(".stat").nth(2).click()
    assert p.locator(".entry .state-review").count() == p.locator(".entry").count() > 0
    p.locator(".box-head .tiny-tag").click()
    p.locator(".bell").click()
    until(p, ".alerts .hit")
    p.locator(".bell").click()
    p.locator(".stat").first.click()
    until(p, ".filter-tabs")
    p.locator(".filters input").fill("ACT-INVALID-QA")
    until(p, ".empty")
    clicktext(p, "مسح التصفية")
    p.locator(".filters select").first.select_option("house")
    assert p.locator(".entry .house").count() == p.locator(".entry").count() > 0
    widths_check(p, "files")
    done("Dashboard, notification queue, combined file filters and empty state")
    for label, selector in [
        ("الأطراف", ".personline"),
        ("فريق المكتب", ".team-grid"),
        ("الأرشيف", ".file-row.entry"),
        ("دليل الاستخدام", ".guide"),
        ("سجل النشاط", ".auditrow"),
        ("النماذج", ".models"),
    ]:
        nav(p, label)
        until(p, selector)
        p.set_viewport_size({"width": 340, "height": 775})
        assert p.evaluate("document.documentElement.scrollWidth") <= 341, label
        p.set_viewport_size({"width": 1440, "height": 940})
    p.locator(".models .btn:not(.solid)").first.click()
    until(p, ".dialog .preview-paper")
    assert len(plain(p)) == 13
    p.keyboard.press("Escape")
    p.locator(".dialog").wait_for(state="detached")
    done(
        "Role directory, archive, activity, team, help and a 6-clause template preview"
    )
    p.locator(".models .btn.solid").first.click()
    until(p, ".step-panel")
    widths_check(p, "intake")
    shot(p, "intake")
    clicktext(p, "تعبئة مثال تدريبي")
    p.locator("[name=date]").fill("2026-12-12")
    step(p, 2)
    clicktext(p, "إضافة بائع")
    p.locator("[name=seller1]").fill("كمال بن عيسى")
    p.locator("[name=share0]").fill("1/3")
    expect(p.locator(".step-actions .solid")).to_be_disabled()
    p.locator("[name=share1]").fill("٢/٣")
    expect(p.locator(".step-actions .solid")).to_be_enabled()
    until(p, ".step-panel .notice.warning")
    widths_check(p, "two-sellers")
    step(p, 3)
    p.locator("[name=area]").fill("١٠٦,٥٠")
    p.locator("[name=price]").fill("٨ ٥٠٠ ٠٠٠")
    p.locator(".step-panel input[type=date]").fill("2027-01-26")
    step(p, 4)
    widths_check(p, "model")
    step(p, 5)
    revision(p, 1)
    doc = rdoc(p)
    ref = doc["ref"]
    assert doc["form"]["area"] == "106.5" and doc["form"]["price"] == "8500000"
    assert (
        doc["document"]["roles"][0]["partyVersionId"]
        != doc["document"]["roles"][1]["partyVersionId"]
    )
    done(
        "Create: equal names, unequal exact shares, Arabic money/area and distinct party identities"
    )
    widths_check(p, "editor")
    p.locator("[data-field=seller]").first.click()
    expect(p.locator("#f-seller")).to_be_focused()
    p.locator("#f-seller").fill("بائع أول")
    assert p.locator("[data-field=seller]").all_text_contents() == ["بائع أول"] * 3
    assert p.locator("[data-field=seller2]").all_text_contents() == ["كمال بن عيسى"] * 3
    # Let this first change exercise the real debounced autosave rather than Ctrl+S.
    revision(p, 2)
    p.reload(wait_until="networkidle")
    expect(p.locator("#f-seller")).to_have_value("بائع أول")
    assert len(rdoc(p)["versions"]) == 2
    done(
        "Focus and autosave: changing one name refreshes three slots, survives reopening, preserves namesake"
    )
    p.locator(".batch-trigger").click()
    g = p.locator("[data-group=seller]")
    inp = g.locator(".proposal-row input")
    inp.nth(0).fill("ألف")
    inp.nth(1).fill("باء")
    p.locator("[data-group=titleNo] .proposal-row input").fill("SIM QA-REF 24")
    expect(p.locator(".dialog footer .solid")).to_be_disabled()
    until(p, ".proposal-group.collision")
    shot(p, "proposal")
    assert len(rdoc(p)["versions"]) == 2
    g.locator(".proposal-choices button").last.click()
    p.locator(".dialog footer .solid").click()
    p.locator(".dialog").wait_for(state="detached")
    revision(p, 3)
    assert p.locator("[data-field=seller]").all_text_contents() == ["باء"] * 3
    assert rdoc(p)["form"]["titleNo"] == "SIM QA-REF 24"
    done(
        "Conflicting batch visibly blocked, manual second choice and independent field committed atomically"
    )
    editor = "#clause-payment .ProseMirror"
    editEnd(p, editor)
    p.keyboard.press("Enter")
    p.keyboard.press("Control+b")
    p.keyboard.insert_text("شرط خاص")
    p.keyboard.press("Control+b")
    p.keyboard.insert_text("، الطرف المشتري: ")
    p.locator(".toolbar-menu .tooltext").click()
    p.locator("[data-insert=buyer]").click()
    expect(p.locator(editor + " strong")).to_have_text("شرط خاص")
    expect(p.locator(editor + " .token[data-field=buyer]")).to_have_count(1)
    save(p)
    done("Tiptap multiline Arabic, bold and atomic insertion at the caret")
    sel = """e=>{e.closest('.ProseMirror').focus();let r=document.createRange();r.selectNode(e);let s=window.getSelection();s.removeAllRanges();s.addRange(r);document.dispatchEvent(new Event('selectionchange'))}"""
    token = p.locator("#clause-purpose .token[data-field=seller]").first
    source_id = token.get_attribute("data-occurrence")
    source_ref = f'[data-occurrence="{source_id}"]'
    target = "#clause-delivery .ProseMirror"
    before_copy = p.locator(target).text_content()
    token.evaluate(sel)
    p.keyboard.press("Control+c")
    editEnd(p, target)
    p.keyboard.press("Control+v")
    expect(p.locator(target + " .token[data-field=seller]")).to_have_count(2)
    fresh = p.locator(target + " .token[data-field=seller]").last
    uid = fresh.get_attribute("data-occurrence")
    assert uid and uid != source_id and p.locator(source_ref).count() == 1
    assert p.locator(target).text_content() == before_copy + "باء"
    same = f'[data-occurrence="{uid}"]'
    fresh.evaluate(sel)
    p.keyboard.press("Control+x")
    expect(p.locator(same)).to_have_count(0)
    assert p.locator(target).text_content() == before_copy
    editEnd(p, editor)
    p.keyboard.insert_text("، والبائع الأول: ")
    p.keyboard.press("Control+v")
    expect(p.locator(editor + " " + same)).to_have_count(1)
    assert (
        p.locator(editor)
        .text_content()
        .endswith("شرط خاص، الطرف المشتري: ريم عبدلي، والبائع الأول: باء")
    )
    save(p)
    p.reload(wait_until="networkidle")
    until(p, editor + " " + same)
    assert p.locator("#clause-purpose " + source_ref).count() == 1
    assert p.locator(target).text_content() == before_copy
    ids = p.locator(".token").evaluate_all("els=>els.map(x=>x.dataset.occurrence)")
    assert len(ids) == len(set(ids))
    done(
        "Chromium clipboard: copy allocates a fresh occurrence; cut/move retains uid through save/reload"
    )
    before_paste = p.locator(editor).text_content()
    # The synthetic paste fires immediately after the native caret move, before the next animation frame.
    editEnd(p, editor)
    p.locator(editor).evaluate(
        """e=>{let d=new DataTransfer();d.setData('text/plain',' · نص & <ABC> مع اسم Latin.');d.setData('text/html','<h1>Not imported</h1>');e.dispatchEvent(new ClipboardEvent('paste',{clipboardData:d,bubbles:true,cancelable:true}))}"""
    )
    assert (
        p.locator(editor).text_content() == before_paste + " · نص & <ABC> مع اسم Latin."
    )
    assert not p.locator(editor + " h1").count()
    save(p)
    p.locator(".add-clause").click()
    new = '[data-clause^="c."]'
    until(p, new)
    p.locator(new + " input").fill("بيانات إضافية")
    p.locator(new + " .ProseMirror").focus()
    p.keyboard.insert_text("إضافة اختبارية.")
    save(p)
    expect(p.locator(".paper-clause")).to_have_count(7)
    p.locator(".editor-tabs button").nth(1).click()
    row = p.locator(".outline-row").filter(has_text="بيانات إضافية")
    row.locator('[title="نقل للأعلى"]').click()
    assert "بيانات إضافية" in p.locator(".outline-row.chosen").inner_text()
    p.locator('.toolbar [title^="تراجع"]').click()
    p.locator('.toolbar [title^="إعادة"]').click()
    save(p)
    p.locator("#clause-review").click()
    expect(p.locator(".toolbar-menu .tooltext")).to_be_disabled()
    assert p.locator("#clause-review [contenteditable=true]").count() == 0
    p.locator(".editor-tabs button").first.click()
    done(
        "Plain-text-only external paste, clause add/move, undo/redo and protected closing clause"
    )
    p.locator(".documentbar .solid").click()
    expect(p.locator(".issue")).to_have_count(3)
    p.locator(".issue").first.click()
    until(p, ".proofs")
    widths_check(p, "info")
    p.locator(".proof-end .btn").click()
    p.locator(".proof-end").wait_for(state="detached")
    p.locator("[data-proof=title] .remove").click()
    confirm(p)
    until(p, "[data-proof=title] .textbtn")
    p.locator("[data-proof=title] .textbtn").click()
    until(p, "[data-proof=title] .remove")
    p.locator(".loadingline").wait_for(state="detached")
    tab(p, "review")
    p.locator(".readybox .btn").click()
    until(p, ".readybox>small")
    p.locator(".loadingline").wait_for(state="detached")
    widths_check(p, "review")
    done(
        "Missing-proof gate and issue navigation, add/withdraw/reattach then server readiness"
    )
    tab(p, "preview")
    until(p, ".preview-paper")
    fonts(p)
    text = plain(p)
    ordinal = rdoc(p)["act"]["ordinal"]
    widths_check(p, "preview")
    fname, data = as_download(p, ".documentbar .word")
    assert f"r{ordinal}.docx" in fname
    w = Document(io.BytesIO(data))
    assert [x.text for x in w.paragraphs][1:] == text
    assert (
        "مراجعة " + str(ordinal) in w.paragraphs[0].text and ref in w.paragraphs[0].text
    )
    assert "مسودة" in w.sections[0].footer.paragraphs[0].text
    assert zipfile.ZipFile(io.BytesIO(data)).testzip() is None
    wordReport.update(
        {
            "ordinal": ordinal,
            "bytes": len(data),
            "sha256": hashlib.sha256(data).hexdigest(),
            "paragraphs": len(text) + 1,
        }
    )
    (qa / "browser-verified.docx").write_bytes(data)
    pdf = p.pdf(prefer_css_page_size=True, print_background=True)
    assert pdf.startswith(b"%PDF-")
    done(
        "Real download equals preview paragraphs incl. inserted bold, newline, Latin and XML characters; ordinary browser PDF emitted"
    )
    tab(p, "edit")
    p.locator(".editor-tabs button").first.click()
    before = len(rdoc(p)["versions"])
    seen = []
    start_requests = len(requests)

    def lose(route):
        if route.request.method == "PUT":
            seen.append(route.request.headers["idempotency-key"])
            r = route.fetch()
            assert r.status == 200
            if len(seen) == 1:
                route.abort("failed")
                return
            route.fulfill(response=r)
            return
        route.continue_()

    p.route("**/document", lose)
    p.locator("#f-seller").fill("تجربة إعادة الطلب")
    save(p)
    p.unroute("**/document", lose)
    assert len(seen) == 2 and seen[0] == seen[1]
    resent = requests[start_requests:]
    assert len(resent) == 2 and resent[0] == resent[1] and all(resent[0])
    assert len(rdoc(p)["versions"]) == before + 1
    done(
        "First committed HTTP reply deliberately lost: same key/tag/body retried, only one revision"
    )
    t = page(1260, 850)
    login(t, "writer2")
    find(t, ref)
    until(t, "#f-buyer")
    orig = t.locator("#f-seller").input_value()
    assert orig == "تجربة إعادة الطلب"
    p.locator("#f-seller").fill("تعديل الكاتبة")
    save(p)
    t.locator("#f-seller").fill("تعديل الكاتب الثاني")
    t.locator("#f-buyer").fill("مشتري التعديل المستقل")
    t.keyboard.press("Control+s")
    until(t, ".compare-option")
    assert t.locator(".compare-option").count() == 2
    expect(t.locator(".dialog footer .solid")).to_be_disabled()
    shot(t, "conflict")
    name, local = as_download(t, ".dialog footer .btn:nth-child(2)")
    assert json.loads(local)["fields"][0]["value"] == "تعديل الكاتب الثاني"
    t.locator(".compare-option").first.locator("button").last.click()
    t.locator(".dialog footer .solid").click()
    expect(t.locator(".savebtn")).to_have_text("محفوظ")
    t.reload(wait_until="networkidle")
    expect(t.locator("#f-seller")).to_have_value("تعديل الكاتبة")
    expect(t.locator("#f-buyer")).to_have_value("مشتري التعديل المستقل")
    t.context.close()
    done(
        "Two separate browser identities, stale 412, local snapshot download, explicit merge and durable choices"
    )
    p.reload(wait_until="networkidle")
    tab(p, "versions")
    until(p, ".comparison")
    widths_check(p, "versions")
    old = rdoc(p)
    p.locator('[data-version="2"]').click()
    until(p, ".comparison .btn.solid")
    p.locator(".comparison .btn.solid").click()
    confirm(p, "استعادة نسخة الحقول")
    until(p, "#f-seller")
    expect(p.locator("#f-seller")).to_have_value("بائع أول")
    newdoc = rdoc(p)
    assert len(newdoc["versions"]) == len(old["versions"]) + 1 and newdoc["versions"][
        0
    ]["source"] == next(r["id"] for r in old["versions"] if r["ordinal"] == 2)
    done("Compare two saved editions; restoration appends and preserves provenance")
    p.locator(".documentbar .solid").click()
    confirm(p)
    until(p, ".decision .softgreen")
    assert (
        p.locator("[data-tab=edit]").count() == 0
        and not p.locator(".decision .solid").count()
    )
    login(p, "reviewer")
    until(p, ".decision .solid")
    p.locator(".conversation select").select_option("property")
    p.locator(".conversation textarea").fill("تُراجع المساحة التجريبية.")
    p.locator(".conversation button.solid").click()
    until(p, ".comment")
    p.locator(".loadingline").wait_for(state="detached")
    shot(p, "review")
    clicktext(p, "إعادة للتعديل")
    confirm(p, "يرجى مراجعة المساحة.")
    until(p, ".document-identity .state-draft")
    login(p, "writer")
    tab(p, "edit")
    p.locator("#f-area").fill("112.5")
    save(p)
    p.locator(".documentbar .solid").click()
    confirm(p)
    until(p, ".document-identity .state-review")
    login(p, "reviewer")
    p.locator(".decision .solid").click()
    confirm(p)
    until(p, ".document-identity .state-approved")
    assert not p.locator("[data-tab=edit]").count()
    done(
        "Send, read-only lock, role switching, pinned comment, return with reason, amend, approve"
    )
    tab(p, "info")
    p.locator(".assignment .userrow").filter(has_text="قراءة فقط").get_by_role(
        "button"
    ).click()
    confirm(p)
    login(p, "reader")
    until(p, ".file-tabs")
    assert not p.locator(".documentbar .actions button").count()
    tab(p, "events")
    until(p, ".auditrow")
    p.locator(".audit-info").first.click()
    until(p, ".hash-detail")
    login(p, "writer", "tlemcen")
    until(p, ".hero")
    p.keyboard.press("Control+k")
    p.locator(".dialog input[type=search]").fill("بائع أول")
    assert not p.locator(".dialog .hit").count()
    p.keyboard.press("Escape")
    done(
        "Reader grant, audit details and switching office clears restricted search and file view"
    )
    q = page(390, 844)
    q.locator(".mobile-menu").click()
    until(q, ".opened .rail")
    nav(q, "الملفات")
    until(q, ".filters input")
    q.locator(".filters input").fill("ACT-" + str(datetime.date.today().year) + "-0013")
    q.locator(".file-row.entry").first.click()
    until(q, ".token")
    q.locator("[data-field=seller]").first.click()
    until(q, ".editor-main.expanded")
    expect(q.locator("#f-seller")).to_be_focused()
    q.locator("#f-seller").fill("تجربة الهاتف")
    q.locator(".editor-tabs button[title]").click()
    q.locator(".savebtn").click()
    expect(q.locator(".savebtn")).to_have_text("محفوظ")
    expect(q.locator("[data-field=seller]").first).to_have_text("تجربة الهاتف")
    q.reload(wait_until="networkidle")
    expect(q.locator("[data-field=seller]").first).to_have_text("تجربة الهاتف")
    done("Mobile navigation, token → drawer → edit → save → reload")
    late_responses(q)
    q.context.close()
    assert not external and not errors and not console, (external, errors, console)
    assert http == [[412, "document"]], http
    done(
        "No third-party requests, unexpected HTTP responses, uncaught exceptions or other console errors"
    )


try:
    p = page()
    test(p)
    result = {
        "browser": br.version,
        "tests": cases,
        "passed": len(cases),
        "layout": {"widths": widths, "areas": sized},
        "document": wordReport,
        "externalRequests": len(external),
        "uncaughtErrors": len(errors),
        "expectedHttp": http,
        "lostReplySimulated": True,
    }
    (qa / "browser.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    )
    print("BROWSER PASS", len(cases), sum(sized.values()))
except Exception:
    print("Diagnostics:", errors, console, http, flush=True)
    for i, c in enumerate(br.contexts):
        for j, t in enumerate(c.pages):
            print(
                t.url,
                t.locator(
                    ".toast,.notice.error,.alert-inline,.dialog footer"
                ).all_text_contents()[:3],
            )
            shot(t, "failure" + str(i) + str(j))
    raise
finally:
    br.close()
    play.stop()
