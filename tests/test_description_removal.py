"""TASK-110: the AI descriptions can be removed without touching any arc, and no arc or shape depends on them (FR-017)."""

import hashlib
import io
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from output_bytes import folder_bytes
from rdflib import RDF, RDFS, Graph
from tipnr_text import PREAMBLE_WITH_NOTES, document, form, place, zorin

from bible_ontology.convert import ONTOLOGY, ConversionError, check, main
from bible_ontology.fixture_cases import CASES
from bible_ontology.passage import BO
from bible_ontology.pins import InputFile, Source

DESCRIPTION = "description-"
TEXT = document(zorin(), ["PLACE", place(), form(unique="Oreb@Gen.1.1", refs="Gen.1.1")], preamble=PREAMBLE_WITH_NOTES)


def without_fields(text: str) -> str:
    """The same file with every @Briefest, @Brief, @Short and @Article line removed."""
    keep = [
        line for line in text.split("\n") if not line.lstrip().startswith(("@Briefest", "@Brief", "@Short", "@Article"))
    ]
    return "\n".join(keep)


def remaining_graph(out: Path) -> Graph:
    """Every shard of the tipnr folder except the description shard, as one graph."""
    graph = Graph()
    for path in sorted((out / "tipnr").glob("*.ttl")):
        if not path.name.startswith(DESCRIPTION):
            graph.parse(path, format="turtle")
    return graph


def check_without_descriptions(out: Path) -> int:
    """Run every shape over the ontology and the shards left after the description shard is deleted."""
    return check({"rest": remaining_graph(out)})


def convert_text(text: str, root: Path, name: str) -> Path:
    cache, out = root / f"cache-{name}", root / f"out-{name}"
    folder = cache / "tipnr"
    folder.mkdir(parents=True)
    (folder / "tipnr.txt").write_text(text, encoding="utf-8", newline="")
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    pin = Source(
        "tipnr",
        "TIPNR",
        "abc",
        "CC BY 4.0",
        "Credit",
        "https://example.org",
        "Changed.",
        (InputFile("tipnr.txt", "https://example.org/tipnr.txt", digest),),
    )
    with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
        code = main(["tipnr", "--out", str(out), "--cache", str(cache), "--jobs", "1"], pins={"tipnr": pin})
    assert code == 0
    return out


class RemovalTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)

    def test_with_the_description_shard_deleted_every_other_shard_is_byte_identical(self):
        full = folder_bytes(convert_text(TEXT, self.root, "full") / "tipnr")
        bare = folder_bytes(convert_text(without_fields(TEXT), self.root, "bare") / "tipnr")
        self.assertIn("description-0001.ttl", full)
        self.assertNotIn("description-0001.ttl", bare)
        self.assertEqual({k: v for k, v in full.items() if not k.startswith(DESCRIPTION)}, bare)

    def test_the_rest_of_the_graph_passes_every_shape_without_the_description_shard(self):
        out = convert_text(TEXT, self.root, "full")
        self.assertGreater(len(remaining_graph(out)), 50)
        bare = convert_text(without_fields(TEXT), self.root, "bare")
        self.assertEqual(
            check_without_descriptions(out), check_without_descriptions(bare)
        )  # same warnings, no violation

    def test_the_description_shard_does_not_pass_alone_because_it_needs_the_entities_it_describes(self):
        out = convert_text(TEXT, self.root, "full")
        graph = Graph().parse(out / "tipnr" / "description-0001.ttl", format="turtle")
        with self.assertRaisesRegex(ConversionError, "shape violation"):
            check({"descriptions": graph})

    def test_nothing_but_the_description_refers_to_a_description(self):
        out = convert_text(TEXT, self.root, "full")
        full = Graph()
        for path in sorted((out / "tipnr").glob("*.ttl")):
            full.parse(path, format="turtle")
        nodes = set(full.subjects(RDF.type, BO.AiDescription))
        self.assertEqual(len(nodes), 3)
        for subject, predicate, value in remaining_graph(out):
            self.assertNotIn(subject, nodes)
            self.assertNotIn(value, nodes)
            self.assertNotEqual(predicate, BO.describes)
        for node in nodes:
            self.assertEqual(list(full.triples((None, None, node))), [])  # nothing points at a description
            used = {p for _, p, _ in full.triples((node, None, None))}
            self.assertEqual(
                used,
                {
                    RDF.type,
                    BO.aiGenerated,
                    BO.aiField,
                    BO.aiModel,
                    BO.generatedOn,
                    BO.descriptionText,
                    BO.describes,
                    BO.source,
                },
            )

    def test_no_shape_or_ontology_term_refers_to_a_description_except_its_own_shapes_and_domains(self):
        terms = {BO.AiDescription, BO.describes}
        for path in sorted((ONTOLOGY / "shapes").glob("*.ttl")):
            graph = Graph().parse(path, format="turtle")
            found = {t for triple in graph for t in triple if t in terms}
            expected = terms if path.name == "entities.ttl" else set()
            self.assertEqual(found, expected, path.name)
        for path in sorted(ONTOLOGY.glob("*.ttl")):
            graph = Graph().parse(path, format="turtle")
            for subject, predicate, value in graph:
                if value in terms:  # as an object: a class of its own, a domain, or a list member of a domain
                    self.assertIn(predicate, (RDF.type, RDFS.domain, RDF.first), (path.name, subject, predicate))
                if predicate in terms:
                    self.fail(f"{path.name}: {predicate} is used as an arc")
            self.assertEqual([t for t in graph.triples((None, RDFS.range, BO.AiDescription))], [])


class ShapeFixtureTest(unittest.TestCase):
    def test_a_description_without_model_without_date_or_with_the_flag_false_is_a_violation(self):
        entities = CASES["entities"]
        for case in ("missing-aiModel", "missing-generatedOn", "aiGenerated-false", "missing-aiGenerated"):
            with self.subTest(case=case):
                self.assertEqual(len(entities[case]), 1)
                self.assertTrue(all(severity == "Violation" for _, severity in entities[case]))


if __name__ == "__main__":
    unittest.main()
