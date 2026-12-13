"""Private synthetic AXF/1 UI acceptance, both the shared and standalone builds."""

from pathlib import Path
import os, io, sys, json
from urllib.parse import urlparse
from playwright.sync_api import sync_playwright, expect
from docx import Document

root = Path(__file__).resolve().parents[1]
os.chdir(root)
qa = root / "qa"
qa.mkdir(exist_ok=True)
local = "--local" in sys.argv
profile = "finance-local" if local else "finance-shared"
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
        result = p.evaluate("""()=>({doc:document.documentElement.scrollWidth, over:[...document.querySelectorAll('.finance-book button,.funds-board button,.dialog,.dialog button,.dialog input,.f-chart,.funds-grid .panel,.finance-book .panel,.money-paper,.confirm-value,.finance-book .balance-head')].filter(el=>{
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


def close():
    click(".dialog>header .iconbtn")
    l(".veil").wait_for(state="detached")


def save_action():
    expect(l(".commit-money")).to_be_enabled()
    click(".commit-money")
    l(".veil").wait_for(state="detached")
    wait()


def balance(key, value):
    expect(l('[data-balance="' + key + '"]')).to_have_text(value)


def down(css):
    with p.expect_download() as info:
        click(css)
    file = info.value
    assert not file.failure()
    return file.path().read_bytes()


def slip(css, name):
    click(css)
    l(".money-paper").wait_for()
    text = l(".money-paper").inner_text()
    assert "Simulation" in text and "تدريب" in text
    contents = down(".slip-word")
    word = Document(io.BytesIO(contents))
    assert (
        word.paragraphs[1].text in text
        and "Simulation" in word.sections[0].footer.paragraphs[0].text
    )
    named = profile + "-" + name
    (qa / (named + ".docx")).write_bytes(contents)
    if name in ["receipt", "card", "reversal"]:
        shot(name, top=False)
        p.pdf(
            path=qa / (named + ".pdf"),
            format="A4",
            prefer_css_page_size=True,
            print_background=True,
        )
    close()
    return contents, text


def desk():
    click(".back-funds")
    l(".receipt-row").first.wait_for()
    wait()


def screen(name, phone=False):
    layout(name)
    shot(name)
    if phone:
        shot(name + "-phone", True)


def edit(price, date):
    tab("edit")
    l("#f-price").fill(price)
    l("#f-date").fill(date)
    # Leaving for the financial tab must flush the current document before fetching the ledger.
    tab("money")
    l(".quote-total").wait_for()
    expect(l(".post-quote")).to_be_disabled()


def suite():
    import csv

    p.goto(base)
    l(".receipt-row").first.wait_for()
    wait()
    expect(l(".receipt-row")).to_have_count(6)
    expect(l(".due-item")).to_have_count(2)
    expect(l(".amount-hero bdi")).to_have_text("2 258 025,00")
    expect(l(".f-key bdi").first).to_have_text("777 325,00")
    screen("board", True)
    click(".bell")
    expect(l(".due-alert")).to_have_count(2)
    shot("bell")
    click(".due-alert")
    l('[data-method="cheque"]').first.wait_for()
    balance("pending", "135 000,00")
    desk()
    click(".to-register")
    expect(l(".reg-row")).to_have_count(4)
    expect(l(".register-summary .net")).to_contain_text("777 325,00")
    screen("register", True)
    click(".reg-slip")
    expect(l(".money-paper")).to_contain_text("Reçu fictif")
    click(".dialog>header .iconbtn")
    expect(l(".reg-row")).to_have_count(4)
    expect(l(".reg-csv")).to_be_enabled()
    assert len(down(".reg-csv").decode("utf-8-sig").splitlines()) == 5
    l("[name=method]").select_option("transfer")
    click(".register-query")
    l(".register .empty").wait_for()
    expect(l(".reg-csv")).to_be_disabled()
    close()
    done(
        "Cheque reminders and settlement-only register with exact filtered CSV, totals and empty transfer filter"
    )
    click('[data-bucket="pending"]')
    expect(l(".receipt-row")).to_have_count(4)
    l(".account-list input").fill("sim-ch-05")
    expect(l(".receipt-row")).to_have_count(1)
    matrix = list(
        csv.reader(
            io.StringIO(down(".export-money").decode("utf-8-sig")), delimiter=";"
        )
    )
    assert (
        len(matrix) == 2
        and matrix[1][2].endswith("-0005")
        and matrix[1][4:8] == ["429450.00", "100000.00", "75000.00", "329450.00"]
    )
    l(".account-list input").fill("")
    click('[data-bucket="all"]')
    click(".f-pages button:last-child")
    expect(l(".receipt-row")).to_have_count(5)
    done(
        "Reconciled active portfolio, upcoming cheques, search, pagination and filtered semicolon CSV"
    )
    click(".to-words")
    val = l(".words-form input")
    val.fill("١,١١١")
    expect(l(".words-form button")).to_be_disabled()
    val.fill("٣٢١ ٩٢٥,٧١")
    click(".words-form button")
    expect(l(".french-ar")).to_contain_text("واحد وسبعون")
    expect(l(".french-fr")).to_contain_text("soixante et onze centimes")
    screen("words")
    close()
    click(".to-rules")
    expect(l(".tariff-info")).to_contain_text("350,00")
    click(".version-choices button")
    expect(l(".tariff-info")).to_contain_text("250,00")
    screen("schedule")
    l(".version-choices button").last.click()
    expect(l(".tariff-info")).to_contain_text("ممنوع")
    close()
    done(
        "AR/FR converter, invalid fraction, LAB-A / LAB-B boundary data and non-postable study rule"
    )
    click(".due-item")
    l('[data-method="cheque"]').first.wait_for()
    expect(l(".payment-row")).to_have_count(2)
    balance("pending", "135 000,00")
    screen("due", True)
    desk()
    click(".start-pay")
    click('[data-choice$="-0005"]')
    l("[data-money-dialog=pay]").wait_for()
    close()
    desk()
    done("Due-date deep link and payment chooser lead to the intended posted cards")
    click(".start-quote")
    l(".f-choose input").fill("0014")
    click('[data-choice$="-0014"]')
    l("[data-money-dialog=quote]").wait_for()
    screen("calculate")
    close()
    expect(l(".quote-total")).to_have_text("462 300,00")
    click("[data-line=fee]")
    expect(l(".calc-detail")).to_contain_text("الشريحة 2")
    click(".quote-words summary")
    expect(l(".written-amount").last).to_contain_text(
        "quatre cent soixante-deux mille trois cents dinars"
    )
    shot("tiers", top=False)
    done("Pinned training estimate, progressive slices and total in both languages")
    edit("٨٥٠٠٠٠٠", "2026-06-30")
    expect(l(".basis-amount")).to_contain_text("8 500 000,00")
    click(".new-calculation")
    expect(l(".tariff-pick")).to_contain_text("LAB-A")
    click("[data-scheme=study]")
    save_action()
    expect(l(".quote-total")).to_have_text("321 925,00")
    expect(l(".quote-blocked")).to_be_visible()
    expect(l(".post-quote")).to_be_disabled()
    screen("blocked")
    blocked = json.loads(down(".quote-json"))["calculation"]
    assert (
        blocked["totalMinor"] is None
        and blocked["subtotalMinor"] == "32192500"
        and blocked["missing"] == ["unit.price"]
    )
    done(
        "Arabic-digit edit flushed before tab switch; incomplete study blocks post and exports total:null"
    )
    click(".new-calculation")
    l("[name=units]").fill("51")
    expect(l(".commit-money")).to_be_disabled()
    l("[name=units]").fill("2")
    save_action()
    expect(l(".quote-total")).to_have_text("316 450,00")
    edit("225000", "2026-07-01")
    click(".new-calculation")
    expect(l(".tariff-pick")).to_contain_text("LAB-B")
    save_action()
    expect(l(".quote-total")).to_have_text("10 000,00")
    expect(l(".choose-estimate option")).to_have_count(4)
    l(".choose-estimate select").select_option(index=1)
    expect(l(".post-quote")).to_be_disabled()
    l(".choose-estimate select").select_option(index=0)
    click("[data-line=tva]")
    expect(l(".calc-detail")).to_contain_text("4 500,00")
    screen("quote", True)
    done(
        "LAB-A two units; new date and price invalidate old estimates; LAB-B VAT depends on fee"
    )
    click(".post-quote")
    expect(l(".commit-money")).to_be_disabled()
    l("[name=consent]").check()
    screen("posting")
    save_action()
    balance("outstanding", "10 000,00")
    balance("paid", "0,00")
    tab("edit")
    expect(l("#f-price")).not_to_be_editable()
    expect(l("#f-date")).not_to_be_editable()
    expect(l("#f-seller")).to_be_editable()
    tab("money")
    balance("available", "10 000,00")
    done(
        "Consent, single posting and protected price/date without locking other editor fields"
    )
    # A second tab holds an older ledger until after the first payment is committed.
    other = ctx.new_page()
    monitor(other)
    other.goto(p.url)
    other.locator(".add-payment").click()
    other.locator("input[name=amount]").fill("4000")
    other.locator(".commit-money").click()
    expect(other.locator(".commit-money")).to_have_text("تأكيد الدفعة")
    click(".add-payment")
    l("[name=amount]").fill("10000,01")
    expect(l(".commit-money")).to_be_disabled()
    l("[name=amount]").fill("٤٠٠٠")
    click(".commit-money")
    expect(l(".confirm-value")).to_contain_text("4 000,00")
    screen("cash")
    save_action()
    balance("paid", "4 000,00")
    balance("available", "6 000,00")
    other.locator(".commit-money").click()
    expect(other.locator("[data-balance=paid]")).to_have_text("4 000,00")
    expect(other.locator(".payment-row")).to_have_count(1)
    other.close()
    p.reload()
    balance("outstanding", "6 000,00")
    expect(l(".payment-row")).to_have_count(1)
    click(".detail-pay")
    expect(l(".history-pay")).to_have_count(1)
    close()
    done(
        "Exact overpayment guard, confirmed 4000.00 cash, second-tab stale retry rejected and reload durable"
    )
    click(".add-payment")
    click("[data-pay=cheque]")
    click(".fill-payment")
    expect(l(".commit-money")).to_be_disabled()
    l("[name=instrument]").fill("QA-CH-14")
    l("[name=due]").fill("2026-12-20")
    screen("cheque", True)
    click(".commit-money")
    expect(l(".q-context")).to_contain_text("850,00")
    save_action()
    balance("available", "0,00")
    balance("pending", "6 000,00")
    balance("outstanding", "6 000,00")
    expect(l("[data-method=cheque] .view-slip")).to_have_count(0)
    expect(l(".add-payment")).to_have_count(0)
    done(
        "Pending cheque reserves the final balance, does not reduce outstanding, no premature receipt"
    )
    click(".reject")
    l("[name=evidence]").fill("LAB-RET-01")
    expect(l(".commit-money")).to_be_disabled()
    l("[name=reason]").fill("رفض تجريبي من البنك")
    screen("reject")
    save_action()
    balance("available", "6 000,00")
    balance("pending", "0,00")
    expect(l("[data-method=cheque]")).to_have_attribute("data-state", "rejected")
    click(".add-payment")
    click("[data-pay=transfer]")
    click(".fill-payment")
    l("[name=instrument]").fill("qa-vir-14")
    click(".commit-money")
    save_action()
    balance("pending", "6 000,00")
    click(".settle")
    expect(l(".commit-money")).to_be_disabled()
    l("[name=evidence]").fill("LAB-OK-01")
    save_action()
    balance("outstanding", "0,00")
    balance("paid", "10 000,00")
    expect(l(".reverse")).to_have_count(0)
    layout("paid")
    raw, text = slip("[data-method=transfer] .view-slip", "receipt")
    assert "ستة آلاف دينار" in text and "six mille dinars" in text
    done(
        "Reasoned rejection, normalized replacement transfer, settlement reference and bilingual receipt bytes"
    )
    login("reviewer")
    click("[data-method=transfer] .reverse")
    l("[name=evidence]").fill("LAB-RV-01")
    expect(l(".commit-money")).to_be_disabled()
    l("[name=reason]").fill("تصحيح تسوية تدريبية")
    screen("reverse")
    save_action()
    balance("outstanding", "6 000,00")
    balance("paid", "4 000,00")
    expect(l("[data-method=transfer] .view-slip")).to_have_count(2)
    expect(l(".add-payment")).to_have_count(0)
    old, _ = slip("[data-method=transfer] .view-slip.cleared", "original")
    assert raw == old
    rev, text = slip("[data-method=transfer] .view-slip.reversed", "reversal")
    assert (
        "Contrepassation" in text
        and "تصحيح تسوية تدريبية" in text
        and "RC-ORAN-" in text
    )
    click("[data-method=transfer] .detail-pay")
    expect(l(".history-pay")).to_have_count(3)
    screen("history")
    close()
    done(
        "Independent reviewer reversal with proof; original receipt unchanged, distinct counter-entry, complete history"
    )
    card, text = slip(".show-card", "card")
    assert "Fiche de paiement" in text and "Contrepassé" in text and "Rejeté" in text
    click(".show-card")
    l(".money-paper").wait_for()
    layout("paper")
    close()
    click("[data-book=log]")
    expect(l(".log-line")).to_have_count(11)
    screen("journal")
    observed = l(".book-main .trace-box code").text_content().strip()
    assert len(observed) == 64
    raw_bundle = down(".book-export")
    (qa / (profile + "-bundle.json")).write_bytes(raw_bundle)
    view = json.loads(raw_bundle)
    assert (
        view["schema"] == "AXF-BUNDLE/1"
        and view["ledger"]["last"] == view["entries"][-1]["sha"]
        and len(view["entries"]) == 11
    )
    book = view["ledger"]
    assert (
        book["seq"] == 11
        and len(book["quotes"]) == 4
        and book["balance"]["office"]["outstanding"] == "85000"
        and book["balance"]["third"]["outstanding"] == "515000"
    )
    sample = {
        "paid": book["balance"]["total"]["paid"],
        "balance": book["balance"],
        "states": [p["state"] for p in book["payments"]],
        "lines": book["posted"]["calculation"]["lines"],
        "words": book["posted"]["calculation"]["words"],
        "method": [p["method"] for p in book["payments"]],
    }
    done(
        "Payment card, 11-step journal and JSON projection agree: 850 office, 5150 third-party open"
    )
    desk()
    click(".to-register")
    l("[name=method]").select_option("transfer")
    click(".register-query")
    expect(l(".reg-row")).to_have_count(2)
    expect(l(".reg-row.voided")).to_have_count(1)
    expect(l(".register-summary .net")).to_contain_text("0,00")
    statement_json = down(".reg-json")
    (qa / (profile + "-statement.json")).write_bytes(statement_json)
    z = json.loads(statement_json)
    assert z["sums"] == {
        "net": "0",
        "gross": "600000",
        "reversed": "600000",
        "office": "0",
        "third": "0",
    }
    shot("netzero")
    click(".voided .reg-slip")
    expect(l(".money-paper")).to_contain_text("Contrepassation")
    assert down(".slip-word") == rev
    click(".dialog>header .iconbtn")
    expect(l("[name=method]")).to_have_value("transfer")
    close()
    done(
        "Settled transfer and later reversal remain separately visible with offsetting balances"
    )
    done(
        "Register opens the matching reversal, retains the filter, original reference and byte-identical DOCX"
    )
    login("reader")
    expect(l('.rail .navlink[title="المصاريف والتحصيل"]')).to_have_count(0)
    expect(l(".finance-book")).to_have_count(0)
    login("writer", "tlemcen")
    click('.navlink[title="المصاريف والتحصيل"]')
    expect(l(".receipt-row")).to_have_count(2)
    expect(l(".amount-hero bdi")).to_have_text("0,00")
    expect(l(".due-item")).to_have_count(0)
    click(".start-pay")
    expect(l(".f-choose .empty")).to_be_visible()
    close()
    done(
        "Reader restriction, office switch, zero-balance empty state and no leakage of prior movements"
    )
    if local:
        shell = ctx.new_page()
        monitor(shell)
        shell.set_content(
            '<iframe sandbox="allow-scripts" width="1260" height="844"></iframe>'
        )
        shell.locator("iframe").evaluate(
            "(f,h)=>f.srcdoc=h", (root / "ActaNext-Finance-AR.html").read_text()
        )
        frame = shell.frame_locator("iframe")
        frame.locator(".start-quote").click()
        frame.locator('[data-choice$="-0014"]').click()
        frame.locator("[data-scheme=study]").click()
        frame.locator(".commit-money").click()
        expect(frame.locator(".quote-blocked")).to_be_visible()
        expect(frame.locator(".office-switch small")).to_have_text("جلسة مؤقتة")
        shell.close()
        done(
            "Opaque allow-scripts preview: RAM-labelled finance workflow, blocked study and no network"
        )
    assert errors_http == ([] if local else [(409, "payments")]), errors_http
    done(
        "No external loads, unhandled errors or unexpected HTTP failures; one intentional stale-tab 409 on network profile"
    )
    return {
        "profile": profile,
        "browser": br.version,
        "passed": len(groups),
        "tests": groups,
        "widths": widths,
        "layoutChecks": sum(sized.values()),
        "layouts": sized,
        "receiptRetained": True,
        "lastObserved": observed,
        "expectedHttp": errors_http,
        "externalRequests": len(external),
        "pageErrors": len(errors),
        "example": sample,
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
        print("FINANCE PASS", profile, len(groups), sum(sized.values()))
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
