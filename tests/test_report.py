"""TASK-051: what a conversion could not use is written to a report next to the shards (FR-014)."""

import unittest
from dataclasses import dataclass

from bible_ontology.report import Converted, report_text


@dataclass(frozen=True)
class Item:
    line: int | None
    tag: str | None
    reason: str
    text: str


class ReportTest(unittest.TestCase):
    def test_one_line_per_item_after_a_header(self):
        text = report_text([Item(12, "Zorin@Gen.1.1", "no coordinate", "https://x/@,14z")])
        self.assertEqual(
            text.splitlines(), ["line\trecord\treason\ttext", "12\tZorin@Gen.1.1\tno coordinate\thttps://x/@,14z"]
        )
        self.assertTrue(text.endswith("\n"))

    def test_an_empty_report_is_just_the_header(self):
        self.assertEqual(report_text([]), "line\trecord\treason\ttext\n")

    def test_the_order_does_not_depend_on_the_order_given(self):
        a, b, c = Item(5, "B", "r", "x"), Item(5, "A", "r", "x"), Item(2, "Z", "r", "x")
        self.assertEqual(report_text([a, b, c]), report_text([c, b, a]))
        self.assertEqual([row.split("\t")[0] for row in report_text([a, b, c]).splitlines()[1:]], ["2", "5", "5"])

    def test_tabs_new_lines_and_backslashes_cannot_break_a_row(self):
        text = report_text([Item(1, None, "a\tb", "first\nsecond\\third\r")])
        (row,) = text.splitlines()[1:]
        self.assertEqual(row.split("\t"), ["1", "", "a\\tb", "first\\nsecond\\\\third\\r"])

    def test_an_item_with_no_line_has_an_empty_line_column(self):
        (row,) = report_text([Item(None, None, "column not imported", "x")]).splitlines()[1:]
        self.assertTrue(row.startswith("\t\t"))

    def test_converted_keeps_the_graphs_and_the_items(self):
        converted = Converted({"a": object()}, [Item(1, None, "r", "t")])
        self.assertEqual(list(converted.kinds), ["a"])
        self.assertEqual(len(converted.skipped), 1)
        self.assertEqual(Converted({}).skipped, ())


if __name__ == "__main__":
    unittest.main()
