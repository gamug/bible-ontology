"""TASK-076: an alignment claim joins an English-numbered passage to the same text in another numbering (adr-024)."""

import unittest
from dataclasses import replace

from pyshacl import validate
from rdflib import RDF, Graph, Literal, Namespace
from shacl_helper import ONTOLOGY

from bible_ontology.claims import ClaimError, add_alignment, add_arc, add_source
from bible_ontology.passage import BO, chapters, ontology_books
from bible_ontology.pins import load_pins
from bible_ontology.textguard import unapproved_text
from bible_ontology.triples import add_passage

EX = Namespace("https://example.org/fixture/")
TVTMS = load_pins()["tvtms"]


def align(graph=None, english=EX.english, other=EX.other, numbering="hebrew", source=TVTMS):
    graph = Graph() if graph is None else graph
    return graph, add_alignment(graph, source, english, other, object_numbering=numbering)


class AlignmentClaimTest(unittest.TestCase):
    def test_an_alignment_is_its_shortcut_and_one_claim_with_both_numberings(self):
        graph, claim = align()
        self.assertIn((EX.english, BO.alignsTo, EX.other), graph)
        self.assertEqual(
            set(graph.predicate_objects(claim)),
            {
                (RDF.type, BO.AlignmentClaim),
                (BO.claimSubject, EX.english),
                (BO.claimPredicate, BO.alignsTo),
                (BO.claimObject, EX.other),
                (BO.source, add_source(Graph(), TVTMS)),
                (BO.subjectNumbering, Literal("english")),
                (BO.objectNumbering, Literal("hebrew")),
                (BO.backedBy, EX.english),
                (BO.backedBy, EX.other),
            },
        )
        self.assertRegex(str(claim), r"^https://gamug\.github\.io/bible-ontology/id/claim/[0-9a-f]{64}$")

    def test_the_same_passages_in_two_traditions_are_two_claims_and_the_same_input_is_one(self):
        graph, hebrew = align()
        _, again = align(graph)
        _, latin = align(graph, numbering="latin")
        _, other_source = align(source=replace(TVTMS, version="another"))
        self.assertEqual(hebrew, again)
        self.assertEqual(len({hebrew, latin, other_source}), 3)
        self.assertEqual(len(list(graph.triples((hebrew, None, None)))), 9)

    def test_what_is_not_an_alignment_is_refused(self):
        for label, kwargs in {
            "english as the other end": {"numbering": "english"},
            "unknown numbering": {"numbering": "slavonic"},
            "capitalised numbering": {"numbering": "Hebrew"},
            "text passage": {"other": "Gen.32:2"},
            "text english passage": {"english": "Gen.32:1"},
            "literal passage": {"other": Literal("x")},
        }.items():
            with self.subTest(label):
                graph = Graph()
                with self.assertRaises(ClaimError):
                    align(graph, **kwargs)
                self.assertEqual(len(graph), 0)

    def test_an_alignment_cannot_be_written_as_a_plain_arc(self):
        graph = Graph()
        with self.assertRaises(ClaimError):
            add_arc(graph, TVTMS, EX.english, BO.alignsTo, EX.other, backed_by=[EX.english])
        self.assertEqual(len(graph), 0)

    def test_the_claim_passes_the_shapes_and_holds_no_text(self):
        graph = Graph()
        add_source(graph, TVTMS)
        books = ontology_books()
        english = add_passage(graph, chapters(books.by_usfm("GEN"), 32))
        other = add_passage(graph, chapters(books.by_usfm("GEN"), 33))
        for numbering in ("hebrew", "latin", "greek"):
            add_alignment(graph, TVTMS, english, other, object_numbering=numbering)
        data, rules = Graph(), Graph()
        for path in sorted(ONTOLOGY.glob("*.ttl")):
            data.parse(path, format="turtle")
        for path in sorted((ONTOLOGY / "shapes").glob("*.ttl")):
            rules.parse(path, format="turtle")
        conforms, _, report = validate(data + graph, shacl_graph=rules, inference="none")
        self.assertTrue(conforms, report)
        self.assertEqual(unapproved_text(graph), [])


if __name__ == "__main__":
    unittest.main()
