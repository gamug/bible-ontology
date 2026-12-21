"""TASK-030: ontology/shapes/core.ttl constrains every bo:Claim."""

import unittest

from shacl_helper import findings

VIOLATION, WARNING = "Violation", "Warning"

# Each fixture breaks one rule; the value is exactly what must be reported.
CASES = {
    "conforming": set(),
    "missing-subject": {("claimSubject", VIOLATION)},
    "missing-predicate": {("ClaimPredicateRequired", VIOLATION)},
    "missing-object": {("ClaimObjectRequired", VIOLATION)},
    "missing-source": {("source", VIOLATION)},
    "source-not-a-source": {("source", VIOLATION)},
    "predicate-not-a-property": {("ClaimPredicateDeclared", VIOLATION)},
    "no-shortcut": {("ClaimShortcut", VIOLATION)},
    "backed-by-not-a-passage": {("backedBy", VIOLATION)},
    "bad-marker": {("marker", VIOLATION)},
    "bad-votes-type": {("votes", VIOLATION)},
    "bad-score-type": {("score", VIOLATION)},
    "mixed-signals": {("ClaimOneSignal", VIOLATION)},
    "descent-without-marker": {("ClaimDescentKind", VIOLATION)},
    "no-verse-but-backed": {("ClaimNoVerseUnbacked", VIOLATION)},
    "unbacked": {("ClaimBacking", WARNING)},
    "unresolved": {("ClaimUnresolvedTarget", WARNING)},
    "unresolved-with-object": {("ClaimUnresolvedHasNoObject", VIOLATION), ("ClaimUnresolvedTarget", WARNING)},
    "undeclared-property": {("Claim", VIOLATION)},
    "literal-object": {("claimObject", VIOLATION)},
    "untyped-claim": {("ClaimTyped", VIOLATION)},
    # A subclass of Claim is checked too: the shortcut ex:passage bo:alignsTo ex:other is missing.
    "subclass-claim": {("ClaimShortcut", VIOLATION)},
    "two-subjects": {("claimSubject", VIOLATION)},
    "two-predicates": {("claimPredicate", VIOLATION)},
    "two-objects": {("claimObject", VIOLATION)},
    "two-sources": {("source", VIOLATION)},
    "literal-subject": {("claimSubject", VIOLATION), ("ClaimShortcut", VIOLATION)},
    "literal-predicate": {
        ("claimPredicate", VIOLATION),
        ("ClaimPredicateDeclared", VIOLATION),
        ("ClaimShortcut", VIOLATION),
    },
    "two-markers": {("marker", VIOLATION)},
    "two-votes": {("votes", VIOLATION)},
    "two-scores": {("score", VIOLATION)},
    "bad-descent-type": {("descentKind", VIOLATION)},
    "two-descent-kinds": {("descentKind", VIOLATION)},
    "bad-no-verse-type": {("noVerseInSource", VIOLATION)},
    "two-no-verse": {("noVerseInSource", VIOLATION)},
    "bad-unresolved-type": {("unresolvedTarget", VIOLATION), ("ClaimUnresolvedTarget", WARNING)},
    "empty-unresolved": {("unresolvedTarget", VIOLATION), ("ClaimUnresolvedTarget", WARNING)},
    "two-unresolved": {("unresolvedTarget", VIOLATION), ("ClaimUnresolvedTarget", WARNING)},
    "untyped-subject": {("ClaimTyped", VIOLATION)},
    "untyped-predicate": {("ClaimTyped", VIOLATION)},
    "untyped-object": {("ClaimTyped", VIOLATION)},
}


class CoreShapesTest(unittest.TestCase):
    def test_each_fixture_reports_exactly_its_rule(self):
        for case, expected in CASES.items():
            with self.subTest(case=case):
                self.assertEqual(findings("core", case), expected)


if __name__ == "__main__":
    unittest.main()
