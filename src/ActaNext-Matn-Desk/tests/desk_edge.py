#!/usr/bin/env python3
"""Negative-path regression in a PRIVATE synthetic QA office created for this suite.
No credentials are supplied, extracted, transmitted to reports or shared across browsers.
Only UI consumption of known lab replies is delayed; edits use the existing writer UI.
The two explicit stub tests check the client, not the server's integrity controls.
"""

from pathlib import Path
import sys
from desk_ui import Office, drive, need, expect

# Pause one UI read, after the real server response. No timing guess about the write.
HOLD = """([suffix,readAs])=>{
  const original=window.fetch;
  window.linkWaiting=false;
  window.fetch=async function(url,opts={}){
    if((opts.method||'GET')!=='GET'||!String(url).includes(suffix)) return original.call(this,url,opts);
    window.fetch=original;
    const r=await original.call(this,url,opts);
    const raw=r[readAs].bind(r);
    r[readAs]=async()=>{
      const data=await raw();
      await new Promise(resolve=>{window.resumeLink=resolve;window.linkWaiting=true});
      return data;
    };
    return r;
  };
}"""


def cash(page, amount):
    find_ui = page.locator
    find_ui(".add-payment").click()
    find_ui("[name=amount]").fill(str(amount))
    find_ui(".commit-money").click()
    expect(find_ui(".confirm-value")).to_be_visible()
    find_ui(".commit-money").click()
    find_ui(".veil").wait_for(state="detached")
    find_ui(".loadingline,main[inert]").first.wait_for(state="detached")


class Edge(Office):
    def delayed(self, trigger, suffix, method="blob"):
        self.f.evaluate(HOLD, [suffix, method])
        self.c(trigger)
        self.f.wait_for_function("()=>window.linkWaiting===true")

    def release(self):
        self.f.evaluate(
            """async()=>{window.resumeLink();await new Promise(ok=>requestAnimationFrame(()=>requestAnimationFrame(ok)))}"""
        )

    def silent(self):
        self.find_ui(".loadingline, main[inert]").first.wait_for(state="detached")
        expect(self.find_ui(".toolroom[open]")).to_have_count(0)
        need(self.saved == self.observed == 0, "unsolicited file")

    def other(self):
        page = self.ctx.new_page()
        self.monitor(page)
        page.goto(self.p.url)
        return page

    def suite(self):
        self.go()
        find_ui = self.find_ui
        page = self.p
        for asset in ("check", "press"):
            r = self.ctx.request.get(self.base + "desk-tools/" + asset + ".html")
            need(
                r.status == 200
                and r.headers["cache-control"] == "no-store"
                and r.headers["x-content-type-options"] == "nosniff"
                and r.headers["referrer-policy"] == "no-referrer"
                and b"connect-src 'none'" in r.body()
                and b"form-action 'none'" in r.body(),
                asset,
            )
        self.due()
        self.ok("Two fixed local tool documents are no-store, with no connect or form destination")
        q = self.other()
        expect(q.locator("[data-balance=paid]")).to_have_text("250 000,00")
        self.delayed(".desk-finance", "/finance/prints/4/card/docx")
        cash(q, 125)
        expect(q.locator("[data-balance=paid]")).to_have_text("250 125,00")
        self.release()
        expect(find_ui(".toast")).to_contain_text("تغيّر السجل أثناء النقل")
        expect(find_ui("[data-balance=paid]")).to_have_text("250 125,00")
        self.silent()
        self.shot("stale-card")
        self.ok("A new cash entry while the card bytes are in flight refreshes amounts and cancels handoff")
        f = self.open(".desk-finance")
        expect(f.locator(".history select")).to_have_value("card:5")
        self.leave()
        self.ok("New click after refresh opens head 5, never stale card 4")
        self.delayed(".desk-finance", "/finance/export", "json")
        self.c(".back-funds")
        find_ui(".receipt-row").first.wait_for()
        self.release()
        self.board()
        self.silent()
        self.ok("A delayed financial export cannot follow navigation to the board")
        self.c(".to-register")
        find_ui(".reg-slip").first.wait_for()
        self.find_ui(".reg-row").filter(has_text="-0006").first.locator(".reg-slip").click()
        find_ui(".money-paper").wait_for()
        # Change a different case in the same selected period. The case of the shown receipt is unchanged.
        q.locator(".back-funds").click()
        q.locator('[data-ref$="-0005"]').click()
        cash(q, 25)
        q.close()
        self.c(".desk-slip")
        expect(find_ui(".register .f-caution")).to_contain_text("تغيّر الكشف")
        expect(find_ui(".reg-json")).to_be_disabled()
        expect(find_ui(".reg-row")).to_have_count(0)
        self.silent()
        self.shot("stale-period")
        self.c(".register-query")
        expect(find_ui(".reg-row")).to_have_count(6)
        self.close()
        self.ok("Changed total on another case invalidates the period handoff; reload explicitly required")
        self.draft_case()
        self.tab("edit")
        find_ui("#f-price").wait_for()
        self.delayed(".desk-draft", "/artifacts/")
        find_ui("#f-price").fill("7100000")
        self.release()
        expect(find_ui(".toast")).to_contain_text("تغيّرت المسودة")
        expect(find_ui(".documentbar .version")).to_have_text("إصدار 3")
        expect(find_ui(".savebtn")).to_have_text("محفوظ")
        self.silent()
        self.ok("A new local edit during Word rendering prevents a stale PDF opening")
        q = self.other()
        expect(q.locator(".documentbar .version")).to_have_text("إصدار 3")
        self.delayed(".desk-draft", "/artifacts/")
        q.locator("#f-price").fill("7100025")
        q.locator(".savebtn").click()
        expect(q.locator(".documentbar .version")).to_have_text("إصدار 4")
        q.close()
        self.release()
        expect(find_ui(".toast")).to_contain_text("تغيّرت المسودة")
        expect(find_ui(".documentbar .version")).to_have_text("إصدار 4")
        self.silent()
        self.ok("Remote edit committed in another tab is detected by the final authorized head read")
        self.tab("versions")
        self.c('[data-version="2"]')
        expect(find_ui(".desk-version")).to_contain_text("2")
        self.delayed(".desk-version", "/artifacts/")
        expect(find_ui('[data-version="3"]')).to_be_disabled()
        self.tab("preview")
        self.release()
        expect(find_ui(".desk-draft")).to_be_enabled()
        self.silent()
        self.ok("Late historical render cannot open over another tab; revision picker locked while busy")
        self.tab("money")
        self.desk()
        self.due()

        # Exercise the negative comparison of a deliberately incorrect local UI fixture. No request is changed on the server.
        def wrong_total(route):
            r = route.fetch()
            x = r.json()
            x["ledger"]["balance"]["total"]["paid"] = "1"
            route.fulfill(response=r, json=x)

        hook = "**/finance/export"
        page.route(hook, wrong_total)
        self.origin = self.f.url
        self.c(".desk-finance")
        expect(find_ui(".room-wait")).to_contain_text("لم تتطابق")
        need(find_ui(".room-body").get_attribute("inert") is not None, "failed press visible")
        self.c("[data-tool=check]")
        expect(find_ui(".room-wait")).to_contain_text("لم تتطابق")
        need(find_ui(".room-body").get_attribute("inert") is not None, "failed check visible")
        self.shot("mismatch")
        self.leave()
        page.unroute(hook, wrong_total)
        self.silent()
        self.ok("Synthetic wrong total is refused independently in both frames, without a usable substitute")
        f = self.open(".desk-finance")
        expect(f.locator(".history select")).to_have_value("card:5")
        f.locator(".shelf-btn").click()
        f.locator(".v-add").click()
        f.locator(".v-commit").click()
        f.locator(".v-row").first.wait_for()
        f.locator(".close-dialog").click()
        self.leave()
        expect(find_ui(".docs-center .count")).to_have_text("1")
        page.route(
            hook,
            lambda r: r.fulfill(status=401, json={"code": "DEMO_EXPIRED", "message": "QA session expired"}),
            times=1,
        )
        self.c(".view-slip")
        find_ui(".money-paper").wait_for()
        self.c(".desk-slip")
        expect(find_ui('[data-login="oran.writer"]')).to_be_enabled()
        expect(
            find_ui(".desk-finance,.money-paper,.room-body iframe,.docs-center .count,.toolroom[open]")
        ).to_have_count(0)
        expect(find_ui(".dialog .bad")).to_contain_text("انتهت الجلسة")
        self.shot("reauth")
        self.c('[data-login="oran.writer"]')
        self.wait()
        self.silent()
        need(self.http == [401], self.http)
        self.ok(
            "Controlled session-expiry reply cancels the slip, discards both frames and drops unexported shelf"
        )
        expect(find_ui(".desk-finance")).to_be_enabled()
        expect(find_ui("[data-balance=paid]")).to_have_text("250 125,00")
        self.c(".reload")
        expect(find_ui(".desk-finance")).to_be_enabled()
        self.ok("Same-account renewal remounts financial reads with the new request scope")
        expect(find_ui(".docs-center .count")).to_have_count(0)
        self.tab("versions")
        expect(find_ui(".desk-version")).to_be_enabled()
        self.delayed(".desk-version", "/artifacts/")
        self.login("reader")
        self.release()
        self.silent()
        expect(find_ui(".desk-version,.desk-draft,.docs-center,.room-body iframe")).to_have_count(0)
        self.ok("In-flight revision retrieval cannot cross an account change into the reader profile")
        need(set(self.assets) == {"press.html", "check.html"}, "missing tools")
        self.ok(
            "No unexpected HTTP failure, external load, incidental download or JavaScript error in edge scenarios"
        )


if __name__ == "__main__":
    drive("edge", Path(sys.argv[1]).resolve(), Edge)
