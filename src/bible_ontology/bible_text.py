"""Verse text from the owner's local Bible file (FR-027, adr-037); the repository stores no Bible text."""

import csv
from bisect import bisect_left, bisect_right
from pathlib import Path

DEFAULT_PATH = Path("bible/rvg_2004.csv")
HEADER = ("Verse ID", "Book Name", "Book Number", "Chapter", "Verse", "Text")

# Book Number (= bo:bookOrder) to bo:usfmCode; a test compares this table with ontology/passage.ttl.
_CODES = [
    "GEN",
    "EXO",
    "LEV",
    "NUM",
    "DEU",
    "JOS",
    "JDG",
    "RUT",
    "1SA",
    "2SA",
    "1KI",
    "2KI",
    "1CH",
    "2CH",
    "EZR",
    "NEH",
    "EST",
    "JOB",
    "PSA",
    "PRO",
    "ECC",
    "SNG",
    "ISA",
    "JER",
    "LAM",
    "EZK",
    "DAN",
    "HOS",
    "JOL",
    "AMO",
    "OBA",
    "JON",
    "MIC",
    "NAM",
    "HAB",
    "ZEP",
    "HAG",
    "ZEC",
    "MAL",
    "MAT",
    "MRK",
    "LUK",
    "JHN",
    "ACT",
    "ROM",
    "1CO",
    "2CO",
    "GAL",
    "EPH",
    "PHP",
    "COL",
    "1TH",
    "2TH",
    "1TI",
    "2TI",
    "TIT",
    "PHM",
    "HEB",
    "JAS",
    "1PE",
    "2PE",
    "1JN",
    "2JN",
    "3JN",
    "JUD",
    "REV",
]
USFM = dict(enumerate(_CODES, start=1))


class BibleTextError(Exception):
    """The local Bible file is missing or does not have the expected layout."""


def cite(ordinal: int) -> str:
    """The book-chapter-verse reference of an ordinal, such as `GEN 1:1`."""
    book, rest = divmod(ordinal, 1_000_000)
    if book not in USFM:
        raise BibleTextError(f"no book {book} in the ordinal {ordinal}")
    chapter, verse = divmod(rest, 1_000)
    return f"{USFM[book]} {chapter}:{verse}"


def _check_limit(limit: int) -> None:
    if limit < 1:
        raise BibleTextError(f"limit must be at least 1, got {limit}")


class Bible:
    def __init__(self, verses: dict[int, str], names: dict[int, str]):
        self._verses = verses
        self._names = names
        self._order = sorted(verses)

    def __len__(self) -> int:
        return len(self._verses)

    def verse(self, ordinal: int) -> str | None:
        return self._verses.get(ordinal)

    def _slice(self, from_ordinal: int, to_ordinal: int) -> list[int]:
        return self._order[bisect_left(self._order, from_ordinal) : bisect_right(self._order, to_ordinal)]

    def range(self, from_ordinal: int, to_ordinal: int, limit: int = 30) -> list[tuple[int, str]]:
        _check_limit(limit)
        return [(o, self._verses[o]) for o in self._slice(from_ordinal, to_ordinal)[:limit]]

    def truncated(self, from_ordinal: int, to_ordinal: int, limit: int = 30) -> bool:
        _check_limit(limit)
        return len(self._slice(from_ordinal, to_ordinal)) > limit

    def book_name(self, book_order: int) -> str:
        return self._names.get(book_order, "")


def load_bible(path: Path = DEFAULT_PATH) -> Bible:
    try:
        with path.open(encoding="utf-8-sig", newline="") as handle:
            rows = list(csv.reader(handle))
    except OSError as error:
        raise BibleTextError(f"cannot read the Bible file {path}: {error}") from error
    start = next((i for i, row in enumerate(rows) if tuple(row) == HEADER), None)
    if start is None:
        raise BibleTextError(f"{path}: no header row {','.join(HEADER)}")
    verses: dict[int, str] = {}
    names: dict[int, str] = {}
    for number, row in enumerate(rows[start + 1 :], start=start + 2):
        if not row:
            continue
        try:
            _, name, book, chapter, verse, text = row
            order = int(book)
            chapter, verse = int(chapter), int(verse)
        except ValueError as error:
            raise BibleTextError(f"{path} line {number}: not a verse row") from error
        if order not in USFM:
            raise BibleTextError(f"{path} line {number}: Book Number {order} is outside 1 to 66")
        if not (1 <= chapter <= 999 and 1 <= verse <= 999):
            raise BibleTextError(f"{path} line {number}: chapter and verse must be 1 to 999")
        ordinal = order * 1_000_000 + chapter * 1_000 + verse
        if ordinal in verses:
            raise BibleTextError(f"{path} line {number}: duplicate verse {cite(ordinal)}")
        verses[ordinal] = text
        names[order] = name
    return Bible(verses, names)
