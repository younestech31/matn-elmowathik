"""Isolated browser storage, concurrency, failure recovery and keyboard checks on the portable build."""

import sys, secrets, io
from pathlib import Path
from browser import Runner, drive, id, doc, act, st, png, expect, LABELS
from PIL import Image
import fitz


class DeviceEdge(Runner):
    def add(
        self, file, lang="ara", turn=0, ref="oran-0003", tag="اختبار خاص", layout="auto", deskew=True
    ):
        self.n("new")
        self.l(id("add-folder")).select_option(ref)
        self.l(id("source")).select_option("scan")
        self.l(id("scan-file")).set_input_files(file)
        self.l(id("lang")).select_option(lang)
        self.l(id("turn")).select_option(str(turn))
        self.type("new-title", tag)
        self.l(id("layout")).select_option(layout)
        if not deskew:
            self.l(id("deskew")).uncheck()
        self.l(id("synthetic")).check()
        self.n("enqueue")
        self.none("dialog")
        self.has(".title-bar", tag)

    def restart(self):
        self.context.close()
        self.start()
        self.pair()

    def drive(self):
        self.pair()
        self.n("help")
        self.has(".d-help", "27")
        self.page.keyboard.press("Escape")
        self.none("dialog")
        expect(self.l(id("help"))).to_be_focused()
        self.n("confidence")
        self.has(".d-score", "الكلمات")
        self.close()
        self.n("expand")
        self.click(".d-image [aria-label=تكبير]")
        self.has(".d-image .scale", "125%")
        self.close()
        self.pass_(
            "Native dialog keyboard dismissal and focus return; confidence and accessible zoom controls"
        )
        # A pending job may be resumed from the stored immutable entry rather than from memory.
        self.job("duo", False)
        self.page.reload(wait_until="domcontentloaded")
        self.wait(doc("duo"))
        self.pick("duo")
        self.wait(st("draft"), 36000)
        self.has(id("reading"), "الريحان")
        self.click('[data-page="2"]')
        self.has(id("reading"), "Basilic")
        self.click("[data-tab=log]")
        expect(self.l(".timeline li")).to_have_count(2)
        self.pass_("Interrupted browser tab reopens the saved source and commits only one result")
        self.job("receipt", False)
        self.complete("cancel", "إيقاف من مختبر القراءة")
        self.page.wait_for_timeout(1700)
        self.wait(st("failed"))
        self.none(".sheet")
        self.has(".no-pages", "أُلغيت")
        self.complete("retry", "تجربة استئناف القراءة")
        self.wait(".sheet")
        self.has(id("reading"), "921/2026")
        self.click("[data-tab=log]")
        expect(self.l(".timeline li")).to_have_count(4)
        self.pass_(
            "Cancellation fences the late worker; a reasoned retry records a new successful attempt"
        )
        # Model checksum failure in this profile is not a generic empty result.
        self.p.evaluate(
            """()=>{const v=document.getElementById('axr-sums');window.cache=v.textContent;v.textContent=JSON.stringify({...JSON.parse(window.cache),fra:'0'.repeat(64)})}"""
        )
        self.job("avis", False)
        self.wait(st("failed"))
        self.has(".no-pages", "لغات")
        self.p.evaluate("document.getElementById('axr-sums').textContent=window.cache")
        self.complete("retry", "إقلاع جديد للمحرك")
        self.has(id("reading"), "surface")
        self.pass_(
            "Engine model mismatch fails visibly with no transcript, recovery with a verified language payload"
        )
        for count in [6, 1]:
            with fitz.open() as d:
                for _ in range(count):
                    d.new_page()
                pdf = d.tobytes(
                    **(
                        {
                            "encryption": fitz.PDF_ENCRYPT_AES_256,
                            "user_pw": "test",
                            "owner_pw": "testOwner",
                        }
                        if count == 1
                        else {}
                    )
                )
            self.add(
                dict(name="mock.pdf", mimeType="application/pdf", buffer=pdf),
                tag="تجربة صفحات " + str(count),
            )
            self.wait(st("failed"))
            self.none(".sheet")
            self.has(".no-pages", "الحماية" if count == 1 else "خمس صفحات")
        self.pass_("Browser PDF.js stops before partial transcription on a protected or six-page PDF")
        b = io.BytesIO()
        with Image.open(png("jasmine")) as im:
            im.transpose(Image.Transpose.ROTATE_90).save(b, format="PNG")
        self.add(
            dict(name="turned.png", mimeType="image/png", buffer=b.getvalue()),
            turn=90,
            deskew=False,
            tag="اتجاه مصحح",
        )
        self.wait(st("draft"), 30000)
        self.has(id("reading"), "العقار")
        self.has(".scan-foot", "90.00")
        self.shot("quarter")
        self.pass_("Physical quarter-turn PNG corrected prior to the Arabic LSTM pass without deskew")
        self.restart()
        self.pick("lot")
        self.click(act("submit"))
        self.type("transcript", LABELS["lot"]["pages"][0] + "\nتصحيح مؤقت للتبويب الأول")
        other = self.context.new_page()
        other.goto(self.url, wait_until="domcontentloaded")
        l = other.locator
        l(doc("lot")).click()
        l(act("submit")).click()
        l(id("transcript")).fill(LABELS["lot"]["pages"][0] + "\nحجز التبويب الثاني")
        l(id("submit")).click()
        l(id("checked")).check()
        l(id("confirm")).click()
        l(st("review")).wait_for()
        other.close()
        self.n("submit")
        self.l(id("checked")).check()
        self.n("confirm")
        self.has(".alert-box", "تبويب")
        self.close()
        expect(self.l(id("transcript"))).to_have_value(
            LABELS["lot"]["pages"][0] + "\nتصحيح مؤقت للتبويب الأول"
        )
        self.n("stop-edit")
        self.n("discard")
        self.n("download")
        self.n("record")
        self.has(".alert-box", "تبويب")
        self.close()
        self.n("refresh")
        self.wait(st("review"))
        self.has(id("reading"), "حجز التبويب الثاني")
        self.pass_(
            "IndexedDB compare-and-write detects a second tab; old draft stays until discard and stale exports are stopped"
        )
        # Two distinct histories of the same preset record must not be overwritten by a restore.
        self.nav("vault")
        self.n("protect")
        pw = secrets.token_urlsafe(20)
        self.type("password", pw)
        self.type("again", pw)
        backup = self.save("crypt", "branch.axr")
        self.wait(id("proof"))
        self.close()
        self.restart()
        self.pick("lot")
        self.click(act("submit"))
        self.type("transcript", "سجل مختلف في فرع مستقل")
        self.complete("submit")
        self.nav("vault")
        proof = self.text(".box-detail code")
        self.n("recover")
        self.l(id("copy-file")).set_input_files(backup)
        self.type("password", pw)
        self.n("crypt")
        self.has(".alert-box", "تعارض")
        self.none(id("proof"))
        self.none(id("merge"))
        self.close()
        self.has(".box-detail code", proof)
        self.nav("documents")
        self.pick("lot")
        self.has(id("reading"), "سجل مختلف")
        expect(self.l(".result")).to_have_count(5)
        self.pass_(
            "Valid backup with a diverged record is rejected as a whole, including previously unseen originals"
        )
        self.switch("tlemcen.writer")
        self.nav("vault")
        self.n("recover")
        self.l(id("copy-file")).set_input_files(backup)
        self.type("password", pw)
        self.n("crypt")
        self.has(".alert-box", "آخر")
        self.none(id("proof"))
        self.close()
        self.pass_("A good phrase cannot move a backup across office roots")
        self.summary()


if __name__ == "__main__":
    drive("special", Path(sys.argv[2]), Path(sys.argv[3]), DeviceEdge)
