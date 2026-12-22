"""TASK-079: the whole TVTMS conversion on an invented file, through the command (FR-013, FR-014)."""

import hashlib
import io
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from rdflib import OWL, RDF, Graph
from tvtms_text import FOUR, document, row, section

from bible_ontology.convert import CONVERTERS, main
from bible_ontology.passage import BO
from bible_ontology.pins import InputFile, Source
from bible_ontology.tvtms import convert

NAME = "tvtms.txt"
TEXT_SECTIONS = (
    section("Gen.31:55--32:32", FOUR, row("OneToOne", "Gen.32:1-32", "Gen.32:2-33", "Gen.32:1-32", "Gen.32:1-32")),
    section("Sir.20:15-17", FOUR, row("OneToOne", "Sir.20:16", "Sir.20:17", "Sir.20:16", "Sir.20:16")),
    section("Gen.2:1", FOUR, row("OneToOne", "Gen.2:1", "Absent", "Gen.2:1", "Gen.2:1")),
)
TEXT = document(*TEXT_SECTIONS)


def pin_for(text: str) -> Source:
    file = InputFile(NAME, f"https://example.org/{NAME}", hashlib.sha256(text.encode()).hexdigest())
    return Source("tvtms", "TVTMS", "abc", "CC BY 4.0", "Credit", "https://example.org", "Changed.", (file,))


class ConvertTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.cache, self.out = self.root / "cache", self.root / "out"

    def run_command(self, text: str = TEXT):
        folder = self.cache / "tvtms"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / NAME).write_text(text, encoding="utf-8", newline="")
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = main(
                ["tvtms", "--out", str(self.out), "--cache", str(self.cache), "--jobs", "1"],
                pins={"tvtms": pin_for(text)},
            )
        return code, out.getvalue(), err.getvalue()

    def report(self) -> list[list[str]]:
        text = (self.out / "tvtms.report.tsv").read_text(encoding="utf-8")
        return [line.split("\t") for line in text.splitlines()[1:]]

    def graph(self) -> Graph:
        graph = Graph()
        for path in (self.out / "tvtms").glob("*.ttl"):
            graph.parse(path, format="turtle")
        return graph

    def test_the_converter_is_registered(self):
        self.assertIs(CONVERTERS["tvtms"], convert)

    def test_a_valid_file_converts_to_shards_that_load(self):
        code, out, err = self.run_command()
        self.assertEqual(code, 0, err)
        kinds = {p.name.rsplit("-", 1)[0] for p in (self.out / "tvtms").glob("*.ttl")}
        self.assertEqual(kinds, {"alignment", "passage", "source"})
        graph = self.graph()
        self.assertEqual(len(list(graph.subjects(RDF.type, BO.AlignmentClaim))), 1)
        self.assertEqual(list(graph.triples((None, OWL.sameAs, None))), [])
        self.assertIn("tvtms.report.tsv", out)

    def test_what_was_not_written_reaches_the_report_with_its_line(self):
        self.run_command()
        rows = {(r[1], r[2]): r for r in self.report()}
        self.assertIn(("Sir.20:15-17", "section not read: its book is outside the 66-book canon"), rows)
        self.assertIn(("Gen.2:1", "cell not written: the cell is Absent"), rows)
        counts = {r[2]: r[3] for r in self.report() if not r[1]}
        self.assertEqual(counts["cells equal to the English cell, so no arc"], "4")

    def test_the_cells_read_written_and_left_out_add_up_and_a_repeat_is_counted(self):
        repeat = section(
            "Gen.31:55--32:32", FOUR, row("OneToOne", "Gen.32:1-32", "Gen.32:2-33", "Gen.32:1-32", "Gen.32:1-32")
        )
        self.run_command(document(*TEXT_SECTIONS, repeat))
        counts = {r[2]: r[3] for r in self.report() if not r[1]}
        self.assertEqual(
            {k: v for k, v in counts.items() if k.startswith("TVTMS cells")},
            {
                "TVTMS cells read": "9",
                "TVTMS cells written": "1",
                "TVTMS cells left out": "8",
                "TVTMS cells left out: the same alignment is already written": "1",
            },
        )

    def test_the_same_file_gives_the_same_bytes(self):
        self.run_command()
        first = {p.name: p.read_bytes() for p in self.out.rglob("*") if p.is_file()}
        self.run_command()
        self.assertEqual({p.name: p.read_bytes() for p in self.out.rglob("*") if p.is_file()}, first)

    def test_a_file_without_its_condensed_part_stops_the_run(self):
        code, _, err = self.run_command("not the file\n")
        self.assertNotEqual(code, 0)
        self.assertFalse((self.out / "tvtms").exists(), err)


if __name__ == "__main__":
    unittest.main()
