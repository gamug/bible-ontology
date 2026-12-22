"""adr-019: the shape check runs in chunks, in parallel, resumably, and with the same verdict as one whole check."""

import json
import os
import tempfile
import unittest
from pathlib import Path

from fixtures import ROOT
from pyshacl import validate
from rdflib import RDF, Graph, Namespace

from bible_ontology.checking import Finding, Progress, check_graph

SH = Namespace("http://www.w3.org/ns/shacl#")
ONTOLOGY = Path(ROOT) / "ontology"
FIXTURES = Path(ROOT) / "tests" / "fixtures" / "shapes"
SHAPES_NS = "https://gamug.github.io/bible-ontology/shapes#"


def load(folder: Path, into: Graph) -> Graph:
    for path in sorted(folder.glob("*.ttl")):
        into.parse(path, format="turtle")
    return into


def data_for(shapes: str, case: str) -> Graph:
    data = load(ONTOLOGY, Graph())
    for name in ("base", case):
        data.parse(FIXTURES / shapes / f"{name}.ttl", format="turtle")
    return data


def whole(data: Graph, shapes: Graph) -> list[Finding]:
    """The reference: one pySHACL call over the whole graph."""
    _, report, _ = validate(data, shacl_graph=shapes, inference="none")
    found = []
    for result in report.subjects(RDF.type, SH.ValidationResult):
        message = report.value(result, SH.resultMessage)
        found.append(
            Finding(
                str(report.value(result, SH.resultSeverity)).removeprefix(str(SH)),
                str(report.value(result, SH.focusNode)),
                str(message).splitlines()[0] if message else "",
                str(report.value(result, SH.sourceShape)).removeprefix(SHAPES_NS),
            )
        )
    return sorted(found)


class CheckingTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.shapes = load(ONTOLOGY / "shapes", Graph())

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.work = Path(folder.name) / "work"

    def test_chunks_give_the_verdict_of_one_whole_check(self):
        # Cases that break different shapes: a missing claim, a wrong class, two depth limits.
        cases = (
            ("edges", "parentOf-unclaimed"),
            ("edges", "parentOf-wrong-object"),
            ("edges", "two-depth-limits"),
        )
        for shapes, case in cases:
            with self.subTest(f"{shapes}/{case}"):
                data = data_for(shapes, case)
                expected = whole(data, self.shapes)
                self.assertEqual(check_graph(data, self.shapes, chunk=7), expected)

    def test_a_sample_of_every_shape_files_cases_matches(self):
        # Every 24th case keeps the suite quick; `FULL_SWEEP=1` checks all of them (about 370).
        step = 1 if os.environ.get("FULL_SWEEP") else 24
        for folder in sorted(p for p in FIXTURES.iterdir() if (p / "base.ttl").is_file()):
            for case in sorted(p.stem for p in folder.glob("*.ttl") if p.stem != "base")[::step]:
                data = data_for(folder.name, case)
                expected = whole(data, self.shapes)
                with self.subTest(f"{folder.name}/{case}"):
                    self.assertEqual(check_graph(data, self.shapes, chunk=25), expected)

    def test_the_answer_does_not_depend_on_the_chunk_size_or_the_worker_count(self):
        data = data_for("edges", "parentOf-wrong-object")
        expected = whole(data, self.shapes)
        self.assertTrue(expected)
        for jobs, chunk in ((1, 1), (1, 10_000), (2, 5), (3, 11)):
            with self.subTest(f"jobs={jobs} chunk={chunk}"):
                self.assertEqual(check_graph(data, self.shapes, jobs=jobs, chunk=chunk), expected)

    def test_progress_counts_every_chunk_once_and_ends_complete(self):
        data = data_for("edges", "parentOf-unclaimed")
        seen: list[Progress] = []
        check_graph(data, self.shapes, chunk=20, progress=seen.append)
        self.assertEqual(seen[-1].done, seen[-1].chunks)
        self.assertEqual(seen[-1].nodes_done, seen[-1].nodes)
        self.assertEqual([p.done for p in seen], sorted(p.done for p in seen))
        self.assertGreater(seen[-1].chunks, 3)
        self.assertEqual(seen[-1].reused, 0)
        self.assertEqual(seen[-1].violations + seen[-1].warnings, len(whole(data, self.shapes)))

    def test_a_stopped_run_resumes_and_only_does_the_chunks_left(self):
        data = data_for("edges", "parentOf-unclaimed")
        expected = whole(data, self.shapes)

        def stop_after_three(progress: Progress):
            if progress.done - progress.reused >= 3:
                raise KeyboardInterrupt

        with self.assertRaises(KeyboardInterrupt):
            check_graph(data, self.shapes, chunk=10, work=self.work, progress=stop_after_three)
        kept = sorted(p.name for p in self.work.glob("chunk-*.json"))
        self.assertGreaterEqual(len(kept), 3)

        seen: list[Progress] = []
        self.assertEqual(check_graph(data, self.shapes, chunk=10, work=self.work, progress=seen.append), expected)
        self.assertEqual(seen[0].reused, len(kept))
        self.assertEqual(seen[-1].reused, len(kept))
        self.assertEqual(seen[-1].done, seen[-1].chunks)

    def test_a_finished_run_repeated_recomputes_nothing(self):
        data = data_for("edges", "parentOf-unclaimed")
        first = check_graph(data, self.shapes, chunk=10, work=self.work)
        seen: list[Progress] = []
        self.assertEqual(check_graph(data, self.shapes, chunk=10, work=self.work, progress=seen.append), first)
        self.assertEqual(seen[-1].reused, seen[-1].chunks)

    def test_changed_content_discards_the_kept_results(self):
        data = data_for("edges", "parentOf-unclaimed")
        check_graph(data, self.shapes, chunk=10, work=self.work)
        changed = data_for("edges", "parentOf-wrong-object")
        seen: list[Progress] = []
        self.assertEqual(
            check_graph(changed, self.shapes, chunk=10, work=self.work, progress=seen.append),
            whole(changed, self.shapes),
        )
        self.assertEqual(seen[-1].reused, 0)

    def test_a_different_chunk_size_discards_the_kept_results(self):
        data = data_for("edges", "parentOf-unclaimed")
        check_graph(data, self.shapes, chunk=10, work=self.work)
        seen: list[Progress] = []
        check_graph(data, self.shapes, chunk=12, work=self.work, progress=seen.append)
        self.assertEqual(seen[-1].reused, 0)

    def test_a_damaged_result_file_is_computed_again(self):
        data = data_for("edges", "parentOf-unclaimed")
        expected = check_graph(data, self.shapes, chunk=10, work=self.work)
        damaged = sorted(self.work.glob("chunk-*.json"))[1]
        damaged.write_text("{not json", encoding="utf-8")
        seen: list[Progress] = []
        self.assertEqual(check_graph(data, self.shapes, chunk=10, work=self.work, progress=seen.append), expected)
        self.assertEqual(seen[-1].reused, seen[-1].chunks - 1)
        json.loads(damaged.read_text(encoding="utf-8"))

    def test_discarding_old_results_leaves_other_files_of_the_folder_alone(self):
        data = data_for("edges", "parentOf-unclaimed")
        check_graph(data, self.shapes, chunk=10, work=self.work)
        (self.work / "notes.txt").write_text("not ours", encoding="utf-8")
        check_graph(data_for("edges", "parentOf-wrong-object"), self.shapes, chunk=10, work=self.work)
        self.assertEqual((self.work / "notes.txt").read_text(encoding="utf-8"), "not ours")

    def test_no_temporary_file_is_left_in_the_work_folder(self):
        data = data_for("edges", "parentOf-unclaimed")
        check_graph(data, self.shapes, chunk=10, work=self.work, jobs=2)
        self.assertEqual([p.name for p in self.work.iterdir() if p.suffix == ".tmp"], [])


if __name__ == "__main__":
    unittest.main()
