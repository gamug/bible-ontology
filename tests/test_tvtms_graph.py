"""TASK-078: the alignment graph, one claim per alignment and the passages it joins (FR-013, adr-024)."""

import tempfile
import unittest
from collections import defaultdict
from pathlib import Path

from rdflib import RDF, Graph, Literal
from tvtms_text import FOUR, document, row, section

from bible_ontology.claims import add_source
from bible_ontology.convert import check
from bible_ontology.passage import BO
from bible_ontology.pins import load_pins
from bible_ontology.shards import write_shards
from bible_ontology.textguard import unapproved_text
from bible_ontology.tvtms import add_alignments, parse

SOURCE = load_pins()["tvtms"]
ROWS = section(
    "Gen.31:55--32:32",
    FOUR,
    row("OneToOne", "Gen.31:55", "Gen.32:1", "Gen.31:55", "Gen.31:55"),
    row("OneToOne", "Gen.32:1-32", "Gen.32:2-33", "Gen.32:1-32", "Gen.32:3-34"),
)


def build(*sections):
    kinds = defaultdict(Graph)
    add_alignments(parse(document(*(sections or (ROWS,)))), SOURCE, kinds)
    return kinds


def iri(key):
    return f"https://gamug.github.io/bible-ontology/id/passage/{key}"


class AlignmentGraphTest(unittest.TestCase):
    def test_each_alignment_is_one_claim_with_its_numbering_and_both_passages(self):
        graph = build()["alignment"]
        found = {
            (
                str(graph.value(c, BO.claimSubject)),
                str(graph.value(c, BO.objectNumbering)),
                str(graph.value(c, BO.claimObject)),
            )
            for c in graph.subjects(RDF.type, BO.AlignmentClaim)
        }
        self.assertEqual(
            found,
            {
                (iri("GEN.31.55"), "hebrew", iri("GEN.32.1")),
                (iri("GEN.32.1-GEN.32.32"), "hebrew", iri("GEN.32.2-GEN.32.33")),
                (iri("GEN.32.1-GEN.32.32"), "greek", iri("GEN.32.3-GEN.32.34")),
            },
        )

    def test_the_passages_are_written_once_with_their_bounds(self):
        passages = build()["passage"]
        nodes = set(passages.subjects(RDF.type, BO.Passage))
        self.assertEqual(
            {str(n) for n in nodes},
            {
                iri(key)
                for key in (
                    "GEN.31.55",
                    "GEN.32.1",
                    "GEN.32.1-GEN.32.32",
                    "GEN.32.2-GEN.32.33",
                    "GEN.32.3-GEN.32.34",
                )
            },
        )
        node = next(n for n in nodes if str(n).endswith("GEN.32.2-GEN.32.33"))
        self.assertEqual(passages.value(node, BO.fromVerse), Literal(2))
        self.assertEqual(passages.value(node, BO.toVerse), Literal(33))

    def test_the_graph_passes_the_shapes_with_the_source_and_holds_no_text(self):
        kinds = build()
        kinds["source"] = Graph()
        add_source(kinds["source"], SOURCE)
        self.assertEqual(check(kinds), 0)
        everything = Graph()
        for part in kinds.values():
            everything += part
        self.assertEqual(unapproved_text(everything), [])

    def test_the_same_input_gives_the_same_files(self):
        out = []
        for _ in range(2):
            with tempfile.TemporaryDirectory() as folder:
                paths = write_shards(Path(folder), "tvtms", build())
                out.append({p.name: p.read_bytes() for p in paths})
        self.assertEqual(out[0], out[1])
        self.assertEqual(set(out[0]), {"alignment-0001.ttl", "passage-0001.ttl"})

    def test_no_alignment_writes_no_graph(self):
        kinds = build(section("Gen.2:1", FOUR, row("OneToOne", "Gen.2:1", "Gen.2:1", "Gen.2:1", "Gen.2:1")))
        self.assertEqual(sum(len(g) for g in kinds.values()), 0)


if __name__ == "__main__":
    unittest.main()
