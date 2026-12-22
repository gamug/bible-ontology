"""Read the TVTMS rows into alignments between an English-numbered passage and another numbering (FR-013, adr-024).

Only the condensed part is read. A section names its columns; the English KJV column is the spine and
Hebrew, Latin and Greek are the traditions. A cell becomes an alignment only when it is a plain reference
that differs from the English cell of its row. Everything else is counted or listed with its reason, and
the test lines of the file are not read, because a row is per tradition.
"""

import re
from collections.abc import Mapping, MutableMapping
from dataclasses import dataclass
from pathlib import Path

from rdflib import RDF, Graph

from bible_ontology.claims import add_alignment
from bible_ontology.passage import BO, Books, Passage, PassageError, ontology_books
from bible_ontology.pins import Source
from bible_ontology.progress import track
from bible_ontology.report import Converted, Count, reconcile
from bible_ontology.triples import add_passage

START, END = "#DataStart(Condensed)", "#DataEnd(Condensed)"
SPINE = "English KJV"
TRADITIONS = {"Hebrew": "hebrew", "Latin": "latin", "Greek": "greek", "Greek*": "greek"}
_SECTION = re.compile(r"[1-9A-Za-z][A-Za-z]{2}\.\d")
_ROW = re.compile(r"[A-Za-z][A-Za-z/]*")
_PLAIN = re.compile(r"([1-9A-Za-z][A-Za-z]{2})\.(\d+):(\d+)(?:-(\d+))?")
_SUBVERSE = re.compile(r"!|:\d+\.\d")
_OUTSIDE = "its book is outside the 66-book canon"
_COLUMN = "column not read: it is not English, Hebrew, Latin or Greek"
_EQUAL = "cells equal to the English cell, so no arc"
_HASHED = "rows marked # not read"


class TvtmsError(ValueError):
    """The file does not have the layout this reader knows; nothing is read."""


@dataclass(frozen=True)
class Alignment:
    line: int
    english: Passage
    numbering: str
    other: Passage


@dataclass(frozen=True)
class Item:
    """Something for the report: a cell, a row, a section or a column with its line, or a count with no line."""

    line: int | None
    tag: str | None
    reason: str
    text: str


@dataclass(frozen=True)
class Parsed:
    alignments: tuple[Alignment, ...]
    items: tuple[Item, ...]
    cells: int = 0  # the cells of the four traditions in rows with a plain English cell
    duplicates: int = 0  # the cells whose alignment an earlier cell already wrote


def _reference(cell: str, books: Books) -> Passage | str:
    """The passage of a plain reference, or what is wrong with the cell as a predicate: `is Absent`, ..."""
    if not cell:
        return "is empty"
    if cell.startswith("Absent"):
        return "is Absent"
    if cell == "NoVerse":
        return "is NoVerse"
    if "[" in cell:
        return "has a verse in brackets"
    if "," in cell:
        return "is a list"
    if _SUBVERSE.search(cell):
        return "is a subverse"
    plain = _PLAIN.fullmatch(cell)
    if plain is None:
        return "is not a plain reference"
    code, chapter, first, last = plain.groups()
    try:
        book = books.by_source("tipnr", code)
    except PassageError:
        return "is in a book outside the 66-book canon"
    try:
        return Passage(book, int(chapter), int(first), int(chapter), int(last or first))
    except PassageError:
        return "is not a plain reference"


def _open(section: str, number: int, names: list[str], items: list[Item]) -> list[str] | None:
    """The columns of a section, or None (reported) when it has no English KJV column."""
    if SPINE not in names:
        items.append(Item(number + 1, section, "section not read: it has no English KJV column", section))
        return None
    for name in names:
        if name and name != SPINE and name not in TRADITIONS:
            items.append(Item(number + 1, section, _COLUMN, name))
    return names


def parse(text: str, books: Books | None = None) -> Parsed:
    books = ontology_books() if books is None else books
    lines = text.lstrip("\ufeff").replace("\r", "").split("\n")
    try:
        start = next(i for i, line in enumerate(lines) if line.startswith(START))
        end = next(i for i, line in enumerate(lines) if i > start and line.startswith(END))
    except StopIteration:
        raise TvtmsError(f"the condensed part is not between {START} and {END}") from None

    alignments: dict[tuple[str, str, str], Alignment] = {}
    items: list[Item] = []
    equal = hashed = cells_read = duplicates = 0
    columns: list[str] | None = None
    section, waiting = "", False
    for number in track(range(start + 1, end), "[1/4] TVTMS: read lines", "line"):
        fields = lines[number].split("\t")
        head = fields[0]
        if head.startswith("$"):
            section, columns, waiting = head[1:], None, False
            if not _SECTION.match(section):
                continue  # the legend line that names the columns
            names = [name.strip() for name in fields[1:] if name.strip()]
            if section[:3] not in books.codes("tipnr"):
                items.append(Item(number + 1, section, f"section not read: {_OUTSIDE}", section))
            elif names:
                columns = _open(section, number, [name.strip() for name in fields[1:]], items)
            else:
                waiting = True  # a Psalm section names its columns on the line that starts BIBLES
            continue
        if waiting and head == "BIBLES":
            columns, waiting = _open(section, number, [name.strip() for name in fields[1:]], items), False
            continue
        if columns is None or head.startswith(("TEST", ">TEST")):
            continue
        if head.startswith("#"):
            hashed += 1
            continue
        if not _ROW.fullmatch(head):
            continue
        cells = {name: fields[i + 1].strip() for i, name in enumerate(columns) if i + 1 < len(fields)}
        english = _reference(cells[SPINE], books) if SPINE in cells else "is empty"
        if isinstance(english, str):
            items.append(Item(number + 1, section, f"row not read: the English cell {english}", cells.get(SPINE, "")))
            continue
        for name, cell in cells.items():
            if name not in TRADITIONS or not cell:
                continue
            cells_read += 1
            if cell == cells[SPINE]:
                equal += 1
                continue
            other = _reference(cell, books)
            if isinstance(other, str):
                items.append(
                    Item(number + 1, section, f"cell not written: the cell {other}", f"{TRADITIONS[name]}: {cell}")
                )
                continue
            key = (english.key, TRADITIONS[name], other.key)
            if key in alignments:
                duplicates += 1
            else:
                alignments[key] = Alignment(number + 1, english, TRADITIONS[name], other)
    items.append(Item(None, None, _EQUAL, str(equal)))
    items.append(Item(None, None, _HASHED, str(hashed)))
    return Parsed(tuple(alignments.values()), tuple(items), cells_read, duplicates)


def add_alignments(parsed: Parsed, source: Source, kinds: MutableMapping[str, Graph]) -> None:
    """Add an alignment claim for each alignment (kind `alignment`) and the passages it joins (kind `passage`)."""
    claims, passages = (kinds.setdefault(name, Graph()) for name in ("alignment", "passage"))
    for alignment in track(parsed.alignments, "[1/4] TVTMS: write alignments", "alignment"):
        english = add_passage(passages, alignment.english)
        other = add_passage(passages, alignment.other)
        add_alignment(claims, source, english, other, object_numbering=alignment.numbering)


def convert(paths: Mapping[str, Path], source: Source) -> Converted:
    """Read the pinned file and return the shard kinds with what was left out."""
    parsed = parse(paths["tvtms.txt"].read_text(encoding="utf-8"))
    kinds: dict[str, Graph] = {}
    add_alignments(parsed, source, kinds)
    equal = next(int(i.text) for i in parsed.items if i.reason == _EQUAL)
    listed = sum(i.reason.startswith("cell not written") for i in parsed.items)
    counts = reconcile(
        "TVTMS cells",
        read=parsed.cells,
        written=len(set(kinds["alignment"].subjects(RDF.type, BO.AlignmentClaim))),
        left_out=equal + listed + parsed.duplicates,
    )
    counts.append(Count("TVTMS cells left out: the same alignment is already written", str(parsed.duplicates)))
    return Converted(kinds, [*parsed.items, *counts])
