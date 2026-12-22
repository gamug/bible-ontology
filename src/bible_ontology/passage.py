"""Passages as book-chapter-verse references, never Bible text (adr-003, adr-007, adr-008)."""

import re
from dataclasses import dataclass
from functools import cache
from pathlib import Path

from rdflib import Graph, Namespace

BASE = "https://gamug.github.io/bible-ontology/"
BO = Namespace(f"{BASE}ns#")
ONTOLOGY_BOOKS = Path(__file__).parents[2] / "ontology" / "passage.ttl"
SOURCES = ("tipnr", "nave", "openbible")
LAST_VERSE = 999  # sentinel: the end of a chapter, whatever the versification


class PassageError(ValueError):
    """A reference that cannot be turned into a passage; it is reported, never guessed."""


@dataclass(frozen=True)
class Book:
    usfm: str
    order: int

    def __post_init__(self):
        if not re.fullmatch(r"[1-9A-Z][A-Z0-9]{2}", self.usfm):
            raise PassageError(f"not a USFM book code: {self.usfm!r}")
        if type(self.order) is not int or not 1 <= self.order <= 66:
            raise PassageError(f"{self.usfm}: the book order is 1 to 66, got {self.order!r}")


@dataclass(frozen=True)
class Passage:
    """A verse, a range or a whole chapter of one book."""

    book: Book
    from_chapter: int
    from_verse: int
    to_chapter: int
    to_verse: int

    def __post_init__(self):
        numbers = (self.from_chapter, self.from_verse, self.to_chapter, self.to_verse)
        if any(type(n) is not int or not 1 <= n <= LAST_VERSE for n in numbers):
            raise PassageError(f"{self.book.usfm}: chapters and verses are integers from 1 to 999, got {numbers}")
        if self.from_verse == LAST_VERSE:
            raise PassageError(f"{self.book.usfm}: no passage starts at verse 999")
        if self.from_ordinal > self.to_ordinal:
            raise PassageError(f"{self.book.usfm}: the range ends before it starts, got {numbers}")

    def _ordinal(self, chapter: int, verse: int) -> int:
        return self.book.order * 1_000_000 + chapter * 1_000 + verse

    @property
    def from_ordinal(self) -> int:
        return self._ordinal(self.from_chapter, self.from_verse)

    @property
    def to_ordinal(self) -> int:
        return self._ordinal(self.to_chapter, self.to_verse)

    @property
    def whole_chapter(self) -> bool:
        return self.from_chapter == self.to_chapter and self.from_verse == 1 and self.to_verse == LAST_VERSE

    @property
    def key(self) -> str:
        """`GEN.1.1`, `GEN.1.1-GEN.1.3` or `GEN.1` (adr-008)."""
        if self.whole_chapter:
            return f"{self.book.usfm}.{self.from_chapter}"
        start = f"{self.book.usfm}.{self.from_chapter}.{self.from_verse}"
        if self.from_ordinal == self.to_ordinal:
            return start
        return f"{start}-{self.book.usfm}.{self.to_chapter}.{self.to_verse}"

    @property
    def iri(self) -> str:
        return f"{BASE}id/passage/{self.key}"


def chapters(book: Book, first: int, last: int | None = None) -> Passage:
    """Whole chapters: one is a chapter reference, several are a range up to verse 999."""
    return Passage(book, first, 1, first if last is None else last, LAST_VERSE)


class Books:
    """The book vocabulary and each source's codes for it, read from the Book individuals."""

    def __init__(self, graph: Graph):
        self._usfm: dict[str, Book] = {}
        self._codes: dict[tuple[str, str], Book] = {}
        for node, usfm in graph.subject_objects(BO.usfmCode):
            book = Book(str(usfm), int(graph.value(node, BO.bookOrder)))
            self._usfm[book.usfm] = book
            for source in SOURCES:
                for code in graph.objects(node, BO[f"{source}BookCode"]):
                    if self._codes.setdefault((source, str(code)), book) != book:
                        raise PassageError(f"{source} book code {code!r} names two books")

    def __len__(self) -> int:
        return len(self._usfm)

    def codes(self, source: str) -> frozenset[str]:
        """Every code the given source uses for a book."""
        return frozenset(code for name, code in self._codes if name == source)

    def by_usfm(self, code: str) -> Book:
        try:
            return self._usfm[code]
        except KeyError:
            raise PassageError(f"unknown USFM book code {code!r}") from None

    def by_source(self, source: str, code: str) -> Book:
        try:
            return self._codes[source, code]
        except KeyError:
            raise PassageError(f"unmapped {source} book code {code!r}") from None


@cache
def ontology_books() -> Books:
    return Books(Graph().parse(ONTOLOGY_BOOKS, format="turtle"))
