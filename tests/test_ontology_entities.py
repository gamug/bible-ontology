"""TASK-026: ontology/entities.ttl follows docs/design/ontology-terms.md, adr-011 and adr-013."""

import unittest
from pathlib import Path

from fixtures import ROOT
from rdflib import OWL, RDF, RDFS, BNode, Graph, Namespace, URIRef
from rdflib.collection import Collection

BO = Namespace("https://gamug.github.io/bible-ontology/ns#")
XSD = "http://www.w3.org/2001/XMLSchema#"
STRING, BOOLEAN, DECIMAL = (URIRef(XSD + n) for n in ("string", "boolean", "decimal"))

CLASSES = {"Person", "Group", "Place", "OtherName", "NameForm", "Location", "AiDescription"}
ENTITY = {"Person", "Group", "Place", "OtherName"}
OBJECT_PROPERTIES = {"hasForm", "formOf", "occursIn", "describes"}
# term -> (domain classes, range, functional)
DATATYPE_PROPERTIES = {
    "sourceTag": (ENTITY | {"Topic"}, STRING, True),
    "labelEn": (ENTITY | {"Topic", "SearchTopic"}, STRING, True),
    "sourceType": (ENTITY, STRING, True),
    "excluded": ({"OtherName"}, BOOLEAN, True),
    "originalText": ({"NameForm"}, STRING, True),
    "translatedName": ({"NameForm"}, STRING, True),
    "dStrong": ({"NameForm"}, STRING, True),
    "latitude": ({"Location"}, DECIMAL, True),
    "longitude": ({"Location"}, DECIMAL, True),
    "confidence": ({"Location"}, DECIMAL, True),
    "wikidataId": ({"Place", "Location"}, STRING, False),
    "tipnrTag": ({"Location"}, STRING, False),
    "aiGenerated": ({"AiDescription", "NameMatch", "PlaceMatch"}, BOOLEAN, True),
    "aiField": ({"AiDescription"}, STRING, True),
    "aiModel": ({"AiDescription", "NameMatch", "PlaceMatch"}, STRING, True),
    "generatedOn": ({"AiDescription", "NameMatch", "PlaceMatch"}, STRING, True),
    "descriptionText": ({"AiDescription"}, STRING, True),
}


def load() -> Graph:
    graph = Graph()
    for name in ("core.ttl", "provenance.ttl", "passage.ttl", "entities.ttl"):
        graph.parse(Path(ROOT) / "ontology" / name, format="turtle")
    return graph


def declared(graph: Graph, kind) -> set[str]:
    return {str(s).removeprefix(str(BO)) for s in graph.subjects(RDF.type, kind) if str(s).startswith(str(BO))}


def classes_of(graph: Graph, node) -> set[str]:
    """The classes named by a domain or range: one class, or an owl:unionOf list."""
    if node in graph.subjects(RDF.type, OWL.Class) and str(node).startswith(str(BO)):
        return {str(node).removeprefix(str(BO))}
    members = Collection(graph, graph.value(node, OWL.unionOf))
    return {str(m).removeprefix(str(BO)) for m in members}


class OntologyEntitiesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.graph = load()

    def test_declares_the_entity_classes(self):
        self.assertTrue(CLASSES <= declared(self.graph, OWL.Class))

    def test_declares_the_entity_properties(self):
        self.assertTrue(OBJECT_PROPERTIES <= declared(self.graph, OWL.ObjectProperty))
        self.assertTrue(set(DATATYPE_PROPERTIES) <= declared(self.graph, OWL.DatatypeProperty))

    def test_every_new_term_has_one_label_and_a_comment(self):
        for term in CLASSES | OBJECT_PROPERTIES | set(DATATYPE_PROPERTIES):
            with self.subTest(term=term):
                self.assertEqual(len(list(self.graph.objects(BO[term], RDFS.label))), 1)
                self.assertEqual(len(list(self.graph.objects(BO[term], RDFS.comment))), 1)

    def test_person_group_and_place_are_not_disjoint(self):
        self.assertEqual(list(self.graph.triples((None, OWL.disjointWith, None))), [])
        self.assertEqual(list(self.graph.subjects(RDF.type, OWL.AllDisjointClasses)), [])
        for name in ("Person", "Group", "Place"):
            with self.subTest(name=name):
                self.assertEqual(list(self.graph.objects(BO[name], RDFS.subClassOf)), [])

    def test_datatype_property_domains_ranges_and_functional(self):
        for term, (domain, rng, functional) in DATATYPE_PROPERTIES.items():
            with self.subTest(term=term):
                self.assertEqual(classes_of(self.graph, self.graph.value(BO[term], RDFS.domain)), domain)
                self.assertEqual(self.graph.value(BO[term], RDFS.range), rng)
                self.assertEqual((BO[term], RDF.type, OWL.FunctionalProperty) in self.graph, functional)

    def test_only_topic_classes_are_forward_references(self):
        """Topic and SearchTopic are declared in topics.ttl (TASK-027) and NameMatch and PlaceMatch in edges.ttl (adr-028, adr-030); nothing else may dangle."""
        declared_classes = set(self.graph.subjects(RDF.type, OWL.Class))
        used = set()
        for prop in (RDFS.domain, RDFS.range):
            for node in self.graph.objects(None, prop):
                if isinstance(node, BNode):
                    used |= set(Collection(self.graph, self.graph.value(node, OWL.unionOf)))
                elif str(node).startswith(str(BO)):
                    used.add(node)
        self.assertEqual(used - declared_classes, {BO.Topic, BO.SearchTopic, BO.NameMatch, BO.PlaceMatch})
        for term in ("sourceTag", "labelEn"):
            self.assertIn("topics.ttl", str(self.graph.value(BO[term], RDFS.comment)))

    def test_form_links(self):
        self.assertEqual(classes_of(self.graph, self.graph.value(BO.hasForm, RDFS.domain)), ENTITY)
        self.assertEqual(self.graph.value(BO.hasForm, RDFS.range), BO.NameForm)
        self.assertEqual(self.graph.value(BO.hasForm, OWL.inverseOf), BO.formOf)
        self.assertEqual(self.graph.value(BO.formOf, RDFS.domain), BO.NameForm)
        self.assertEqual(classes_of(self.graph, self.graph.value(BO.formOf, RDFS.range)), ENTITY)
        self.assertEqual(self.graph.value(BO.occursIn, RDFS.domain), BO.NameForm)
        self.assertEqual(self.graph.value(BO.occursIn, RDFS.range), BO.Passage)

    def test_ai_description_links_only_to_an_entity(self):
        self.assertEqual(self.graph.value(BO.describes, RDFS.domain), BO.AiDescription)
        self.assertEqual(classes_of(self.graph, self.graph.value(BO.describes, RDFS.range)), ENTITY)

    def test_ai_provenance_is_documented(self):
        text = str(self.graph.value(BO.aiGenerated, RDFS.comment)).lower()
        self.assertIn("always true", text)
        field = str(self.graph.value(BO.aiField, RDFS.comment))
        for name in ("Brief", "Short", "Article", "Briefest"):
            self.assertIn(name, field)

    def test_no_identity_axioms(self):
        for predicate in (OWL.sameAs, OWL.equivalentClass, OWL.equivalentProperty):
            with self.subTest(predicate=predicate):
                self.assertEqual(list(self.graph.triples((None, predicate, None))), [])


if __name__ == "__main__":
    unittest.main()
