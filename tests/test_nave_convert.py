"""TASK-057: the whole Nave's conversion on an invented file, through the command (FR-008, FR-014)."""

import hashlib
import io
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

from nave_text import document, lines
from rdflib import Graph

from bible_ontology.convert import CONVERTERS, main
from bible_ontology.nave import Patch
from bible_ontology.nave_import import convert
from bible_ontology.pins import InputFile, Source

NAME = "NavesTopicalDictionary.csv"


def pin_for(text: str) -> Source:
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    return Source(
        "nave",
        "Nave",
        "abc123",
        "CC BY 4.0",
        "Credit",
        "https://example.org",
        "Changed.",
        (InputFile(NAME, "https://example.org/nave.csv", digest),),
    )


PATCH = Patch(
    "ZORIN", "-Patched GEN 1:1", ("Odd: GEN 1:1, 2", "Odder: 3", "Oddest: 4"), "https://example.org/z", "2026-12-21"
)


def entries(*more: tuple[str, str]) -> str:
    """The file must hold the heading its patch names; the committed patch is too big to check in a test."""
    return document(("ZORIN", "-cut off 1CO 1"), *more)


class ConvertTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.cache, self.out = self.root / "cache", self.root / "out"
        patch = mock.patch("bible_ontology.nave_import.read_patch", return_value=PATCH)
        patch.start()
        self.addCleanup(patch.stop)

    def run_command(self, text: str):
        source = pin_for(text)
        folder = self.cache / "nave"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / NAME).write_text(text, encoding="utf-8", newline="")
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = main(
                ["nave", "--out", str(self.out), "--cache", str(self.cache), "--jobs", "1"], pins={"nave": source}
            )
        return code, out.getvalue(), err.getvalue()

    def report(self) -> list[list[str]]:
        text = (self.out / "nave.report.tsv").read_text(encoding="utf-8")
        return [line.split("\t") for line in text.splitlines()[1:]]

    def test_the_converter_is_registered(self):
        self.assertIs(CONVERTERS["nave"], convert)

    def test_a_valid_file_converts_to_shards_that_load_and_a_report(self):
        text = entries(
            ("ABARIM", "-See NEBO"), ("NEBO", lines("-A mountain DEU 34:1", "     -Its top DEU 3:27; NUM 33"))
        )
        code, out, err = self.run_command(text)
        self.assertEqual(code, 0, err)
        kinds = {p.name.rsplit("-", 1)[0] for p in (self.out / "nave").glob("*.ttl")}
        self.assertEqual(kinds, {"topic", "reference", "see", "passage", "source"})
        graph = Graph()
        for path in (self.out / "nave").glob("*.ttl"):
            graph.parse(path, format="turtle")
        self.assertGreater(len(graph), 100)
        self.assertIn("nave.report.tsv", out)

    def test_the_patch_and_what_the_patch_could_not_read_reach_the_report(self):
        code, _, err = self.run_command(entries())
        self.assertEqual(code, 0, err)
        reasons = [r[2] for r in self.report()]
        self.assertIn("fixed: entry replaced by a patch", reasons)
        self.assertEqual(sum(r.startswith("reference not read") for r in reasons), 3)

    def test_a_scan_artefact_fix_reaches_the_report_with_its_row(self):
        code, _, err = self.run_command(entries(("[260]GOD", "-A GEN 1:1")))
        self.assertEqual(code, 0, err)
        self.assertIn(["2", "[260]GOD", "fixed: bracketed number removed", "[260]GOD"], self.report())

    def test_the_same_file_gives_the_same_bytes(self):
        text = entries(("NEBO", "-A mountain DEU 34:1"))
        self.run_command(text)
        first = {p.name: p.read_bytes() for p in self.out.rglob("*") if p.is_file()}
        self.run_command(text)
        self.assertEqual({p.name: p.read_bytes() for p in self.out.rglob("*") if p.is_file()}, first)


if __name__ == "__main__":
    unittest.main()
