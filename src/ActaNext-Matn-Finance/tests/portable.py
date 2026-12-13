"""The standalone artifact is local, not an authentication boundary. Run against a new browser profile."""

from pathlib import Path
import sys, io, json, subprocess as sp, hashlib, base64
from playwright.sync_api import sync_playwright, expect
from docx import Document

expect.set_options(timeout=16000)
root = Path(__file__).resolve().parents[1]
qa = root / "qa"
qa.mkdir(exist_ok=True)
app = Path(
    sys.argv[1] if len(sys.argv) > 1 else root / "ActaNext-Finance-AR.html"
).absolute()
external = []
errors = []
tested = []


def passed(title):
    tested.append(title)
    print("PASS", len(tested), title)


def monitor(p):
    p.set_default_timeout(16000)
    p.on("pageerror", lambda e: errors.append(str(e)))
    p.on(
        "request",
        lambda r: external.append(r.url)
        if r.url.startswith(("http:", "https:", "ws:", "wss:"))
        else None,
    )


def openfile(p, selector):
    p.locator(selector).first.click()
    p.locator(".token").first.wait_for()


def save(p):
    p.keyboard.press("Control+s")
    expect(p.locator(".savebtn")).to_have_text("محفوظ")


def click(p, label):
    p.get_by_text(label, exact=True).first.click()


def change(p, login):
    p.locator(".account-trigger").click()
    p.locator(".profmenu button").first.click()
    p.locator(f'[data-login="oran.{login}"]').click()
    p.locator(".veil").wait_for(state="detached")


with sync_playwright() as pw:
    br = pw.chromium.launch(args=["--no-sandbox", "--disable-dev-shm-usage"])
    ctx = br.new_context(
        viewport={"width": 1320, "height": 830},
        locale="ar-DZ",
        timezone_id="Africa/Algiers",
    )
    p = ctx.new_page()
    monitor(p)
    p.goto(app.as_uri() + "#home")
    p.locator(".hero").wait_for()
    expect(p.locator(".office-switch small")).to_contain_text("محلية")
    expect(p.locator(".stat b").first).to_have_text("13")
    openfile(p, ".file-row.entry")
    expect(p.locator(".token")).to_have_count(13)
    passed("Standalone file URL, seeded accounts and live Tiptap atoms")
    p.locator("#f-seller").fill("طرف تجريبي")
    save(p)
    p.reload(wait_until="domcontentloaded")
    expect(p.locator("#f-seller")).to_have_value("طرف تجريبي")
    assert p.locator("[data-field=seller]").all_text_contents() == ["طرف تجريبي"] * 3
    passed("Local IndexedDB persistence after reload")
    url = p.url
    q = ctx.new_page()
    monitor(q)
    q.goto(url)
    q.locator("#f-seller").wait_for()
    p.locator("#f-seller").fill("طرف تجريبي أ")
    save(p)
    q.locator("#f-seller").fill("طرف تجريبي ب")
    q.keyboard.press("Control+s")
    q.locator(".compare-option").wait_for()
    expect(q.locator(".dialog footer .solid")).to_be_disabled()
    q.locator(".compare-option button").first.click()
    q.locator(".dialog footer .solid").click()
    expect(q.locator(".savebtn")).to_have_text("محفوظ")
    p.reload(wait_until="domcontentloaded")
    expect(p.locator("#f-seller")).to_have_value("طرف تجريبي ب")
    q.close()
    passed("Two local tabs compare a stale edit without implicit replacement")
    row = p.evaluate(
        """()=>new Promise((resolve,reject)=>{let r=indexedDB.open('ActaNext.Matn.training.4',1);r.onsuccess=()=>{let q=r.result.transaction('data').objectStore('data').get('office-pilot');q.onsuccess=()=>{let d=q.result.oran.files.find(f=>location.hash.includes(f.id));resolve({doc:d.document,h:d.act})}}})"""
    )
    expected = sp.run(
        [
            "node",
            "--input-type=module",
            "-e",
            "import fs from 'node:fs';import {handle,renderer} from './domain/authority.mjs';const {doc,h}=JSON.parse(fs.readFileSync(0));console.log(handle({op:'render',doc,ordinal:h.ordinal,sourceSha:h.contentSha256,expectedRenderer:renderer}).data)",
        ],
        cwd=root,
        text=True,
        capture_output=True,
        input=json.dumps(row),
        check=True,
    )
    with p.expect_download() as pending:
        p.locator(".documentbar .word").click()
    data = pending.value.path().read_bytes()
    assert (
        data == base64.b64decode(expected.stdout)
        and "طرف تجريبي ب" in Document(io.BytesIO(data)).paragraphs[3].text
    )
    passed("Offline AXJ digest verified by Node; identical DOCX bytes")
    p.locator(".documentbar .solid").click()
    p.locator(".dialog footer .solid").click()
    p.locator(".decision").wait_for()
    assert not p.locator(".decision .solid").count()
    change(p, "reviewer")
    p.locator(".decision .solid").click()
    p.locator(".dialog footer .solid").click()
    p.locator(".document-identity .state-approved").wait_for()
    passed("Demo reviewer switch and approval lock")
    change(p, "writer")
    p.locator(".rail .brand").click()
    p.locator(".hero .btn").click()
    click(p, "تعبئة مثال تدريبي")
    for step in [2, 3, 4]:
        p.locator(".step-actions .solid").click()
        expect(p.locator(".step-panel .block-title span")).to_have_text(
            "الخطوة " + str(step) + " من 4"
        )
    p.locator(".proof-end .btn").click()
    p.locator(".proof-end").wait_for(state="detached")
    p.locator(".step-actions .solid").click()
    p.locator(".token").first.wait_for()
    expect(p.locator(".document-identity .version")).to_have_text("إصدار 1")
    passed("Complete local intake, required samples and draft creation")
    f = ctx.new_page()
    monitor(f)
    f.set_content('<iframe sandbox="allow-scripts" width="1200" height="760"></iframe>')
    f.locator("iframe").evaluate(
        "(e,html)=>e.srcdoc=html", app.read_text(encoding="utf-8")
    )
    frame = f.frame_locator("iframe")
    frame.locator(".funds-board").wait_for()
    frame.locator(".rail .brand").click()
    frame.locator(".hero").wait_for()
    expect(frame.locator(".office-switch small")).to_have_text("جلسة مؤقتة")
    openfile(frame, ".file-row.entry")
    frame.locator("#f-seller").fill("تجربة معزولة")
    frame.locator(".savebtn").click()
    expect(frame.locator(".document-identity .version")).to_have_text("إصدار 3")
    assert (
        frame.locator("[data-field=seller]").all_text_contents() == ["تجربة معزولة"] * 3
    )
    passed("Opaque allow-scripts frame falls back to labelled RAM session and can edit")
    assert not errors and not external, (errors, external)
    passed("No remote resources, network calls or page exceptions")
    (qa / "portable.json").write_text(
        json.dumps(
            {
                "browser": br.version,
                "tests": tested,
                "passed": len(tested),
                "portableSha256": hashlib.sha256(app.read_bytes()).hexdigest(),
                "testedDocxSha256": hashlib.sha256(data).hexdigest(),
            },
            indent=2,
        )
        + "\n"
    )
    br.close()
