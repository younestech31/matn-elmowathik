#!/usr/bin/env python3
"""Check two restricted presentation environments separately from the full device lab."""

from pathlib import Path
import sys
import json
from desk_ui import Office, drive, need, expect, PRESS, sha, save


class Preview(Office):
    def suite(self):
        self.go()
        find_ui = self.find_ui
        expect(find_ui(".office-switch small")).to_have_text("جلسة مؤقتة")
        self.c(".to-words")
        find_ui(".words-form input").fill("١٢٣٤٥")
        self.c(".words-form button")
        expect(find_ui(".french-fr")).to_contain_text("douze mille")
        self.close()
        self.ok(
            "Opaque allow-scripts office is labelled temporary; local amount action does not submit a form"
        )
        self.due()
        f = self.open(".desk-finance")
        expect(f.locator(".opened-name")).to_contain_text("0006")
        self.pin_shelf(f)
        self.leave()
        expect(find_ui(".docs-center .count")).to_have_text("1")
        self.ok("Embedded press works inside a second opaque frame; shelf action needs no form permission")
        self.c(".view-slip")
        f = self.open(".desk-slip")
        expect(f.locator(".opened-name")).to_contain_text("0006")
        ck = self.choose("check")
        expect(ck.locator(".proof .output")).to_contain_text("الحركة 3")
        self.leave()
        self.desk()
        self.c(".to-register")
        find_ui("[name=method]").select_option("cash")
        self.c(".register-query")
        find_ui(".reg-slip").first.wait_for()
        self.c(".reg-slip")
        ck = self.open(".desk-slip", "check")
        expect(ck.locator(".tick.register")).to_contain_text("الملف")
        self.leave()
        expect(find_ui("[name=method]")).to_have_value("cash")
        self.close()
        self.ok("Case slip and filtered register survive the restricted outer preview, no download required")
        self.draft_case()
        self.tab("edit")
        find_ui("#f-price").wait_for()
        f = self.open(".desk-draft")
        expect(f.locator(".opened-name")).to_contain_text("0014-r2.docx")
        expect(find_ui("[data-tool=check]")).to_be_hidden()
        self.leave()
        self.tab("money")
        f = self.open(".desk-finance", "check")
        expect(f.locator(".unposted")).to_be_visible()
        self.leave()
        self.ok("Draft opening and estimate-only check keep the previous in-memory shelf separate")
        f = self.open(".docs-center")
        f.locator(".shelf-btn").click()
        expect(f.locator(".v-row")).to_have_count(1)
        expect(f.locator(".v-save")).to_be_disabled()
        expect(f.locator(".v-note.warn")).to_be_visible()
        f.locator(".close-dialog").click()
        self.c(".room-info")
        self.c(".finish-room")
        self.c(".room-warning .danger")
        expect(find_ui(".docs-center .count, .toolroom[open], .room-body iframe")).to_have_count(0)
        self.ok("No WebCrypto: encrypted export disabled; explicit global clear destroys both tool frames")
        self.f.evaluate("()=>{window.MessageChannel=undefined}")
        self.c(".docs-center")
        expect(find_ui(".room-wait")).to_contain_text("الربط المحلي")
        need(find_ui(".room-body").get_attribute("inert") is not None, "failed frame must be inert")
        self.c(".room-back")
        expect(find_ui(".room-body iframe")).to_have_count(0)
        self.ok("Missing local channel is reported without opening an interactive fallback or networking")


class Limited(Office):
    def suite(self):
        self.go()
        self.due()
        self.origin = self.f.url
        self.c(".desk-finance")
        find_ui = self.find_ui
        expect(find_ui(".room-wait")).to_contain_text("الخطوط")
        self.shot("restricted")
        need(find_ui(".room-body").get_attribute("inert") is not None, "stale frame must be inert")
        self.ok("Without WebAssembly a live journal is refused, not substituted with a sample")
        ck = self.choose("check")
        expect(ck.locator(".proof .output")).to_contain_text("الحركة 4")
        expect(ck.locator(".ref")).to_contain_text("0006")
        self.leave()
        self.ok("Independent comparison remains available after rendering is refused")
        f = self.open(".docs-center")
        q = f.locator
        expect(q(".upload")).to_have_count(0)
        q(".shelf-btn").click()
        expect(q(".v-load")).to_be_disabled()
        q(".close-dialog").click()
        index = []
        for row in json.loads((PRESS / "samples/index.json").read_text("utf8")):
            k = row["choice"]
            if k == "contract":
                k = "sale" if "Sale" in row["source"] else "agents"
            if k.startswith("card:"):
                q(".history select").select_option(k)
            else:
                q('[data-key="' + k + '"]').click()
            q(".studio:not(.busy) .paper").first.wait_for()
            expect(q(".tested.pending,.errorbar")).to_have_count(0)
            raw = self.down(q(".exports .save-pdf"), ".pdf")
            need(
                sha(raw) == row["sha256"]
                and raw == (PRESS / "samples" / row["dir"] / row["file"]).read_bytes(),
                "sample " + row["dir"],
            )
            index.append({"id": row["dir"], "sha256": sha(raw)})
        need(len(index) == 13, "missing example")
        save(self.out / "limited.json", index)
        self.leave()
        self.ok("All 13 pre-tested samples match exact PDF bytes in limited mode; no arbitrary imports")
        self.desk()
        self.draft_case()
        self.tab("edit")
        self.find_ui("#f-price").wait_for()
        self.origin = self.f.url
        self.c(".desk-draft")
        expect(find_ui(".room-wait")).to_contain_text("الخطوط")
        expect(find_ui("[data-tool=check]")).to_be_hidden()
        self.leave()
        expect(find_ui(".documentbar .word")).to_be_enabled()
        self.ok("Contract refusal leaves the ordinary Word route usable; no financial checker for a draft")


if __name__ == "__main__":
    mode = sys.argv[1]
    need(mode in ("preview", "limited"), "mode")
    drive(mode, Path(sys.argv[2]).resolve(), Preview if mode == "preview" else Limited)
