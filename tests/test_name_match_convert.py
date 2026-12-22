"""TASK-073: the whole name-match conversion on invented files, through the command (FR-012, FR-014)."""

import hashlib
import io
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

from nave_text import document as nave_document
from nave_text import lines
from rdflib import OWL, Graph, Literal
from tipnr_text import document as tipnr_document
from tipnr_text import form, person

from bible_ontology.convert import CONVERTERS, main
from bible_ontology.name_match import convert
from bible_ontology.nave import Patch
from bible_ontology.nave_import import topic_node
from bible_ontology.passage import BO
from bible_ontology.pins import InputFile, Source

TIPNR, NAVE = "tipnr.txt", "NavesTopicalDictionary.csv"
PATCH = Patch("ZORIN", "-Also called AARON", (), "https://example.org/z", "2026-12-22")
RECORDS = [
    ["PERSON(s)", person("Aaron@Exo.4.14=H0175"), form(unique="Aaron@Exo.4.14")],
    ["PERSON(s)", person("Abdon@Jdg.12.13=H9101"), form(unique="Abdon@Jdg.12.13")],
    ["PERSON(s)", person("Abdon@Jos.21.30=H9102"), form(unique="Abdon@Jos.21.30")],
]


def pin_for(files: dict[str, str]) -> Source:
    return Source(
        "name-match",
        "Bridge",
        "abc",
        "CC BY 4.0",
        "Credit",
        "https://example.org",
        "Changed.",
        tuple(
            InputFile(name, f"https://example.org/{name}", hashlib.sha256(text.encode()).hexdigest())
            for name, text in files.items()
        ),
    )


def entries(*more: tuple[str, str]) -> str:
    """The file must hold the heading its patch names; the committed patch is too big to check in a test."""
    return nave_document(("ZORIN", "-cut off"), *more)


class ConvertTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.cache, self.out = self.root / "cache", self.root / "out"
        patch = mock.patch("bible_ontology.name_match.read_patch", return_value=PATCH)
        patch.start()
        self.addCleanup(patch.stop)

    def run_command(self, nave: str, records=RECORDS):
        files = {TIPNR: tipnr_document(*records), NAVE: nave}
        folder = self.cache / "name-match"
        folder.mkdir(parents=True, exist_ok=True)
        for name, text in files.items():
            (folder / name).write_text(text, encoding="utf-8", newline="")
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = main(
                ["name-match", "--out", str(self.out), "--cache", str(self.cache), "--jobs", "1"],
                pins={"name-match": pin_for(files)},
            )
        return code, out.getvalue(), err.getvalue()

    def report(self) -> list[list[str]]:
        text = (self.out / "name-match.report.tsv").read_text(encoding="utf-8")
        return [line.split("\t") for line in text.splitlines()[1:]]

    def graph(self) -> Graph:
        graph = Graph()
        for path in (self.out / "name-match").glob("*.ttl"):
            graph.parse(path, format="turtle")
        return graph

    def test_the_converter_is_registered(self):
        self.assertIs(CONVERTERS["name-match"], convert)

    def test_valid_files_convert_to_shards_that_load_and_a_report(self):
        code, out, err = self.run_command(entries(("ABDON", "-A judge"), ("ZEAL", "-A")))
        self.assertEqual(code, 0, err)
        kinds = {p.name.rsplit("-", 1)[0] for p in (self.out / "name-match").glob("*.ttl")}
        self.assertEqual(kinds, {"match", "endpoint", "source"})
        self.assertGreater(len(self.graph()), 20)
        self.assertEqual(list(self.graph().triples((None, OWL.sameAs, None))), [])
        self.assertIn("name-match.report.tsv", out)

    def test_the_patch_is_read_like_the_nave_converter_reads_it(self):
        """ZORIN has no TIPNR name; only the alias in its patched entry finds one."""
        self.run_command(entries())
        graph = self.graph()
        (claim,) = graph.subjects(BO.claimSubject, topic_node("ZORIN", 0))
        self.assertEqual(graph.value(claim, BO.method), Literal("alias"))
        self.assertEqual(graph.value(claim, BO.candidateCount), Literal(1))

    def test_ambiguous_unmatched_and_the_counts_reach_the_report(self):
        self.run_command(entries(("ABDON", "-A judge"), ("ZEAL", "-A")))
        rows = {(r[1], r[2]): r for r in self.report()}
        self.assertIn(("ABDON", "ambiguous: several TIPNR names match"), rows)
        self.assertIn(("ZEAL", "not matched: no TIPNR name matches"), rows)
        counts = {r[2]: r[3] for r in self.report() if not r[1]}
        self.assertEqual(
            counts,
            {
                "headings with one candidate": "1",
                "headings with several candidates": "1",
                "headings with no candidate": "1",
                "TIPNR names left out: excluded": "0",
                "Nave's headings read": "3",
                "Nave's headings written": "2",
                "Nave's headings left out": "1",
                "TIPNR candidates read": "3",
                "TIPNR candidates written": "3",
                "TIPNR candidates left out": "0",
            },
        )

    def test_an_alias_that_is_not_used_reaches_the_report_with_its_row(self):
        self.run_command(entries(("ABDON", lines("-Also called AARON, son of Amram"))))
        self.assertIn(["2", "ABDON", "alias not used: it is not written in capitals", "son of Amram"], self.report())

    def test_the_same_files_give_the_same_bytes(self):
        text = entries(("ABDON", "-A judge"), ("ZEAL", "-A"))
        self.run_command(text)
        first = {p.name: p.read_bytes() for p in self.out.rglob("*") if p.is_file()}
        self.run_command(text)
        self.assertEqual({p.name: p.read_bytes() for p in self.out.rglob("*") if p.is_file()}, first)


if __name__ == "__main__":
    unittest.main()
