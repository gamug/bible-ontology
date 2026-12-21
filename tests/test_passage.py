"""TASK-038: passage values follow adr-007 (ordinals, whole chapters) and adr-008 (keys, IRIs, book codes)."""

import unittest

from rdflib import Graph, Literal

from bible_ontology.passage import BO, Book, Books, Passage, PassageError, chapters, ontology_books

GEN = Book("GEN", 1)
JOB = Book("JOB", 18)


class PassageTest(unittest.TestCase):
    def test_verse(self):
        passage = Passage(GEN, 1, 2, 1, 2)
        self.assertEqual(passage.key, "GEN.1.2")
        self.assertEqual(passage.iri, "https://gamug.github.io/bible-ontology/id/passage/GEN.1.2")
        self.assertEqual((passage.from_ordinal, passage.to_ordinal), (1001002, 1001002))
        self.assertFalse(passage.whole_chapter)

    def test_range_across_chapters(self):
        passage = Passage(JOB, 1, 3, 2, 4)
        self.assertEqual(passage.key, "JOB.1.3-JOB.2.4")
        self.assertEqual((passage.from_ordinal, passage.to_ordinal), (18001003, 18002004))
        self.assertFalse(passage.whole_chapter)

    def test_one_whole_chapter(self):
        passage = chapters(GEN, 3)
        self.assertEqual(passage, Passage(GEN, 3, 1, 3, 999))
        self.assertEqual(passage.key, "GEN.3")
        self.assertTrue(passage.whole_chapter)

    def test_several_whole_chapters_are_a_range(self):
        passage = chapters(GEN, 1, 3)
        self.assertEqual(passage.key, "GEN.1.1-GEN.3.999")
        self.assertFalse(passage.whole_chapter)

    def test_impossible_references_are_rejected(self):
        for endpoints in [
            (0, 1, 1, 1),
            (1, 0, 1, 1),
            (1, 1, 1000, 1),
            (1, 1, 1, 1000),
            (2, 1, 1, 1),
            (1, 5, 1, 4),
            (1, 999, 1, 999),
            (1, 999, 2, 3),
            (True, 1, 1, 1),
            ("1", 1, 1, 1),
            (1.0, 1, 1, 1),
        ]:
            with self.subTest(endpoints=endpoints), self.assertRaises(PassageError):
                Passage(GEN, *endpoints)


class BookTest(unittest.TestCase):
    def test_a_book_outside_the_canon_is_rejected(self):
        for usfm, order in [("XXX", 0), ("XXX", 67), ("GEN", True), ("GEN", "1"), ("gen", 1), ("Gen.1", 1), ("", 1)]:
            with self.subTest(usfm=usfm, order=order), self.assertRaises(PassageError):
                Book(usfm, order)


def graph(*codes) -> Graph:
    """Invented books with invented per-source codes."""
    data = Graph()
    for usfm, order, source, code in codes:
        node = BO[f"test-{usfm}"]
        data.add((node, BO.usfmCode, Literal(usfm)))
        data.add((node, BO.bookOrder, Literal(order)))
        if source:
            data.add((node, BO[f"{source}BookCode"], Literal(code)))
    return data


class BooksTest(unittest.TestCase):
    def test_ontology_holds_the_66_books(self):
        books = ontology_books()
        self.assertEqual(books.by_usfm("GEN"), GEN)
        self.assertEqual(books.by_usfm("REV"), Book("REV", 66))
        self.assertEqual(len(books), 66)

    def test_ontology_maps_the_tipnr_codes(self):
        books = ontology_books()
        self.assertEqual(books.by_source("tipnr", "Gen"), GEN)
        self.assertEqual(books.by_source("tipnr", "Rev"), Book("REV", 66))
        self.assertEqual(books.by_source("tipnr", "1Sa"), Book("1SA", 9))
        with self.assertRaises(PassageError):
            books.by_source("tipnr", "GEN")

    def test_source_codes(self):
        books = Books(graph(("GEN", 1, "tipnr", "Gn"), ("GEN", 1, "tipnr", "Gen"), ("EXO", 2, "openbible", "Ex")))
        self.assertEqual(books.by_source("tipnr", "Gn"), GEN)
        self.assertEqual(books.by_source("tipnr", "Gen"), GEN)
        self.assertEqual(books.by_source("openbible", "Ex"), Book("EXO", 2))

    def test_unmapped_codes_are_errors(self):
        books = Books(graph(("GEN", 1, "tipnr", "Gn")))
        for lookup in (
            lambda: books.by_usfm("XXX"),
            lambda: books.by_usfm("gen"),
            lambda: books.by_source("tipnr", "GEN"),
            lambda: books.by_source("nave", "Gn"),
            lambda: books.by_source("other", "Gn"),
        ):
            with self.assertRaises(PassageError):
                lookup()

    def test_one_source_code_for_two_books_is_an_error(self):
        with self.assertRaises(PassageError):
            Books(graph(("GEN", 1, "nave", "X"), ("EXO", 2, "nave", "X")))


if __name__ == "__main__":
    unittest.main()
