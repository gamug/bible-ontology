"""TASK-034: ontology/shapes/topics.ttl constrains Nave's topics, search topics and their claims."""

import unittest

from shacl_helper import findings

VIOLATION = "Violation"

# Each fixture breaks one rule; the value is exactly what must be reported. Claim structure is
# core.ttl's, so the claims here carry only what these shapes read.
CASES = {
    "conforming": set(),
    "missing-sourceTag": {("topicSourceTag", VIOLATION)},
    "blank-sourceTag": {("topicSourceTag", VIOLATION)},
    "two-sourceTag": {("topicSourceTag", VIOLATION)},
    "number-sourceTag": {("topicSourceTag", VIOLATION)},
    "missing-labelEn": {("topicLabel", VIOLATION)},
    "blank-labelEn": {("topicLabel", VIOLATION)},
    "two-labelEn": {("topicLabel", VIOLATION)},
    "number-labelEn": {("topicLabel", VIOLATION)},
    "missing-depth": {("depth", VIOLATION)},
    "two-depth": {("depth", VIOLATION), ("TopicDepth", VIOLATION)},
    "text-depth": {("depth", VIOLATION), ("TopicDepth", VIOLATION)},
    "depth-zero": {("depth", VIOLATION), ("TopicDepth", VIOLATION)},
    "decimal-depth": {("depth", VIOLATION)},
    "depth-too-deep": {("TopicDepth", VIOLATION)},
    "depth-equals-parent": {("TopicDepth", VIOLATION)},
    "root-not-one": {("TopicDepth", VIOLATION)},
    "two-parents": {("oneParent", VIOLATION)},
    "nested-only-by-hasSubtopic": {("TopicDepth", VIOLATION)},
    "second-parent-by-hasSubtopic": {("oneParent", VIOLATION)},
    "parent-not-topic": {("parentTopic", VIOLATION)},
    "subtopic-not-topic": {("hasSubtopic", VIOLATION)},
    "seeAlso-not-topic": {("seeAlso", VIOLATION)},
    "passage-not-passage": {("topicPassage", VIOLATION)},
    "score-on-topic": {("Topic", VIOLATION), ("ScoreOnlyRelevant", VIOLATION)},
    "undeclared-topic": {("Topic", VIOLATION)},
    "missing-search-label": {("searchLabel", VIOLATION)},
    "blank-search-label": {("searchLabel", VIOLATION)},
    "two-search-label": {("searchLabel", VIOLATION)},
    "number-search-label": {("searchLabel", VIOLATION)},
    "relevantTo-not-passage": {("relevantTo", VIOLATION)},
    "score-on-search-topic": {("SearchTopic", VIOLATION), ("ScoreOnlyRelevant", VIOLATION)},
    "untyped-depth": {("TopicTyped", VIOLATION)},
    "untyped-parentTopic": {("TopicTyped", VIOLATION)},
    "untyped-hasSubtopic": {("TopicTyped", VIOLATION)},
    "untyped-seeAlso": {("TopicTyped", VIOLATION)},
    "untyped-topicPassage": {("TopicTyped", VIOLATION)},
    "untyped-relevantTo": {("SearchTopicTyped", VIOLATION)},
    "relevant-without-score": {("RelevantScored", VIOLATION)},
    "score-on-other-claim": {("ScoreOnlyRelevant", VIOLATION)},
    "unresolved-not-seeAlso": {("UnresolvedSeeAlso", VIOLATION)},
    "unresolved-not-topic": {("UnresolvedSeeAlso", VIOLATION)},
    "unresolved-no-predicate": {("UnresolvedSeeAlso", VIOLATION)},
}


class TopicShapesTest(unittest.TestCase):
    def test_each_fixture_reports_exactly_its_rule(self):
        for case, expected in CASES.items():
            with self.subTest(case=case):
                self.assertEqual(findings("topics", case), expected)


if __name__ == "__main__":
    unittest.main()
