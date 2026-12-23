"""TASK-046: one command fetches a source's pins, converts, validates and writes shards (FR-006)."""

import hashlib
import io
import shutil
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import dataclass
from pathlib import Path
from unittest.mock import patch

from rdflib import RDF, Graph, Literal, Namespace

from bible_ontology.checking import WorkerError
from bible_ontology.claims import add_arc, source_iri
from bible_ontology.convert import CONVERTERS, main
from bible_ontology.passage import BO, chapters, ontology_books
from bible_ontology.pins import InputFile, Source
from bible_ontology.report import Converted
from bible_ontology.triples import add_passage

EX = Namespace("https://example.org/fixture/")


@dataclass(frozen=True)
class Item:
    line: int
    tag: str
    reason: str
    text: str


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

    def run_command(self, converter=convert_families, source="demo", jobs=("--jobs", "1")):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = main(
                [source, "--out", str(self.out), "--cache", str(self.root / "cache"), *jobs],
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

    def test_the_registered_converters_are_the_ones_that_exist(self):
        self.assertEqual(
            set(CONVERTERS),
            {
                "tipnr",
                "nave",
                "cross-references",
                "topic-scores",
                "geocoding",
                "name-match",
                "name-match-ai",
                "place-match",
                "place-match-ai",
                "tvtms",
            },
        )

    def test_what_a_converter_skips_is_written_to_a_report_beside_the_shards(self):
        def skipping(paths, source):
            return Converted(convert_families(paths, source), [Item(3, "adam", "no verse", "Gen.9.9")])

        code, out, err = self.run_command(skipping)
        self.assertEqual(code, 0, err)
        report = self.out / "demo.report.tsv"
        self.assertEqual(report.read_text(encoding="utf-8").splitlines()[1:], ["3\tadam\tno verse\tGen.9.9"])
        self.assertIn("1 skipped", out)
        self.assertIn("demo.report.tsv", out.replace("\\", "/"))

    def test_a_converter_that_returns_only_graphs_gets_an_empty_report(self):
        code, out, _ = self.run_command()
        self.assertEqual(code, 0)
        self.assertEqual(
            (self.out / "demo.report.tsv").read_text(encoding="utf-8").splitlines(), ["line\trecord\treason\ttext"]
        )
        self.assertIn("0 skipped", out)

    def test_the_report_is_the_same_bytes_on_every_run(self):
        def skipping(paths, source):
            return Converted(convert_families(paths, source), [Item(2, "b", "r", "x"), Item(1, "a", "r", "y")])

        self.run_command(skipping)
        first = (self.out / "demo.report.tsv").read_bytes()
        self.run_command(skipping)
        self.assertEqual((self.out / "demo.report.tsv").read_bytes(), first)

    def test_no_report_is_written_when_the_run_fails(self):
        def broken(paths, source):
            return {"text": text_graph()}

        def text_graph():
            graph = Graph()
            graph.add((EX.a, BO.verseText, Literal("invented words")))
            return graph

        code, _, _ = self.run_command(broken)
        self.assertEqual(code, 1)
        self.assertFalse((self.out / "demo.report.tsv").exists())

    def test_progress_goes_to_stderr_and_not_into_the_output(self):
        code, out, err = self.run_command()
        self.assertEqual(code, 0, err)
        self.assertRegex(err, r"checked \d+/\d+ chunks")
        self.assertNotIn("chunks", out)

    def test_the_work_folder_is_kept_when_the_run_fails_and_removed_when_it_succeeds(self):
        def untyped(paths, source):
            graph = Graph()
            add_arc(graph, source, EX.a, BO.parentOf, EX.b, backed_by=[])
            return {"family": graph}

        self.assertEqual(self.run_command(untyped)[0], 1)
        self.assertTrue((self.out / "demo.work" / "manifest.json").is_file())
        self.assertEqual(self.run_command()[0], 0)
        self.assertFalse((self.out / "demo.work").exists())

    def test_a_run_that_was_stopped_resumes_and_writes_the_same_bytes(self):
        self.run_command()
        reference = self.files()
        shutil.rmtree(self.out)

        def stop_early(progress):
            if progress.done - progress.reused >= 2:
                raise KeyboardInterrupt

        with patch("bible_ontology.convert.CHUNK", 5), patch("bible_ontology.convert._progress_line", stop_early):
            code, _, err = self.run_command()
        self.assertEqual(code, 130)
        self.assertIn("run the same command again", err)
        kept = list((self.out / "demo.work").glob("chunk-*.json"))
        self.assertGreaterEqual(len(kept), 2)
        self.assertEqual(self.files(), {})

        with patch("bible_ontology.convert.CHUNK", 5):
            code, _, err = self.run_command()
        self.assertEqual(code, 0, err)
        self.assertEqual(self.files(), reference)
        self.assertIn(f"{len(kept)} reused", err)

    def test_jobs_gives_the_same_bytes_as_one_worker(self):
        self.run_command()
        reference = self.files()
        shutil.rmtree(self.out)
        with patch("bible_ontology.convert.CHUNK", 5):
            code, _, err = self.run_command(jobs=("--jobs", "2"))
        self.assertEqual(code, 0, err)
        self.assertEqual(self.files(), reference)

    def test_a_worker_that_dies_stops_with_a_message_that_says_how_to_resume(self):
        def dying(*args, **kwargs):
            raise WorkerError("a worker process stopped")

        with patch("bible_ontology.convert.check_graph", dying):
            code, _, err = self.run_command()
        self.assertEqual(code, 1)
        self.assertIn("a worker process stopped", err)
        self.assertIn("--jobs", err)
        self.assertIn("resume", err)

    def test_jobs_must_be_a_positive_number(self):
        for bad in ("0", "-1", "many"):
            with self.subTest(bad), self.assertRaises(SystemExit), redirect_stderr(io.StringIO()):
                main(["demo", "--jobs", bad], pins=self.pins, converters={"demo": convert_families})


if __name__ == "__main__":
    unittest.main()
