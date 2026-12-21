"""TASK-035: ontology/shapes/edges.ttl constrains the relations, name matches and shortcut triples."""

import unittest

from shacl_helper import findings

VIOLATION = "Violation"

# Each fixture breaks one rule; the value is exactly what must be reported. Claim structure is
# core.ttl's, so the claims here carry only what these shapes read.
CASES = {
    "conforming": set(),
    "parentOf-wrong-subject": {("parentOfDomain", VIOLATION)},
    "parentOf-wrong-object": {("parentOfRange", VIOLATION)},
    "parentOf-unclaimed": {("ShortcutClaimed", VIOLATION)},
    "childOf-wrong-subject": {("childOfDomain", VIOLATION)},
    "childOf-wrong-object": {("childOfRange", VIOLATION)},
    "childOf-unclaimed": {("ShortcutClaimed", VIOLATION)},
    "siblingOf-wrong-subject": {("siblingOfDomain", VIOLATION)},
    "siblingOf-wrong-object": {("siblingOfRange", VIOLATION)},
    "siblingOf-unclaimed": {("ShortcutClaimed", VIOLATION)},
    "partnerOf-wrong-subject": {("partnerOfDomain", VIOLATION)},
    "partnerOf-wrong-object": {("partnerOfRange", VIOLATION)},
    "partnerOf-unclaimed": {("ShortcutClaimed", VIOLATION)},
    "ancestorOf-wrong-subject": {("ancestorOfDomain", VIOLATION)},
    "ancestorOf-wrong-object": {("ancestorOfRange", VIOLATION)},
    "ancestorOf-unclaimed": {("ShortcutClaimed", VIOLATION)},
    "descendantOf-wrong-subject": {("descendantOfDomain", VIOLATION)},
    "descendantOf-wrong-object": {("descendantOfRange", VIOLATION)},
    "descendantOf-unclaimed": {("ShortcutClaimed", VIOLATION)},
    "memberOfTribe-wrong-subject": {("memberOfTribeDomain", VIOLATION)},
    "memberOfTribe-wrong-object": {("memberOfTribeRange", VIOLATION)},
    "memberOfTribe-unclaimed": {("ShortcutClaimed", VIOLATION)},
    "hasLocation-wrong-subject": {("hasLocationDomain", VIOLATION)},
    "hasLocation-wrong-object": {("hasLocationRange", VIOLATION)},
    "hasLocation-unclaimed": {("ShortcutClaimed", VIOLATION)},
    "crossReference-wrong-subject": {("crossReferenceDomain", VIOLATION)},
    "crossReference-wrong-object": {("crossReferenceRange", VIOLATION)},
    "crossReference-unclaimed": {("ShortcutClaimed", VIOLATION)},
    "alignsTo-unclaimed": {("ShortcutClaimed", VIOLATION)},
    "parentTopic-unclaimed": {("ShortcutClaimed", VIOLATION)},
    "hasSubtopic-unclaimed": {("ShortcutClaimed", VIOLATION)},
    "seeAlso-unclaimed": {("ShortcutClaimed", VIOLATION)},
    "topicPassage-unclaimed": {("ShortcutClaimed", VIOLATION)},
    "relevantTo-unclaimed": {("ShortcutClaimed", VIOLATION)},
    "hasForm-unclaimed": {("ShortcutClaimed", VIOLATION)},
    "formOf-unclaimed": {("ShortcutClaimed", VIOLATION)},
    "occursIn-unclaimed": {("OccurrenceClaimed", VIOLATION)},
    "name-links-claimed": set(),
    "describes-unclaimed": set(),
    "claimed-another-object": {("ShortcutClaimed", VIOLATION)},
    "claimed-another-predicate": {("ShortcutClaimed", VIOLATION)},
    "reverse-not-inverse": {("ShortcutClaimed", VIOLATION)},
    "crossReference-no-votes": {("CrossReferenceVotes", VIOLATION)},
    "crossReference-nine-votes": {("CrossReferenceVotes", VIOLATION)},
    "votes-on-other-claim": {("VotesOnlyCrossReference", VIOLATION)},
    "marker-on-crossReference": {("MarkerOnlyFamily", VIOLATION)},
    "marker-on-hasLocation": {("MarkerOnlyFamily", VIOLATION)},
    "marker-without-predicate": {("MarkerOnlyFamily", VIOLATION)},
    "marker-on-family": set(),
    "match-missing-nameMatchTarget": {("nameMatchTarget", VIOLATION)},
    "match-missing-method": {("method", VIOLATION)},
    "match-missing-ambiguous": {("ambiguous", VIOLATION)},
    "match-missing-candidateCount": {("candidateCount", VIOLATION)},
    "match-missing-claimSubject": {("nameMatchSubject", VIOLATION)},
    "match-two-targets": {("nameMatchTarget", VIOLATION)},
    "match-target-not-entity": {("nameMatchTarget", VIOLATION)},
    "match-subject-not-topic": {("nameMatchSubject", VIOLATION)},
    "match-unknown-method": {("method", VIOLATION)},
    "match-two-methods": {("method", VIOLATION)},
    "match-two-ambiguous": {("ambiguous", VIOLATION), ("AmbiguousExactly", VIOLATION)},
    "match-text-ambiguous": {("ambiguous", VIOLATION), ("AmbiguousExactly", VIOLATION)},
    "match-two-counts": {("candidateCount", VIOLATION), ("AmbiguousExactly", VIOLATION)},
    "match-zero-count": {("candidateCount", VIOLATION)},
    "match-decimal-count": {("candidateCount", VIOLATION)},
    "match-ambiguous-single": {("AmbiguousExactly", VIOLATION)},
    "match-unflagged-several": {("AmbiguousExactly", VIOLATION)},
    "match-has-object": {("nameMatchNoObject", VIOLATION)},
    "match-has-predicate": {("nameMatchNoPredicate", VIOLATION)},
    "method-on-plain-claim": {("NameMatchTyped", VIOLATION)},
    "ambiguous-on-plain-claim": {("NameMatchTyped", VIOLATION)},
    "candidateCount-on-plain-claim": {("NameMatchTyped", VIOLATION)},
    "nameMatchTarget-on-plain-claim": {("NameMatchTyped", VIOLATION)},
    "chainable-not-boolean": {("chainable", VIOLATION)},
    "two-chainable": {("chainable", VIOLATION)},
    "two-depth-limits": {("suggestedMaxDepth", VIOLATION)},
    "depth-limit-zero": {("suggestedMaxDepth", VIOLATION)},
    "depth-limit-not-integer": {("suggestedMaxDepth", VIOLATION)},
}


class EdgeShapesTest(unittest.TestCase):
    def test_each_fixture_reports_exactly_its_rule(self):
        for case, expected in CASES.items():
            with self.subTest(case=case):
                self.assertEqual(findings("edges", case), expected)


if __name__ == "__main__":
    unittest.main()
