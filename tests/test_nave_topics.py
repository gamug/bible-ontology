"""TASK-053: topics and their nesting from the Nave's lines (FR-008, adr-008, adr-011)."""

import unittest
from collections import defaultdict

from nave_text import document, lines
from rdflib import RDF, Graph, Literal, URIRef

from bible_ontology.claims import add_source
from bible_ontology.convert import check
from bible_ontology.nave import parse
from bible_ontology.nave_import import add_topics, topic_node
from bible_ontology.passage import BASE, BO
from bible_ontology.pins import Source
from bible_ontology.textguard import unapproved_text

SOURCE = Source("nave", "Nave", "abc123", "CC BY 4.0", "Credit", "https://example.org", "Changed.", ())
INT = "http://www.w3.org/2001/XMLSchema#integer"


def build(*entries):
    parsed = parse(document(*entries))
    kinds = defaultdict(Graph)
    problems = add_topics(parsed, SOURCE, kinds)
    return kinds, problems


def depth(graph: Graph, node: URIRef) -> int:
    return int(graph.value(node, BO.depth))


class TopicTest(unittest.TestCase):
    def test_a_heading_and_its_lines_become_topics_with_tag_label_and_depth(self):
        kinds, problems = build(("ZORIN", lines("-OF KINDS GEN 1:1", "     -Small GEN 2:2")))
        graph = kinds["topic"]
        self.assertEqual(problems, [])
        self.assertEqual(
            {str(t) for t in graph.subjects(RDF.type, BO.Topic)},
            {f"{BASE}id/topic/ZORIN", f"{BASE}id/topic/ZORIN%231", f"{BASE}id/topic/ZORIN%232"},
        )
        top, kind, small = topic_node("ZORIN", 0), topic_node("ZORIN", 1), topic_node("ZORIN", 2)
        self.assertEqual(graph.value(top, BO.sourceTag), Literal("ZORIN"))
        self.assertEqual(graph.value(kind, BO.sourceTag), Literal("ZORIN#1"))
        self.assertEqual(graph.value(small, BO.labelEn), Literal("Small"))
        self.assertEqual([depth(graph, n) for n in (top, kind, small)], [1, 2, 3])
        self.assertEqual(graph.value(kind, BO.depth).datatype, URIRef(INT))

    def test_a_subtopic_has_one_parent_arc_with_a_claim_and_no_verse(self):
        kinds, _ = build(("ZORIN", lines("-A GEN 1:1", "     -B GEN 2:2")))
        graph = kinds["topic"]
        child, parent = topic_node("ZORIN", 2), topic_node("ZORIN", 1)
        self.assertEqual(list(graph.objects(child, BO.parentTopic)), [parent])
        self.assertEqual(list(graph.objects(topic_node("ZORIN", 1), BO.parentTopic)), [topic_node("ZORIN", 0)])
        self.assertEqual(list(graph.objects(topic_node("ZORIN", 0), BO.parentTopic)), [])
        claims = list(graph.subjects(BO.claimSubject, child))
        self.assertEqual(len(claims), 1)
        self.assertEqual(graph.value(claims[0], BO.claimObject), parent)
        self.assertEqual(graph.value(claims[0], BO.noVerseInSource), Literal(True))

    def test_a_line_that_only_points_elsewhere_is_no_topic(self):
        kinds, _ = build(("ZORIN", lines("-OF KINDS", "     -See ENEMY")))
        graph = kinds["topic"]
        self.assertEqual(len(list(graph.subjects(RDF.type, BO.Topic))), 2)

    def test_a_topic_under_a_pointer_line_takes_the_nearest_topic_as_its_parent(self):
        kinds, _ = build(("ZORIN", lines("-LISTS OF", "     -See under words", "          -Real GEN 1:1")))
        graph = kinds["topic"]
        real = topic_node("ZORIN", 3)
        self.assertEqual(list(graph.objects(real, BO.parentTopic)), [topic_node("ZORIN", 1)])
        self.assertEqual(depth(graph, real), 3)

    def test_a_line_with_nothing_on_it_is_reported_and_not_written(self):
        kinds, problems = build(("ZORIN", lines("-A GEN 1:1", "-")))
        self.assertEqual(len(list(kinds["topic"].subjects(RDF.type, BO.Topic))), 2)
        (problem,) = problems
        self.assertEqual((problem.line, problem.tag), (1, "ZORIN"))
        self.assertEqual(problem.reason, "line not imported: it has no text, no reference and no pointer")

    def test_a_heading_that_repeats_is_reported_and_not_merged(self):
        kinds, problems = build(("ZORIN", "-A GEN 1:1"), ("ZORIN", "-Other GEN 2:2"))
        graph = kinds["topic"]
        self.assertEqual(graph.value(topic_node("ZORIN", 1), BO.labelEn), Literal("A"))
        self.assertEqual(len(list(graph.subjects(RDF.type, BO.Topic))), 2)
        (problem,) = problems
        self.assertEqual((problem.line, problem.tag), (2, "ZORIN"))
        self.assertEqual(problem.reason, "heading not imported: an earlier row has the same heading")

    def test_the_same_input_gives_the_same_nodes(self):
        first, _ = build(("ZORIN", lines("-A GEN 1:1")), ("BEL", "-B GEN 2:2"))
        second, _ = build(("ZORIN", lines("-A GEN 1:1")), ("BEL", "-B GEN 2:2"))
        self.assertEqual(set(first["topic"]), set(second["topic"]))

    def test_topics_pass_the_shapes_with_no_warning_and_the_text_guard(self):
        kinds, _ = build(("ZORIN", lines("-A GEN 1:1", "     -B GEN 2:2")), ("BEL", "-C"))
        source = Graph()
        add_source(source, SOURCE)
        part = {"topic": kinds["topic"], "source": source}
        self.assertEqual(check(part), 0)
        for graph in part.values():
            self.assertEqual(unapproved_text(graph), [])


if __name__ == "__main__":
    unittest.main()
