"""TASK-058: read the OpenBible cross-reference rows, and report what cannot be read (FR-009, FR-014)."""

import io
import tempfile
import unittest
import zipfile
from pathlib import Path

from openbible_text import table

from bible_ontology.openbible import MEMBER, OpenBibleError, parse, read
from bible_ontology.passage import Book, Passage

GEN = Book("GEN", 1)
EXO = Book("EXO", 2)


class RowsTest(unittest.TestCase):
    def test_a_row_with_enough_votes_is_a_verse_and_its_target(self):
        found = parse(table(("Gen.1.1", "Exod.3.4", 12), ("Gen.1.2", "Gen.2.1-Gen.2.3", 10)))
        self.assertEqual(found.problems, ())
        self.assertEqual(
            [(r.line, r.source, r.target, r.votes) for r in found.rows],
            [
                (2, Passage(GEN, 1, 1, 1, 1), Passage(EXO, 3, 4, 3, 4), 12),
                (3, Passage(GEN, 1, 2, 1, 2), Passage(GEN, 2, 1, 2, 3), 10),
            ],
        )

    def test_a_range_across_chapters_keeps_both_bounds(self):
        (row,) = parse(table(("Gen.1.1", "Gen.1.30-Gen.2.4", 11))).rows
        self.assertEqual(row.target, Passage(GEN, 1, 30, 2, 4))

    def test_rows_under_ten_votes_are_counted_and_not_read(self):
        found = parse(table(("Gen.1.1", "Gen.1.2", 9), ("Gen.1.1", "Gen.1.3", -4), ("Nope.1.1", "Gen.1.4", 3)))
        self.assertEqual((found.rows, found.problems, found.below), ((), (), 3))

    def test_the_threshold_is_a_parameter(self):
        self.assertEqual(len(parse(table(("Gen.1.1", "Gen.1.2", 9)), minimum=9).rows), 1)


class ReportTest(unittest.TestCase):
    def reported(self, *row):
        found = parse(table(("Gen.1.1", "Gen.1.2", 20), row))
        self.assertEqual(len(found.rows), 1)
        (problem,) = found.problems
        self.assertEqual((problem.line, problem.tag), (3, row[0]))
        self.assertEqual(problem.text, "\t".join(str(c) for c in row))
        return problem.reason

    def test_a_range_across_books_cannot_be_one_passage(self):
        self.assertEqual(
            self.reported("Gen.50.1", "Gen.50.26-Exod.1.5", 15),
            "range not written: it crosses from one book to another",
        )

    def test_a_book_code_outside_the_crosswalk_is_reported(self):
        self.assertIn("unmapped openbible book code 'Nope'", self.reported("Nope.1.1", "Gen.1.2", 15))

    def test_a_malformed_reference_is_reported(self):
        self.assertEqual(self.reported("Gen.1", "Gen.1.2", 15), "reference not read: 'Gen.1'")
        self.assertEqual(self.reported("Gen.1.1", "Gen.1.x", 15), "reference not read: 'Gen.1.x'")

    def test_a_range_that_ends_before_it_starts_is_reported(self):
        self.assertIn("ends before it starts", self.reported("Gen.1.1", "Gen.1.9-Gen.1.2", 15))

    def test_a_row_with_the_wrong_shape_is_reported(self):
        found = parse(table(("Gen.1.1", "Gen.1.2", "many"), ("Gen.1.1", "Gen.1.3", 14)))
        self.assertEqual([r.line for r in found.rows], [3])
        (problem,) = found.problems
        self.assertEqual((problem.line, problem.reason), (2, "row not read: the votes are not a whole number"))

    def test_a_short_row_is_reported_with_its_line(self):
        found = parse("From Verse\tTo Verse\tVotes\t#x\nGen.1.1\tGen.1.2\n")
        (problem,) = found.problems
        self.assertEqual((problem.line, problem.reason), (2, "row not read: it has 2 columns, not 3"))

    def test_nothing_is_dropped_silently(self):
        found = parse(
            table(("Gen.1.1", "Gen.1.2", 20), ("Gen.1.1", "Gen.1.3", 3), ("Gen.1", "Gen.1.4", 30), ("Gen.1.1", "x", 1))
        )
        self.assertEqual(len(found.rows) + len(found.problems) + found.below, 4)

    def test_a_file_that_is_not_the_table_is_refused(self):
        with self.assertRaises(OpenBibleError):
            parse("Verse\tVotes\nGen.1.1\t3\n")


class ZipTest(unittest.TestCase):
    def test_the_table_is_read_from_the_zip_member(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "x.zip"
            buffer = io.BytesIO()
            with zipfile.ZipFile(buffer, "w") as archive:
                archive.writestr(MEMBER, table(("Gen.1.1", "Gen.1.2", 20)))
            path.write_bytes(buffer.getvalue())
            self.assertEqual(len(parse(read(path)).rows), 1)

    def test_a_zip_without_the_table_is_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "x.zip"
            with zipfile.ZipFile(path, "w") as archive:
                archive.writestr("other.txt", "x")
            with self.assertRaises(OpenBibleError):
                read(path)
