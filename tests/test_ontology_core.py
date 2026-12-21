"""TASK-024: ontology/core.ttl and ontology/provenance.ttl follow docs/design/ontology-terms.md."""

import unittest
from pathlib import Path

from fixtures import ROOT
from rdflib import OWL, RDF, RDFS, Graph, Namespace, URIRef
from rdflib.collection import Collection

BO = Namespace("https://gamug.github.io/bible-ontology/ns#")
ONTOLOGY_IRI = URIRef("https://gamug.github.io/bible-ontology/ns")
DCTERMS_LICENSE = URIRef("http://purl.org/dc/terms/license")
CC_BY_4 = URIRef("https://creativecommons.org/licenses/by/4.0/")

CORE_CLASSES = {"Source", "Claim"}
CORE_OBJECT_PROPERTIES = {"claimSubject", "claimObject", "claimPredicate", "source", "backedBy"}
CORE_DATATYPE_PROPERTIES = {"marker", "descentKind", "votes", "score", "noVerseInSource", "unresolvedTarget"}
PROVENANCE_DATATYPE_PROPERTIES = {"sourceName", "pinnedVersion", "licence", "attribution", "sourceUrl", "changeNote"}


def load(*names: str) -> Graph:
    graph = Graph()
    for name in names:
        graph.parse(Path(ROOT) / "ontology" / name, format="turtle")
    return graph


def declared(graph: Graph, kind) -> set[str]:
    return {str(s).removeprefix(str(BO)) for s in graph.subjects(RDF.type, kind) if str(s).startswith(str(BO))}


class OntologyCoreTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.graph = load("core.ttl", "provenance.ttl")

    def test_files_parse_and_declare_the_ontology(self):
        self.assertIn((ONTOLOGY_IRI, RDF.type, OWL.Ontology), self.graph)
        self.assertIn((ONTOLOGY_IRI, DCTERMS_LICENSE, CC_BY_4), self.graph)

    def test_declares_exactly_the_core_classes(self):
        self.assertEqual(declared(self.graph, OWL.Class), CORE_CLASSES)

    def test_declares_exactly_the_core_and_provenance_properties(self):
        self.assertEqual(declared(self.graph, OWL.ObjectProperty), CORE_OBJECT_PROPERTIES)
        self.assertEqual(
            declared(self.graph, OWL.DatatypeProperty),
            CORE_DATATYPE_PROPERTIES | PROVENANCE_DATATYPE_PROPERTIES,
        )

    def test_every_term_has_one_label_and_a_comment(self):
        terms = CORE_CLASSES | CORE_OBJECT_PROPERTIES | CORE_DATATYPE_PROPERTIES | PROVENANCE_DATATYPE_PROPERTIES
        for term in terms:
            with self.subTest(term=term):
                self.assertEqual(len(list(self.graph.objects(BO[term], RDFS.label))), 1)
                self.assertEqual(len(list(self.graph.objects(BO[term], RDFS.comment))), 1)

    def test_each_term_has_a_single_kind(self):
        for term in CORE_CLASSES | CORE_OBJECT_PROPERTIES | CORE_DATATYPE_PROPERTIES | PROVENANCE_DATATYPE_PROPERTIES:
            with self.subTest(term=term):
                kinds = [o for o in self.graph.objects(BO[term], RDF.type) if o != OWL.NamedIndividual]
                self.assertEqual(len(kinds), 1)

    def test_provenance_fields_belong_to_source(self):
        for term in PROVENANCE_DATATYPE_PROPERTIES:
            with self.subTest(term=term):
                self.assertEqual(list(self.graph.objects(BO[term], RDFS.domain)), [BO.Source])

    def test_claim_links_to_source_and_backing_passages(self):
        self.assertEqual(list(self.graph.objects(BO.claimSubject, RDFS.domain)), [BO.Claim])
        self.assertEqual(list(self.graph.objects(BO.claimObject, RDFS.domain)), [BO.Claim])
        self.assertEqual(list(self.graph.objects(BO.backedBy, RDFS.domain)), [BO.Claim])
        self.assertEqual(list(self.graph.objects(BO.backedBy, RDFS.range)), [BO.Passage])
        self.assertEqual(list(self.graph.objects(BO.source, RDFS.range)), [BO.Source])

    def test_claim_predicate_points_at_a_property(self):
        self.assertEqual(list(self.graph.objects(BO.claimPredicate, RDFS.range)), [RDF.Property])

    def test_source_property_covers_claim_location_and_ai_description(self):
        (domain,) = self.graph.objects(BO.source, RDFS.domain)
        members = set(Collection(self.graph, self.graph.value(domain, OWL.unionOf)))
        self.assertEqual(members, {BO.Claim, BO.Location, BO.AiDescription})

    def test_signals_are_separate_and_never_converted(self):
        for term in ("marker", "votes", "score"):
            with self.subTest(term=term):
                self.assertEqual(list(self.graph.objects(BO[term], RDFS.domain)), [BO.Claim])
        self.assertEqual(len({BO.marker, BO.votes, BO.score}), 3)

    def test_no_identity_or_reasoning_axioms(self):
        for predicate in (OWL.sameAs, OWL.equivalentClass, OWL.equivalentProperty):
            with self.subTest(predicate=predicate):
                self.assertEqual(list(self.graph.triples((None, predicate, None))), [])


if __name__ == "__main__":
    unittest.main()
