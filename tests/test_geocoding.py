"""TASK-065: read the geocoding files into candidate locations, and report what cannot be used (FR-011, FR-014)."""

import unittest
from decimal import Decimal

from geo_text import TIPNR, WIKIDATA, ancient, modern, resolution, sources

from bible_ontology.geocoding import GeocodingError, parse


def one(*lines, places=(("m1", "wikidata"),)):
    return parse("".join(lines), modern(*places), sources())


class CandidateTest(unittest.TestCase):
    def test_a_resolution_with_a_coordinate_is_a_candidate_with_the_identifications_confidence(self):
        found = one(ancient("a1", (500, [resolution()])))
        self.assertEqual(found.problems, ())
        (c,) = found.candidates
        self.assertEqual((c.place, c.identification, c.resolution), ("a1", 0, 0))
        self.assertEqual((c.longitude, c.latitude, c.confidence), (Decimal("35.2"), Decimal("31.5"), 500))
        self.assertEqual(c.coordinate_source, "wikidata")

    def test_a_negative_confidence_is_kept_as_the_source_states_it(self):
        (c,) = one(ancient("a1", (-117, [resolution()]))).candidates
        self.assertEqual(c.confidence, -117)

    def test_every_resolution_of_every_identification_is_kept_and_none_is_preferred(self):
        found = one(ancient("a1", (500, [resolution(), resolution()]), (40, [resolution()])))
        self.assertEqual(
            [(c.identification, c.resolution, c.confidence) for c in found.candidates],
            [(0, 0, 500), (0, 1, 500), (1, 0, 40)],
        )

    def test_the_wikidata_and_tipnr_identifiers_are_found_by_the_names_of_their_sources(self):
        (c,) = one(ancient("a1", (500, [resolution()]), wikidata="Q42", tipnr="Abana@2Ki.5.12")).candidates
        self.assertEqual((c.wikidata, c.tipnr), ("Q42", "Abana@2Ki.5.12"))
        (c,) = one(ancient("a1", (500, [resolution()]))).candidates
        self.assertEqual((c.wikidata, c.tipnr), (None, None))
        self.assertNotEqual(WIKIDATA, TIPNR)

    def test_a_place_with_a_tipnr_entry_that_has_no_id_has_no_tag(self):
        text = ancient("a1", (500, [resolution()]), tipnr="x").replace('{"id": "x"}', "{}")
        (c,) = one(text).candidates
        self.assertIsNone(c.tipnr)

    def test_a_coordinate_with_no_modern_place_has_no_source_type(self):
        (c,) = one(ancient("a1", (500, [resolution(basis=None)]))).candidates
        self.assertIsNone(c.coordinate_source)
        (c,) = one(ancient("a1", (500, [resolution(basis="m9")]))).candidates
        self.assertIsNone(c.coordinate_source)

    def test_the_place_count_is_kept_for_the_join(self):
        found = one(ancient("a1", (500, [resolution()]), tipnr="T1"), ancient("a2", (5, [resolution()])))
        self.assertEqual(found.places, {"a1": "T1", "a2": None})


class ReportTest(unittest.TestCase):
    def test_a_resolution_with_no_coordinate_is_reported(self):
        found = one(ancient("a1", (500, [resolution(lonlat=None), resolution()])))
        self.assertEqual(len(found.candidates), 1)
        (problem,) = found.problems
        self.assertEqual(
            (problem.line, problem.tag, problem.reason, problem.text),
            (1, "Name a1", "resolution not written: it has no coordinate", "identification 1, resolution 1"),
        )

    def test_a_coordinate_that_cannot_be_read_is_reported(self):
        for bad in ("35.2", "x,y", "35.2,31.5,9", "35.2,"):
            with self.subTest(bad=bad):
                found = one(ancient("a1", (500, [resolution(lonlat=bad)])))
                self.assertEqual(found.candidates, ())
                self.assertEqual(found.problems[0].reason, "resolution not written: the coordinate is not read")

    def test_a_coordinate_outside_the_globe_is_reported(self):
        found = one(ancient("a1", (500, [resolution(lonlat="200.0,31.5")])))
        self.assertEqual(found.candidates, ())
        self.assertEqual(found.problems[0].reason, "resolution not written: the coordinate is outside the globe")

    def test_a_line_that_is_not_json_is_reported_with_its_line(self):
        found = one(ancient("a1", (500, [resolution()])) + "not json\n")
        self.assertEqual(len(found.candidates), 1)
        (problem,) = found.problems
        self.assertEqual((problem.line, problem.reason), (2, "line not read: it is not JSON"))

    def test_an_identification_with_no_score_is_reported(self):
        text = ancient("a1", (500, [resolution()])).replace('"time_total": 500, ', "")
        found = one(text)
        self.assertEqual(found.candidates, ())
        self.assertEqual(found.problems[0].reason, "identification not read: it has no time_total")

    def test_nothing_is_dropped_silently(self):
        found = one(ancient("a1", (5, [resolution(), resolution(lonlat=None), resolution(lonlat="q")])))
        self.assertEqual(len(found.candidates) + len(found.problems), 3)

    def test_a_missing_wikidata_source_stops_with_a_message(self):
        with self.assertRaises(GeocodingError):
            parse("", modern(), '{"id": "s3", "display_name": "A Book", "type": "book"}\n')


if __name__ == "__main__":
    unittest.main()
