"""TASK-033: ontology/shapes/entities.ttl constrains named entities, name forms, locations and AI descriptions."""

import unittest

from shacl_helper import findings

from bible_ontology.fixture_cases import CASES


class EntityShapesTest(unittest.TestCase):
    def test_each_fixture_reports_exactly_its_rule(self):
        for case, expected in CASES["entities"].items():
            with self.subTest(case=case):
                self.assertEqual(findings("entities", case), expected)


if __name__ == "__main__":
    unittest.main()
