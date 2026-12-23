"""TASK-032: ontology/shapes/passage.ttl constrains books, passages and alignment claims."""

import unittest

from shacl_helper import findings

from bible_ontology.fixture_cases import CASES


class PassageShapesTest(unittest.TestCase):
    def test_each_fixture_reports_exactly_its_rule(self):
        for case, expected in CASES["passage"].items():
            with self.subTest(case=case):
                self.assertEqual(findings("passage", case), expected)


if __name__ == "__main__":
    unittest.main()
