"""TASK-062: search topics and their relevance arcs (FR-010, adr-008, adr-011, adr-014)."""

import unittest
from collections import defaultdict
from decimal import Decimal

from rdflib import RDF, Graph, Literal, URIRef
from topic_text import table

from bible_ontology.claims import add_source
from bible_ontology.convert import check
from bible_ontology.passage import BASE, BO
from bible_ontology.pins import Source
from bible_ontology.textguard import unapproved_text
from bible_ontology.topic_import import add_search_topics, search_topic_node
from bible_ontology.topic_scores import parse

SOURCE = Source("topic-scores", "OpenBible", "2026", "CC BY", "Credit", "https://example.org", "Changed.", ())


def passage(key: str) -> URIRef:
    return URIRef(f"{BASE}id/passage/{key}")


def build(*rows):
    kinds = defaultdict(Graph)
    add_search_topics(parse(table(*rows)), SOURCE, kinds)
    return kinds


class TopicTest(unittest.TestCase):
    def test_a_topic_is_a_search_topic_with_its_label_and_no_score(self):
        kinds = build(("10 commandments", "Exod.20.1-Exod.20.26", 7))
        node = search_topic_node("10 commandments")
        self.assertEqual(node, URIRef(f"{BASE}id/searchtopic/10%20commandments"))
        graph = kinds["searchtopic"]
        self.assertIn((node, RDF.type, BO.SearchTopic), graph)
        self.assertEqual(list(graph.objects(node, BO.labelEn)), [Literal("10 commandments")])
        self.assertEqual(set(graph.predicates(node, None)), {RDF.type, BO.labelEn})
        self.assertEqual(list(graph.objects(node, BO.score)), [])
        self.assertEqual(list(graph.objects(node, BO.sourceTag)), [])

    def test_a_row_is_a_relevance_arc_with_its_claim_and_score(self):
        kinds = build(("faith", "Gen.1.1", 7))
        node, there = search_topic_node("faith"), passage("GEN.1.1")
        graph = kinds["reference"]
        self.assertEqual(list(graph.objects(node, BO.relevantTo)), [there])
        (claim,) = graph.subjects(BO.claimObject, there)
        self.assertEqual(graph.value(claim, BO.score), Literal(Decimal(7)))
        self.assertEqual(graph.value(claim, BO.claimPredicate), BO.relevantTo)
        self.assertEqual(list(graph.objects(claim, BO.backedBy)), [there])

    def test_a_topic_with_several_rows_is_one_node(self):
        kinds = build(("faith", "Gen.1.1", 7), ("faith", "Gen.1.2", 3), ("hope", "Gen.1.1", 5))
        self.assertEqual(len(list(kinds["searchtopic"].subjects(RDF.type, BO.SearchTopic))), 2)
        self.assertEqual(len(list(kinds["reference"].subjects(BO.claimPredicate, BO.relevantTo))), 3)
        self.assertEqual(len(list(kinds["passage"].subjects(RDF.type, BO.Passage))), 2)

    def test_a_search_topic_is_never_a_nave_topic(self):
        kinds = build(("faith", "Gen.1.1", 7))
        self.assertEqual(list(kinds["searchtopic"].subjects(RDF.type, BO.Topic)), [])
        self.assertNotIn("/id/topic/", str(search_topic_node("faith")))

    def test_the_same_input_gives_the_same_graph(self):
        rows = (("faith", "Gen.1.1", 7), ("hope", "Exod.1.1-Exod.1.3", 44))
        one, two = build(*rows), build(*rows)
        for kind in one:
            self.assertEqual(
                sorted(one[kind].serialize(format="nt").splitlines()),
                sorted(two[kind].serialize(format="nt").splitlines()),
            )

    def test_the_arcs_pass_the_shapes_with_no_warning_and_the_text_guard(self):
        kinds = build(("faith", "Gen.1.1", 7), ("faith", "Exod.1.1-Exod.1.3", 2), ("a husband", "Gen.2.24", 80))
        source = Graph()
        add_source(source, SOURCE)
        part = {**kinds, "source": source}
        self.assertEqual(check(part), 0)
        for graph in part.values():
            self.assertEqual(unapproved_text(graph), [])


if __name__ == "__main__":
    unittest.main()
