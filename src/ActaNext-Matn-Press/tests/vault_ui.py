#!/usr/bin/env python3
"""Offline browser↔CLI and encrypted, restore and shelf interaction tests."""

from browser import (
    Test,
    root,
    need,
    expect,
    file,
    change,
    outdict,
    page_file,
    sync_playwright,
    inspect_layout,
    widths,
)
from pathlib import Path
from tempfile import TemporaryDirectory
import hashlib, json, subprocess, secrets, argparse, time

pin = "dff46dbc495b2d1d2edd67d721ab4eb00f933e422b93857d69db76a358328619"


def cli(password, *args, err=None):
    p = subprocess.run(
        ["node", str(root / "tools" / "vault.mjs"), *map(str, args)],
        input=(password + "\n").encode(),
        capture_output=True,
        cwd=root,
        timeout=65,
    )
    need(password.encode() not in p.stdout + p.stderr, "secret printed")
    if err:
        need(
            p.returncode == 1 and not p.stdout and err in p.stderr.decode(),
            (err, p.returncode, p.stderr[:150]),
        )
        return
    need(p.returncode == 0, p.stderr[:170])
    return json.loads(p.stdout)


class VaultTest(Test):
    def esc(self):
        if self.l(".vault").count():
            self.l(".vault[aria-busy=false]").wait_for(timeout=60000)
        super().esc()
        self.l(".vault").wait_for(state="detached")

    def shelf(self):
        self.l(".shelf-btn").click()
        self.l(".vault").wait_for()

    def clear(self):
        l = self.l
        l(".v-clear").click()
        l(".v-danger").click()
        l(".v-demo").wait_for()
        expect(l(".shelf-btn b")).to_have_count(0)

    def check_count(self, n=6):
        l = self.l
        expect(l(".v-row")).to_have_count(n)
        expect(l(".shelf-btn b")).to_have_text(str(n))

    def load(self, data, secret, line="", error=None):
        l = self.l
        # Hand Playwright the local path, not repeated multi-megabyte RPC strings.
        self.held.write_bytes(data)
        l(".v-file").set_input_files(self.held)
        tick = time.monotonic()
        l(".v-pass").fill(secret)
        l(".v-pin").fill(line)
        l(".v-commit").click()
        l(".vault[aria-busy=false]").wait_for(timeout=60000)
        print("Restore path in browser", round(time.monotonic() - tick, 2), "seconds", flush=True)
        if error:
            expect(l(".issue")).to_contain_text(error)
            expect(l(".v-pass")).to_have_value("")
            expect(l(".v-row")).to_have_count(0)
            expect(l(".shelf-btn b")).to_have_count(0)
        else:
            self.check_count()
            expect(l(".v-digest code")).to_have_text(pin)

    def flow(self, tmp):
        self.held = tmp / "trained.axv"
        self.new()
        l = self.l
        p = self.p
        self.shelf()
        self.shot("empty")
        l(".v-demo").click()
        self.check_count()
        expect(l(".v-digest code")).to_have_text(pin)
        self.shot("shelf")
        expect(l(".v-counts")).to_contain_text("وهران")
        expect(l(".v-counts")).to_contain_text("10")
        l(".v-filter").select_option("contract")
        expect(l(".v-row")).to_have_count(2)
        l(".v-search input").fill("التمثيل")
        expect(l(".v-row")).to_have_count(1)
        l(".v-row").click()
        l(".vault").wait_for(state="detached")
        self.same(".exports .save-pdf", self.r / "QA007")
        self.ok(
            "Built-in collection: six packs / nine documents / ten pages; contract text hit opens exact r6"
        )
        self.shelf()
        l(".v-filter").select_option("finance")
        expect(l(".v-row")).to_have_count(4)
        for term in ["٦٠٠٠", "۶۰۰۰", "6 000,00", "6000,00"]:
            l(".v-search input").fill(term)
            expect(l(".v-row")).to_have_count(4)
        self.shot("amount")
        l(".v-search input").fill("no such person")
        l(".v-empty").wait_for()
        l(".v-search input").fill("contrepassation")
        expect(l(".v-row")).to_have_count(2)
        self.shot("find")
        l('.v-row[data-no="1"]').click()
        l(".vault").wait_for(state="detached")
        expect(l(".pager span")).to_have_text("3 / 4")
        self.same(".save-word", self.r / "QA005")
        self.ok(
            "Cross-pack search in Arabic and French, Arabic-Indic numerals, opens containing document within a collection"
        )
        self.shelf()
        l(".v-add").click()
        l(".v-commit").click()
        expect(l(".issue")).to_contain_text("بالفعل")
        self.esc()
        self.upload(self.r / "finance-local-bundle.json")
        self.shelf()
        l(".v-add").click()
        l(".v-commit").click()
        expect(l(".issue")).to_contain_text("يختلف")
        self.shot("history-conflict")
        self.esc()
        self.upload(self.r / "download-r2.docx")
        self.shelf()
        l(".v-add").click()
        l(".choose-office").select_option("tlemcen")
        expect(l(".v-commit")).to_be_disabled()
        l(".choose-office").select_option("oran")
        l(".v-commit").click()
        expect(l(".issue")).to_contain_text("استبداله")
        l(".v-back").click()
        self.check_count()
        expect(l(".v-digest code")).to_have_text(pin)
        self.ok(
            "Duplicate, forked run, revision conflict and cross-office assignment never replace a stored record"
        )
        l(".v-save").click()
        self.shot("save")
        l(".v-pass").fill("temporary")
        l(".v-repeat").fill("mismatch")
        l(".v-commit").click()
        expect(l(".issue")).to_contain_text("متطابقتين")
        expect(l(".v-pass")).to_have_value("")
        expect(l(".v-repeat")).to_have_value("")
        l(".v-pass").fill("short")
        l(".v-repeat").fill("short")
        l(".v-commit").click()
        expect(l(".issue")).to_contain_text("12")
        expect(l(".v-pass")).to_have_value("")
        password = "تجربة " + secrets.token_hex(18)
        l(".v-pass").fill(password)
        l(".v-repeat").fill(password)
        name, data = self.down(".v-commit")
        need(name == "Matn-oran-" + pin[:12] + ".axv" and len(data) == 2714027, "encrypted file")
        self.check_count()
        need(password not in p.content(), "secret remains in document")
        vfile = tmp / "browser.axv"
        vfile.write_bytes(data)
        self.ok(
            "Rejected short and mismatched passphrases, encrypted browser export with no plaintext fallback"
        )
        self.clear()
        l(".v-load").click()
        l(".v-file").set_input_files(file("case.pdf", data[:10]))
        expect(l(".issue")).to_contain_text("AXV")
        l(".v-file").set_input_files(vfile)
        self.shot("load")
        self.load(data, password + "?", pin, "عبارة المرور")
        self.load(change(data), password, pin, "عبارة المرور")
        self.load(data, password, "a" * 64, "البصمة المرجعية")
        self.load(data, password, pin)
        expect(l(".v-state")).to_contain_text("بصمتك المرجعية")
        self.shot("restored")
        self.ok(
            "Authenticated restore: bad suffix, password, ciphertext or stale anchor blocked; correct anchor restores all packs"
        )
        l('.v-row[data-no="2"]').click()
        l(".vault").wait_for(state="detached")
        self.same(".exports .save-pdf", self.r / "QA006")
        self.shelf()
        self.clear()
        self.esc()
        expect(l(".opened-name")).to_have_count(0)
        expect(l(".inside")).to_have_count(4)
        self.key("agents")
        self.shelf()
        l(".v-add").click()
        expect(l(".v-commit")).to_be_disabled()
        l(".choose-office").select_option("tlemcen")
        l(".v-commit").click()
        self.check_count(1)
        expect(l(".v-counts")).to_contain_text("تلمسان")
        self.esc()
        self.key("card")
        self.shelf()
        l(".v-add").click()
        expect(l(".warn")).to_contain_text("تلمسان")
        expect(l(".v-commit")).to_be_disabled()
        self.esc()
        p.reload()
        l(".inside.here").wait_for()
        expect(l(".shelf-btn b")).to_have_count(0)
        self.ok(
            "Manual Word assignment, wrong-office AXF disabled and volatile shelf removed on reload"
        )
        self.shelf()
        l(".v-add").click()
        l(".v-commit").click()
        self.check_count(1)
        self.esc()
        self.key("card:10")
        self.shelf()
        l(".v-add").click()
        l(".v-commit").click()
        self.check_count(2)
        self.clear()
        self.esc()
        need(
            p.evaluate("localStorage.length+sessionStorage.length") == 0
            and p.evaluate("indexedDB.databases().then(x=>x.length)") == 0,
            "storage",
        )
        self.close()
        self.ok(
            "Explicit addition of current four-document collection, then a second version from the same journal"
        )
        dest = tmp / "restored"
        cli(password + "-", "restore", vfile, "--pin", pin, "--out", dest, err="VAULT_AUTH")
        cli(password, "restore", vfile, "--pin", "c" * 64, "--out", dest, err="VAULT_PIN")
        need(not dest.exists(), "unexpected partial restore")
        info = cli(password, "restore", vfile, "--out", dest, "--pin", pin)
        need(
            info["verified"]
            and info["pinMatched"]
            and info["seal"] == pin
            and info["pages"] == 10
            and not info["signature"],
            "CLI restore",
        )
        cli(password, "restore", vfile, "--pin", pin, "--out", dest, err="NEW_PATH_REQUIRED")
        for row in (dest / "SHA256SUMS").read_text("ascii").splitlines():
            h, n = row.split("  ")
            need(hashlib.sha256((dest / n).read_bytes()).hexdigest() == h, "restore checksum")
        for i, index in enumerate([5, 6, 13, 4, 1, 7]):
            name = "S%02d" % (i + 1)
            a = dest / name
            b = self.r / ("QA%03d" % index)
            need(
                {e.name: e.read_bytes() for e in a.iterdir()}
                == {f.name: f.read_bytes() for f in b.iterdir()},
                "extracted byte mismatch",
            )
            need(
                (dest / "zips" / (name + ".zip")).read_bytes() == b.with_suffix(".zip").read_bytes(),
                "raw ZIP bytes",
            )
        found = cli(password, "check", vfile, "--find", "التمثيل")
        need(
            not found["pinMatched"] and len(found["matches"]) == 1 and found["matches"][0]["no"] == 6,
            "CLI find",
        )
        self.ok(
            "Browser → command-line recovery to new folder only, 6 exact bundles, fresh reconstruction and independent file SHA checks"
        )
        native = tmp / "node.axv"
        d = cli(password, "create", root / "examples/plan.json", "--out", native)
        need(d["seal"] == pin and d["encryptedSha256"] != info["encryptedSha256"], "fresh randomness")
        self.new()
        self.shelf()
        self.l(".v-load").click()
        self.load(native.read_bytes(), password, pin)
        self.ok(
            "Command-line → browser recovery of a different ciphertext with the same anchored content"
        )
        self.new(limited=True)
        self.shelf()
        expect(self.l(".v-load")).to_be_disabled()
        self.l(".v-demo").click()
        self.check_count()
        expect(self.l(".v-save")).to_be_disabled()
        self.l(".v-search input").fill("SIM-POA")
        expect(self.l(".v-row")).to_have_count(1)
        self.ok(
            "WASM-restricted mode retains search of training packs; no unsupported encrypted operations"
        )

    def layouts(self):
        self.new()
        self.shelf()
        l = self.l
        p = self.p

        def measure(name):
            for w in widths:
                p.set_viewport_size(
                    {
                        "width": w,
                        "height": 680 if w <= 360 else 844 if w <= 550 else 740 if w < 1140 else 930,
                    }
                )
                p.wait_for_timeout(65)
                p.evaluate("new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(()=>r(0))))")
                issues = p.evaluate(inspect_layout, False)
                if issues:
                    self.shot("failure-" + name + "-" + str(w))
                    need(False, (name, w, issues))
                self.states.setdefault(name, []).append(w)
                if w == 390 and name in ("store", "matches", "lock", "clear", "backup"):
                    self.shot(name + "-phone")

        measure("empty")
        l(".v-load").click()
        l(".v-file").set_input_files(file("أ" * 88 + ".axv", b"AXV1"))
        measure("backup")
        l(".v-back").click()
        l(".v-demo").click()
        self.check_count()
        measure("store")
        l(".v-search input").fill("6000")
        measure("matches")
        l(".v-add").click()
        measure("add")
        l(".v-back").click()
        l(".v-save").click()
        measure("lock")
        l(".v-back").click()
        l(".v-clear").click()
        measure("clear")
        self.ok(
            "Empty, file, search, add, save and clear shelf states at 17 phone/tablet/desktop widths"
        )

    def run_suite(self, section):
        try:
            with TemporaryDirectory() as tmp:
                if section != "layout":
                    self.flow(Path(tmp))
                if section != "behavior":
                    self.layouts()
            info = {
                "chromium": self.b.version,
                "html": hashlib.sha256(page_file.read_bytes()).hexdigest(),
                "groups": self.results,
                "seal": pin,
                "errors": self.errors,
                "external": self.ext,
                "layouts": self.states,
                "totalLayouts": sum(map(len, self.states.values())),
            }
            outdict(self.out / "results.json", info)
        except Exception:
            if self.p:
                self.shot("last-failure")
                print(self.errors, self.ext, flush=True)
            raise
        finally:
            self.close()


if __name__ == "__main__":
    opt = argparse.ArgumentParser(description=__doc__)
    opt.add_argument("stage", type=Path)
    opt.add_argument("shots", type=Path)
    opt.add_argument("--only", choices=["all", "layout", "behavior"], default="all")
    a = opt.parse_args()
    expect.set_options(timeout=12000)
    with sync_playwright() as w:
        b = w.chromium.launch(args=["--disable-dev-shm-usage"])
        try:
            VaultTest(b, a.stage, a.shots).run_suite(a.only)
        finally:
            b.close()
