"""TASK-055: the see-also arcs between Nave's topics (FR-008, adr-008, adr-021)."""

import unittest
from collections import defaultdict

from nave_text import document, lines
from rdflib import RDF, Graph, Literal

from bible_ontology.claims import ClaimError, add_source, add_unresolved
from bible_ontology.convert import check
from bible_ontology.nave import parse
from bible_ontology.nave_import import add_see_also, add_topics, topic_node
from bible_ontology.passage import BO
from bible_ontology.pins import Source
from bible_ontology.textguard import unapproved_text

SOURCE = Source("nave", "Nave", "abc123", "CC BY 4.0", "Credit", "https://example.org", "Changed.", ())


def build(*entries):
    parsed = parse(document(*entries))
    kinds = defaultdict(Graph)
    add_topics(parsed, SOURCE, kinds)
    problems = add_see_also(parsed, SOURCE, kinds)
    return kinds, problems


class SeeAlsoTest(unittest.TestCase):
    def test_a_pointer_to_a_heading_is_an_arc_from_the_topic_above_it(self):
        kinds, problems = build(("ABARIM", "-See NEBO"), ("NEBO", "-A mountain"))
        graph = kinds["see"]
        self.assertEqual(problems, [])
        self.assertEqual(list(graph.objects(topic_node("ABARIM", 0), BO.seeAlso)), [topic_node("NEBO", 0)])
        (claim,) = graph.subjects(BO.claimObject, topic_node("NEBO", 0))
        self.assertEqual(graph.value(claim, BO.noVerseInSource), Literal(True))
        self.assertIsNone(graph.value(claim, BO.unresolvedTarget))

    def test_a_pointer_under_a_line_starts_at_that_line(self):
        kinds, _ = build(("FORGIVENESS", lines("-OF SINS", "     -See SIN")), ("SIN", "-A"))
        self.assertEqual(list(kinds["see"].objects(topic_node("FORGIVENESS", 1), BO.seeAlso)), [topic_node("SIN", 0)])

    def test_case_and_spaces_do_not_matter_and_also_is_the_same(self):
        kinds, _ = build(("A", lines("-See also  b ")), ("B", "-x"))
        self.assertEqual(list(kinds["see"].objects(topic_node("A", 0), BO.seeAlso)), [topic_node("B", 0)])

    def test_a_target_that_matches_no_heading_keeps_its_text_and_has_no_arc(self):
        kinds, problems = build(("A", "-See SIN, FORGIVENESS OF"), ("SIN", "-x"))
        graph = kinds["see"]
        self.assertEqual(problems, [])
        self.assertEqual(list(graph.triples((None, BO.seeAlso, None))), [])
        (claim,) = graph.subjects(RDF.type, BO.Claim)
        self.assertEqual(graph.value(claim, BO.unresolvedTarget), Literal("SIN, FORGIVENESS OF"))
        self.assertEqual(graph.value(claim, BO.claimSubject), topic_node("A", 0))
        self.assertEqual(graph.value(claim, BO.claimPredicate), BO.seeAlso)
        self.assertIsNone(graph.value(claim, BO.claimObject))
        self.assertEqual(graph.value(claim, BO.noVerseInSource), Literal(True))

    def test_the_same_pointer_twice_is_one_arc(self):
        kinds, _ = build(("A", lines("-See B", "-See B")), ("B", "-x"))
        self.assertEqual(len(list(kinds["see"].subjects(RDF.type, BO.Claim))), 1)

    def test_pointers_pass_the_shapes_with_one_warning_for_each_unresolved_target_and_the_text_guard(self):
        kinds, _ = build(("A", lines("-See B", "-See nowhere")), ("B", "-x"))
        source = Graph()
        add_source(source, SOURCE)
        part = {"topic": kinds["topic"], "see": kinds["see"], "source": source}
        self.assertEqual(check(part), 1)
        for graph in part.values():
            self.assertEqual(unapproved_text(graph), [])


class UnresolvedClaimTest(unittest.TestCase):
    def test_blank_text_and_a_plain_string_subject_are_refused(self):
        graph = Graph()
        with self.assertRaises(ClaimError):
            add_unresolved(graph, SOURCE, topic_node("A", 0), BO.seeAlso, "  ")
        with self.assertRaises(ClaimError):
            add_unresolved(graph, SOURCE, "A", BO.seeAlso, "x")  # type: ignore[arg-type]
        self.assertEqual(len(graph), 0)


if __name__ == "__main__":
    unittest.main()
