"""TASK-063: the whole topic score conversion on an invented file, through the command (FR-010, FR-014)."""

import hashlib
import io
import tempfile
import unittest
import zipfile
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from rdflib import Graph
from topic_text import table

from bible_ontology.convert import CONVERTERS, main
from bible_ontology.pins import InputFile, Source
from bible_ontology.topic_import import convert
from bible_ontology.topic_scores import MEMBER

NAME = "topic-scores.zip"


def archive(text: str) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as zipped:
        zipped.writestr(MEMBER, text)
    return buffer.getvalue()


def pin_for(data: bytes) -> Source:
    return Source(
        "topic-scores",
        "OpenBible",
        "2026",
        "CC BY",
        "Credit",
        "https://example.org",
        "Changed.",
        (InputFile(NAME, "https://example.org/x.zip", hashlib.sha256(data).hexdigest()),),
    )


class ConvertTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.cache, self.out = self.root / "cache", self.root / "out"

    def run_command(self, text: str):
        data = archive(text)
        folder = self.cache / "topic-scores"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / NAME).write_bytes(data)
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = main(
                ["topic-scores", "--out", str(self.out), "--cache", str(self.cache), "--jobs", "1"],
                pins={"topic-scores": pin_for(data)},
            )
        return code, out.getvalue(), err.getvalue()

    def all_rows(self) -> list[list[str]]:
        text = (self.out / "topic-scores.report.tsv").read_text(encoding="utf-8")
        return [line.split("\t") for line in text.splitlines()[1:]]

    def report(self) -> list[list[str]]:
        """The report without the read, written and left-out lines, which have their own test."""
        return [r for r in self.all_rows() if not r[2].startswith("OpenBible topic-score rows") or r[0]]

    def test_the_converter_is_registered(self):
        self.assertIs(CONVERTERS["topic-scores"], convert)

    def test_a_valid_file_converts_to_shards_that_load(self):
        code, out, err = self.run_command(table(("faith", "Gen.1.1", 7), ("hope", "Gen.1.30-Gen.2.4", 2)))
        self.assertEqual(code, 0, err)
        kinds = {p.name.rsplit("-", 1)[0] for p in (self.out / "topic-scores").glob("*.ttl")}
        self.assertEqual(kinds, {"searchtopic", "reference", "passage", "source"})
        graph = Graph()
        for path in (self.out / "topic-scores").glob("*.ttl"):
            graph.parse(path, format="turtle")
        self.assertGreater(len(graph), 40)
        self.assertIn("topic-scores.report.tsv", out)

    def test_what_was_read_written_and_left_out_reaches_the_report(self):
        self.run_command(table(("faith", "Gen.1.1", 7), ("hope", "Gen.1.30-Gen.2.4", 2)))
        counts = {r[2]: r[3] for r in self.all_rows() if not r[0]}
        self.assertEqual(
            {k: v for k, v in counts.items() if k.startswith("OpenBible topic-score rows")},
            {
                "OpenBible topic-score rows read": "2",
                "OpenBible topic-score rows written": "2",
                "OpenBible topic-score rows left out": "0",
            },
        )

    def test_a_label_fix_reaches_the_report_with_its_row(self):
        code, _, err = self.run_command(table(("afraid ", "Gen.1.1", 7)))
        self.assertEqual(code, 0, err)
        self.assertEqual(self.report(), [["2", "afraid", "fixed: trailing space removed", "afraid "]])

    def test_a_row_that_cannot_be_read_reaches_the_report_with_its_line(self):
        code, _, err = self.run_command(table(("faith", "Gen.1.1", 7), ("hope", "Gen.50.26-Exod.1.5", 5)))
        self.assertEqual(code, 0, err)
        (row,) = self.report()
        self.assertEqual(row[:3], ["3", "hope", "range not written: it crosses from one book to another"])

    def test_the_same_file_gives_the_same_bytes(self):
        text = table(("faith", "Gen.1.2", 20), ("hope", "Exod.1.1-Exod.1.3", 44))
        self.run_command(text)
        first = {p.name: p.read_bytes() for p in self.out.rglob("*") if p.is_file()}
        self.run_command(text)
        self.assertEqual({p.name: p.read_bytes() for p in self.out.rglob("*") if p.is_file()}, first)

    def test_a_file_that_is_not_the_table_stops_with_a_message(self):
        code, _, err = self.run_command("Verse\tVotes\nGen.1.1\t3\n")
        self.assertEqual(code, 1)
        self.assertIn("header", err)


if __name__ == "__main__":
    unittest.main()
