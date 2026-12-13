#!/usr/bin/env python3
"""CLI and negative-control checks on temporary, isolated copies. Standard library."""

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from types import SimpleNamespace
import unittest, json, subprocess, shutil, sys, xml.etree.ElementTree as ET, hashlib

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "tools"))
import validate
import gate


def digest(b):
    return hashlib.sha256(b).hexdigest()


base = root / "samples" / "AX05"
source = root / "examples" / "finance-bundle.json"
pin = json.loads(source.read_text("utf8"))["ledger"]["last"]
contract = root / "examples" / "ActaNext-Representation-AR-r6.docx"


class Checks(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.d = self.tmp / "output"
        self.t = self.d / "trace.json"

    def cp(self):
        shutil.copytree(base, self.d)

    def cli(self, *args, expect_error=None):
        p = subprocess.run(
            ["node", str(root / "tools" / "press.mjs"), *map(str, args)],
            capture_output=True,
            timeout=40,
            cwd=self.tmp,
        )
        if expect_error:
            self.assertEqual(p.returncode, 1)
            self.assertEqual(p.stdout, b"")
            self.assertIn("FAIL " + expect_error, p.stderr.decode())
            return
        self.assertEqual(p.returncode, 0, p.stderr.decode()[:160])
        return json.loads(p.stdout)

    def trace(self):
        return json.loads(self.t.read_text("utf8"))

    def refresh(self, t):
        self.t.write_text(json.dumps(t, indent=2, ensure_ascii=False) + "\n", "utf8")
        (self.d / "SHA256SUMS").write_text(
            "".join(
                digest(p.read_bytes()) + "  " + p.name + "\n"
                for p in sorted(self.d.iterdir())
                if p.name != "SHA256SUMS"
            ),
            "ascii",
        )

    def test_cli_recreate_anchored_set(self):
        a = self.cli("list", source, "--pin", pin)
        self.assertTrue(a["pinMatched"])
        self.assertEqual(len(a["choices"]), 11)
        self.assertEqual(a["default"], "card:11")
        args = [source, "--select", "collection", "--out", self.d, "--pin", pin]
        before = digest(source.read_bytes())
        v = self.cli("make", *args)
        self.assertTrue(v["reproduced"] and v["sourcePinMatched"])
        self.assertFalse(v["externallyTestedByThisCommand"] or v["digitalSignature"])
        self.assertEqual(v["files"], 11)
        self.assertEqual(before, digest(source.read_bytes()))
        self.assertEqual(self.cli("check", *args), v)
        self.assertEqual(
            {p.name: p.read_bytes() for p in self.d.iterdir()},
            {p.name: p.read_bytes() for p in base.iterdir()},
        )
        self.assertEqual(validate.audit(self.d)["wordFiles"], 4)

    def test_cli_historical_word_and_new_directory(self):
        args = [contract, "--out", self.d]
        r = self.cli("make", *args)
        self.assertFalse(r["sourcePinMatched"])
        self.assertEqual(r["pdf"]["pages"], 2)
        self.assertEqual(next(self.d.glob("*.docx")).read_bytes(), contract.read_bytes())
        self.cli("make", *args, expect_error="NEW_DIRECTORY_REQUIRED")
        self.assertEqual(r, self.cli("check", *args))

    def test_cli_does_not_emit_partial_selection(self):
        self.cli("make", source, "--out", self.d, "--select", "receipt:7", expect_error="SELECTION")
        self.assertFalse(self.d.exists())
        self.cli("make", source, "--out", self.d, "--pin", "f" * 64, expect_error="PIN")
        self.assertFalse(self.d.exists())
        self.cli("make", source, "--out", self.d, "--out", self.tmp, expect_error="ARGUMENTS")
        self.assertFalse(self.d.exists())
        wrong = self.tmp / "wrong.docx"
        shutil.copy(source, wrong)
        self.cli("list", wrong, expect_error="FORMAT")

    def test_cli_bytes_and_exact_inventory(self):
        self.cp()
        args = ["check", source, "--out", self.d, "--select", "collection"]
        extra = self.d / "extra.pdf"
        extra.write_bytes(b"0123")
        self.cli(*args, expect_error="OUTPUT_SET")
        extra.unlink()
        text = next(self.d.glob("*.txt"))
        text.write_bytes(b"!" + text.read_bytes()[1:])
        self.cli(*args, expect_error="OUTPUT_CHANGED")

    def test_symlinks_not_sample_data(self):
        self.cp()
        p = self.d / "trace.json"
        tmp = self.tmp / "same.json"
        shutil.move(p, tmp)
        try:
            p.symlink_to(tmp)
        except OSError as e:
            self.skipTest(str(e))
        with self.assertRaises(ValueError):
            validate.audit(self.d)
        self.cli("check", source, "--out", self.d, "--select", "collection", expect_error="SIZE")

    def test_python_inventory_and_fields(self):
        for p in sorted((root / "samples").glob("AX??")):
            x = validate.audit(p)
            self.assertEqual(x["sha256"], digest(next(p.glob("*.pdf")).read_bytes()))
            self.assertGreater(x["paragraphs"], 0)
        self.cp()
        junk = self.d / "old"
        junk.write_text("leftover")
        with self.assertRaisesRegex(ValueError, "Unexpected"):
            validate.audit(self.d)
        junk.unlink()
        t = self.trace()
        t["documents"][0]["fieldsSha256"]["ref"] = "f" * 64
        self.refresh(t)
        with self.assertRaisesRegex(ValueError, "Field projection"):
            validate.audit(self.d)

    def test_rehashed_text_does_not_match_word(self):
        self.cp()
        t = self.trace()
        info = t["documents"][0]["text"]
        f = self.d / info["name"]
        f.write_bytes(f.read_bytes().replace(b"DZD", b"EUR"))
        info["sha256"] = digest(f.read_bytes())
        self.refresh(t)
        with self.assertRaisesRegex(ValueError, "Word/text"):
            validate.audit(self.d)

    def test_pdf_grammatical_rejection_even_with_refresh(self):
        self.cp()
        t = self.trace()
        info = t["pdf"]
        p = self.d / info["name"]
        p.write_bytes(p.read_bytes()[:-1] + b" ")
        info["sha256"] = digest(p.read_bytes())
        self.refresh(t)
        with self.assertRaisesRegex(ValueError, "PDF envelope"):
            validate.audit(self.d)

    def test_page_and_span_order(self):
        self.cp()
        t = self.trace()
        t["pages"][0], t["pages"][2] = t["pages"][2], t["pages"][0]
        self.refresh(t)
        with self.assertRaisesRegex(ValueError, "Page order"):
            validate.audit(self.d)
        t["pages"][0], t["pages"][2] = t["pages"][2], t["pages"][0]
        t["pages"][0]["spanSha256"] = "1" * 64
        self.refresh(t)
        with self.assertRaisesRegex(ValueError, "Span parity"):
            validate.audit(self.d)

    def test_digest_and_profile(self):
        self.cp()
        t = self.trace()
        t["signature"] = True
        self.t.write_text(json.dumps(t), "utf8")
        with self.assertRaisesRegex(ValueError, "digest"):
            validate.audit(self.d)
        self.refresh(t)
        with self.assertRaisesRegex(ValueError, "Profile"):
            validate.audit(self.d)

    def test_inconsistent_verapdf_results_blocked(self):
        # Negative controls for the XML result reader only. This method does not
        # count as an external PDF/A pass or generate any conformance records.
        for change in ("status", "profile", "failure", "path", "size", "summary", "empty", "error"):
            report = ET.parse(root / "reports/archive/vera.xml")
            jobs = report.find("jobs")
            job = list(jobs)[4]
            jobs.clear()
            jobs.append(job)
            report.find("batchSummary").set("totalJobs", "1")
            pdf = next(base.glob("*.pdf"))
            job.find("item/name").text = str(pdf.resolve())
            q = job.find("validationReport")
            if change == "status":
                q.set("isCompliant", "false")
            if change == "profile":
                q.set("profileName", "PDF/A-2b validation profile")
            if change == "failure":
                q.find("details").set("failedChecks", "1")
            if change == "path":
                job.find("item/name").text = "other.pdf"
            if change == "size":
                job.find("item").set("size", "4")
            if change == "summary":
                report.find("batchSummary").set("outOfMemory", "1")
            if change == "empty":
                jobs.clear()
            result = SimpleNamespace(
                stdout=ET.tostring(report.getroot()), returncode=int(change == "error")
            )
            with patch.object(validate.sp, "run", return_value=result), self.assertRaises(ValueError):
                validate.validate([base])

    def test_gate_requires_source_pin_and_exclusive_output(self):
        name = self.tmp / "review.zip"
        for bad in [None, "short", "4" * 64]:
            with self.assertRaises(ValueError):
                gate.gate(source, "collection", bad, name)
            self.assertFalse(name.exists())
        name.write_bytes(b"prior result")
        with self.assertRaises(ValueError):
            gate.gate(source, "collection", pin, name)
        self.assertEqual(name.read_bytes(), b"prior result")

    def test_gate_never_commits_without_an_external_pass(self):
        name = self.tmp / "review.zip"
        with (
            patch.object(gate, "validate", side_effect=ValueError("gate refused")),
            self.assertRaisesRegex(ValueError, "gate refused"),
        ):
            gate.gate(source, "collection", pin, name)
        self.assertEqual(list(self.tmp.iterdir()), [])

    def test_bounded_batches(self):
        for paths in [[], [base] * 61, [base, base]]:
            with self.assertRaises(ValueError):
                validate.validate(paths)


if __name__ == "__main__":
    unittest.main(verbosity=2)
