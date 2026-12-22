"""TASK-054: the verses and chapters filed under each Nave's topic (FR-008, adr-008)."""

import unittest
from collections import defaultdict

from nave_text import document, lines
from rdflib import RDF, Graph, Literal, URIRef

from bible_ontology.claims import add_source
from bible_ontology.convert import check
from bible_ontology.nave import parse
from bible_ontology.nave_import import add_references, add_topics, topic_node
from bible_ontology.passage import BASE, BO
from bible_ontology.pins import Source
from bible_ontology.textguard import unapproved_text

SOURCE = Source("nave", "Nave", "abc123", "CC BY 4.0", "Credit", "https://example.org", "Changed.", ())


def passage(key: str) -> URIRef:
    return URIRef(f"{BASE}id/passage/{key}")


def build(*entries):
    parsed = parse(document(*entries))
    kinds = defaultdict(Graph)
    add_topics(parsed, SOURCE, kinds)
    problems = add_references(parsed, SOURCE, kinds)
    return kinds, problems


def arcs(kinds, topic: URIRef) -> set[URIRef]:
    return set(kinds["reference"].objects(topic, BO.topicPassage))


class ReferenceTest(unittest.TestCase):
    def test_a_verse_is_an_arc_backed_by_itself(self):
        kinds, problems = build(("ZORIN", "-A GEN 1:2"))
        node = passage("GEN.1.2")
        self.assertEqual(problems, [])
        self.assertEqual(arcs(kinds, topic_node("ZORIN", 1)), {node})
        self.assertIn((node, RDF.type, BO.Passage), kinds["passage"])
        graph = kinds["reference"]
        (claim,) = graph.subjects(BO.claimObject, node)
        self.assertEqual(list(graph.objects(claim, BO.backedBy)), [node])

    def test_a_list_and_a_range_are_one_arc_each(self):
        kinds, _ = build(("ZORIN", "-A GEN 1:2,4-6"))
        self.assertEqual(arcs(kinds, topic_node("ZORIN", 1)), {passage("GEN.1.2"), passage("GEN.1.4-GEN.1.6")})

    def test_a_whole_chapter_is_a_whole_chapter_passage(self):
        kinds, _ = build(("ZORIN", "-A NUM 17"))
        node = passage("NUM.17")
        self.assertEqual(arcs(kinds, topic_node("ZORIN", 1)), {node})
        self.assertEqual(kinds["passage"].value(node, BO.wholeChapter), Literal(True))

    def test_the_lines_of_a_topic_keep_their_own_arcs_and_a_passage_is_written_once(self):
        kinds, _ = build(("ZORIN", lines("-A GEN 1:2", "     -B GEN 1:2; EXO 3")))
        self.assertEqual(arcs(kinds, topic_node("ZORIN", 1)), {passage("GEN.1.2")})
        self.assertEqual(arcs(kinds, topic_node("ZORIN", 2)), {passage("GEN.1.2"), passage("EXO.3")})
        self.assertEqual(len(list(kinds["passage"].subjects(RDF.type, BO.Passage))), 2)

    def test_a_repeated_heading_adds_no_arcs_to_the_first_one(self):
        kinds, _ = build(("ZORIN", "-A GEN 1:2"), ("ZORIN", "-A EXO 3:4"))
        self.assertEqual(arcs(kinds, topic_node("ZORIN", 1)), {passage("GEN.1.2")})

    def test_a_verse_named_twice_on_one_line_is_one_arc_and_the_second_is_listed(self):
        kinds, problems = build(("ZORIN", "-A GEN 1:2; GEN 1:2"))
        (problem,) = problems
        self.assertEqual(problem.reason, "reference not imported: the same topic already has this passage")
        self.assertEqual(len(list(kinds["reference"].subjects(BO.claimPredicate, BO.topicPassage))), 1)

    def test_a_passage_that_cannot_exist_is_reported_and_not_written(self):
        kinds, problems = build(("ZORIN", "-A GEN 3:5-2; GEN 1:1"))
        self.assertEqual(arcs(kinds, topic_node("ZORIN", 1)), {passage("GEN.1.1")})
        (problem,) = problems
        self.assertEqual((problem.line, problem.tag), (1, "ZORIN"))
        self.assertTrue(problem.reason.startswith("passage not written: "), problem.reason)
        self.assertEqual(problem.text, "GEN 3:5-2")

    def test_references_pass_the_shapes_with_no_warning_and_the_text_guard(self):
        kinds, _ = build(("ZORIN", lines("-A GEN 1:2,4-6", "     -B NUM 17")))
        source = Graph()
        add_source(source, SOURCE)
        part = {**kinds, "source": source}
        self.assertEqual(check(part), 0)
        for graph in part.values():
            self.assertEqual(unapproved_text(graph), [])


class EmptyLineTest(unittest.TestCase):
    def test_a_line_with_references_and_no_text_is_reported_for_what_it_is(self):
        parsed = parse(document(("ZORIN", "-GEN 1:2")))
        problems = add_topics(parsed, SOURCE, defaultdict(Graph))
        (problem,) = problems
        self.assertEqual(problem.reason, "line not imported: it has references but no text")


if __name__ == "__main__":
    unittest.main()
