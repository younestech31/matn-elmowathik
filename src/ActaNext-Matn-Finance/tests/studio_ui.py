"""Acceptance of the V0.3 Arabic UI on an isolated studio_qa deployment or the standalone file.
Exercises workflows as a person would, then compares published content, state and actual Word bytes.
"""

from pathlib import Path
import os, io, sys, json, hashlib, zipfile, subprocess as sp
from urllib.parse import urlparse
from playwright.sync_api import sync_playwright, expect
from docx import Document

root = Path(__file__).resolve().parents[1]
os.chdir(root)
qa = root / "qa"
qa.mkdir(exist_ok=True)
local = "--local" in sys.argv
profile = "studio-local" if local else "studio-shared"
base = (
    (root / "ActaNext-Finance-AR.html").as_uri()
    if local
    else os.environ["AX_BROWSER_URL"]
)
if not local:
    assert (
        urlparse(base).hostname in ("localhost", "127.0.0.1")
        and os.environ["AX_DEMO"] == "1"
        and os.environ["AX_PG_DATABASE"].endswith("_qa")
    )
store = qa / profile
store.mkdir(exist_ok=True)
expect.set_options(timeout=16000)
widths = [320, 360, 390, 430, 560, 680, 768, 820, 960, 1024, 1160, 1280, 1440, 1680]
external = []
errors = []
errors_http = []
groups = []
sized = {}
screens = []


def monitor(page):
    page.set_default_timeout(16000)
    page.on("pageerror", lambda err: errors.append(str(err)))
    page.on(
        "console",
        lambda m: errors.append(m.text[:220])
        if m.type in ["warning", "error"] and "Failed to load resource" not in m.text
        else None,
    )
    page.on(
        "response",
        lambda r: errors_http.append((r.status, urlparse(r.url).path.split("/")[-1]))
        if r.status >= 400
        else None,
    )
    page.on(
        "request",
        lambda r: external.append(urlparse(r.url).netloc)
        if urlparse(r.url).scheme in ("https", "http")
        and urlparse(r.url).netloc != urlparse(base).netloc
        else None,
    )


def done(title):
    assert not errors and not external, (errors, external)
    groups.append(title)
    print(profile, "OK", len(groups), title, flush=True)


def shot(k, mobile=False, top=True):
    old = p.viewport_size
    if mobile:
        p.set_viewport_size({"width": 390, "height": 844})
    if top:
        p.evaluate("window.scrollTo(0,0)")
    p.evaluate("document.fonts.ready")
    # Toast visibility is transient and not part of the screenshot assertion. Close it atomically
    # rather than clicking a locator that can disappear while the viewport animates.
    p.evaluate("document.querySelector('.toast button')?.click()")
    l(".toast").wait_for(state="detached")
    p.screenshot(path=store / (k + ".png"), animations="disabled")
    screens.append(k)
    if mobile:
        p.set_viewport_size(old)


def layout(k):
    old = p.viewport_size
    for width in widths:
        p.set_viewport_size({"width": width, "height": 882})
        result = p.evaluate("""()=>({doc:document.documentElement.scrollWidth, over:[...document.querySelectorAll('.studio button,.designer button, .step-panel button, .toolbar, .dialog, .library-card, .agent-form, .agent-data, .source-area, .model-selected, .proof-row, .file-shell .panel')].filter(el=>{
   const r=el.getBoundingClientRect();if(!r.width||el.closest('.studio-tabs,.structure-list,.segmented,.editor-side,.file-tabs,.version-list-scroll'))return false;
   return (r.left < -1||r.right > innerWidth+1||el.scrollWidth>el.clientWidth+2);
  }).map(e=>[e.className,e.scrollWidth,e.clientWidth]).slice(0,6)})""")
        assert result["doc"] <= width + 1 and not result["over"], (k, width, result)
    sized[k] = len(widths)
    p.set_viewport_size(old)


def wait():
    l(".loadingline").wait_for(state="detached")
    l("main[inert]").wait_for(state="detached")


def click(css):
    l(css).first.click()


def tab(t):
    click('[data-tab="' + t + '"]')
    l('[data-tab="' + t + '"].on').wait_for()
    wait()


def login(name, office="oran"):
    click(".account-trigger")
    click(".profmenu button")
    if office == "tlemcen":
        l(".dialog .segmented button").last.click()
    click(f'[data-login="{office}.{name}"]')
    l(".veil").wait_for(state="detached")
    wait()


def confirm(text=""):
    if text:
        l(".dialog textarea").fill(text)
    click(".dialog footer .btn")
    l(".dialog").wait_for(state="detached")
    wait()


def step(n):
    click(".step-actions .solid")
    if n < 5:
        expect(l(".step-panel .block-title span")).to_have_text(f"الخطوة {n} من 4")
        l(".step-panel fieldset:not(:disabled)").wait_for()
    else:
        l(".file-shell .doc-title").wait_for()
        wait()


def saved():
    p.keyboard.press("Control+s")
    expect(l(".savebtn")).to_have_text("محفوظ")
    wait()


def persist():
    click(".design-save")
    expect(l(".design-save")).to_have_text("محفوظة")
    wait()


def studio():
    click('.rail .navlink[title="النماذج"]')
    l(".studio .office-model").first.wait_for()
    wait()


def verify(who):
    click("#power-" + who + " .verify-power")
    confirm()
    l("#power-" + who + " .power-state.verify").wait_for()


def bundle():
    if local:
        return p.evaluate(
            """()=>new Promise((resolve,reject)=>{let r=indexedDB.open('ActaNext.Matn.training.4',1);r.onsuccess=()=>{let q=r.result.transaction('data').objectStore('data').get('office-pilot');q.onsuccess=()=>{let f=q.result.oran.files.find(x=>x.id===location.hash.split('/')[1]);resolve({document:f.document,act:f.act,versions:f.versions,checks:f.checks})}}})"""
        )
    return p.evaluate(
        """async()=>{let id=location.hash.split('/')[1];let req=await fetch('/api/v1/dossiers/'+id,{headers:{Authorization:'Bearer '+sessionStorage.getItem('ax.session')}});return req.json()}"""
    )


def find(ref):
    p.keyboard.press("Control+k")
    l(".dialog input[type=search]").fill(ref)
    p.keyboard.press("Enter")
    l(".file-tabs").wait_for()
    wait()


def word():
    with p.expect_download(timeout=24000) as grab:
        click(".documentbar .word")
    d = grab.value
    data = d.path().read_bytes()
    assert d.suggested_filename.endswith(".docx")
    wait()
    return data


def validate_word(content, document, revision):
    result = sp.run(
        [
            "node",
            "--input-type=module",
            "-e",
            "import {reviewView} from './domain/document.mjs';import {digest} from './domain/digest.cjs';import {readFileSync} from 'node:fs';let d=JSON.parse(readFileSync(0));console.log(JSON.stringify({view:reviewView(d),sha:digest(d)}))",
        ],
        input=json.dumps(document),
        capture_output=True,
        text=True,
        check=True,
    )
    source = json.loads(result.stdout)
    v = source["view"]
    assert source["sha"] == revision["contentSha256"]
    expect_paras = [
        v["notice"]
        + "   •   "
        + v["ref"]
        + "   •   مراجعة "
        + str(revision["ordinal"]),
        v["title"],
    ]
    for section in v["sections"]:
        expect_paras += [section["head"], "".join(x["text"] for x in section["runs"])]
    with zipfile.ZipFile(io.BytesIO(content)) as z:
        assert z.testzip() is None
    assert [p.text for p in Document(io.BytesIO(content)).paragraphs] == expect_paras
    result = {
        "version": revision["ordinal"],
        "reference": document["ref"],
        "paragraphs": expect_paras,
        "sha256": hashlib.sha256(content).hexdigest(),
        "bytes": len(content),
    }
    (qa / (profile + "-paragraphs.json")).write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return len(expect_paras)


def suite():
    p.goto(base + "#models")
    l(".office-model").wait_for()
    wait()
    layout("studio")
    shot("studio")
    shot("studio-phone", True)
    assert l(".models article").count() == 3 and l(".office-model").count() == 1
    click('[data-studio="library"]')
    assert l(".library-card").count() == 12
    l(".library-filter input[type=search]").fill("القطعة")
    expect(l(".library-card")).to_have_count(1)
    l(".library-filter input").fill("")
    l(".library-filter select").last.select_option("land")
    assert l('[data-snippet="lib.keys.1"]').count() == 0
    l(".library-filter select").last.select_option("")
    layout("catalog")
    shot("library")
    click("[data-studio=models]")
    done(
        "Initial catalog: 3 fixed templates, 1 office release, 12 searchable clauses with property filters"
    )
    click(".studio-inspect")
    wait()
    l(".preview-surface .paper").wait_for()
    expect(l(".recipe-grid")).not_to_be_visible()
    counts = []
    for scenario in ["single", "joint", "represented", "company"]:
        l("select[name=scenario]").select_option(scenario)
        counts.append(l(".preview-surface .print-clause").count())
    assert counts == [7, 7, 9, 9] and "SIM-ENT" in l(".preview-surface").inner_text()
    l(".simulation input[type=checkbox]").uncheck()
    expect(l(".preview-surface")).to_contain_text("[عدد المفاتيح]")
    l(".simulation input[type=checkbox]").check()
    layout("simulation")
    shot("scenario")
    shot("scenario-phone", True)
    click(".back-studio")
    wait()
    done(
        "Conditional preview with linked values, split seller shares, agent and entity; no dossiers created by preview"
    )
    click(".studio-use")
    click(".example-entity")
    step(2)
    l("[data-agent=seller] [name=agent-number]").wait_for()
    expect(l("[data-agent=seller] [name=agent-number]")).to_have_value("SIM-ENT-908")
    l("[data-agent=buyer] select.capacity-mode").select_option("represented")
    click("[data-agent=buyer] .sample-agent")
    expect(l("[data-agent=buyer] [name=agent-scope]")).to_have_value("شراء")
    layout("agency")
    shot("agency")
    shot("agency-phone", True)
    step(3)
    step(4)
    expect(l(".model-selected")).to_contain_text("محضر تسليم")
    expect(l(".proofs .num")).to_have_text("0 / 7")
    assert l(".proof-row").count() == 7
    selected = l("select[name=chosen]").input_value()
    l("[name=chosen]").select_option("")
    expect(l(".proofs .num")).to_have_text("0 / 6")
    l("[name=chosen]").select_option(selected)
    expect(l(".proofs .num")).to_have_text("0 / 7")
    click(".proof-end .btn")
    expect(l(".proofs .num")).to_have_text("7 / 7")
    wait()
    layout("proofs")
    shot("intake-pins")
    step(5)
    done(
        "Company principal plus buyer agent; intake retains both and dynamically switches between 6 and 7 proofs"
    )
    ref = l(".document-identity .ref-code").inner_text()
    initial = bundle()
    assert len(initial["document"]["roles"]) == 4
    assert (
        l(".paper-clause.locked").count() == 2
        and l("#clause-authority .ProseMirror").count() == 0
    )
    expect(l("#clause-authority")).to_contain_text("SIM-ENT-908")
    expect(l("#clause-authority")).to_contain_text("SIM-POA-572")
    l('[id="f-extra.keys"]').fill("٤")
    l('[id="f-extra.receipt"]').fill("SIM-REF-306")
    saved()
    expect(l('[id="f-extra.keys"]')).to_have_value("4")
    l('[id="f-power.scope.buyer"]').select_option("بيع")
    saved()
    click(".word")
    l(".readybox").first.wait_for()
    expect(l(".readybox")).to_contain_text("لا يتضمن عملية الشراء")
    click(".editor-tabs button")
    l('[id="f-power.scope.buyer"]').select_option("شراء")
    saved()
    click('#clause-authority [data-field="agent.buyer"]')
    expect(l('[id="f-agent.buyer"]')).to_be_focused()
    layout("contract")
    shot("contract", top=False)
    done(
        "Locked representation section displays linked values, integer normalizes, wrong buyer scope blocks Word, selecting a locked value focuses its field"
    )
    click(".library-button")
    l(".library-insert").wait_for()
    expect(l('[data-snippet="lib.entity.1"]')).to_have_count(1)
    assert (
        not l('[data-snippet="lib.bounds.1"]').count()
        and not l('[data-snippet="lib.authority.1"]').count()
    )
    l(".library-insert input[type=checkbox]").uncheck()
    expect(l('[data-snippet="lib.bounds.1"] .choose-snippet')).to_be_disabled()
    expect(l('[data-snippet="lib.authority.1"] .choose-snippet')).to_be_disabled()
    l(".library-insert input[type=checkbox]").check()
    l(".shelf-params select").select_option("delivery")
    click('[data-snippet="lib.entity.1"] .textbtn')
    l(".lib-resolved .marked").first.wait_for()
    layout("shelf")
    shot("shelf", top=False)
    click('[data-snippet="lib.entity.1"] .choose-snippet')
    l(".dialog").wait_for(state="detached")
    wait()
    l(".origin-tag").wait_for()
    bs = bundle()
    cs = bs["document"]["clauses"]
    pos = next(i for i, c in enumerate(cs) if c["uid"] == "delivery")
    assert cs[pos + 1]["originVersionId"] == "lib.entity.1"
    click(".documentbar .btn.solid")
    l(".issue").first.wait_for()
    assert l(".issue").count() == 2
    click(".issue")
    l("#powers").wait_for()
    wait()
    expect(l(".verify-power")).to_have_count(0)
    done(
        "Role-aware shelf, excluded and duplicate clauses, value preview, insertion position, source retained; submission navigates to pending checks"
    )
    login("reviewer")
    click("#power-seller .reject-power")
    expect(l(".dialog footer .danger")).to_be_disabled()
    confirm("يرجى مطابقة سند الشركة مع القيد التدريبي.")
    expect(l("#power-seller .power-state")).to_contain_text("مُعاد")
    verify("seller")
    verify("buyer")
    expect(l("#powers .num")).to_have_text("2 / 2")
    login("writer")
    tab("edit")
    l('[id="f-power.number.seller"]').fill("SIM-ENT-777")
    saved()
    tab("info")
    expect(l("#powers .num")).to_have_text("0 / 2")
    assert len(bundle()["checks"]) == 3
    login("reviewer")
    verify("seller")
    layout("mandates")
    l("#power-seller").evaluate("e=>e.scrollIntoView({block:'center'})")
    shot("mandates", top=False)
    verify("buyer")
    expect(l("#powers .num")).to_have_text("2 / 2")
    click("#power-seller .proof-history summary")
    expect(l("#power-seller .proof-history")).to_contain_text("نتيجة سابقة")
    done(
        "Independent veto with required reason, role-specific rechecks and history, source edit invalidates both prior decisions"
    )
    login("writer")
    click(".documentbar .btn.solid")
    confirm()
    l(".state-review").first.wait_for()
    login("reviewer")
    l(".decision .btn.solid").wait_for()
    click(".decision .btn.solid")
    confirm()
    l(".state-approved").first.wait_for()
    login("writer")
    tab("preview")
    old = bundle()
    assert old["act"]["state"] == "approved" and len(old["checks"]) == 5
    data = word()
    n = validate_word(data, old["document"], old["act"])
    assert b"SIM-ENT-777" in data and b"SIM-POA-572" in data
    (qa / (profile + "-verified.docx")).write_bytes(data)
    done(
        "Two-side approval and actual DOCX download verified against the independent Node view, digest and paragraph list"
    )
    studio()
    click(".studio-inspect")
    click(".design-revise")
    confirm()
    l(".design-save").wait_for()
    expect(l(".design-submit")).to_be_disabled()
    expect(l(".design-title")).to_contain_text("1.1.0")
    l("[name=recipe-name]").fill("شقة بتسليم مفصّل")
    l("[name=recipe-title]").fill("عقد بيع شقة مع ملحق التسليم")
    l("[name=recipe-plan]").uncheck()
    click("[data-part=fields]")
    click(".create-field")
    l("[name=field-label]").fill("رقم الطابق")
    l("[name=field-key]").fill("keys")
    expect(l(".apply-field")).to_be_disabled()
    l("[name=field-key]").fill("floor")
    l("[name=field-kind]").select_option("number")
    click(".apply-field")
    expect(l(".lint-panel")).to_contain_text("رقم الطابق")
    layout("fields")
    shot("fields")
    click('[data-part="part.keys"]')
    l(".part-text").focus()
    p.keyboard.press("Control+End")
    p.keyboard.insert_text(" الطابق: ")
    click('[data-bind="extra.floor"]')
    expect(l(".lint-panel")).to_have_count(0)
    expect(l(".linked-preview")).to_contain_text("رقم الطابق")
    layout("editing")
    shot("editing")
    shot("editing-phone", True)
    click(".from-library")
    click('[data-snippet="lib.coowners.1"] .choose-snippet')
    expect(l(".part-when")).to_have_value("joint")
    click(".part-up")
    expect(l(".structure-list button").nth(6)).to_contain_text("مراجعة الحصص")
    click("[data-view=preview]")
    expect(l(".print-clause")).to_have_count(7)
    l("[name=scenario]").select_option("joint")
    expect(l(".print-clause")).to_have_count(8)
    click("[data-view=diff]")
    expect(l(".release-diff")).to_contain_text("رقم الطابق")
    layout("diff")
    shot("diff")
    click(".back-studio")
    click(".dialog .btn.plain")
    expect(l(".release-diff")).to_be_visible()
    p.keyboard.press("Control+s")
    expect(l(".design-save")).to_have_text("محفوظة")
    wait()
    done(
        "Revision editor: duplicate variable key blocked, required field inserted at caret, condition copied, reorder, live diff, leave guard and Ctrl+S"
    )
    # Stale edits must not overwrite a colleague or silently lose the local recipe.
    click("[data-view=edit]")
    click("[data-part=setup]")
    url = p.url
    q = ctx.new_page()
    monitor(q)
    q.goto(url)
    q.locator("[name=recipe-name]").fill("فرع محلي للمقارنة")
    l("[name=recipe-name]").fill("شقة مع ملحق تسليم خاص")
    persist()
    q.locator(".design-save").click()
    q.locator(".stale-recipe").wait_for()
    expect(q.locator("[name=recipe-name]")).to_have_value("فرع محلي للمقارنة")
    q.close(run_before_unload=False)
    click(".design-submit")
    confirm()
    l(".design-title .review").wait_for()
    expect(l(".design-publish")).to_have_count(0)
    login("reviewer")
    click(".design-return")
    confirm("وضح عنوان محضر التسليم")
    expect(l(".designer .notice.warning")).to_contain_text("عنوان محضر التسليم")
    expect(l(".design-save")).to_have_count(0)
    login("writer")
    click('[data-part="part.keys"]')
    l(".clause-label").fill("محضر تسليم الشقة")
    persist()
    click(".design-submit")
    confirm()
    login("reviewer")
    click("[data-view=diff]")
    expect(l(".release-diff")).to_contain_text("محضر تسليم الشقة")
    click(".design-publish")
    confirm()
    l(".design-title .published").wait_for()
    click("[data-view=history]")
    expect(l(".designer .work-row")).to_have_count(2)
    shot("journal")
    done(
        "Two-tab template conflict preserves the local branch; independent return, resubmission, publication and two visible releases"
    )
    login("writer")
    find(ref)
    after = bundle()
    assert all(old[k] == after[k] for k in ["document", "versions", "act"])
    assert word() == data
    tab("info")
    expect(l(".source-note")).to_contain_text("1.0.0")
    expect(l(".proofs .num")).to_have_text("7 / 7")
    studio()
    expect(l(".office-model")).to_contain_text("1.1.0")
    click(".studio-use")
    click(".example-entity")
    step(2)
    step(3)
    step(4)
    expect(l(".proofs .num")).to_have_text("0 / 5")
    step(5)
    newRef = l(".document-identity .ref-code").inner_text()
    newdoc = bundle()["document"]
    assert (
        newdoc["edition"]["version"] == "1.1.0"
        and newdoc["templateVersionId"] != old["document"]["templateVersionId"]
    )
    expect(l('[id="f-extra.floor"]')).to_have_count(1)
    assert not l('[data-clause="part.coowners"]').count()
    expect(l(".doc-title")).to_have_value("عقد بيع شقة مع ملحق التسليم")
    done(
        "V1 approved document, head, history and Word stay byte-stable after V2; new V2 dossier gets its own policy, title and extra field"
    )
    studio()
    click(".new-snippet")
    l("[name=recipe-name]").fill("مطابقة محضر الشركة")
    l("[name=recipe-category]").select_option("التمثيل")
    l("[name=recipe-type]").select_option("flat")
    l("[name=recipe-when]").select_option("company")
    l(".part-text").fill("يراجع الممثّل {{oops}}")
    expect(l(".lint-panel")).to_contain_text("oops")
    persist()
    expect(l(".design-submit")).to_be_disabled()
    l(".part-text").fill("يراجع الممثّل عنوان العقار: ")
    p.keyboard.press("Control+End")
    click("[data-bind=address]")
    persist()
    click(".design-submit")
    confirm()
    login("reviewer")
    expect(l(".preview-surface")).to_contain_text("يراجع الممثّل")
    click(".design-publish")
    confirm()
    login("writer")
    find(newRef)
    click(".library-button")
    l(".library-insert .featured").first.wait_for()
    expect(l(".library-insert .featured")).to_contain_text("مطابقة محضر الشركة")
    click(".library-insert .featured .choose-snippet")
    l(".dialog").wait_for(state="detached")
    wait()
    expect(l(".origin-tag")).to_contain_text("مطابقة محضر الشركة")
    assert bundle()["document"]["clauses"][1]["originVersionId"].startswith("st_")
    done(
        "Clause authoring: save unfinished draft, block invalid submission, bind, publish as reviewer and insert eligible office release into a real draft"
    )
    before = bundle()
    click("#clause-authority .clause-head")
    click('[title="خيارات البند"]')
    expect(l(".propose-clause")).to_be_disabled()
    p.keyboard.press("Escape")
    click('[data-clause="part.keys"] .clause-head input')
    click('[title="خيارات البند"]')
    click(".propose-clause")
    expect(l(".extract-clause")).to_contain_text("حقل خاص")
    expect(l(".extract-next")).to_have_count(0)
    p.keyboard.press("Escape")
    click("#clause-delivery .clause-head input")
    click('[title="خيارات البند"]')
    click(".propose-clause")
    expect(l(".extract-next")).to_be_disabled()
    expect(l(".sample-proposal .token")).to_have_count(3)
    for val in ["المثال", "مرابط", "3104", "2027", "بلال", newRef]:
        assert val not in l(".extract-clause").inner_text()
    layout("proposal")
    shot("proposal", top=False)
    shot("proposal-phone", True, top=False)
    click(".extract-clause input[type=checkbox]")
    click(".extract-next")
    expect(l("[name=recipe-name]")).to_have_value("التسليم والحيازة")
    expect(l("[name=recipe-category]")).to_have_value("التسليم")
    expect(l("[name=recipe-type]")).to_have_value("flat")
    generic = l(".part-text").input_value()
    assert all(
        v in generic for v in ["{{sellers}}", "{{buyer}}", "{{delivery}}"]
    ) and not any(v in generic for v in ["المثال", "مرابط", "3104", "2027", newRef])
    expect(l(".design-save")).to_be_enabled()
    expect(l(".design-submit")).to_be_disabled()
    l("[name=recipe-name]").fill("مقترح موعد تسليم الشقة")
    persist()
    find(newRef)
    later = bundle()
    assert all(before[k] == later[k] for k in ["document", "versions", "act"])
    done(
        "Clause proposal: blocked protected or private fields, explicit free-text check, generic linked draft, source contract and history intact"
    )
    studio()
    click(".new-model")
    click(".dialog .tselect button:nth-child(2)")
    click(".dialog footer .solid")
    expect(l("[name=recipe-name]")).to_have_value("بيع قطعة أرض · نسخة المكتب")
    persist()
    login("reader")
    expect(l(".new-model")).to_have_count(0)
    expect(l("[data-studio=queue]")).to_have_count(0)
    expect(l(".office-model")).to_have_count(1)
    login("writer", "tlemcen")
    l(".hero").wait_for()
    studio()
    expect(l(".office-model")).to_contain_text("1.0.0")
    click('[data-studio="library"]')
    expect(l(".library-card")).to_have_count(12)
    done(
        "New land template and reader restrictions; Tlemcen cannot see Oran drafts, office snippets or the replacement release"
    )
    if local:
        shell = ctx.new_page()
        monitor(shell)
        shell.set_content(
            '<iframe sandbox="allow-scripts" width="1250" height="830"></iframe>'
        )
        shell.locator("iframe").evaluate(
            "(f,h)=>f.srcdoc=h", (root / "ActaNext-Finance-AR.html").read_text()
        )
        frame = shell.frame_locator("iframe")
        frame.locator('.navlink[title="النماذج"]').click()
        frame.locator(".studio-inspect").click()
        frame.locator(".design-revise").click()
        frame.locator(".dialog footer .solid").click()
        frame.locator("[name=recipe-name]").fill("تجربة الإطار المعزول")
        frame.locator(".design-save").click()
        expect(frame.locator(".design-save")).to_have_text("محفوظة")
        expect(frame.locator(".office-switch small")).to_have_text("جلسة مؤقتة")
        shell.close()
        done(
            "Opaque no-network sandbox opens studio, revises and saves in explicitly temporary memory"
        )
    assert errors_http == ([] if local else [(409, "changes")]), errors_http
    done(
        "Zero external requests, page exceptions, console alerts or unexpected HTTP responses; stale 409 is intentional on shared server"
    )
    return {
        "profile": profile,
        "browser": br.version,
        "passed": len(groups),
        "tests": groups,
        "widths": widths,
        "layoutChecks": sum(sized.values()),
        "layouts": sized,
        "word": {
            "exactAfterPublication": True,
            "paragraphs": n,
            "sha256": hashlib.sha256(data).hexdigest(),
            "bytes": len(data),
            "ordinal": old["act"]["ordinal"],
        },
        "oldRelease": old["document"]["edition"]["version"],
        "newRelease": newdoc["edition"]["version"],
        "externalRequests": len(external),
        "pageErrors": len(errors),
        "expectedHttp": errors_http,
    }


with sync_playwright() as pw:
    br = pw.chromium.launch(args=["--no-sandbox", "--disable-dev-shm-usage"])
    ctx = br.new_context(
        viewport={"width": 1440, "height": 940},
        locale="ar-DZ",
        timezone_id="Africa/Algiers",
        accept_downloads=True,
    )
    p = ctx.new_page()
    l = p.locator
    monitor(p)
    try:
        result = suite()
        (qa / (profile + ".json")).write_text(
            json.dumps(result, ensure_ascii=False, indent=2) + "\n"
        )
        print("STUDIO PASS", profile, len(groups), sum(sized.values()))
    except Exception:
        print(
            "Unexpected details:",
            errors,
            errors_http,
            external,
            p.url,
            l("body").inner_text()[-650:],
            flush=True,
        )
        p.screenshot(path=store / "error.png")
        raise
    finally:
        br.close()
