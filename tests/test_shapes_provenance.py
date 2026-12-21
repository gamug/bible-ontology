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
    "blank-name": {("sourceName", VIOLATION)},
    "non-text-name": {("sourceName", VIOLATION)},
    "two-names": {("sourceName", VIOLATION)},
    "blank-version": {("pinnedVersion", VIOLATION)},
    "non-text-version": {("pinnedVersion", VIOLATION)},
    "blank-licence": {("licence", VIOLATION)},
    "non-text-licence": {("licence", VIOLATION)},
    "two-licences": {("licence", VIOLATION)},
    "non-text-attribution": {("attribution", VIOLATION)},
    "two-attributions": {("attribution", VIOLATION)},
    "two-urls": {("sourceUrl", VIOLATION)},
    "two-change-notes": {("changeNote", VIOLATION)},
    "untyped-name": {("SourceTyped", VIOLATION)},
    "untyped-licence": {("SourceTyped", VIOLATION)},
    "untyped-attribution": {("SourceTyped", VIOLATION)},
    "untyped-url": {("SourceTyped", VIOLATION)},
    "untyped-change-note": {("SourceTyped", VIOLATION)},
}


class ProvenanceShapesTest(unittest.TestCase):
    def test_each_fixture_reports_exactly_its_rule(self):
        for case, expected in CASES.items():
            with self.subTest(case=case):
                self.assertEqual(findings("provenance", case), expected)


if __name__ == "__main__":
    unittest.main()
