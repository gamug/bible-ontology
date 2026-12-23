"""TASK-027: ontology/topics.ttl and ontology/edges.ttl follow docs/design/ontology-terms.md, adr-010, adr-011, adr-012."""

import unittest
from pathlib import Path

from fixtures import ROOT
from rdflib import OWL, RDF, RDFS, BNode, Graph, Literal, Namespace, URIRef
from rdflib.collection import Collection

BO = Namespace("https://gamug.github.io/bible-ontology/ns#")
XSD = "http://www.w3.org/2001/XMLSchema#"
STRING, BOOLEAN, INTEGER = (URIRef(XSD + n) for n in ("string", "boolean", "integer"))
ENTITY = {"Person", "Group", "Place", "OtherName"}
FILES = ("core", "provenance", "passage", "entities", "topics", "edges")

CLASSES = {"Topic", "SearchTopic", "NameMatch", "PlaceMatch"}
# object property -> (domain, range, inverse or None, symmetric)
OBJECT_PROPERTIES = {
    "parentTopic": ({"Topic"}, {"Topic"}, "hasSubtopic", False),
    "hasSubtopic": ({"Topic"}, {"Topic"}, None, False),
    "seeAlso": ({"Topic"}, {"Topic"}, None, False),
    "topicPassage": ({"Topic"}, {"Passage"}, None, False),
    "relevantTo": ({"SearchTopic"}, {"Passage"}, None, False),
    "parentOf": ({"Person", "Group"}, {"Person", "Group"}, "childOf", False),
    "childOf": ({"Person", "Group"}, {"Person", "Group"}, None, False),
    "ancestorOf": ({"Person", "Group"}, {"Person", "Group"}, "descendantOf", False),
    "descendantOf": ({"Person", "Group"}, {"Person", "Group"}, None, False),
    "siblingOf": ({"Person", "Group"}, {"Person", "Group"}, None, True),
    "partnerOf": ({"Person", "Group"}, {"Person", "Group"}, None, True),
    "memberOfTribe": ({"Person"}, {"Group"}, None, False),
    "hasLocation": ({"Place"}, {"Location"}, None, False),
    "nameMatchTarget": ({"NameMatch"}, ENTITY, None, False),
    "placeMatchTarget": ({"PlaceMatch"}, {"Place"}, None, False),
    "crossReference": ({"Passage"}, {"Passage"}, None, False),
}
DATATYPE_PROPERTIES = {
    "depth": ({"Topic"}, INTEGER),
    "method": ({"NameMatch", "PlaceMatch"}, STRING),
    "ambiguous": ({"NameMatch", "PlaceMatch"}, BOOLEAN),
    "candidateCount": ({"NameMatch", "PlaceMatch"}, INTEGER),
    "geocodedPlaceId": ({"PlaceMatch"}, STRING),
}
ANNOTATIONS = {"chainable", "suggestedMaxDepth"}
CHAINABLE = {
    "parentOf",
    "childOf",
    "ancestorOf",
    "descendantOf",
    "siblingOf",
    "partnerOf",
    "parentTopic",
    "hasSubtopic",
    "seeAlso",
    "crossReference",
}


def load() -> Graph:
    graph = Graph()
    for name in FILES:
        graph.parse(Path(ROOT) / "ontology" / f"{name}.ttl", format="turtle")
    return graph


def declared(graph: Graph, kind) -> set[str]:
    return {str(s).removeprefix(str(BO)) for s in graph.subjects(RDF.type, kind) if str(s).startswith(str(BO))}


def classes_of(graph: Graph, node) -> set[str]:
    if isinstance(node, BNode):
        members = Collection(graph, graph.value(node, OWL.unionOf))
        return {str(m).removeprefix(str(BO)) for m in members}
    return {str(node).removeprefix(str(BO))}


class OntologyTopicsEdgesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.graph = load()

    def test_declares_the_classes_and_the_match_subclass(self):
        self.assertTrue(CLASSES <= declared(self.graph, OWL.Class))
        self.assertIn((BO.NameMatch, RDFS.subClassOf, BO.Claim), self.graph)
        self.assertIn((BO.PlaceMatch, RDFS.subClassOf, BO.Claim), self.graph)

    def test_declares_properties_and_annotations(self):
        self.assertTrue(set(OBJECT_PROPERTIES) <= declared(self.graph, OWL.ObjectProperty))
        self.assertTrue(set(DATATYPE_PROPERTIES) <= declared(self.graph, OWL.DatatypeProperty))
        self.assertTrue(ANNOTATIONS <= declared(self.graph, OWL.AnnotationProperty))

    def test_every_new_term_has_one_label_and_a_comment(self):
        terms = CLASSES | set(OBJECT_PROPERTIES) | set(DATATYPE_PROPERTIES) | ANNOTATIONS
        for term in terms:
            with self.subTest(term=term):
                self.assertEqual(len(list(self.graph.objects(BO[term], RDFS.label))), 1)
                self.assertEqual(len(list(self.graph.objects(BO[term], RDFS.comment))), 1)

    def test_object_property_domains_ranges_inverses_and_symmetry(self):
        for term, (domain, rng, inverse, symmetric) in OBJECT_PROPERTIES.items():
            with self.subTest(term=term):
                self.assertEqual(classes_of(self.graph, self.graph.value(BO[term], RDFS.domain)), domain)
                self.assertEqual(classes_of(self.graph, self.graph.value(BO[term], RDFS.range)), rng)
                if inverse:
                    self.assertEqual(self.graph.value(BO[term], OWL.inverseOf), BO[inverse])
                self.assertEqual((BO[term], RDF.type, OWL.SymmetricProperty) in self.graph, symmetric)

    def test_datatype_property_domains_ranges_and_functional(self):
        for term, (domain, rng) in DATATYPE_PROPERTIES.items():
            with self.subTest(term=term):
                self.assertEqual(classes_of(self.graph, self.graph.value(BO[term], RDFS.domain)), domain)
                self.assertEqual(self.graph.value(BO[term], RDFS.range), rng)
                self.assertIn((BO[term], RDF.type, OWL.FunctionalProperty), self.graph)

    def test_marker_a_is_ancestor_not_parent(self):
        """adr-010: ancestry is its own relation, so parentOf stays a direct parent only."""
        self.assertNotEqual(BO.parentOf, BO.ancestorOf)
        self.assertIn("direct", str(self.graph.value(BO.parentOf, RDFS.comment)).lower())
        self.assertIn("marker a", str(self.graph.value(BO.ancestorOf, RDFS.comment)).lower())

    def test_chainable_allow_list_is_family_sub_see_and_xref_only(self):
        marked = {
            str(s).removeprefix(str(BO)) for s, o in self.graph.subject_objects(BO.chainable) if o == Literal(True)
        }
        self.assertEqual(marked, CHAINABLE)
        # No depth number is stated by any record, so none is invented.
        self.assertEqual(list(self.graph.triples((None, BO.suggestedMaxDepth, None))), [])

    def test_a_name_match_has_one_target_per_claim(self):
        """adr-012: one NameMatch claim per candidate, so the target is single-valued."""
        self.assertIn((BO.nameMatchTarget, RDF.type, OWL.FunctionalProperty), self.graph)

    def test_name_match_is_a_labelled_claim_never_identity(self):
        comment = str(self.graph.value(BO.NameMatch, RDFS.comment)).lower()
        self.assertIn("never identity", comment)

    def test_every_class_used_is_now_declared(self):
        declared_classes = set(self.graph.subjects(RDF.type, OWL.Class))
        used = set()
        for prop in (RDFS.domain, RDFS.range):
            for node in self.graph.objects(None, prop):
                if isinstance(node, BNode):
                    used |= set(Collection(self.graph, self.graph.value(node, OWL.unionOf)))
                elif str(node).startswith(str(BO)):
                    used.add(node)
        self.assertEqual(used - declared_classes, set())

    def test_no_identity_axioms(self):
        for predicate in (OWL.sameAs, OWL.equivalentClass, OWL.equivalentProperty):
            with self.subTest(predicate=predicate):
                self.assertEqual(list(self.graph.triples((None, predicate, None))), [])


if __name__ == "__main__":
    unittest.main()
