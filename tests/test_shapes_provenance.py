"""TASK-031: ontology/shapes/provenance.ttl constrains every bo:Source and its provenance fields."""

import unittest

from shacl_helper import findings

VIOLATION = "Violation"

# Each fixture breaks one rule; the value is exactly what must be reported.
CASES = {
    "conforming": set(),
    "conforming-without-optional": set(),
    "missing-name": {("sourceName", VIOLATION)},
    "missing-version": {("pinnedVersion", VIOLATION)},
    "missing-licence": {("licence", VIOLATION)},
    "missing-attribution": {("attribution", VIOLATION)},
    "blank-attribution": {("attribution", VIOLATION)},
    "two-versions": {("pinnedVersion", VIOLATION)},
    "bad-url-type": {("sourceUrl", VIOLATION)},
    "bad-change-note-type": {("changeNote", VIOLATION)},
    "undeclared-property": {("Source", VIOLATION)},
    "untyped-source": {("SourceTyped", VIOLATION)},
}


class ProvenanceShapesTest(unittest.TestCase):
    def test_each_fixture_reports_exactly_its_rule(self):
        for case, expected in CASES.items():
            with self.subTest(case=case):
                self.assertEqual(findings("provenance", case), expected)


if __name__ == "__main__":
    unittest.main()
