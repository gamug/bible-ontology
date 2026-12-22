"""TASK-059: the cross-reference arcs between passages (FR-009, adr-008, adr-011)."""

import unittest
from collections import defaultdict

from openbible_text import table
from rdflib import RDF, Graph, Literal, URIRef

from bible_ontology.claims import add_source
from bible_ontology.convert import check
from bible_ontology.openbible import parse
from bible_ontology.openbible_import import add_cross_references
from bible_ontology.passage import BASE, BO
from bible_ontology.pins import Source
from bible_ontology.textguard import unapproved_text

SOURCE = Source("cross-references", "OpenBible", "2026", "CC BY", "Credit", "https://example.org", "Changed.", ())


def passage(key: str) -> URIRef:
    return URIRef(f"{BASE}id/passage/{key}")


def build(*rows):
    kinds = defaultdict(Graph)
    add_cross_references(parse(table(*rows)), SOURCE, kinds)
    return kinds


class ArcTest(unittest.TestCase):
    def test_a_row_is_a_cross_reference_arc_with_its_claim_and_votes(self):
        kinds = build(("Gen.1.1", "Exod.3.4", 12))
        here, there = passage("GEN.1.1"), passage("EXO.3.4")
        graph = kinds["reference"]
        self.assertEqual(list(graph.objects(here, BO.crossReference)), [there])
        (claim,) = graph.subjects(BO.claimObject, there)
        self.assertEqual(graph.value(claim, BO.votes), Literal(12))
        self.assertEqual(graph.value(claim, BO.claimPredicate), BO.crossReference)
        self.assertEqual(list(graph.objects(claim, BO.backedBy)), [here])

    def test_a_range_target_keeps_its_from_and_to_bounds(self):
        kinds = build(("Gen.1.1", "Gen.1.30-Gen.2.4", 11))
        node = passage("GEN.1.30-GEN.2.4")
        self.assertIn((node, RDF.type, BO.Passage), kinds["passage"])
        self.assertEqual(kinds["passage"].value(node, BO.toChapter), Literal(2))
        self.assertEqual(kinds["passage"].value(node, BO.toVerse), Literal(4))

    def test_a_passage_is_written_once_however_many_rows_name_it(self):
        kinds = build(("Gen.1.1", "Gen.1.2", 20), ("Gen.1.1", "Gen.1.3", 30), ("Gen.1.2", "Gen.1.3", 10))
        self.assertEqual(len(list(kinds["passage"].subjects(RDF.type, BO.Passage))), 3)
        self.assertEqual(len(list(kinds["reference"].subjects(BO.claimPredicate, BO.crossReference))), 3)

    def test_no_arc_comes_from_a_row_under_the_threshold(self):
        self.assertEqual(len(build(("Gen.1.1", "Gen.1.2", 9))["reference"]), 0)

    def test_the_same_input_gives_the_same_graph(self):
        rows = (("Gen.1.1", "Gen.1.2", 20), ("Gen.1.5", "Exod.1.1-Exod.1.3", 44))
        one, two = build(*rows), build(*rows)
        for kind in one:
            self.assertEqual(
                sorted(one[kind].serialize(format="nt").splitlines()),
                sorted(two[kind].serialize(format="nt").splitlines()),
            )

    def test_the_arcs_pass_the_shapes_with_no_warning_and_the_text_guard(self):
        kinds = build(("Gen.1.1", "Exod.3.4", 12), ("Gen.1.1", "Gen.1.30-Gen.2.4", 11))
        source = Graph()
        add_source(source, SOURCE)
        part = {**kinds, "source": source}
        self.assertEqual(check(part), 0)
        for graph in part.values():
            self.assertEqual(unapproved_text(graph), [])


if __name__ == "__main__":
    unittest.main()
