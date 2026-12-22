"""TASK-044: Source nodes from the pins, and each arc as a shortcut triple plus its claim (adr-008, adr-010)."""

import unittest
from dataclasses import replace
from decimal import Decimal

from pyshacl import validate
from rdflib import RDF, Graph, Literal, Namespace
from shacl_helper import ONTOLOGY

from bible_ontology.claims import ClaimError, add_alignment, add_arc, add_source
from bible_ontology.passage import BO, chapters, ontology_books
from bible_ontology.pins import load_pins
from bible_ontology.textguard import unapproved_text
from bible_ontology.triples import add_passage

EX = Namespace("https://example.org/fixture/")
TIPNR = load_pins()["tipnr"]


class SourceTest(unittest.TestCase):
    def test_every_pinned_source_becomes_a_valid_node(self):
        data = Graph()
        for pin in load_pins().values():
            node = add_source(data, pin)
            self.assertEqual(str(node), f"https://gamug.github.io/bible-ontology/id/source/{pin.id}")
            self.assertEqual(data.value(node, BO.pinnedVersion), Literal(pin.version))
            self.assertEqual(data.value(node, BO.attribution), Literal(pin.attribution))
        rules = Graph().parse(ONTOLOGY / "shapes" / "provenance.ttl", format="turtle")
        conforms, _, report = validate(data, shacl_graph=rules, inference="none")
        self.assertTrue(conforms, report)
        self.assertEqual(unapproved_text(data), [])


class ArcTest(unittest.TestCase):
    def test_an_arc_is_its_shortcut_and_its_claim(self):
        data = Graph()
        claim = add_arc(data, TIPNR, EX.adam, BO.parentOf, EX.seth, backed_by=[], marker="a", descent_kind=None)
        self.assertIn((EX.adam, BO.parentOf, EX.seth), data)
        self.assertEqual(
            set(data.predicate_objects(claim)),
            {
                (RDF.type, BO.Claim),
                (BO.claimSubject, EX.adam),
                (BO.claimPredicate, BO.parentOf),
                (BO.claimObject, EX.seth),
                (BO.source, add_source(data, TIPNR)),
                (BO.noVerseInSource, Literal(True)),
                (BO.marker, Literal("a")),
            },
        )
        self.assertRegex(str(claim), r"^https://gamug\.github\.io/bible-ontology/id/claim/[0-9a-f]{64}$")

    def test_the_claim_iri_follows_source_kind_subject_object_and_version(self):
        def iri(source=TIPNR, subject=EX.a, predicate=BO.parentOf, obj=EX.b):
            return add_arc(Graph(), source, subject, predicate, obj, backed_by=[])

        self.assertEqual(iri(), iri())
        others = [
            iri(source=replace(TIPNR, id="other")),
            iri(source=replace(TIPNR, version="2")),
            iri(subject=EX.c),
            iri(predicate=BO.childOf),
            iri(obj=EX.c),
            iri(subject=EX.b, obj=EX.a),
        ]
        self.assertEqual(len({iri(), *others}), 7)

    def test_the_same_claim_twice_is_one_claim(self):
        data = Graph()
        first = add_arc(data, TIPNR, EX.a, BO.siblingOf, EX.b, backed_by=[EX.p, EX.q])
        size = len(data)
        self.assertEqual(add_arc(data, TIPNR, EX.a, BO.siblingOf, EX.b, backed_by=[EX.q, EX.p]), first)
        self.assertEqual(len(data), size)

    def test_two_different_claims_with_one_iri_are_an_error(self):
        data = Graph()
        add_arc(data, TIPNR, EX.a, BO.parentOf, EX.b, backed_by=[EX.p], marker="d")
        before = set(data)
        for change in ({"marker": "a"}, {"marker": None}, {"backed_by": []}, {"backed_by": [EX.p, EX.q]}):
            with self.subTest(change=change), self.assertRaises(ClaimError):
                add_arc(data, TIPNR, EX.a, BO.parentOf, EX.b, **{"backed_by": [EX.p], "marker": "d", **change})
        self.assertEqual(set(data), before)

    def test_values_that_are_not_what_the_source_gave_are_rejected(self):
        for label, arguments in {
            "literal object": {"obj": Literal("x")},
            "float score": {"score": 1.5},
            "text votes": {"votes": "12"},
            "boolean votes": {"votes": True},
        }.items():
            obj = arguments.pop("obj", EX.b)
            with self.subTest(label), self.assertRaises(ClaimError):
                add_arc(Graph(), TIPNR, EX.a, BO.parentOf, obj, backed_by=[], **arguments)

    def test_only_iris_are_joined_and_nothing_is_half_written(self):
        for label, change in {
            "text predicate": {"predicate": "parentOf"},
            "literal subject": {"subject": Literal("x")},
            "text passage": {"backed_by": ["x"]},
            "a passage, not a list": {"backed_by": EX.p},
            "literal passage": {"backed_by": [EX.p, Literal("x")]},
        }.items():
            data = Graph()
            arguments = {"subject": EX.a, "predicate": BO.parentOf, "obj": EX.b, "backed_by": [], **change}
            with self.subTest(label):
                with self.assertRaises(ClaimError):
                    add_arc(data, TIPNR, **arguments)
                self.assertEqual(len(data), 0)

    def test_the_output_passes_the_core_shapes(self):
        data = Graph()
        add_source(data, TIPNR)  # claims only point to it; a shard is read with the Source file
        add_source(data, load_pins()["tvtms"])
        books = ontology_books()
        verse = add_passage(data, chapters(books.by_usfm("GEN"), 4))
        other = add_passage(data, chapters(books.by_usfm("GEN"), 5))
        data.add((EX.adam, RDF.type, BO.Person))
        data.add((EX.seth, RDF.type, BO.Person))
        add_arc(data, TIPNR, EX.adam, BO.parentOf, EX.seth, backed_by=[verse], marker="d", descent_kind="adopted")
        add_arc(data, TIPNR, verse, BO.crossReference, other, backed_by=[verse], votes=12)
        add_alignment(data, load_pins()["tvtms"], other, verse, object_numbering="hebrew")
        self.assertIn((None, RDF.type, BO.AlignmentClaim), data)
        topic = EX.search
        data.add((topic, RDF.type, BO.SearchTopic))
        score = Decimal("1.50")
        claim = add_arc(data, TIPNR, topic, BO.relevantTo, verse, backed_by=[verse], score=score)
        self.assertEqual(str(data.value(claim, BO.score)), "1.50")
        self.assertEqual(unapproved_text(data), [])
        for path in sorted(ONTOLOGY.glob("*.ttl")):
            data.parse(path, format="turtle")
        rules = Graph().parse(ONTOLOGY / "shapes" / "core.ttl", format="turtle")
        conforms, _, report = validate(data, shacl_graph=rules, inference="none")
        self.assertTrue(conforms, report)


if __name__ == "__main__":
    unittest.main()
