"""TASK-046: one command fetches a source's pins, converts, validates and writes shards (FR-006)."""

import hashlib
import io
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from rdflib import RDF, Graph, Literal, Namespace

from bible_ontology.claims import add_arc, source_iri
from bible_ontology.convert import CONVERTERS, main
from bible_ontology.passage import BO, chapters, ontology_books
from bible_ontology.pins import InputFile, Source
from bible_ontology.triples import add_passage

EX = Namespace("https://example.org/fixture/")


def person(graph: Graph, name: str):
    node = EX[name]
    graph.add((node, RDF.type, BO.Person))
    graph.add((node, BO.sourceTag, Literal(name)))
    graph.add((node, BO.labelEn, Literal(name)))
    return node


def convert_families(paths, source):
    """An invented source: one `parent,child` pair per line."""
    people, arcs = Graph(), Graph()
    verse = add_passage(arcs, chapters(ontology_books().by_usfm("GEN"), 4))
    for line in paths["families.csv"].read_text(encoding="utf-8").split():
        parent, child = (person(people, name) for name in line.split(","))
        add_arc(arcs, source, parent, BO.parentOf, child, backed_by=[verse])
    return {"person": people, "family": arcs}


class ConvertTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.out = self.root / "out"
        upstream = self.root / "families.csv"
        upstream.write_bytes(b"adam,seth\nseth,enos\n")
        pin = InputFile("families.csv", upstream.as_uri(), hashlib.sha256(upstream.read_bytes()).hexdigest())
        self.pins = {"demo": Source("demo", "Demo", "1", "CC BY 4.0", "Demo", "https://example.org", "None.", (pin,))}

    def run_command(self, converter=convert_families, source="demo"):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = main(
                [source, "--out", str(self.out), "--cache", str(self.root / "cache")],
                pins=self.pins,
                converters={"demo": converter} if converter else {},
            )
        return code, out.getvalue(), err.getvalue()

    def files(self) -> dict[str, bytes]:
        return {p.relative_to(self.out).as_posix(): p.read_bytes() for p in sorted(self.out.rglob("*.ttl"))}

    def test_writes_valid_content_with_its_source(self):
        code, out, err = self.run_command()
        self.assertEqual(code, 0, err)
        self.assertEqual(list(self.files()), ["demo/family-0001.ttl", "demo/person-0001.ttl", "demo/source-0001.ttl"])
        data = Graph()
        for content in self.files().values():
            data.parse(data=content, format="turtle")
        claims = set(data.subjects(RDF.type, BO.Claim))
        self.assertEqual(len(claims), 2)
        for claim in claims:
            self.assertEqual(data.value(claim, BO.source), source_iri(self.pins["demo"]))
        source = source_iri(self.pins["demo"])
        for field in (BO.sourceName, BO.pinnedVersion, BO.licence, BO.attribution):
            self.assertIsNotNone(data.value(source, field))
        self.assertIn("demo/family-0001.ttl", out.replace("\\", "/"))

    def test_the_same_pins_give_the_same_bytes(self):
        self.run_command()
        first = self.files()
        self.run_command()
        self.assertEqual(self.files(), first)

    def test_warnings_are_counted_and_do_not_stop_the_run(self):
        def unbacked(paths, source):
            graph = Graph()
            add_arc(graph, source, person(graph, "a"), BO.parentOf, person(graph, "b"), backed_by=[])
            claim = next(graph.subjects(RDF.type, BO.Claim))
            graph.remove((claim, BO.noVerseInSource, None))
            return {"family": graph}

        code, out, err = self.run_command(unbacked)
        self.assertEqual(code, 0, err)
        self.assertIn("1 warning", out)

    def test_a_shape_violation_writes_nothing_and_echoes_no_value(self):
        def untyped(paths, source):
            graph = Graph()
            add_arc(graph, source, EX.secret_a, BO.parentOf, EX.secret_b, backed_by=[])
            graph.add((person(graph, "c"), BO.sourceTag, Literal("second tag kept private")))
            return {"family": graph}

        code, _, err = self.run_command(untyped)
        self.assertEqual(code, 1)
        self.assertIn("violation", err)
        self.assertNotIn("kept private", err)
        self.assertEqual(self.files(), {})

    def test_a_failure_before_writing_stops_with_a_message(self):
        def broken(paths, source):
            raise ValueError("cannot read line 3")

        def with_text(paths, source):
            graph = Graph()
            graph.add((EX.a, BO.verseText, Literal("invented words")))
            return {"text": graph}

        def own_source_kind(paths, source):
            return {"source": Graph()}

        for label, converter, source, message in (
            ("reserved kind", own_source_kind, "demo", "reserved"),
            ("unknown source", convert_families, "other", "no source"),
            ("no converter yet", None, "demo", "no converter"),
            ("converter error", broken, "demo", "line 3"),
            ("unapproved text", with_text, "demo", ""),
        ):
            with self.subTest(label):
                code, _, err = self.run_command(converter, source)
                self.assertEqual(code, 1)
                self.assertIn(message, err)
                self.assertEqual(self.files(), {})

    def test_a_changed_input_writes_nothing(self):
        (self.root / "families.csv").write_bytes(b"changed\n")
        code, _, err = self.run_command()
        self.assertEqual((code, self.files()), (1, {}))
        self.assertIn("SHA-256", err)

    def test_no_real_converter_is_registered_yet(self):
        self.assertEqual(CONVERTERS, {})


if __name__ == "__main__":
    unittest.main()
