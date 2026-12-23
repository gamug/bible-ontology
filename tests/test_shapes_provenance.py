"""TASK-031: ontology/shapes/provenance.ttl constrains every bo:Source and its provenance fields."""

import unittest

from shacl_helper import findings

from bible_ontology.fixture_cases import CASES


class ProvenanceShapesTest(unittest.TestCase):
    def test_each_fixture_reports_exactly_its_rule(self):
        for case, expected in CASES["provenance"].items():
            with self.subTest(case=case):
                self.assertEqual(findings("provenance", case), expected)


if __name__ == "__main__":
    unittest.main()
