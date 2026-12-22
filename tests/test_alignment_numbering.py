"""TASK-075: an alignment claim says which numbering each end is in (adr-024)."""

import unittest

from pyshacl import validate
from rdflib import OWL, RDF, RDFS, Graph, Literal, Namespace
from shacl_helper import ONTOLOGY

BO = Namespace("https://gamug.github.io/bible-ontology/ns#")
BOOK = Namespace("https://gamug.github.io/bible-ontology/id/book/")
SOURCE = Namespace("https://gamug.github.io/bible-ontology/id/source/")
EX = Namespace("https://example.org/fixture/")


def claim(subject_numbering=("english",), object_numbering=("hebrew",)):
    """An alignment of two invented passages; a tuple holds every value the claim states."""
    graph = Graph()
    graph.add((SOURCE.tvtms, RDF.type, BO.Source))
    for name, value in (
        ("sourceName", "TVTMS"),
        ("pinnedVersion", "x"),
        ("licence", "CC BY 4.0"),
        ("attribution", "a"),
        ("sourceUrl", "https://example.org"),
        ("changeNote", "n"),
    ):
        graph.add((SOURCE.tvtms, BO[name], Literal(value)))
    graph.add((BOOK.GEN, RDF.type, BO.Book))
    for passage, verse in ((EX.english, 1), (EX.hebrew, 2)):
        graph.add((passage, RDF.type, BO.Passage))
        graph.add((passage, BO.book, BOOK.GEN))
        for name, value in (("fromChapter", 32), ("toChapter", 32), ("fromVerse", verse), ("toVerse", verse)):
            graph.add((passage, BO[name], Literal(value)))
        for name in ("fromOrdinal", "toOrdinal"):
            graph.add((passage, BO[name], Literal(1032000 + verse)))
        graph.add((passage, BO.wholeChapter, Literal(False)))
    graph.add((EX.english, BO.alignsTo, EX.hebrew))
    graph.add((EX.hebrew, BO.alignsTo, EX.english))
    node = EX.claim
    graph.add((node, RDF.type, BO.AlignmentClaim))
    graph.add((node, BO.claimSubject, EX.english))
    graph.add((node, BO.claimObject, EX.hebrew))
    graph.add((node, BO.claimPredicate, BO.alignsTo))
    graph.add((node, BO.source, SOURCE.tvtms))
    graph.add((node, BO.backedBy, EX.english))
    graph.add((node, BO.backedBy, EX.hebrew))
    for value in subject_numbering:
        graph.add((node, BO.subjectNumbering, Literal(value)))
    for value in object_numbering:
        graph.add((node, BO.objectNumbering, Literal(value)))
    return graph


def check(graph):
    data, rules = Graph(), Graph()
    for path in sorted(ONTOLOGY.glob("*.ttl")):
        data.parse(path, format="turtle")
    for path in sorted((ONTOLOGY / "shapes").glob("*.ttl")):
        rules.parse(path, format="turtle")
    conforms, _, report = validate(data + graph, shacl_graph=rules, inference="none")
    return conforms, report


class AlignmentNumberingTest(unittest.TestCase):
    def test_the_ontology_declares_both_properties_on_the_alignment_claim(self):
        ontology = Graph().parse(ONTOLOGY / "passage.ttl", format="turtle")
        for name in ("subjectNumbering", "objectNumbering"):
            with self.subTest(name):
                self.assertIn((BO[name], RDF.type, OWL.DatatypeProperty), ontology)
                self.assertIn((BO[name], RDF.type, OWL.FunctionalProperty), ontology)
                self.assertIn((BO[name], RDFS.domain, BO.AlignmentClaim), ontology)

    def test_each_numbering_of_the_four_traditions_conforms(self):
        for value in ("english", "hebrew", "latin", "greek"):
            with self.subTest(value):
                conforms, report = check(claim(object_numbering=(value,)))
                self.assertTrue(conforms, report)

    def test_a_claim_without_a_numbering_is_a_violation(self):
        for label, change in {
            "no subject numbering": {"subject_numbering": ()},
            "no object numbering": {"object_numbering": ()},
            "two subject numberings": {"subject_numbering": ("english", "hebrew")},
            "two object numberings": {"object_numbering": ("hebrew", "greek")},
            "unknown numbering": {"object_numbering": ("slavonic",)},
            "a number": {"object_numbering": (3,)},
        }.items():
            with self.subTest(label):
                conforms, _ = check(claim(**change))
                self.assertFalse(conforms)


if __name__ == "__main__":
    unittest.main()
