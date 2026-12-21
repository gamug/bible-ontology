"""TASK-032: ontology/shapes/passage.ttl constrains books, passages and alignment claims."""

import unittest

from shacl_helper import findings

VIOLATION = "Violation"

# Each fixture breaks one rule; the value is exactly what must be reported. A fixture with two
# values or a text value also breaks the rules that compare them, and an extra book
# necessarily repeats a code or an order.
CASES = {
    "conforming": set(),
    "missing-book": {("book", VIOLATION)},
    "missing-fromChapter": {("fromChapter", VIOLATION)},
    "missing-fromVerse": {("fromVerse", VIOLATION)},
    "missing-toChapter": {("toChapter", VIOLATION)},
    "missing-toVerse": {("toVerse", VIOLATION)},
    "missing-fromOrdinal": {("fromOrdinal", VIOLATION)},
    "missing-toOrdinal": {("toOrdinal", VIOLATION)},
    "two-book": {("PassageFromOrdinal", VIOLATION), ("PassageToOrdinal", VIOLATION), ("book", VIOLATION)},
    "two-fromChapter": {("PassageFromOrdinal", VIOLATION), ("PassageOrder", VIOLATION), ("fromChapter", VIOLATION)},
    "two-fromVerse": {("PassageFromOrdinal", VIOLATION), ("fromVerse", VIOLATION)},
    "two-toChapter": {("PassageToOrdinal", VIOLATION), ("toChapter", VIOLATION)},
    "two-toVerse": {("PassageToOrdinal", VIOLATION), ("toVerse", VIOLATION)},
    "two-fromOrdinal": {("PassageFromOrdinal", VIOLATION), ("fromOrdinal", VIOLATION)},
    "two-toOrdinal": {("PassageToOrdinal", VIOLATION), ("toOrdinal", VIOLATION)},
    "two-wholeChapter": {("PassageWholeChapter", VIOLATION), ("wholeChapter", VIOLATION)},
    "text-fromChapter": {("PassageOrder", VIOLATION), ("fromChapter", VIOLATION)},
    "text-fromVerse": {("PassageOrder", VIOLATION), ("fromVerse", VIOLATION)},
    "text-toChapter": {("toChapter", VIOLATION)},
    "text-toVerse": {("toVerse", VIOLATION)},
    "text-fromOrdinal": {("PassageFromOrdinal", VIOLATION), ("fromOrdinal", VIOLATION)},
    "text-toOrdinal": {("PassageToOrdinal", VIOLATION), ("toOrdinal", VIOLATION)},
    "text-wholeChapter": {("PassageWholeChapter", VIOLATION), ("wholeChapter", VIOLATION)},
    "zero-fromChapter": {("fromChapter", VIOLATION)},
    "zero-fromVerse": {("fromVerse", VIOLATION)},
    "zero-toChapter": {("fromChapter", VIOLATION), ("toChapter", VIOLATION)},
    "zero-toVerse": {("PassageOrder", VIOLATION), ("toVerse", VIOLATION)},
    "huge-fromChapter": {("fromChapter", VIOLATION), ("toChapter", VIOLATION)},
    "huge-verse": {("fromVerse", VIOLATION), ("toVerse", VIOLATION)},
    "book-not-a-book": {("book", VIOLATION)},
    "wrong-fromOrdinal": {("PassageFromOrdinal", VIOLATION)},
    "wrong-toOrdinal": {("PassageToOrdinal", VIOLATION)},
    "reversed": {("PassageOrder", VIOLATION)},
    "reversed-chapters": {("PassageOrder", VIOLATION)},
    "whole-not-flagged": {("PassageWholeChapter", VIOLATION)},
    "flag-on-partial": {("PassageWholeChapter", VIOLATION)},
    "undeclared-passage-property": {("Passage", VIOLATION)},
    "untyped-passage": {("PassageTyped", VIOLATION)},
    "untyped-alignment-end": {("PassageTyped", VIOLATION)},
    "alignsTo-not-a-passage": {("alignsTo", VIOLATION)},
    "alignment-subject-not-passage": {("alignmentSubject", VIOLATION)},
    "alignment-object-not-passage": {("alignmentObject", VIOLATION)},
    "alignment-wrong-predicate": {("alignmentPredicate", VIOLATION)},
    "bad-code": {("oneBookPerOrder", VIOLATION), ("usfmCode", VIOLATION)},
    "missing-code": {("oneBookPerOrder", VIOLATION), ("usfmCode", VIOLATION)},
    "two-codes": {("oneBookPerCode", VIOLATION), ("oneBookPerOrder", VIOLATION), ("usfmCode", VIOLATION)},
    "missing-order": {("bookOrder", VIOLATION), ("oneBookPerCode", VIOLATION)},
    "two-orders": {("bookOrder", VIOLATION), ("oneBookPerCode", VIOLATION), ("oneBookPerOrder", VIOLATION)},
    "order-zero": {("bookOrder", VIOLATION), ("oneBookPerCode", VIOLATION)},
    "order-67": {("bookOrder", VIOLATION), ("oneBookPerCode", VIOLATION)},
    "text-order": {("bookOrder", VIOLATION), ("oneBookPerCode", VIOLATION)},
    "undeclared-book-property": {("Book", VIOLATION)},
    "untyped-book": {("BookTyped", VIOLATION), ("oneBookPerCode", VIOLATION)},
    "untyped-bookOrder": {("BookTyped", VIOLATION), ("oneBookPerOrder", VIOLATION)},
    "untyped-tipnrBookCode": {("BookTyped", VIOLATION)},
    "untyped-naveBookCode": {("BookTyped", VIOLATION)},
    "untyped-openbibleBookCode": {("BookTyped", VIOLATION)},
    "untyped-book-only": {("PassageTyped", VIOLATION)},
    "untyped-fromVerse-only": {("PassageTyped", VIOLATION)},
    "untyped-toChapter-only": {("PassageTyped", VIOLATION)},
    "untyped-toVerse-only": {("PassageTyped", VIOLATION)},
    "untyped-fromOrdinal-only": {("PassageTyped", VIOLATION)},
    "untyped-toOrdinal-only": {("PassageTyped", VIOLATION)},
    "untyped-wholeChapter-only": {("PassageTyped", VIOLATION)},
    "decimal-fromChapter": {("fromChapter", VIOLATION)},
    "decimal-fromVerse": {("fromVerse", VIOLATION)},
    "decimal-toChapter": {("toChapter", VIOLATION)},
    "decimal-toVerse": {("toVerse", VIOLATION)},
    "decimal-order": {("bookOrder", VIOLATION), ("oneBookPerCode", VIOLATION)},
    "duplicate-code": {("oneBookPerCode", VIOLATION), ("bookOrder", VIOLATION)},
    "duplicate-order": {("oneBookPerOrder", VIOLATION), ("usfmCode", VIOLATION)},
}


class PassageShapesTest(unittest.TestCase):
    def test_each_fixture_reports_exactly_its_rule(self):
        for case, expected in CASES.items():
            with self.subTest(case=case):
                self.assertEqual(findings("passage", case), expected)


if __name__ == "__main__":
    unittest.main()
