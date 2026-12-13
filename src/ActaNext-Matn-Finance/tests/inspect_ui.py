"""No service or network: exercise browser/CLI reconciliation of real QA downloads."""

from pathlib import Path
from hashlib import sha256
import json, subprocess, tempfile
from playwright.sync_api import sync_playwright, expect

root = Path(__file__).resolve().parents[1]
qa = root / "qa"
screens = qa / "inspector"
screens.mkdir(exist_ok=True, parents=True)
page = root / "ActaNext-Check-AR.html"
examples = root / "examples"
sizes = [320, 360, 390, 430, 560, 680, 768, 820, 960, 1024, 1160, 1280, 1440, 1680]
layouts = {}
tests = []
errors = []
network = []
source = lambda where, name: qa / ("finance-" + where + "-" + name)
js = lambda f: json.loads(f.read_text(encoding="utf8"))


def done(s):
    assert not errors and not network, (errors, network)
    tests.append(s)
    print("inspector OK", len(tests), s, flush=True)


def monitor(p):
    p.set_default_timeout(16000)
    p.on("pageerror", lambda err: errors.append(str(err)))
    p.on(
        "console",
        lambda m: errors.append(m.text[:150])
        if m.type in ["error", "warning"]
        else None,
    )
    p.on(
        "request",
        lambda r: network.append(r.method)
        if r.url.startswith(("https:", "http:"))
        else None,
    )


def layout(name):
    original = p.viewport_size
    for width in sizes:
        p.set_viewport_size({"width": width, "height": 924})
        report = p.evaluate(
            """()=>({doc:document.documentElement.scrollWidth,over:[...document.querySelectorAll('button,.panel,.balance,.event,.error,summary,code,.file,footer')].filter(el=>{const r=el.getBoundingClientRect();return r.width&&(r.left< -1||r.right>innerWidth+1||el.scrollWidth>el.clientWidth+2)}).map(e=>[e.className,e.clientWidth,e.scrollWidth])})"""
        )
        assert report["doc"] <= width + 1 and not report["over"], (width, name, report)
        if width == 390:
            p.screenshot(path=screens / (name + "-phone.png"), full_page=True)
    p.set_viewport_size(original)
    p.screenshot(path=screens / (name + ".png"), full_page=True)
    layouts[name] = len(sizes)


def reset():
    if l(".clear").count():
        l(".clear").click()
    expect(l(".file,.error,.proof")).to_have_count(0)
    expect(l("#pin")).to_have_value("")
    expect(l(".primary")).to_be_disabled()


def run(why=""):
    l(".primary").click()
    l(".proof,.error").wait_for()
    if why:
        assert (
            not l(".proof,.save,.print").count() and why in l(".error").inner_text()
        ), (why, l(".feedback").inner_text())
    else:
        assert l(".proof").count() == 1, l(".feedback").inner_text()


def get_report():
    with p.expect_download() as received:
        l(".save").click()
    raw = received.value.path().read_bytes()
    v = json.loads(raw)
    assert (
        v["signatureVerified"] is False
        and v["consistency"] is True
        and v["schema"] == "AXF-CHECK/1"
    )
    for private in [
        b"QA-VIR",
        b"LAB-OK",
        b"writer",
        b"reviewer",
        b"docx",
        b"paymentId",
        b"reason",
    ]:
        assert private not in raw
    return v


def cli(*args):
    return subprocess.run(
        ["node", "tools/check-finance.mjs", *[str(a) for a in args]],
        cwd=root,
        capture_output=True,
        timeout=25,
    )


def agrees(key, report):
    match = (
        js(source(key, "check.json"))
        if key != "example"
        else js(examples / "sample-check.json")
    )
    for prop in [
        "reference",
        "count",
        "totalsMinor",
        "outputs",
        "last",
        "signatureVerified",
        "consistency",
    ]:
        assert report[prop] == match[prop], (prop, report[prop])
    assert len(report["registers"]) == 1
    for k, v in match["registers"][0].items():
        assert report["registers"][0][k] == v
    assert report["pinMatched"] == (key != "example") and report["example"] == (
        key == "example"
    )


with sync_playwright() as w, tempfile.TemporaryDirectory(prefix="ax-inspect-") as tmp:
    tmp = Path(tmp)
    b = w.chromium.launch(args=["--no-sandbox", "--disable-dev-shm-usage"])
    ctx = b.new_context(
        accept_downloads=True,
        viewport={"width": 1366, "height": 1050},
        locale="ar-DZ",
        offline=True,
    )
    p = ctx.new_page()
    monitor(p)
    p.goto(page.as_uri())
    l = p.locator
    expect(l("h1")).to_have_text("مطابقة السجل المالي")
    p.evaluate("document.fonts.ready")
    reset()
    layout("start")
    done(
        "Offline start without previous data and disabled actions until a supported file is chosen"
    )
    l(".demo").click()
    l(".proof").wait_for()
    expect(l(".demo-label")).to_be_visible()
    expect(l(".output")).to_have_count(3)
    expect(l(".register")).to_have_count(1)
    assert l(".pinned").count() == 0
    expect(l("[data-field=outstanding]")).to_have_text("6 000,00")
    sample = get_report()
    agrees("example", sample)
    p.pdf(
        path=qa / "inspector-sample.pdf",
        prefer_css_page_size=True,
        print_background=True,
        tagged=True,
    )
    layout("verified")
    l("summary").click()
    expect(l(".event")).to_have_count(11)
    expect(l(".negative bdi")).to_have_text("− 6 000,00 DZD")
    expect(l(".event").nth(1)).to_contain_text("غير مكتمل")
    layout("events")
    done(
        "Built-in example: incomplete quote, 11 events, 2 matching register rows, 3 exact Word files, partial report and no assumed pin"
    )
    for key in ["shared", "local"]:
        if key == "local":
            reset()
        files = [
            source(key, n)
            for n in [
                "bundle.json",
                "statement.json",
                "receipt.docx",
                "reversal.docx",
                "card.docx",
            ]
        ]
        # For shared, selecting files must replace rather than concatenate with the embedded example.
        l("#files").set_input_files([files[0]])
        expect(l(".file")).to_have_count(1)
        expect(l(".proof")).to_have_count(0)
        run()
        expect(l(".alone")).to_be_visible()
        expect(l(".demo-label")).to_have_count(0)
        l("#files").set_input_files(files[1:])
        expect(l(".proof")).to_have_count(0)
        expect(l(".file")).to_have_count(5)
        anchor = js(qa / ("finance-" + key + ".json"))["lastObserved"]
        l("#pin").fill(anchor.upper())
        run()
        expect(l(".pinned")).to_be_visible()
        assert l(".last").text_content() == anchor
        agrees(key, get_report())
        done(
            "Live downloads from "
            + key
            + ": ledger alone then separately held end hash, statement and Word outputs match CLI"
        )
    l("#pin").fill("12")
    expect(l(".proof")).to_have_count(0)
    run("64")
    l("#pin").fill("0" * 64)
    run("بصمة آخر حركة لا تطابق")
    layout("refusal")
    l("#pin").fill(anchor)
    run()
    l(".delete").last.click()
    expect(l(".proof,.error")).to_have_count(0)
    run()
    expect(l(".output")).to_have_count(2)
    done(
        "Invalid / mismatched pin blocks export; removing a file clears the result and requires a new match"
    )
    reset()
    bad_doc = tmp / "modified.docx"
    bad_doc.write_bytes(files[-1].read_bytes() + b"!")
    l("#files").set_input_files([files[0], bad_doc])
    run("مستند Word")
    assert bad_doc.name in l(".error").inner_text()
    renamed = tmp / "renamed-لفحص-البايت.docx"
    renamed.write_bytes(files[-1].read_bytes())
    l(".delete").last.click()
    l("#files").set_input_files(renamed)
    run()
    expect(l(".output")).to_have_count(1)
    l("#files").set_input_files(files[-1])
    run("المستند نفسه مرتين")
    done(
        "One surplus byte in a card is detected; unchanged renamed Word passes and exact duplicates are refused"
    )
    reset()
    ledger = js(files[0])
    ledger["ledger"]["balance"]["total"]["paid"] = "1"
    bad = tmp / "altered.json"
    bad.write_text(json.dumps(ledger, indent=2, ensure_ascii=False) + "\n")
    l("#files").set_input_files(bad)
    run("لا يتطابق السجل")
    reset()
    duplicate = tmp / "duplicate.json"
    duplicate.write_bytes(files[0].read_bytes().replace(b"{", b'{"sha":"x",', 1))
    l("#files").set_input_files(duplicate)
    run("صيغة JSON")
    reset()
    l("#files").set_input_files([files[0], source("shared", "bundle.json")])
    run("سجلّين")
    reset()
    l("#files").set_input_files(files[1])
    run("يلزم ملف")
    reset()
    l("#files").set_input_files([files[0], source("shared", "statement.json")])
    run("الكشف لا يطابق")
    done(
        "Modified balance, duplicate JSON field, missing or ambiguous ledger and statement from another run refused"
    )
    reset()
    l("#files").set_input_files(
        {"name": "bad.csv", "mimeType": "text/csv", "buffer": b"not an export"}
    )
    expect(l(".error")).to_contain_text("الامتداد")
    reset()
    p.evaluate(
        """()=>{const el=document.querySelector('#choose'),dt=new DataTransfer();dt.items.add(new File([new Uint8Array(6000001)],'test.docx'));el.dispatchEvent(new DragEvent('drop',{dataTransfer:dt,bubbles:true,cancelable:true}))}"""
    )
    expect(l(".error")).to_contain_text("يتجاوز")
    reset()
    p.evaluate(
        """()=>{const dt=new DataTransfer();for(const {name,source} of JSON.parse(document.querySelector('#sample').textContent))dt.items.add(new File([Uint8Array.from(atob(source),c=>c.charCodeAt(0))],name));document.querySelector('#choose').dispatchEvent(new DragEvent('drop',{dataTransfer:dt,bubbles:true,cancelable:true}))}"""
    )
    expect(l(".file")).to_have_count(5)
    run()
    p.reload()
    l(".demo").wait_for()
    reset()
    assert p.evaluate("localStorage.length + sessionStorage.length") == 0
    done(
        "Extension and size guards, multi-file drag and drop, explicit clearing and empty reload without stored data"
    )
    assert cli("--help").returncode == 0
    for args in [
        (),
        (files[0], "--pin", "012"),
        (files[0], "--pin", anchor, "--pin", anchor),
        (files[0], "--word", "receipt:10", bad_doc),
        (files[0], "--word", "card:11", bad_doc),
        (files[0], "--register", source("shared", "statement.json")),
        (files[0], "--unknown"),
        (duplicate,),
        (bad,),
    ]:
        result = cli(*args)
        assert (
            result.returncode == 1
            and not result.stdout
            and result.stderr.startswith(b"FAIL")
        ), (args, result)
    done(
        "CLI help plus nine rejection cases: missing/unknown arguments, pin, damaged Word, foreign statement, malformed JSON and altered amounts"
    )
    frame = ctx.new_page()
    monitor(frame)
    frame.set_content(
        '<iframe sandbox="allow-scripts" width="1200" height="858"></iframe>'
    )
    frame.locator("iframe").evaluate(
        "(f,source)=>f.srcdoc=source", page.read_text(encoding="utf8")
    )
    child = frame.frame_locator("iframe")
    child.locator(".demo").click()
    expect(child.locator(".proof")).to_be_visible()
    expect(child.locator(".output")).to_have_count(3)
    assert child.locator(".last").inner_text() == sample["last"]
    frame.close()
    done(
        "Opaque allow-scripts frame: embedded case still verifies with no external requests, page exceptions or console warnings"
    )
    version = b.version
    b.close()
    assert len(tests) == 10 and sum(layouts.values()) == 56
    report = {
        "browser": version,
        "tests": tests,
        "passed": len(tests),
        "widths": sizes,
        "layouts": layouts,
        "layoutChecks": sum(layouts.values()),
        "externalRequests": len(network),
        "pageErrors": len(errors),
        "htmlSha256": sha256(page.read_bytes()).hexdigest(),
        "sample": sample,
    }
    (qa / "inspector.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n"
    )
    print("INSPECTOR PASS", len(tests), report["layoutChecks"])
