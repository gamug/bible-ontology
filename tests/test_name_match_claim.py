"""TASK-070: a name-match claim links a Nave's topic to a TIPNR name and is never identity (adr-012, adr-023)."""

import unittest
from dataclasses import replace

from pyshacl import validate
from rdflib import OWL, RDF, SKOS, Graph, Literal, Namespace
from shacl_helper import ONTOLOGY

from bible_ontology.claims import ClaimError, add_name_match, add_source
from bible_ontology.passage import BO
from bible_ontology.pins import load_pins

EX = Namespace("https://example.org/fixture/")
MATCH = load_pins()["name-match"]


def match(graph=None, topic=EX.topic, target=EX.person, method="exact-normalised", count=1, source=MATCH):
    graph = Graph() if graph is None else graph
    return graph, add_name_match(graph, source, topic, target, method=method, candidate_count=count)


class NameMatchClaimTest(unittest.TestCase):
    def test_a_match_is_one_claim_with_how_it_was_found_and_no_verse(self):
        graph, claim = match(count=1)
        self.assertEqual(
            set(graph.predicate_objects(claim)),
            {
                (RDF.type, BO.NameMatch),
                (BO.claimSubject, EX.topic),
                (BO.nameMatchTarget, EX.person),
                (BO.source, add_source(Graph(), MATCH)),
                (BO.method, Literal("exact-normalised")),
                (BO.ambiguous, Literal(False)),
                (BO.candidateCount, Literal(1)),
                (BO.noVerseInSource, Literal(True)),
            },
        )
        self.assertRegex(str(claim), r"^https://gamug\.github\.io/bible-ontology/id/claim/[0-9a-f]{64}$")

    def test_a_match_stands_for_no_shortcut_and_no_identity(self):
        graph, _ = match(count=2)
        for end in (EX.topic, EX.person):
            self.assertEqual(list(graph.predicate_objects(end)), [], "only the claim points at either end")
        for identity in (OWL.sameAs, SKOS.exactMatch):
            self.assertEqual(list(graph.triples((None, identity, None))), [])

    def test_ambiguous_is_true_exactly_when_there_are_several_candidates(self):
        for count, flag in ((1, False), (2, True), (7, True)):
            with self.subTest(count=count):
                graph, claim = match(count=count)
                self.assertEqual(graph.value(claim, BO.ambiguous), Literal(flag))
                self.assertEqual(graph.value(claim, BO.candidateCount), Literal(count))

    def test_the_alias_method_is_kept(self):
        graph, claim = match(method="alias")
        self.assertEqual(graph.value(claim, BO.method), Literal("alias"))

    def test_the_claim_iri_follows_source_topic_and_name_and_not_how_it_was_found(self):
        _, first = match()
        self.assertEqual(first, match()[1])
        self.assertEqual(first, match(method="alias")[1])
        others = [
            match(topic=EX.other)[1],
            match(target=EX.other)[1],
            match(source=replace(MATCH, version="another"))[1],
        ]
        self.assertEqual(len({first, *others}), 4)

    def test_the_same_match_twice_is_one_claim_and_a_different_statement_of_it_is_refused(self):
        graph, claim = match()
        match(graph)
        self.assertEqual(len(list(graph.triples((claim, None, None)))), 8)
        for method, count in (("alias", 1), ("exact-normalised", 2)):
            with self.subTest(method=method, count=count), self.assertRaises(ClaimError):
                match(graph, method=method, count=count)

    def test_what_is_not_a_match_is_refused(self):
        for label, kwargs in {
            "no candidate": {"count": 0},
            "a flag for a count": {"count": True},
            "a text count": {"count": "2"},
            "unknown method": {"method": "fuzzy"},
            "text topic": {"topic": "AARON"},
            "text name": {"target": "Aaron"},
            "a literal for a name": {"target": Literal("x")},
        }.items():
            with self.subTest(label), self.assertRaises(ClaimError):
                match(**kwargs)

    def test_the_claim_passes_the_shapes(self):
        graph, _ = match(count=2)
        add_source(graph, MATCH)
        graph.add((EX.topic, RDF.type, BO.Topic))
        graph.add((EX.topic, BO.sourceTag, Literal("AARON")))
        graph.add((EX.topic, BO.labelEn, Literal("AARON")))
        graph.add((EX.topic, BO.depth, Literal(1)))
        graph.add((EX.person, RDF.type, BO.Person))
        graph.add((EX.person, BO.sourceTag, Literal("Aaron@Exo.4.14")))
        graph.add((EX.person, BO.labelEn, Literal("Aaron")))
        data, rules = Graph(), Graph()
        for path in sorted(ONTOLOGY.glob("*.ttl")):
            data.parse(path, format="turtle")
        for path in sorted((ONTOLOGY / "shapes").glob("*.ttl")):
            rules.parse(path, format="turtle")
        conforms, _, report = validate(data + graph, shacl_graph=rules, inference="none")
        self.assertTrue(conforms, report)


if __name__ == "__main__":
    unittest.main()
