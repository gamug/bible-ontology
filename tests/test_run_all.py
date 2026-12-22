"""TASK-088: one command converts every source in a fixed order and commits nothing by itself (adr-026)."""

import hashlib
import io
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from tvtms_text import FOUR, document, row, section

from bible_ontology.pins import InputFile, Source
from bible_ontology.run_all import main
from bible_ontology.tvtms import convert as convert_tvtms

TEXT = document(section("Gen.2:1", FOUR, row("OneToOne", "Gen.2:1", "Gen.2:2", "Absent", "Gen.2:1")))


class RunAllTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.pins = {name: self.pin(name) for name in ("first", "second", "third")}
        self.converters = {name: convert_tvtms for name in self.pins}

    def pin(self, name: str) -> Source:
        folder = self.root / "cache" / name
        folder.mkdir(parents=True)
        (folder / "tvtms.txt").write_text(TEXT, encoding="utf-8", newline="")
        file = InputFile("tvtms.txt", "https://example.org/x", hashlib.sha256(TEXT.encode()).hexdigest())
        return Source(name, "Name", "abc", "CC BY 4.0", "Credit", "https://example.org", "Changed.", (file,))

    def run_all(self, *extra: str, order=("first", "second", "third")):
        args = [
            "--out", str(self.root / "out"),
            "--cache", str(self.root / "cache"),
            "--reports", str(self.root / "reports"),
            "--jobs", "1",
            "--no-bars",
            *extra,
        ]  # fmt: skip
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = main(args, pins=self.pins, converters=self.converters, order=order)
        return code, err.getvalue()

    def test_every_source_is_converted_in_order_and_its_report_is_copied(self):
        code, err = self.run_all()
        self.assertEqual(code, 0)
        for name in self.pins:
            self.assertTrue((self.root / "reports" / f"{name}.report.tsv").is_file())
        self.assertLess(err.index("[1/3] first"), err.index("[2/3] second"))
        self.assertLess(err.index("[2/3] second"), err.index("[3/3] third"))
        self.assertIn("3 of 3 sources converted", err)

    def test_a_second_run_gives_the_same_report_bytes(self):
        self.run_all()
        first = {p.name: p.read_bytes() for p in (self.root / "reports").iterdir()}
        self.assertEqual(self.run_all()[0], 0)
        self.assertEqual({p.name: p.read_bytes() for p in (self.root / "reports").iterdir()}, first)

    def test_it_stops_at_the_first_failure_and_names_the_source(self):
        (self.root / "cache" / "second" / "tvtms.txt").write_text("changed\n", encoding="utf-8")
        code, err = self.run_all()
        self.assertEqual(code, 1)
        self.assertIn("stopped at second", err)
        self.assertIn("run the same command again", err)
        self.assertTrue((self.root / "reports" / "first.report.tsv").is_file())
        self.assertFalse((self.root / "reports" / "third.report.tsv").exists())

    def test_a_finished_source_is_skipped_on_the_next_run(self):
        self.run_all()
        code, err = self.run_all()
        self.assertEqual(code, 0)
        self.assertEqual(err.count("already converted"), 3)
        self.assertNotIn("[1/4]", err)

    def test_the_run_resumes_after_the_source_that_failed(self):
        good = (self.root / "cache" / "second" / "tvtms.txt").read_text(encoding="utf-8")
        (self.root / "cache" / "second" / "tvtms.txt").write_text("changed\n", encoding="utf-8")
        self.assertEqual(self.run_all()[0], 1)
        (self.root / "cache" / "second" / "tvtms.txt").write_text(good, encoding="utf-8", newline="")
        code, err = self.run_all()
        self.assertEqual(code, 0)
        self.assertIn("first: already converted", err)
        self.assertNotIn("second: already converted", err)
        self.assertIn("[1/4] second", err)
        self.assertIn("[1/4] third", err)

    def test_force_converts_again(self):
        self.run_all()
        code, err = self.run_all("--force")
        self.assertEqual(code, 0)
        self.assertNotIn("already converted", err)
        self.assertIn("[1/4] first", err)

    def test_changed_code_converts_again(self):
        self.run_all()
        with patch("bible_ontology.run_all._code_key", return_value="other code"):
            self.assertNotIn("already converted", self.run_all()[1])

    def test_a_missing_report_converts_that_source_again(self):
        self.run_all()
        (self.root / "reports" / "first.report.tsv").unlink()
        err = self.run_all()[1]
        self.assertIn("[1/4] first", err)
        self.assertIn("second: already converted", err)

    def test_a_changed_pin_converts_again(self):
        self.run_all()
        self.pins["first"] = replace(self.pins["first"], version="different")
        err = self.run_all()[1]
        self.assertIn("[1/4] first", err)
        self.assertIn("second: already converted", err)

    def test_only_converts_the_sources_named(self):
        code, _ = self.run_all("--only", "third", "first")
        self.assertEqual(code, 0)
        self.assertTrue((self.root / "reports" / "first.report.tsv").is_file())
        self.assertTrue((self.root / "reports" / "third.report.tsv").is_file())
        self.assertFalse((self.root / "reports" / "second.report.tsv").exists())

    def test_an_unknown_name_in_only_is_refused_before_anything_runs(self):
        code, err = self.run_all("--only", "nope")
        self.assertEqual(code, 2)
        self.assertIn("nope", err)
        self.assertFalse((self.root / "reports").exists())


if __name__ == "__main__":
    unittest.main()
