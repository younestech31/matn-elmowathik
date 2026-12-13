from browser import Runner, drive, id, act, save, png
from pathlib import Path
import sys

WIDTHS = [
    320,
    336,
    346,
    360,
    375,
    389,
    390,
    391,
    412,
    430,
    450,
    480,
    501,
    528,
    560,
    604,
    656,
    685,
    686,
    720,
    768,
    809,
    840,
    841,
    875,
    913,
    948,
    959,
    960,
    972,
    999,
    1024,
    1064,
    1091,
    1120,
    1180,
    1231,
    1280,
    1366,
    1440,
    1501,
    1580,
    1800,
]


class Layout(Runner):
    errorset = []
    catalog = []

    def sweep(self, label):
        names = []
        self.catalog.append(label)
        self.page.wait_for_timeout(85)
        for w in WIDTHS:
            self.page.set_viewport_size(
                dict(
                    width=w,
                    height=568
                    if w <= 360
                    else 740
                    if w < 685
                    else 720
                    if w <= 973 or w == 1280
                    else 812
                    if w < 1170 or w == 1366
                    else 940,
                )
            )
            x = self.p.evaluate("""()=>{
              const seen=window.axrseen||=( {names:{},fields:0,panels:0} );
              const flags=[], test=(s,x,a,b)=>{if(a-b>2)flags.push(s+':'+String(x.className||x.nodeName).slice(0,37)+' +'+(a-b))};
              let d=document.documentElement;test('body',d,d.scrollWidth,d.clientWidth);
              for(let el of document.querySelectorAll('.wide,.bar-inner,.board,.shelf,.reader,.heading,.reader-top,.reader-bottom,.review-bits,.card-info,.title-bar,.details,.reading,.panel-toolbar,.page-bar,.read-tabs,.draft-editor,.search-line,.scope-line,.switch-counts,.appbar,.tabs,.root,.dialog,.dialog-inner,.dialog-body,.stack,.actions,.two,.section-line,.group-head,.group-row,.task-layout,.option,.todo,.section-pad,.note,.line-between,.totals,.reader-flag,.scan-foot,.read-foot,.reading-switch,.read-details,.paragraphs,.draft-editor,.mobile-mode,.document,.btn,.person,.h-title,.vault-title,.proof-list,.warnbar,.shelf-foot,.toast,.dialog-top,.sheet,.box-detail,.card-title,.transcript,.change-line,.editor-head')){
               if(!el.clientWidth) continue;
               seen.panels++;for(const name of el.classList)seen.names[name]=(seen.names[name]||0)+1;
               test('width',el,el.scrollWidth,el.clientWidth);
               if(!el.matches('.dialog-body,.paragraphs,.read-details,.draft-editor,.stack,.actions,.card-title,.tabs,.editor-head,.scope-line,.search-line,.two,.btn,.person,.h-title,.option,.line-between,.note,.heading,.board'))test('height',el,el.scrollHeight,el.clientHeight)
              }
              for(const e of document.querySelectorAll('.sheet')) if(e.clientWidth&&Math.min(e.clientWidth,e.clientHeight)<136)flags.push('scan area '+e.clientWidth+'x'+e.clientHeight);
              for(const el of document.querySelectorAll('button,input:not([type=hidden]),textarea,select')){
               if(!el.clientWidth)continue;
               seen.fields++;
               if(!(el.getAttribute('aria-label')||el.getAttribute('aria-labelledby')||el.innerText?.trim()||el.labels?.[0]?.innerText?.trim()))flags.push('name '+(el.className||el.dataset.id||el.nodeName));
              }
              return flags;
            }""")
            if x:
                self.errorset.append([label, w, x])
                names += x
        print(label, len(names), list(dict.fromkeys(names))[:4])
        self.page.set_viewport_size({"width": 1366, "height": 844})

    def drive(self):
        self.sweep("read")
        self.n("raw")
        self.sweep("machine")
        self.n("expand")
        self.sweep("zoom")
        self.close()
        self.n("changes")
        self.sweep("differences")
        self.close()
        self.n("new")
        self.wait(id("enqueue"))
        self.sweep("new")
        self.l(id("source")).select_option("scan")
        self.l(id("scan-file")).set_input_files(png("duo"))
        self.sweep("picker")
        self.close()
        self.n("filters")
        self.sweep("filters")
        self.close()
        self.n("integrity")
        self.sweep("verify")
        self.close()
        self.n("accounts")
        self.sweep("teams")
        self.close()
        self.n("help")
        self.click(".d-help summary")
        self.sweep("licenses")
        self.close()
        self.n("confidence")
        self.sweep("score")
        self.close()
        self.n("download")
        self.sweep("copies")
        self.close()
        self.query("تسوية", 1)
        self.wait(".page-bar")
        self.sweep("hits")
        self.click('[data-page="2"]')
        self.sweep("second")
        self.query("", 5)
        self.pick("lot")
        self.click(act("submit"))
        self.wait(".draft-editor")
        self.sweep("edit")
        self.n("submit")
        self.sweep("send")
        self.close()
        self.n("stop-edit")
        self.pick("delivery")
        self.sweep("returned")
        self.n("more")
        self.click(act("retry"))
        self.sweep("retry")
        self.close()
        self.nav("folders")
        self.sweep("folders")
        self.click('[data-ref="0002"]')
        self.sweep("dossier")
        self.close()
        self.nav("tasks")
        self.sweep("tasks")
        self.nav("vault")
        self.sweep("backup")
        self.n("protect")
        self.sweep("protect")
        self.close()
        self.n("recover")
        self.sweep("decrypt")
        self.close()
        self.n("pair")
        self.sweep("pair")
        self.close()
        self.nav("documents")
        self.switch("oran.reviewer")
        self.pick("reglement")
        self.sweep("reviewer")
        self.click("[data-tab=log]")
        self.sweep("events")
        self.click(act("return"))
        self.sweep("reason")
        self.close()
        self.click(act("approve"))
        self.sweep("approve")
        self.close()
        self.nav("folders")
        self.n("only-missing")
        self.sweep("missing")
        covered = self.p.evaluate("window.axrseen")
        assert covered["fields"] > 12000 and covered["panels"] > 12000
        for anchor in (
            "wide",
            "reader",
            "board",
            "sheet",
            "search-line",
            "draft-editor",
            "group-row",
            "dialog",
            "dialog-body",
            "actions",
            "page-bar",
            "reading",
            "todo",
            "person",
        ):
            assert covered["names"].get(anchor, 0) >= len(WIDTHS), anchor
        self.observed = dict(
            inspected=covered,
            widths=WIDTHS,
            views=self.catalog,
            count=len(WIDTHS) * len(self.catalog),
            issues=self.errorset,
        )
        save(self.out / "measures.json", self.observed)
        print("FLAGS", len(self.errorset), "/", self.observed["count"])
        assert not self.errorset, self.errorset[:2]
        self.pass_("Content bounds across widths, RTL desktop, mobile and modal states")
        self.summary()


if __name__ == "__main__":
    drive("layout", Path(sys.argv[2]), Path(sys.argv[3]), Layout)
