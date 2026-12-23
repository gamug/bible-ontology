"""TASK-034: ontology/shapes/topics.ttl constrains Nave's topics, search topics and their claims."""

import unittest

from shacl_helper import findings

from bible_ontology.fixture_cases import CASES


class TopicShapesTest(unittest.TestCase):
    def test_each_fixture_reports_exactly_its_rule(self):
        for case, expected in CASES["topics"].items():
            with self.subTest(case=case):
                self.assertEqual(findings("topics", case), expected)


if __name__ == "__main__":
    unittest.main()
