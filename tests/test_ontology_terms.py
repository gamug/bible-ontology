"""TASK-028: the ontology as a whole follows docs/design/ontology-terms.md and adr-009, adr-010."""

import re
import unittest
from pathlib import Path

from fixtures import ROOT
from rdflib import OWL, RDF, RDFS, Graph, Namespace

BO = Namespace("https://gamug.github.io/bible-ontology/ns#")
ONTOLOGY = Path(ROOT) / "ontology"
TERM_LIST = Path(ROOT) / "docs" / "design" / "ontology-terms.md"
# adr-009 names core, passage, entities, edges and provenance. The owner-approved term list
# (section 1) adds topics.ttl for Topic and SearchTopic, so the expected set is these six.
FILES = {"core.ttl", "passage.ttl", "entities.ttl", "topics.ttl", "edges.ttl", "provenance.ttl"}
KINDS = (OWL.Class, OWL.ObjectProperty, OWL.DatatypeProperty, OWL.AnnotationProperty)


def parse(name: str) -> Graph:
    graph = Graph()
    graph.parse(ONTOLOGY / name, format="turtle")
    return graph


def whole() -> Graph:
    graph = Graph()
    for name in sorted(FILES):
        graph.parse(ONTOLOGY / name, format="turtle")
    return graph


def term_list_names() -> set[str]:
    """Every term named in the first cell of a table row of the approved list."""
    names = set()
    for line in TERM_LIST.read_text(encoding="utf-8").splitlines():
        if line.startswith("| `"):
            names |= set(re.findall(r"`(\w+)`", line.split("|")[1]))
    return names


class OntologyTermsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.graph = whole()

    def test_file_set_matches_the_layout(self):
        self.assertEqual({p.name for p in ONTOLOGY.glob("*.ttl")}, FILES)

    def test_every_term_is_declared_in_exactly_one_file(self):
        owners: dict = {}
        for name in sorted(FILES):
            graph = parse(name)
            for kind in KINDS:
                for term in graph.subjects(RDF.type, kind):
                    if str(term).startswith(str(BO)):
                        owners.setdefault(term, set()).add(name)
        self.assertTrue(owners)
        for term, files in owners.items():
            with self.subTest(term=str(term)):
                self.assertEqual(len(files), 1, files)

    def test_every_term_has_one_kind_one_label_and_one_comment(self):
        terms = {
            term for kind in KINDS for term in self.graph.subjects(RDF.type, kind) if str(term).startswith(str(BO))
        }
        for term in terms:
            with self.subTest(term=str(term)):
                kinds = [kind for kind in KINDS if (term, RDF.type, kind) in self.graph]
                self.assertEqual(len(kinds), 1, kinds)
                self.assertEqual(len(list(self.graph.objects(term, RDFS.label))), 1)
                self.assertEqual(len(list(self.graph.objects(term, RDFS.comment))), 1)

    def test_every_label_and_comment_is_english(self):
        for predicate in (RDFS.label, RDFS.comment):
            for term, text in self.graph.subject_objects(predicate):
                if str(term).startswith(str(BO)):
                    with self.subTest(term=str(term)):
                        self.assertEqual(text.language, "en")

    def test_declared_terms_are_exactly_the_approved_list(self):
        declared = {
            str(term).removeprefix(str(BO))
            for kind in KINDS
            for term in self.graph.subjects(RDF.type, kind)
            if str(term).startswith(str(BO))
        }
        # Inverses are listed in the approved list's Inverse column, so they are found from the graph.
        inverses = {str(o).removeprefix(str(BO)) for o in self.graph.objects(None, OWL.inverseOf)}
        inverses |= {str(s).removeprefix(str(BO)) for s in self.graph.subjects(OWL.inverseOf, None)}
        listed_inverses = {"childOf", "descendantOf", "formOf", "hasSubtopic"}
        self.assertEqual(declared - term_list_names(), listed_inverses)
        self.assertTrue(listed_inverses <= inverses)

    def test_no_identity_axiom_in_any_file(self):
        for name in sorted(FILES):
            graph = parse(name)
            for predicate in (OWL.sameAs, OWL.equivalentClass, OWL.equivalentProperty):
                with self.subTest(file=name, predicate=predicate):
                    self.assertEqual(list(graph.triples((None, predicate, None))), [])

    def test_no_person_group_place_disjointness_anywhere(self):
        self.assertEqual(list(self.graph.triples((None, OWL.disjointWith, None))), [])
        self.assertEqual(list(self.graph.subjects(RDF.type, OWL.AllDisjointClasses)), [])

    def test_files_are_lf_and_end_with_one_newline(self):
        for name in sorted(FILES):
            data = (ONTOLOGY / name).read_bytes()
            with self.subTest(file=name):
                self.assertNotIn(b"\r", data)
                self.assertTrue(data.endswith(b"\n") and not data.endswith(b"\n\n"))


if __name__ == "__main__":
    unittest.main()
