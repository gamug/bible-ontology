"""Read the pinned OpenBible cross-references into rows (FR-009, adr-008, adr-011).

The file is a tab-separated table of `From Verse`, `To Verse` and `Votes`, with a header whose fourth
cell carries the licence line. A reference is `Gen.1.1`; a target may be a range, `Prov.8.22-Prov.8.30`.
Only rows with 10 or more votes are kept; the others are counted and are not read, because they are
not imported (FR-009). `parse` reports each kept row it cannot turn into passages, so that nothing
is dropped silently (FR-014). It reads no Bible text.
"""

import re
import zipfile
from dataclasses import dataclass
from pathlib import Path

from bible_ontology.passage import Passage, PassageError, ontology_books
from bible_ontology.progress import track

MEMBER = "cross_references.txt"
MINIMUM_VOTES = 10
_HEADER = ("From Verse", "To Verse", "Votes")
_REFERENCE = re.compile(r"(\w+)\.(\d+)\.(\d+)")


class OpenBibleError(ValueError):
    """The file is not the table this reader knows."""


@dataclass(frozen=True)
class Row:
    line: int
    source: Passage
    target: Passage
    votes: int


@dataclass(frozen=True)
class Problem:
    line: int | None
    tag: str | None
    reason: str
    text: str


@dataclass(frozen=True)
class Parsed:
    rows: tuple[Row, ...]
    problems: tuple[Problem, ...]
    below: int  # rows under the threshold, counted and not read


def read(path: Path) -> str:
    """The table inside the pinned zip."""
    with zipfile.ZipFile(path) as archive:
        if MEMBER not in archive.namelist():
            raise OpenBibleError(f"{path.name} has no {MEMBER}")
        return archive.read(MEMBER).decode("utf-8")


def _split(text: str) -> tuple[str, str, str]:
    match = _REFERENCE.fullmatch(text)
    if not match:
        raise PassageError(f"reference not read: {text!r}")
    return match.groups()


def passage_from(first: str, last: str | None) -> Passage:
    books = ontology_books()
    book, chapter, verse = _split(first)
    start = (books.by_source("openbible", book), int(chapter), int(verse))
    if last is None:
        return Passage(start[0], start[1], start[2], start[1], start[2])
    other, chapter, verse = _split(last)
    if other != book:
        books.by_source("openbible", other)
        raise PassageError("range not written: it crosses from one book to another")
    return Passage(start[0], start[1], start[2], int(chapter), int(verse))


def parse(text: str, minimum: int = MINIMUM_VOTES) -> Parsed:
    lines = text.splitlines()
    if not lines or tuple(lines[0].split("\t")[:3]) != _HEADER:
        raise OpenBibleError(f"the first line is not the header {'/'.join(_HEADER)}")
    rows: list[Row] = []
    problems: list[Problem] = []
    below = 0
    for number, line in track(list(enumerate(lines[1:], start=2)), "[1/4] OpenBible: read rows"):
        cells = line.split("\t")
        tag = cells[0]
        if len(cells) != 3:
            problems.append(Problem(number, tag, f"row not read: it has {len(cells)} columns, not 3", line))
            continue
        try:
            votes = int(cells[2])
        except ValueError:
            problems.append(Problem(number, tag, "row not read: the votes are not a whole number", line))
            continue
        if votes < minimum:
            below += 1
            continue
        try:
            first, _, last = cells[1].partition("-")
            rows.append(Row(number, passage_from(cells[0], None), passage_from(first, last or None), votes))
        except PassageError as error:
            problems.append(Problem(number, tag, str(error), line))
    return Parsed(tuple(rows), tuple(problems), below)
