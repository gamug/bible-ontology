"""TASK-081: the read, written and left-out lines of a unit, and the check that they add up (FR-014, adr-025)."""

import unittest

from bible_ontology.report import Count, reconcile, report_text


class ReconcileTest(unittest.TestCase):
    def test_the_three_lines_name_the_unit_and_carry_no_line_or_tag(self):
        lines = reconcile("TIPNR records", read=10, written=7, left_out=3)
        self.assertEqual(
            [(c.line, c.tag, c.reason, c.text) for c in lines],
            [
                (None, None, "TIPNR records read", "10"),
                (None, None, "TIPNR records written", "7"),
                (None, None, "TIPNR records left out", "3"),
            ],
        )
        self.assertTrue(all(isinstance(c, Count) for c in lines))

    def test_the_lines_reach_the_report_as_count_rows(self):
        text = report_text(reconcile("rows", read=2, written=2, left_out=0))
        self.assertIn("\t\trows read\t2\n", text)

    def test_counts_that_do_not_add_up_are_refused(self):
        for read, written, left_out in ((10, 7, 2), (10, 7, 4), (1, 2, -1), (0, 1, 0)):
            with self.subTest(read=read, written=written, left_out=left_out), self.assertRaises(ValueError):
                reconcile("rows", read=read, written=written, left_out=left_out)

    def test_a_count_that_is_not_an_integer_or_is_negative_is_refused(self):
        for read, written, left_out in ((2.0, 1, 1), ("2", 1, 1), (True, 1, 0), (-1, -2, 1), (2, 1, True)):
            with self.subTest(read=read, written=written, left_out=left_out), self.assertRaises(ValueError):
                reconcile("rows", read=read, written=written, left_out=left_out)

    def test_nothing_read_is_a_valid_unit(self):
        self.assertEqual([c.text for c in reconcile("rows", read=0, written=0, left_out=0)], ["0", "0", "0"])


if __name__ == "__main__":
    unittest.main()
