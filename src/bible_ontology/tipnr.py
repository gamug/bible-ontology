"""Read the pinned TIPNR file into records (FR-007, adr-011).

TIPNR is one tab-separated text file. A record starts at a line `$========== <SECTION>`, has a head
line of nine columns, one `– <significance>` line per name form and `@Field=` lines of descriptions.
`parse` keeps every column and form it can read and reports every line it cannot as a `Problem`,
so that nothing is dropped silently (FR-014). It reads no Bible text and decides nothing about the
graph: turning records into nodes is the converter's job.
"""

import re
from dataclasses import dataclass
from decimal import Decimal

from bible_ontology.progress import track

DASH = "\u2013"  # every sub-record line starts with an en dash
SECTIONS = ("PERSON(s)", "PLACE", "PLACE+PERSON", "OTHER", "EXCLUDED OTHER")
PLACE_SECTIONS = ("PLACE", "PLACE+PERSON")  # these two have the place column layout
MARKERS = ("?", "d", "a", "f", "d?")
HEAD_COLUMNS = 9
FORM_COLUMNS = 5
_TAG = re.compile(r"([^@=\t]+@[1-3A-Za-z]{3}\.\d+\.\d+[^=\t]*)=([HG]\d{4}[A-Za-z]?)")
_STRONG = re.compile(r"([HG]\d{4}[A-Za-z]?)(?:\u00ab([HG]\d{4}[A-Za-z]*))?=(.*)")
_FULL_REF = re.compile(r"([1-3A-Za-z]{3})\.(\d+)\.(\d+)[a-e]?")
_VERSE_ONLY = re.compile(r"(\d+)[a-e]?")
_MARKED = re.compile(r"(.+?)\s*\(([^()]*)\)")
_AI_FIELDS = ("Brief", "Short", "Article")
_AI_NOTE = re.compile(r"@(Brief|Short|Article)=.*?output by (.+?) AI in (.+?)\s*$")
_UNREAD = "line not read: it is not a column row, a form or a field"
_COORDINATE = re.compile(r"@(-?\d+(?:\.\d+)?),\s*(-?\d+(?:\.\d+)?),")


@dataclass(frozen=True)
class Ref:
    """A verse by TIPNR's own book code, in English versification."""

    book: str
    chapter: int
    verse: int


@dataclass(frozen=True)
class Relation:
    """A tag in a family column, with the marker written after it: ?, d, a, f or d?."""

    tag: str
    marker: str | None


@dataclass(frozen=True)
class Form:
    line: int
    significance: str
    unique_name: str
    dstrong: str
    estrong: str | None
    original: str | None
    translated: str | None
    refs: tuple[Ref, ...]


@dataclass(frozen=True)
class Record:
    line: int
    tag: str
    ustrong: str
    section: str
    kind: str
    description: str | None
    columns: tuple[str, ...]  # the nine head columns, stripped, for what no field above names
    parents: tuple[Relation, ...]
    siblings: tuple[Relation, ...]
    partners: tuple[Relation, ...]
    offspring: tuple[Relation, ...]
    tribe: str | None
    latitude: Decimal | None
    longitude: Decimal | None
    forms: tuple[Form, ...]
    fields: dict[str, str]


@dataclass(frozen=True)
class Problem:
    line: int
    tag: str | None
    reason: str
    text: str


@dataclass(frozen=True)
class Parsed:
    records: tuple[Record, ...]
    problems: tuple[Problem, ...]


def _relations(text: str, tag: str, line: int, problems: list[Problem]) -> tuple[Relation, ...]:
    found = []
    for part in re.split(r"[+,]", text):
        part = part.strip().lstrip(">").strip()
        if not part:
            continue
        marked = _MARKED.fullmatch(part)
        base, marker = (marked[1].strip(), marked[2].strip()) if marked else (part, None)
        if marker is not None and marker not in MARKERS:
            problems.append(Problem(line, tag, f"unknown family marker {marker!r}", part))
        else:
            found.append(Relation(base, marker))
    return tuple(found)


def _refs(text: str, tag: str, line: int, problems: list[Problem]) -> tuple[Ref, ...]:
    refs = []
    for item in text.split(";"):
        item = item.strip()
        if not item:
            continue
        if item.startswith("LXX"):
            problems.append(Problem(line, tag, "reference found only in the Septuagint", item))
            continue
        found, book, chapter = [], None, None
        for part in (p.strip() for p in item.split(",")):
            if full := _FULL_REF.fullmatch(part):
                book, chapter = full[1], int(full[2])
                found.append(Ref(book, chapter, int(full[3])))
            elif (verse := _VERSE_ONLY.fullmatch(part)) and book is not None:
                found.append(Ref(book, chapter, int(verse[1])))
            else:
                problems.append(Problem(line, tag, "reference not read", item))
                break
        else:
            refs.extend(found)
    return tuple(dict.fromkeys(refs))


def _form(columns: list[str], tag: str, line: int, problems: list[Problem]) -> Form | None:
    if any(c.strip() for c in columns[FORM_COLUMNS:]):
        problems.append(Problem(line, tag, "form line has more than five columns", "\t".join(columns)))
    if len(columns) < FORM_COLUMNS:
        problems.append(Problem(line, tag, "form line has fewer than five columns", "\t".join(columns)))
        return None
    strong = _STRONG.fullmatch(columns[2].strip())
    if not strong:
        problems.append(Problem(line, tag, "form not read: its Strong's column has no number", columns[2]))
        return None
    original = strong[3].strip()
    translated = columns[3].strip()
    return Form(
        line=line,
        significance=columns[0].lstrip(DASH).strip(),
        unique_name=columns[1].strip(),
        dstrong=strong[1],
        estrong=strong[2],
        original=None if original in ("", ".") else original,
        translated=None if translated in ("", "[ ]") else translated,
        refs=_refs(columns[4], tag, line, problems),
    )


class _Reader:
    def __init__(self):
        self.records: list[Record] = []
        self.problems: list[Problem] = []
        self.seen: set[str] = set()
        self._head: tuple[int, str, str, list[str]] | None = None  # line, tag, section, columns
        self._forms: list[Form] = []
        self._fields: dict[str, str] = {}
        self._unread: list[tuple[int, str]] = []

    def flush_unread(self, reason: str = _UNREAD):
        if self._unread:
            tag = self._head[1] if self._head else None
            text = "\n".join(line for _, line in self._unread)
            self.problems.append(Problem(self._unread[0][0], tag, reason, text))
            self._unread = []

    def unread(self, number: int, line: str):
        self._unread.append((number, line))

    def start(self, number: int, section: str, columns: list[str]) -> bool:
        """Open a record from its head line; False means the record is skipped."""
        if len(columns) < HEAD_COLUMNS:
            self.problems.append(Problem(number, None, "head has fewer than nine columns", "\t".join(columns)))
            return False
        tag = _TAG.fullmatch(columns[0].strip())
        if not tag:
            self.problems.append(Problem(number, None, "the first column is not a tag", columns[0]))
            return False
        if tag[1] in self.seen:
            self.problems.append(Problem(number, tag[1], "tag seen twice; the first record is kept", tag[1]))
            return False
        if any(c.strip() for c in columns[HEAD_COLUMNS:]):
            self.problems.append(Problem(number, tag[1], "head has more than nine columns", "\t".join(columns)))
        self.seen.add(tag[1])
        self._head = (number, tag[1], section, [c.strip() for c in columns[:HEAD_COLUMNS]])
        return True

    def form(self, number: int, columns: list[str]):
        if columns[0].lstrip(DASH).strip() == "Total":
            return
        built = _form(columns, self._head[1], number, self.problems)
        if built:
            self._forms.append(built)

    def field(self, line: str):
        name, _, value = line.partition("=")
        self._fields.setdefault(name.strip(), value.strip())

    def finish(self):
        if self._head is None:
            return
        number, tag, section, columns = self._head
        person = section == "PERSON(s)"

        def relation(column: int) -> tuple[Relation, ...]:
            return _relations(columns[column], tag, number, self.problems) if person else ()

        latitude = longitude = None
        if section in PLACE_SECTIONS:
            found = _COORDINATE.search(columns[4])
            if found:
                latitude, longitude = Decimal(found[1]), Decimal(found[2])
            else:
                self.problems.append(Problem(number, tag, "no coordinate in the map link", columns[4]))
        self.records.append(
            Record(
                line=number,
                tag=tag,
                ustrong=_TAG.fullmatch(columns[0])[2],
                section=section,
                kind=columns[8],
                description=None if section in PLACE_SECTIONS else columns[1],
                columns=tuple(columns),
                parents=relation(2),
                siblings=relation(3),
                partners=relation(4),
                offspring=relation(5),
                tribe=(columns[6].lstrip(">").strip() or None) if person else None,
                latitude=latitude,
                longitude=longitude,
                forms=tuple(self._forms),
                fields=self._fields,
            )
        )
        self._head, self._forms, self._fields = None, [], {}


def ai_notes(text: str) -> dict[str, tuple[str, str]]:
    """The model and date that the header states for @Brief, @Short and @Article, by field; none for the rest.

    Only the lines before the first section are read. The date is kept as the header writes it (adr-013).
    """
    notes: dict[str, tuple[str, str]] = {}
    for line in text.removeprefix("\ufeff").split("\n"):
        if line.startswith("$"):
            break
        found = _AI_NOTE.search(line.strip())
        if found:
            notes.setdefault(found[1], (found[2].strip(), found[3].strip()))
    return notes


def parse(text: str) -> Parsed:
    """Read the whole file. A line that is not read is in `problems` with its number and reason."""
    reader = _Reader()
    section = None
    mode = "preamble"  # preamble, head, record, skip or end
    lines = list(enumerate(text.removeprefix("\ufeff").split("\n"), start=1))
    for number, line in track(lines, "[1/4] TIPNR: read lines", "line"):
        line = line.rstrip("\r")
        if mode == "end":
            if line.strip():
                reader.unread(number, line)
            continue
        if line.startswith("$"):
            reader.flush_unread()
            reader.finish()
            section = line.split("\t")[0].lstrip("$").strip("= ")
            if not section:
                mode = "end"
            elif section in SECTIONS:
                mode = "head"
            else:
                reader.problems.append(Problem(number, None, f"unknown section {section!r} not read", line))
                mode = "skip"
            continue
        if mode in ("preamble", "skip") or not line.strip():
            continue
        columns = line.split("\t")
        if mode == "head":
            if columns[0].startswith(("UnifiedName=", "UniqueName=")):
                mode = "skip"  # a template record that documents the layout
            else:
                mode = "record" if reader.start(number, section, columns) else "skip"
        elif line.startswith(DASH):
            reader.flush_unread()
            reader.form(number, columns)
        elif line.lstrip().startswith("@"):
            reader.flush_unread()
            reader.field(line)
        else:
            reader.unread(number, line)
    reader.flush_unread("text after the end marker not read" if mode == "end" else _UNREAD)
    reader.finish()
    return Parsed(tuple(reader.records), tuple(reader.problems))
