"""TASK-066: the locations, and the refusal of OpenStreetMap coordinates (FR-011, adr-011, adr-014, adr-022)."""

import unittest
from collections import defaultdict
from decimal import Decimal

from geo_text import ancient, modern, resolution, sources
from rdflib import RDF, Graph, Literal, URIRef

from bible_ontology.claims import add_source, source_iri
from bible_ontology.convert import check
from bible_ontology.geocoding import parse
from bible_ontology.geocoding_import import add_locations, location_node
from bible_ontology.passage import BASE, BO
from bible_ontology.pins import Source
from bible_ontology.textguard import unapproved_text

SOURCE = Source("geocoding", "OpenBible", "abc", "CC BY 4.0", "Credit", "https://example.org", "Changed.", ())


def build(*places, origins=(("m1", "wikidata"),)):
    kinds = defaultdict(Graph)
    problems = add_locations(parse("".join(places), modern(*origins), sources()), SOURCE, kinds)
    return kinds, problems


class LocationTest(unittest.TestCase):
    def test_a_candidate_is_a_location_with_its_coordinate_confidence_and_source(self):
        kinds, problems = build(ancient("a1", (500, [resolution()]), wikidata="Q42", tipnr="Abana@2Ki.5.12"))
        self.assertEqual(problems, [])
        node = location_node("a1", 0, 0)
        self.assertEqual(node, URIRef(f"{BASE}id/location/openbible-a1-0-0"))
        g = kinds["location"]
        self.assertIn((node, RDF.type, BO.Location), g)
        self.assertEqual(g.value(node, BO.longitude), Literal(Decimal("35.2")))
        self.assertEqual(g.value(node, BO.latitude), Literal(Decimal("31.5")))
        self.assertEqual(g.value(node, BO.confidence), Literal(Decimal(500)))
        self.assertEqual(g.value(node, BO.wikidataId), Literal("Q42"))
        self.assertEqual(g.value(node, BO.tipnrTag), Literal("Abana@2Ki.5.12"))
        self.assertEqual(g.value(node, BO.source), source_iri(SOURCE))

    def test_the_identifiers_are_left_out_when_the_source_has_none(self):
        kinds, _ = build(ancient("a1", (500, [resolution()])))
        node = location_node("a1", 0, 0)
        self.assertEqual(list(kinds["location"].objects(node, BO.wikidataId)), [])
        self.assertEqual(list(kinds["location"].objects(node, BO.tipnrTag)), [])

    def test_a_place_with_several_candidates_keeps_them_all(self):
        kinds, _ = build(ancient("a1", (500, [resolution(), resolution()]), (-40, [resolution()])))
        nodes = set(kinds["location"].subjects(RDF.type, BO.Location))
        self.assertEqual(nodes, {location_node("a1", 0, 0), location_node("a1", 0, 1), location_node("a1", 1, 0)})
        self.assertEqual(kinds["location"].value(location_node("a1", 1, 0), BO.confidence), Literal(Decimal(-40)))

    def test_no_arc_geometry_name_or_text_is_written(self):
        kinds, _ = build(ancient("a1", (500, [resolution()])))
        allowed = {RDF.type, BO.latitude, BO.longitude, BO.confidence, BO.source}
        self.assertLessEqual(set(kinds["location"].predicates()), allowed)
        self.assertEqual(list(kinds["location"].subjects(BO.labelEn, None)), [])

    def test_the_same_input_gives_the_same_graph(self):
        rows = (ancient("a1", (500, [resolution()]), wikidata="Q1"), ancient("a2", (3, [resolution()])))
        one, two = build(*rows)[0], build(*rows)[0]
        self.assertEqual(
            sorted(one["location"].serialize(format="nt").splitlines()),
            sorted(two["location"].serialize(format="nt").splitlines()),
        )


class OpenStreetMapTest(unittest.TestCase):
    def test_a_coordinate_from_openstreetmap_is_refused_and_reported_and_the_place_keeps_its_others(self):
        kinds, problems = build(
            ancient("a1", (500, [resolution(basis="m2", lonlat="36.0,33.0"), resolution(basis="m1")])),
            origins=(("m1", "wikidata"), ("m2", "osm")),
        )
        self.assertEqual(set(kinds["location"].subjects(RDF.type, BO.Location)), {location_node("a1", 0, 1)})
        (problem,) = problems
        self.assertEqual(
            (problem.line, problem.tag, problem.reason, problem.text),
            (
                1,
                "Name a1",
                "location refused: its coordinate comes from OpenStreetMap (ODbL, adr-014)",
                "identification 1, resolution 1",
            ),
        )

    def test_no_value_of_a_refused_coordinate_is_in_the_output(self):
        kinds, _ = build(
            ancient("a1", (500, [resolution(basis="m2", lonlat="36.123,33.456")])), origins=(("m2", "osm"),)
        )
        text = "".join(g.serialize(format="nt") for g in kinds.values())
        self.assertNotIn("36.123", text)
        self.assertNotIn("33.456", text)

    def test_a_modern_place_with_no_stated_origin_is_not_refused(self):
        kinds, problems = build(ancient("a1", (500, [resolution(basis="m3")])), origins=(("m3", None),))
        self.assertEqual(problems, [])
        self.assertEqual(len(set(kinds["location"].subjects(RDF.type, BO.Location))), 1)


class ShapeTest(unittest.TestCase):
    def test_the_locations_pass_the_shapes_with_no_warning_and_the_text_guard(self):
        kinds, _ = build(
            ancient("a1", (500, [resolution()]), (-40, [resolution()]), wikidata="Q42", tipnr="Abana@2Ki.5.12")
        )
        source = Graph()
        add_source(source, SOURCE)
        part = {**kinds, "source": source}
        self.assertEqual(check(part), 0)
        for graph in part.values():
            self.assertEqual(unapproved_text(graph), [])


if __name__ == "__main__":
    unittest.main()
