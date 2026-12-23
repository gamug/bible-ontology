"""TASK-101: a place-match claim links a geocoded place id to a TIPNR place and is never identity (adr-030)."""

import unittest
from dataclasses import replace

from pyshacl import validate
from rdflib import OWL, RDF, SKOS, Graph, Literal, Namespace, URIRef
from shacl_helper import ONTOLOGY

from bible_ontology.claims import ClaimError, add_place_match, add_source, add_suggested_place_match
from bible_ontology.passage import BASE, BO
from bible_ontology.pins import load_pins

EX = Namespace("https://example.org/fixture/")
SOURCE = load_pins()["name-match"]  # any pinned source stands in; the real one is added with the converter
PLACE_ID = "a0001zz"  # an invented id
NODE = URIRef(f"{BASE}id/geocoded-place/{PLACE_ID}")


def plain(graph=None, place_id=PLACE_ID, target=EX.place, source=SOURCE):
    graph = Graph() if graph is None else graph
    return graph, add_place_match(graph, source, place_id, target)


def suggested(graph=None, place_id=PLACE_ID, target=EX.place, source=SOURCE, **kwargs):
    graph = Graph() if graph is None else graph
    given = {"candidate_count": 2, "model": "model-x", "date": "2026-12-22", "reason": "The verses fit one."}
    return graph, add_suggested_place_match(graph, source, place_id, target, **{**given, **kwargs})


class PlaceMatchClaimTest(unittest.TestCase):
    def test_a_name_match_is_one_claim_with_the_place_node_id_target_and_no_verse(self):
        graph, claim = plain()
        self.assertEqual(
            set(graph.predicate_objects(claim)),
            {
                (RDF.type, BO.PlaceMatch),
                (BO.claimSubject, NODE),
                (BO.geocodedPlaceId, Literal(PLACE_ID)),
                (BO.placeMatchTarget, EX.place),
                (BO.source, add_source(Graph(), SOURCE)),
                (BO.method, Literal("name-match")),
                (BO.ambiguous, Literal(False)),
                (BO.candidateCount, Literal(1)),
                (BO.noVerseInSource, Literal(True)),
            },
        )
        self.assertRegex(str(claim), r"^https://gamug\.github\.io/bible-ontology/id/claim/[0-9a-f]{64}$")

    def test_a_suggestion_carries_the_model_the_date_and_the_reason(self):
        graph, claim = suggested(candidate_count=3)
        self.assertEqual(graph.value(claim, BO.method), Literal("ai-suggested"))
        self.assertEqual(graph.value(claim, BO.ambiguous), Literal(True))
        self.assertEqual(graph.value(claim, BO.candidateCount), Literal(3))
        self.assertEqual(graph.value(claim, BO.aiGenerated), Literal(True))
        self.assertEqual(graph.value(claim, BO.aiModel), Literal("model-x"))
        self.assertEqual(graph.value(claim, BO.generatedOn), Literal("2026-12-22"))
        self.assertEqual(graph.value(claim, BO.aiReason), Literal("The verses fit one."))
        self.assertEqual(graph.value(claim, BO.noVerseInSource), Literal(True))

    def test_a_suggestion_may_have_a_single_candidate_and_is_then_not_ambiguous(self):
        graph, claim = suggested(candidate_count=1)
        self.assertEqual(graph.value(claim, BO.ambiguous), Literal(False))
        self.assertEqual(graph.value(claim, BO.candidateCount), Literal(1))

    def test_the_geocoded_place_node_is_the_claim_subject_and_has_no_other_triple(self):
        graph, claim = plain()
        self.assertEqual(graph.value(claim, BO.claimSubject), NODE)
        self.assertEqual(list(graph.predicate_objects(NODE)), [])

    def test_a_claim_stands_for_no_shortcut_and_no_identity(self):
        for make in (plain, suggested):
            with self.subTest(make=make.__name__):
                graph, _ = make()
                self.assertEqual(list(graph.predicate_objects(EX.place)), [], "only the claim points at the place")
                for identity in (OWL.sameAs, SKOS.exactMatch, SKOS.closeMatch, SKOS.broadMatch, SKOS.narrowMatch):
                    self.assertEqual(list(graph.triples((None, identity, None))), [])

    def test_the_claim_iri_follows_source_place_id_and_target_and_not_how_it_was_found(self):
        _, first = plain()
        self.assertEqual(first, plain()[1])
        self.assertEqual(first, suggested()[1])
        others = [
            plain(place_id="a0002zz")[1],
            plain(target=EX.other)[1],
            plain(source=replace(SOURCE, version="another"))[1],
        ]
        self.assertEqual(len({first, *others}), 4)

    def test_the_same_claim_twice_is_one_claim_and_a_different_statement_of_it_is_refused(self):
        graph, claim = plain()
        plain(graph)
        self.assertEqual(len(list(graph.triples((claim, None, None)))), 9)
        with self.assertRaises(ClaimError):
            suggested(graph)
        graph, claim = suggested()
        suggested(graph)
        self.assertEqual(len(list(graph.triples((claim, None, None)))), 13)
        with self.assertRaises(ClaimError):
            suggested(graph, reason="Another reason.")
        with self.assertRaises(ClaimError):
            plain(graph)

    def test_the_place_id_is_trimmed_and_escaped_in_the_node(self):
        graph, claim = plain(place_id=" a b/c ")
        self.assertEqual(graph.value(claim, BO.claimSubject), URIRef(f"{BASE}id/geocoded-place/a%20b%2Fc"))
        self.assertEqual(graph.value(claim, BO.geocodedPlaceId), Literal("a b/c"))
        self.assertEqual(plain(place_id="a b/c")[1], claim)

    def test_what_is_not_a_place_match_is_refused(self):
        for label, kwargs in {
            "blank place id": {"place_id": "  "},
            "non-text place id": {"place_id": 7},
            "text target": {"target": "Zion"},
            "a literal target": {"target": Literal("x")},
        }.items():
            with self.subTest(label), self.assertRaises(ClaimError):
                plain(**kwargs)
            with self.subTest("suggestion " + label), self.assertRaises(ClaimError):
                suggested(**kwargs)

    def test_what_is_not_a_suggestion_is_refused(self):
        for label, kwargs in {
            "no candidate": {"candidate_count": 0},
            "a flag for a count": {"candidate_count": True},
            "a text count": {"candidate_count": "2"},
            "blank model": {"model": " "},
            "blank date": {"date": ""},
            "blank reason": {"reason": "  "},
            "non-text reason": {"reason": None},
        }.items():
            with self.subTest(label), self.assertRaises(ClaimError):
                suggested(**kwargs)

    def test_both_claims_pass_the_shapes(self):
        graph, _ = plain()
        suggested(graph, place_id="a0002zz", target=EX.place2)
        add_source(graph, SOURCE)
        for place in (EX.place, EX.place2):
            graph.add((place, RDF.type, BO.Place))
            graph.add((place, BO.sourceTag, Literal("Zion@Psa.2.6")))
            graph.add((place, BO.labelEn, Literal("Zion")))
        data, rules = Graph(), Graph()
        for path in sorted(ONTOLOGY.glob("*.ttl")):
            data.parse(path, format="turtle")
        for path in sorted((ONTOLOGY / "shapes").glob("*.ttl")):
            rules.parse(path, format="turtle")
        conforms, _, report = validate(data + graph, shacl_graph=rules, inference="none")
        self.assertTrue(conforms, report)


if __name__ == "__main__":
    unittest.main()
