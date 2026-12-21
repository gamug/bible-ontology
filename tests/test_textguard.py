"""TASK-040: no string literal outside the approved text properties (AC-FR005-01)."""

import unittest

import rdflib
from rdflib import OWL, RDF, RDFS, Graph, Literal, URIRef
from shacl_helper import FIXTURES, ONTOLOGY

from bible_ontology.passage import BASE, BO, chapters, ontology_books
from bible_ontology.textguard import APPROVED, unapproved_text
from bible_ontology.triples import passage_turtle

VERSE = "invented words standing in for a verse"
NODE = URIRef(f"{BASE}id/passage/GEN.1")
BOOK = URIRef(f"{BASE}id/book/GEN")


def found(subject, predicate, value) -> list:
    graph = Graph()
    graph.add((subject, predicate, value))
    return unapproved_text(graph)


def ontology() -> Graph:
    graph = Graph()
    for path in sorted(ONTOLOGY.glob("*.ttl")):
        graph.parse(path, format="turtle")
    return graph


class TextGuardTest(unittest.TestCase):
    def test_the_list_is_the_string_properties_of_the_ontology(self):
        declared = {
            s for s in ontology().subjects(RDFS.range, rdflib.XSD.string) if (s, RDF.type, OWL.DatatypeProperty)
        }
        self.assertEqual(set(APPROVED), declared)
        self.assertTrue(all(reason.strip() for reason in APPROVED.values()))

    def test_the_project_graphs_pass(self):
        complete = Graph().parse(FIXTURES / "all" / "conforming.ttl", format="turtle")
        books = ontology_books()
        passages = Graph().parse(data=passage_turtle([chapters(books.by_usfm("GEN"), 1)]), format="turtle")
        self.assertEqual(unapproved_text(ontology(), vocabulary=True), [])
        for name, graph in (("complete", complete), ("passages", passages)):
            with self.subTest(graph=name):
                self.assertEqual(unapproved_text(graph), [])

    def test_other_text_is_reported_without_repeating_it(self):
        for predicate, value in (
            (BO.verseText, Literal(VERSE)),
            (BO.verseText, Literal(VERSE, lang="en")),
            (BO.fromVerse, Literal(VERSE)),
            (BO.fromVerse, Literal(VERSE, datatype=rdflib.XSD.string)),
            (BO.fromVerse, Literal(VERSE, datatype=rdflib.XSD.integer)),
            (BO.wholeChapter, Literal(VERSE, datatype=rdflib.XSD.boolean)),
            (BO.score, Literal(VERSE, datatype=rdflib.XSD.decimal)),
            (BO.generated, Literal(VERSE, datatype=rdflib.XSD.date)),
            (BO.verseText, Literal(VERSE, datatype=rdflib.XSD.token)),
            (RDFS.label, Literal(VERSE)),
            (RDFS.comment, Literal(VERSE)),
        ):
            with self.subTest(predicate=predicate, datatype=value.datatype, language=value.language):
                self.assertEqual(found(NODE, predicate, value), [(NODE, predicate)])

    def test_typed_values_and_iris_are_not_text(self):
        for value in (Literal(1), Literal(True), Literal("1.5", datatype=rdflib.XSD.decimal), BOOK):
            with self.subTest(value=value):
                self.assertEqual(found(NODE, BO.fromVerse, value), [])

    def test_only_the_vocabulary_describes_itself(self):
        for subject, predicate in ((BO.Passage, RDFS.comment), (BO.invented, RDFS.label), (BOOK, RDFS.label)):
            graph = Graph()
            graph.add((subject, predicate, Literal(VERSE)))
            with self.subTest(subject=subject, predicate=predicate):
                self.assertEqual(unapproved_text(graph), [(subject, predicate)])
                self.assertEqual(unapproved_text(graph, vocabulary=True), [])

    def test_the_vocabulary_has_no_other_text(self):
        graph = Graph()
        graph.add((BO.Passage, BO.verseText, Literal(VERSE)))
        self.assertEqual(unapproved_text(graph, vocabulary=True), [(BO.Passage, BO.verseText)])


if __name__ == "__main__":
    unittest.main()
