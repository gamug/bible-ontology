"""TASK-035: ontology/shapes/edges.ttl constrains the relations, name matches and shortcut triples."""

import unittest

from shacl_helper import findings

from bible_ontology.fixture_cases import CASES


class EdgeShapesTest(unittest.TestCase):
    def test_each_fixture_reports_exactly_its_rule(self):
        for case, expected in CASES["edges"].items():
            with self.subTest(case=case):
                self.assertEqual(findings("edges", case), expected)


if __name__ == "__main__":
    unittest.main()
