"""TASK-067: the join of the geocoding places with TIPNR places is a lookup, with what is unmatched on both sides."""

import unittest

from geo_text import ancient, modern, resolution, sources
from tipnr_text import document, place, zorin

from bible_ontology.geocoding import parse
from bible_ontology.geocoding_import import report_join, tipnr_places


def geo(*places):
    return parse("".join(places), modern(("m1", "wikidata")), sources())


class TipnrPlacesTest(unittest.TestCase):
    def test_only_the_tags_of_places_are_kept(self):
        tags = tipnr_places(document(zorin(), ["PLACE", place("Oreb@Gen.1.1=H9002")]))
        self.assertEqual(tags, {"Oreb@Gen.1.1"})

    def test_a_place_that_is_also_a_person_counts_as_a_place(self):
        mixed = place("Dan@Gen.14.14=H9003")
        self.assertEqual(tipnr_places(document(["PLACE+PERSON", mixed])), {"Dan@Gen.14.14"})


class JoinTest(unittest.TestCase):
    def test_the_coverage_is_one_line_with_both_sides(self):
        found = geo(
            ancient("a1", (5, [resolution()]), tipnr="T1"),
            ancient("a2", (5, [resolution()]), tipnr="T2"),
            ancient("a3", (5, [resolution()])),
        )
        coverage, *_ = report_join(found, {"T1", "T9"})
        self.assertEqual((coverage.line, coverage.tag, coverage.reason), (None, None, "join coverage"))
        self.assertEqual(
            coverage.text, "1 of 3 geocoded places have a TIPNR place; 1 of 2 TIPNR places have a geocoded place"
        )

    def test_a_geocoded_place_with_no_tag_or_an_unknown_tag_is_reported(self):
        found = geo(
            ancient("a1", (5, [resolution()]), tipnr="T1"),
            ancient("a2", (5, [resolution()]), tipnr="T2"),
            ancient("a3", (5, [resolution()])),
        )
        rows = {(p.tag, p.reason, p.text) for p in report_join(found, {"T1"})[1:]}
        self.assertEqual(
            rows,
            {
                ("a2", "join: the geocoded place has no TIPNR place", "T2"),
                ("a3", "join: the geocoded place has no TIPNR tag", ""),
            },
        )

    def test_a_tipnr_place_with_no_geocoded_place_is_reported(self):
        found = geo(ancient("a1", (5, [resolution()]), tipnr="T1"))
        rows = {(p.tag, p.reason) for p in report_join(found, {"T1", "T9"})[1:]}
        self.assertEqual(rows, {("T9", "join: the TIPNR place has no geocoded place")})

    def test_a_full_match_reports_only_the_coverage(self):
        found = geo(ancient("a1", (5, [resolution()]), tipnr="T1"))
        (coverage,) = report_join(found, {"T1"})
        self.assertEqual(
            coverage.text, "1 of 1 geocoded places have a TIPNR place; 1 of 1 TIPNR places have a geocoded place"
        )


if __name__ == "__main__":
    unittest.main()
