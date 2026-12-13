"""Bounded application-state regressions. Only on a freshly seeded local _qa lab.
Two ordinary participants use the UI. 401 and a lost reply are controlled browser
fixtures, not attempts to access another system. No credentials enter reports.
"""

from flow_browser import App, expect, need

HOLD = """([part,method])=>{
 const real=window.fetch;
 window.paused=false;
 window.fetch=async function(url,init){
   if(!String(url).endsWith(part))return real.call(this,url,init);
   window.fetch=real;
   const r=await real.call(this,url,init);
   if(!r.ok)throw Error('Fixture was not successful');
   const fn=r[method].bind(r);
   r[method]=async()=>{
    const v=await fn();await new Promise(k=>{window.proceed=k;window.paused=true});return v;
   };return r;
 };
}"""


class Edge(App):
    def second(self):
        other = self.ctx.new_page()
        self.monitor(other)
        other.goto(self.address)
        other.locator(".fl-docket").wait_for()
        return other

    def hold(self, trigger, url, method):
        self.f.evaluate(HOLD, [url, method])
        self.c(trigger)
        self.f.wait_for_function("()=>window.paused===true")

    def release(self):
        self.f.evaluate(
            """async()=>{window.proceed();await new Promise(k=>requestAnimationFrame(()=>requestAnimationFrame(k)))}"""
        )

    def expired(self):
        self.p.route(
            "**/register",
            lambda r: r.fulfill(status=401, json={"code": "TEST", "message": "انتهت جلسة الاختبار."}),
            times=1,
        )
        self.c(".fl-suggest")
        self.c(".fl-commit")
        self.l(".dialog").wait_for()
        expect(self.l(".dialog [data-login]")).to_have_count(1)
        expect(self.l(".dialog [data-login]")).to_have_attribute("data-login", "oran.writer")
        expect(self.l(".fl-space")).to_have_count(0)

    def suite(self):
        self.start()
        self.open()
        self.address = self.p.url
        o = self.second()
        l = o.locator
        l("[name=checked]").check()
        l(".fl-commit").click()
        l('[data-seq="1"]').wait_for()
        o.close()
        self.l("[name=checked]").check()
        self.c(".fl-commit")
        self.l(".fl-stale-msg").wait_for()
        expect(self.l(".fl-commit")).to_have_count(0)
        self.shot("stale-write")
        self.c(".fl-sync")
        self.docket(1, "registration")
        need(self.http == [412], self.http)
        self.ok(
            "Parallel writer advances first; obsolete command stops on 412; refresh reads the one accepted entry"
        )
        # Suppress the success reply once. Client sends the same command again.
        commits = []

        def lost(route):
            res = route.fetch()
            need(res.ok, "Expected committed response")
            commits.append(res.json()["seq"])
            route.fulfill(status=503, json={"code": "FIXTURE", "message": "جواب مؤجّل."})

        self.p.route("**/register", lost, times=1)
        self.do("file")
        need(commits == [2] and self.http == [412, 503], self.http)
        expect(self.l(".fl-logline")).to_have_count(2)
        self.ok(
            "One simulated lost success; automatic retry returns one deposit and no duplicate audit entry"
        )
        self.expired()
        self.shot("reauth")
        self.c('[data-login="oran.writer"]')
        self.docket(2)
        expect(self.l("[name=sim]")).to_have_value("")
        expect(self.l(".fl-logline")).to_have_count(2)
        self.ok("Controlled 401: same login only, no stale form, no implicit re-submission")
        self.expired()
        o = self.second()
        l = o.locator

        def oc(q):
            l(q).first.click()

        def settle():
            l(".veil,.loadingline,main[inert]").first.wait_for(state="detached")

        oc(".account-trigger")
        oc(".profmenu button")
        oc('[data-login="oran.reviewer"]')
        settle()
        oc(".fl-open-file")
        settle()
        member = l(".assignment .userrow").filter(has_text="ليلى").get_by_role("button")

        def grant(allow):
            expect(member).to_have_text("تكليف" if allow else "سحب التكليف")
            member.click()
            oc(".dialog footer " + (".solid" if allow else ".danger"))
            settle()
            expect(member).to_have_text("سحب التكليف" if allow else "تكليف")

        grant(False)
        self.c('[data-login="oran.writer"]')
        self.board()
        expect(self.l(".fl-docket")).to_have_count(0)
        self.l(".fl-search input").fill("0002")
        expect(self.l(".fl-row")).to_have_count(0)
        expect(self.l(".fl-stats .fl-qty")).to_contain_text("10")
        self.ok(
            "Renewal after assignment withdrawal closes the inaccessible case, clears its route and recomputes the board"
        )
        grant(True)
        o.close()
        self.c(".reload")
        self.board()
        self.c(".fl-open-best")
        self.docket(2)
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
        self.ok(
            "Renewed command scope accepts new writes after reassignment, through independent final review"
        )
        self.c(".fl-period-link")
        self.l('.fl-result[data-count="1"]').wait_for()
        self.hold("[data-kind=publication]", "/flow/period", "json")
        self.c("[data-kind=press]")
        self.l('.fl-result[data-count="0"]').wait_for()
        self.release()
        expect(self.l("[data-kind=press]")).to_have_attribute("aria-pressed", "true")
        expect(self.l(".fl-result")).to_have_attribute("data-count", "0")
        self.ok("Delayed previous report cannot replace a newer empty press query")
        self.c("[data-kind=fiscal]")
        self.c(".fl-report-open")
        self.docket(9, "done")
        self.switch("writer")
        # The reviewer can remove a writer from the assignment while the first
        # response is being consumed. Release it only AFTER that action is complete.
        o = self.second()
        l = o.locator
        oc(".account-trigger")
        oc(".profmenu button")
        oc('[data-login="oran.reviewer"]')
        settle()
        oc(".fl-open-file")
        settle()
        member = l(".assignment .userrow").filter(has_text="ليلى").get_by_role("button")
        self.hold("[data-export=work-pdf]", "/work/pdf", "blob")
        grant(False)
        self.release()
        self.l(".fl-retry").wait_for()
        self.wait()
        expect(self.l(".fl-docket,.fl-outputs")).to_have_count(0)
        need(self.http[-1] == 404 and self.observed == 0, self.http)
        self.ok(
            "Assignment lost after authentic PDF bytes arrived: final read refused and no download or displayed balance survives"
        )
        grant(True)
        self.c(".fl-sync")
        self.docket(9, "done")
        expect(self.l("[data-export=work-zip]")).to_be_enabled()
        self.ok("Explicit refresh after a new assignment restores the current copy controls")
        self.hold("[data-export=refs-zip]", "/refs/zip", "blob")
        self.c(".fl-back")
        self.l(".fl-board").wait_for()  # The held response still owns the global busy line.
        self.release()
        self.wait()
        expect(self.l(".fl-docket")).to_have_count(0)
        self.ok("Leaving the docket drops a late ZIP result instead of downloading it into the next view")
        self.c(".fl-period-link")
        self.l('.fl-result[data-count="1"]').wait_for()
        o.goto(self.address)
        l(".fl-docket[data-state=done]").wait_for()
        oc(".fl-withdraw")
        l("[name=reason]").fill("إيقاف الدورة لاختبار الكشف")
        oc(".fl-commit")
        oc(".dialog footer .danger")
        l('[data-seq="10"]').wait_for()
        o.close()
        self.c("[data-report=xlsx]")
        self.l('.fl-result[data-count="0"]').wait_for()
        expect(self.l(".fl-error")).to_contain_text("تغيّرت النتائج")
        self.ok(
            "Period changed after independent withdrawal: refuse the stale spreadsheet and show the new zero total"
        )
        self.c(".fl-back")
        self.board()
        self.hold(".fl-open-best", "/flow", "json")
        self.switch("reader", record=False)
        self.release()
        self.wait()
        expect(self.l('.fl-space,.fl-docket,.fl-outputs,.navlink[title="التسجيل والنشر"]')).to_have_count(0)
        expect(self.l('.navlink[title="الرئيسية"]')).to_have_class("navlink active")
        need(self.http == [412, 503, 401, 401, 404], self.http)
        self.ok(
            "Late assignment read cannot cross to a reader; only the five expected HTTP errors were observed"
        )
