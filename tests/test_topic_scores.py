"""TASK-061: read the OpenBible topic score rows, and report what cannot be read (FR-010, FR-014)."""

import io
import tempfile
import unittest
import zipfile
from pathlib import Path

from topic_text import table

from bible_ontology.openbible import OpenBibleError
from bible_ontology.passage import Book, Passage
from bible_ontology.topic_scores import MEMBER, parse, read

GEN = Book("GEN", 1)
EXO = Book("EXO", 2)


class RowsTest(unittest.TestCase):
    def test_a_row_is_a_topic_a_passage_and_a_score(self):
        found = parse(table(("faith", "Gen.1.1", 7), ("faith", "Exod.20.1-Exod.20.26", 100)))
        self.assertEqual(found.problems, ())
        self.assertEqual(
            [(r.line, r.topic, r.passage, r.score) for r in found.rows],
            [(2, "faith", Passage(GEN, 1, 1, 1, 1), 7), (3, "faith", Passage(EXO, 20, 1, 20, 26), 100)],
        )

    def test_a_low_score_is_kept_because_nothing_is_filtered(self):
        (row,) = parse(table(("faith", "Gen.1.1", 2))).rows
        self.assertEqual(row.score, 2)

    def test_a_trailing_space_is_removed_and_each_label_is_reported_once(self):
        found = parse(table(("afraid ", "Gen.1.1", 5), ("afraid ", "Gen.1.2", 4), ("faith", "Gen.1.3", 3)))
        self.assertEqual({r.topic for r in found.rows}, {"afraid", "faith"})
        (fix,) = found.problems
        self.assertEqual(
            (fix.line, fix.tag, fix.reason, fix.text), (2, "afraid", "fixed: trailing space removed", "afraid ")
        )


class ReportTest(unittest.TestCase):
    def reported(self, *row):
        found = parse(table(("faith", "Gen.1.1", 20), row))
        self.assertEqual(len(found.rows), 1)
        (problem,) = found.problems
        self.assertEqual((problem.line, problem.tag), (3, row[0]))
        self.assertEqual(problem.text, "\t".join(str(c) for c in row))
        return problem.reason

    def test_a_range_across_books_cannot_be_one_passage(self):
        self.assertEqual(
            self.reported("hope", "Gen.50.26-Exod.1.5", 15), "range not written: it crosses from one book to another"
        )

    def test_a_book_code_outside_the_crosswalk_is_reported(self):
        self.assertIn("unmapped openbible book code 'Nope'", self.reported("hope", "Nope.1.1", 15))

    def test_a_malformed_reference_is_reported(self):
        self.assertEqual(self.reported("hope", "Gen.1", 15), "reference not read: 'Gen.1'")

    def test_a_score_that_is_not_a_number_is_reported(self):
        self.assertEqual(self.reported("hope", "Gen.1.2", "high"), "row not read: the score is not a whole number")

    def test_an_empty_topic_is_reported(self):
        self.assertEqual(self.reported(" ", "Gen.1.2", 5), "row not read: the topic is empty")

    def test_a_short_row_is_reported_with_its_line(self):
        found = parse(table() + "hope\tGen.1.1\n")
        (problem,) = found.problems
        self.assertEqual((problem.line, problem.reason), (2, "row not read: it has 2 columns, not 3"))

    def test_nothing_is_dropped_silently(self):
        found = parse(table(("a", "Gen.1.1", 5), ("b", "Gen.1", 5), ("c", "Gen.1.2", "x")))
        self.assertEqual(len(found.rows) + len(found.problems), 3)

    def test_a_file_that_is_not_the_table_is_refused(self):
        with self.assertRaises(OpenBibleError):
            parse("Verse\tVotes\nGen.1.1\t3\n")


class ZipTest(unittest.TestCase):
    def test_the_table_is_read_from_the_zip_member(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "x.zip"
            buffer = io.BytesIO()
            with zipfile.ZipFile(buffer, "w") as archive:
                archive.writestr(MEMBER, table(("faith", "Gen.1.1", 7)))
            path.write_bytes(buffer.getvalue())
            self.assertEqual(len(parse(read(path)).rows), 1)

    def test_a_zip_without_the_table_is_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "x.zip"
            with zipfile.ZipFile(path, "w") as archive:
                archive.writestr("other.txt", "x")
            with self.assertRaises(OpenBibleError):
                read(path)
