"""TASK-030: ontology/shapes/core.ttl constrains every bo:Claim."""

import unittest

from shacl_helper import findings

from bible_ontology.fixture_cases import CASES


class CoreShapesTest(unittest.TestCase):
    def test_each_fixture_reports_exactly_its_rule(self):
        for case, expected in CASES["core"].items():
            with self.subTest(case=case):
                self.assertEqual(findings("core", case), expected)


if __name__ == "__main__":
    unittest.main()
