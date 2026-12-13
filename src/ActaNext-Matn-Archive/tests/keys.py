"""Use real key events, including in compact viewports. No on-screen keyboard simulation."""

from browser import Runner, drive, id, expect
from pathlib import Path
import sys


class Keys(Runner):
    def drive(self):
        self.observed["focusChecks"] = []
        kb = self.page.keyboard
        for w, h in ((360, 444), (844, 390), (1024, 500), (320, 470), (658, 350), (1366, 720)):
            self.page.set_viewport_size(dict(width=w, height=h))
            self.l(id("new")).focus()
            kb.press("Enter")
            self.wait("dialog[open]")
            self.wait(id("source"))
            expect(self.l(id("close"))).to_be_focused()
            todo = {
                "add-folder",
                "source",
                "new-title",
                "kind",
                "lang",
                "turn",
                "layout",
                "deskew",
                "enqueue",
            }
            order = []
            for _ in range(17):
                kb.press("Tab")
                self.page.wait_for_timeout(45)
                info = self.p.evaluate("""()=>{
                    const x=document.activeElement;if(!x?.closest('dialog[open]'))return [];
                    const a=x.getBoundingClientRect(),v=document.elementFromPoint(a.x+a.width/2,a.y+a.height/2);
                    return [x.dataset.id||x.tagName,x.contains(v),v?.className||v?.tagName,Math.round(a.y),Math.round(a.bottom),document.documentElement.scrollWidth-innerWidth];
                }""")
                assert info, (w, h, order)
                key = info[0]
                order.append(key)
                if key in todo:
                    assert info[1] and info[3] >= 0 and info[4] <= h and info[5] <= 1, (w, h, order, info)
                    todo.remove(key)
                if key == "deskew":
                    kb.press("Space")
                    expect(self.l(id("deskew"))).not_to_be_checked()
                if key == "enqueue":
                    break
            assert not todo, (w, h, order, todo)
            kb.press("Escape")
            self.none("dialog[open]")
            expect(self.l(id("new"))).to_be_focused()
            self.observed["focusChecks"].append({"width": w, "height": h, "order": order})
        self.pass_(
            "Nine intake controls keyboard-reachable with unobstructed centre, including sticky footer, in six viewport sizes"
        )
        self.page.set_viewport_size(dict(width=390, height=600))
        kb.press("/")
        expect(self.l(id("search"))).to_be_focused()
        kb.insert_text("عِمـارة ١٧")
        kb.press("Enter")
        expect(self.l(".result")).to_have_count(1)
        kb.press("Escape")
        expect(self.l(".result")).to_have_count(5)
        self.nav("vault")
        self.l(id("pair")).focus()
        kb.press("Enter")
        self.wait(id("pair-source"))
        expect(self.l(id("close"))).to_be_focused()
        kb.press("Tab")
        expect(self.l(id("pair-log"))).to_be_focused()
        kb.press("Tab")
        expect(self.l(id("pair-source"))).to_be_focused()
        kb.press("Escape")
        self.none("dialog[open]")
        expect(self.l(id("pair"))).to_be_focused()
        self.pass_(
            "Compact keyboard-only diacritics search, clear, tab through both file controls, Escape and refocus"
        )
        self.summary()


if __name__ == "__main__":
    drive("keys", Path(sys.argv[2]), Path(sys.argv[3]), Keys)
