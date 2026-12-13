"""New readings of all samples in an unconnected browser profile, via the external file picker."""

import sys, time, subprocess as sp, json
from pathlib import Path
from browser import ROOT, Runner, drive, INDEX, save, st, id, png

GET = """async()=>{const db=await new Promise((ok,fail)=>{const t=indexedDB.open('ActaNext.Matn.Archive.1');t.onsuccess=()=>ok(t.result);t.onerror=fail});
try{let s=await new Promise((ok,fail)=>{const t=db.transaction('office').objectStore('office').get('oran');t.onsuccess=()=>ok(t.result);t.onerror=fail});
return Object.fromEntries(s.db.list.filter(x=>x.record.meta.source.type==='scan').map(x=>[x.record.meta.title,{result:x.record.events[1].data,photos:x.previews[0].photos}]))}finally{db.close()}}"""


class Benchmark(Runner):
    def drive(self):
        slots = {}
        times = []
        self.nav("folders")
        self.n("new-folder")
        self.type("local-ref", "ACT-2026-0035")
        self.type("local-label", "دفعة المقارنة المصطنعة")
        self.n("insert")
        self.wait(".d-folder")
        for i, c in enumerate(INDEX):
            if i:
                self.n("dossier")
            self.n("attach")
            self.l(id("source")).select_option("scan")
            self.l(id("scan-file")).set_input_files(png(c["key"]))
            self.l(id("lang")).select_option(c["lang"])
            self.l(id("synthetic")).check()
            title = "اختبار مستقل " + str(i + 11)
            slots[title] = c["key"]
            self.type("new-title", title)
            s = time.monotonic()
            self.n("enqueue")
            self.none("dialog[open]")
            self.has(".title-bar", title)
            self.wait(st("draft"), 85000)
            t = round((time.monotonic() - s) * 1000)
            times.append({"id": c["key"], "ms": t})
            assert not self.l("[data-id=corrected]").count()
            self.pass_(c["key"] + " · fresh " + c["lang"] + " / " + str(c["n"]) + " page(s)")
        got = self.page.evaluate(GET)
        assert len(got) == len(slots)
        save(self.out / "readings.json", {slots[k]: v for k, v in got.items()})
        self.observed.update(times=times, browser=self.b.version)
        self.context.close()
        z = json.loads(
            sp.check_output(
                ["node", "tests/browser-eval.mjs", str(self.out), *sys.argv[4:]], cwd=ROOT, text=True
            )
        )
        self.observed.update(z)
        print(self.observed)
        assert (
            z["n"] == 13
            and z["totals"]["strict"]["characters"] == 2766
            and z["totals"]["strict"]["cerPercent"] < 5
        )
        self.pass_(
            "Validated the 13 new page records, preview bytes, SHA-256 and aligned text quality after all OCR"
        )
        self.summary()


if __name__ == "__main__":
    drive("bench", Path(sys.argv[2]), Path(sys.argv[3]), Benchmark)
