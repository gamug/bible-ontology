"""TASK-036: every ontology term has a shape, and the shapes files agree with each other (AC-FR004-01)."""

import unittest

from pyshacl import validate
from rdflib import OWL, RDF, Graph, Namespace
from shacl_helper import FIXTURES, ONTOLOGY

SH = Namespace("http://www.w3.org/ns/shacl#")
BO = "https://gamug.github.io/bible-ontology/ns#"


def load(folder: str = ".") -> Graph:
    graph = Graph()
    for path in sorted((ONTOLOGY / folder).glob("*.ttl")):
        graph.parse(path, format="turtle")
    return graph


def declared(ontology: Graph, *kinds) -> set[str]:
    return {str(s) for kind in kinds for s in ontology.subjects(RDF.type, kind) if str(s).startswith(BO)}


def path_terms(shapes: Graph, node) -> set[str]:
    """The properties of a SHACL path: a property, or an inverse, alternative or sequence of them."""
    found = {str(node)} if str(node).startswith(BO) else set()
    for _, value in shapes.predicate_objects(node):
        found |= path_terms(shapes, value)
    return found


class CoverageTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ontology = load()
        cls.shapes = load("shapes")

    def test_every_class_is_targeted(self):
        targeted = {str(o) for o in self.shapes.objects(None, SH.targetClass)}
        self.assertEqual(declared(self.ontology, OWL.Class) - targeted, set())

    def test_every_property_is_a_path_or_a_target(self):
        covered = set()
        for predicate in (SH.targetSubjectsOf, SH.targetObjectsOf):
            covered |= {str(o) for o in self.shapes.objects(None, predicate)}
        # only a property shape that a targeted shape uses ever runs
        targets = (SH.targetClass, SH.targetSubjectsOf, SH.targetObjectsOf)
        for target in targets:
            for shape in self.shapes.subjects(target, None):
                for used in self.shapes.objects(shape, SH.property):
                    for path in self.shapes.objects(used, SH.path):
                        covered |= path_terms(self.shapes, path)
        properties = declared(self.ontology, OWL.ObjectProperty, OWL.DatatypeProperty, OWL.AnnotationProperty)
        self.assertEqual(properties - covered, set())

    def test_a_complete_graph_passes_all_shapes_together(self):
        data = load()
        data.parse(FIXTURES / "all" / "conforming.ttl", format="turtle")
        conforms, _, report = validate(data, shacl_graph=self.shapes, inference="none")
        self.assertTrue(conforms, report)


if __name__ == "__main__":
    unittest.main()
