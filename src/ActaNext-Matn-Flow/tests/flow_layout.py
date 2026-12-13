#!/usr/bin/env python3
"""Render actual viewports, including both sides of the rail break and near container-query cuts."""

from flow_browser import App, drive, write, need
from pathlib import Path
import sys

WIDTHS = [
    320,
    335,
    346,
    359,
    360,
    375,
    390,
    404,
    429,
    446,
    462,
    480,
    515,
    560,
    583,
    584,
    600,
    664,
    701,
    720,
    721,
    768,
    794,
    795,
    820,
    920,
    960,
    1000,
    1001,
    1024,
    1100,
    1196,
    1230,
    1231,
    1366,
    1440,
    1580,
    1680,
]
JS = """async()=>{
 await document.fonts.ready;
 await new Promise(k=>requestAnimationFrame(()=>requestAnimationFrame(k)));
 const q=s=>[...document.querySelectorAll(s)],bad=[];
 const shown=e=>{const r=e.getBoundingClientRect();return r.width>0&&r.height>0&&getComputedStyle(e).visibility==='visible'};
 const name=e=>typeof e.className==='string'&&e.className?e.className:e.nodeName;
 const clip='.fl-space,.fl-space *:not(svg *):not(svg),.book-title,.book-title button,.book-title .actions,.documentbar,.documentbar button,.go-flow,.dialog,.dialog button,.flow-bell,.flow-bell-hit,.popover.alerts,.topbar,.topbar button';
 for(const a of q(clip).filter(shown)){
  const r=a.getBoundingClientRect(),s=getComputedStyle(a);
  if(r.left< -1||r.right>innerWidth+1)bad.push(['edge',name(a),Math.round(r.left),Math.round(r.right)]);
  if(a.clientWidth>0&&!a.matches('input,textarea')&&s.textOverflow!=='ellipsis'&&a.scrollWidth>a.clientWidth+2)bad.push(['x',name(a),a.scrollWidth,a.clientWidth]);
  if(a.matches('button, .fl-play, .fl-records, .fl-outputs, .fl-notice, .fl-stack, .fl-way, .fl-basis, .fl-date')&&a.clientHeight>0&&a.scrollHeight>a.clientHeight+2)bad.push(['y',name(a),a.scrollHeight,a.clientHeight]);
 }
 for(const a of q('.fl-top,.fl-inline,.fl-fields,.fl-channels,.fl-title,.fl-line,.fl-records,.fl-tabs,.fl-breakdown,.fl-step,.fl-tags,.fl-report-item,.fl-filters,.fl-choose,.fl-board,.fl-canvas,.fl-stack,.fl-way,.fl-tablemini>div,.fl-amounts,.fl-types,.fl-range,.fl-packs,.fl-outputs,.fl-items,.fl-role,.fl-meter,.fl-pins,.fl-logline summary,.fl-downloads,.book-title,.book-title .actions,.dialog footer,.fl-play>header,.fl-backrow,.fl-route').filter(shown)){
  const list=[...a.children].filter(shown);
  for(const [i,el]of list.entries())for(const sib of list.slice(i+1)){
   const r=el.getBoundingClientRect(),t=sib.getBoundingClientRect();
   if(Math.min(r.right,t.right)-Math.max(r.left,t.left)>1.5&&Math.min(r.bottom,t.bottom)-Math.max(r.top,t.top)>1.5)bad.push(['overlap',name(a),name(el),name(sib)]);
  }
 }
 if(document.documentElement.scrollWidth>innerWidth+1)bad.push(['width',document.documentElement.scrollWidth]);
 if(document.documentElement.dir!=='rtl')bad.push(['rtl']);
 return bad.slice(0,30)
}"""


class Layout(App):
    def scan(self, name):
        print("scan", name, flush=True)
        self.scans[name] = []
        self.f.evaluate("window.scrollTo(0,0)")
        self.waitExceptVeil()
        for w in WIDTHS:
            self.p.set_viewport_size({"width": w, "height": 930 if w >= 800 else 820})
            errors = self.p.evaluate(JS)
            if errors:
                if not any(r[0] == name for r in self.bad):
                    print(name, w, errors[:6], flush=True)
                    self.shot("bad-" + name)
                self.bad.append([name, w, errors])
            if w == 390 and name in (
                "board",
                "open",
                "record",
                "works",
                "ledger",
                "report",
                "parallel",
                "ready",
                "returned",
                "done",
                "revoked",
                "posts",
            ):
                self.shot(name + "-390", full=name in ("record", "parallel", "done", "report"))
            self.scans[name].append(w)
        self.p.set_viewport_size({"width": 1400, "height": 960})
        self.p.evaluate(JS)

    def waitExceptVeil(self):
        self.l("main[inert],.loadingline").first.wait_for(state="detached")

    def suite(self):
        self.scans = {}
        self.bad = []
        self.start()
        self.scan("board")
        self.c(".fl-intro")
        self.l(".fl-help").wait_for()
        self.scan("guide")
        self.c(".dialog footer .solid")
        self.c("[data-filter=mine]")
        self.scan("ready")
        self.open()
        self.l("[name=nrg]").check()
        self.l("[name=press]").check()
        self.scan("open")
        self.do("open")
        self.c(".fl-suggest")
        self.scan("file")
        self.do("file")
        self.c("[data-do-choice=returned]")
        self.l("[name=reason]").fill("سبب إرجاع تدريبي")
        self.do("returned", "إعادة إدخال نسخة تدريبية")
        self.scan("returned")
        self.do("file")
        self.c(".fl-suggest")
        self.scan("record")
        self.do("record")
        self.switch("reviewer")
        self.c(".bell")
        self.l(".flow-bell-hit").first.wait_for()
        self.scan("alerts")
        self.c(".bell")
        self.scan("review")
        self.do("verify")
        self.switch("writer")
        self.scan("parallel")
        self.c(".fl-back")
        self.board()
        self.scan("tasks")
        self.c(".fl-open-best")
        self.docket()
        for k in ("chahr", "nrg", "press"):
            self.do("file")
            self.do("record")
        self.switch("reviewer")
        self.do("verify")
        self.do("verify")
        self.do("verify")
        self.switch("writer")
        self.c(".fl-suggest")
        self.scan("works")
        self.do("draft")
        self.switch("reviewer")
        self.do("verify")
        self.c(".fl-pins summary")
        self.c(".fl-logline summary")
        self.scan("done")
        self.c(".fl-period-link")
        self.l('.fl-result[data-count="1"]').wait_for()
        self.scan("report")
        self.c("[data-kind=publication]")
        self.l('.fl-result[data-count="3"]').wait_for()
        self.scan("posts")
        self.c(".fl-report-open")
        self.docket()
        self.c(".fl-cash")
        self.l(".reverse").first.wait_for()
        self.scan("ledger")
        self.c(".reverse")
        self.l("[name=evidence]").fill("SIM-RV-77")
        self.l("[name=reason]").fill("تصحيح سداد تجربة المكتب")
        self.c(".commit-money")
        self.wait()
        self.c(".go-flow")
        self.docket(self.seq, "stale")
        self.scan("revoked")
        self.c(".fl-withdraw-now")
        self.l("[name=reason]").fill("إيقاف دورة المتابعة")
        self.scan("withdraw")
        self.do("withdraw", "إرجاع الدورة بعد العكس")
        self.scan("blocked")
        count = sum(len(v) for v in self.scans.values())
        write(self.out / "geometry.json", dict(widths=WIDTHS, states=self.scans, bad=self.bad, checks=count))
        need(not self.bad, (len(self.bad), "geometry failures"))
        print("Layouts PASS", count, flush=True)


if __name__ == "__main__":
    drive("layout", Path(sys.argv[1]).resolve(), Layout)
