"""TASK-051: the whole TIPNR conversion on an invented file, through the command (FR-007, FR-014)."""

import hashlib
import io
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from rdflib import Graph
from tipnr_text import document, form, person, place, row, zorin

from bible_ontology.convert import CONVERTERS, main
from bible_ontology.pins import InputFile, Source
from bible_ontology.tipnr_import import convert


def pin_for(text: str) -> Source:
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    files = (InputFile("tipnr.txt", "https://example.org/tipnr.txt", digest),)
    return Source("tipnr", "TIPNR", "abc123", "CC BY 4.0", "Credit", "https://example.org", "Changed.", files)


class ConvertTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.cache = self.root / "cache"
        self.out = self.root / "out"

    def stage(self, text: str) -> Source:
        source = pin_for(text)
        folder = self.cache / "tipnr"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "tipnr.txt").write_text(text, encoding="utf-8", newline="")
        return source

    def run_command(self, text: str):
        source = self.stage(text)
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = main(["tipnr", "--out", str(self.out), "--cache", str(self.cache)], pins={"tipnr": source})
        return code, out.getvalue(), err.getvalue()

    def report(self) -> list[list[str]]:
        text = (self.out / "tipnr.report.tsv").read_text(encoding="utf-8")
        return [line.split("\t") for line in text.splitlines()[1:]]

    def test_the_tipnr_converter_is_registered(self):
        self.assertIs(CONVERTERS["tipnr"], convert)

    def test_a_valid_file_converts_to_shards_that_load_and_a_report(self):
        text = document(
            zorin(),
            ["PLACE", place(), form(unique="Oreb@Gen.1.1", dstrong=None, translated="Oreb", refs="Gen.1.1")],
        )
        code, out, err = self.run_command(text)
        self.assertEqual(code, 0, err)
        kinds = {p.name.rsplit("-", 1)[0] for p in (self.out / "tipnr").glob("*.ttl")}
        self.assertTrue({"entity", "form", "occurrence", "passage", "source"} <= kinds, kinds)
        graph = Graph()
        for path in (self.out / "tipnr").glob("*.ttl"):
            graph.parse(path, format="turtle")
        self.assertGreater(len(graph), 50)
        self.assertIn("tipnr.report.tsv", out)

    def test_the_reader_problems_reach_the_report_with_their_line_and_reason(self):
        bad = form(refs="Gen.1.1; LXX Psa.9.9")
        code, _, err = self.run_command(document(["PERSON(s)", person(), bad]))
        self.assertEqual(code, 0, err)
        reasons = [row_[2] for row_ in self.report()]
        self.assertIn("reference found only in the Septuagint", reasons)

    def test_the_columns_that_are_not_imported_are_reported_for_each_record_that_has_them(self):
        founder = row(
            "Oreb@Gen.1.1=H9002",
            "Oreb",
            "Founded by Zorin",
            "People of Oreb",
            "https://x/@33.5,36.2",
            "",
            ">",
            "#s",
            "Place",
        )
        text = document(["PLACE", founder, form(unique="Oreb@Gen.1.1", refs="Gen.1.1")])
        code, _, err = self.run_command(text)
        self.assertEqual(code, 0, err)
        texts = {r[3] for r in self.report()}
        self.assertIn("Founded by Zorin", texts)
        self.assertIn("People of Oreb", texts)

    def test_what_every_record_leaves_out_is_summarised_once_without_a_line_number(self):
        code, _, err = self.run_command(document(zorin()))
        self.assertEqual(code, 0, err)
        summary = [r for r in self.report() if r[0] == ""]
        self.assertTrue(summary)
        self.assertTrue(all(r[1] == "" for r in summary))
        self.assertTrue(any("summary sentence" in r[2] for r in summary))

    def test_a_record_with_nothing_unusual_adds_no_per_record_line(self):
        code, _, err = self.run_command(document(zorin()))
        self.assertEqual(code, 0, err)
        self.assertEqual([r for r in self.report() if r[0] != ""], [])

    def test_the_same_file_gives_the_same_bytes(self):
        text = document(zorin(), ["PLACE", place(), form(unique="Oreb@Gen.1.1", refs="Gen.1.1")])
        self.run_command(text)
        first = {p.name: p.read_bytes() for p in self.out.rglob("*") if p.is_file()}
        self.run_command(text)
        self.assertEqual({p.name: p.read_bytes() for p in self.out.rglob("*") if p.is_file()}, first)
