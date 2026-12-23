"""TASK-085: --reports copies the report to the folder where it is committed (FR-014, adr-025)."""

import hashlib
import io
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from output_bytes import folder_bytes
from tvtms_text import FOUR, document, row, section

from bible_ontology.convert import main
from bible_ontology.pins import InputFile, Source

TEXT = document(section("Gen.2:1", FOUR, row("OneToOne", "Gen.2:1", "Gen.2:2", "Absent", "Gen.2:1")))


class ReportsTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        folder = self.root / "cache" / "tvtms"
        folder.mkdir(parents=True)
        (folder / "tvtms.txt").write_text(TEXT, encoding="utf-8", newline="")
        file = InputFile("tvtms.txt", "https://example.org/x", hashlib.sha256(TEXT.encode()).hexdigest())
        self.pin = Source("tvtms", "TVTMS", "abc", "CC BY 4.0", "Credit", "https://example.org", "Changed.", (file,))

    def run_command(self, *extra: str) -> int:
        args = ["tvtms", "--out", str(self.root / "out"), "--cache", str(self.root / "cache"), "--jobs", "1", *extra]
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            return main(args, pins={"tvtms": self.pin})

    def test_the_report_is_copied_byte_for_byte_and_twice_gives_the_same_bytes(self):
        reports = self.root / "reports"
        self.assertEqual(self.run_command("--reports", str(reports)), 0)
        copy = reports / "tvtms.report.tsv"
        first = copy.read_bytes()
        self.assertEqual(first, (self.root / "out" / "tvtms.report.tsv").read_bytes())
        self.assertEqual(self.run_command("--reports", str(reports)), 0)
        self.assertEqual(copy.read_bytes(), first)
        self.assertIn(b"TVTMS cells read", first)

    def test_two_runs_give_the_same_bytes(self):
        self.assertEqual(self.run_command(), 0)
        first = folder_bytes(self.root / "out")
        self.assertIn("tvtms.report.tsv", first)
        self.assertTrue(any(name.endswith(".ttl") for name in first))
        self.assertEqual(self.run_command(), 0)
        self.assertEqual(folder_bytes(self.root / "out"), first)

    def test_without_the_option_nothing_is_copied(self):
        self.assertEqual(self.run_command(), 0)
        self.assertFalse((self.root / "reports").exists())

    def test_every_stage_announces_itself_on_stderr_before_the_check_starts(self):
        err = io.StringIO()
        args = ["tvtms", "--out", str(self.root / "out"), "--cache", str(self.root / "cache"), "--jobs", "1"]
        with redirect_stdout(io.StringIO()), redirect_stderr(err):
            self.assertEqual(main(args, pins={"tvtms": self.pin}), 0)
        lines = err.getvalue().splitlines()
        stages = [i for i, line in enumerate(lines) if line.startswith("[")]
        self.assertGreaterEqual(len(stages), 4)
        first_check = next(i for i, line in enumerate(lines) if line.startswith("checked "))
        self.assertTrue(all(i < first_check for i in stages[:3]))
        self.assertIn("[1/", lines[stages[0]])

    def test_the_bars_cover_every_stage_and_change_no_output_byte(self):
        def convert(out: str, flag: str):
            err = io.StringIO()
            args = ["tvtms", "--out", str(self.root / out), "--cache", str(self.root / "cache"), "--jobs", "1", flag]
            with redirect_stdout(io.StringIO()), redirect_stderr(err):
                self.assertEqual(main(args, pins={"tvtms": self.pin}), 0)
            files = {
                p.relative_to(self.root / out).as_posix(): p.read_bytes()
                for p in (self.root / out).rglob("*")
                if p.is_file()
            }
            return err.getvalue(), {k: v for k, v in files.items() if ".work/" not in k}

        shown, with_bars = convert("bars", "--bars")
        _, without = convert("plain", "--no-bars")
        for stage in (
            "[1/4] TVTMS: read lines",
            "[1/4] TVTMS: write alignments",
            "[3/4] shape check",
            "[4/4] write shards",
        ):
            self.assertIn(stage, shown)
        self.assertTrue(with_bars)
        self.assertEqual(with_bars, without)

    def test_a_failed_conversion_leaves_the_committed_report_alone(self):
        reports = self.root / "reports"
        reports.mkdir()
        (reports / "tvtms.report.tsv").write_text("old\n", encoding="utf-8")
        (self.root / "cache" / "tvtms" / "tvtms.txt").write_text("changed\n", encoding="utf-8")
        self.assertEqual(self.run_command("--reports", str(reports)), 1)
        self.assertEqual((reports / "tvtms.report.tsv").read_text(encoding="utf-8"), "old\n")


if __name__ == "__main__":
    unittest.main()
