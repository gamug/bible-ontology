"""Read the pinned Nave's Topical Bible CSV into lines (FR-008, adr-011, adr-021).

The file has three columns: section, subject (the heading) and entry. An entry is a list of lines; a
line starts with a dash, is indented by five spaces for each level below the first, and ends with a
list of references such as `GEN 1:2,4-6; EXO 3`. A line that only points elsewhere reads `See HEADING`.
`parse` keeps every line and reference it can read, fixes the scan artefacts of adr-021 by a fixed list
of rules, and reports each fix and each thing it cannot read, so that nothing is dropped silently
(FR-014). It reads no Bible text and decides nothing about the graph.
"""

import csv
import io
import json
import re
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from bible_ontology.passage import ontology_books
from bible_ontology.progress import track

COLUMNS = ["section", "subject", "entry"]
PATCH_FILE = Path(__file__).parents[2] / "data" / "nave-patch.json"
CODE_FIXES = {"1JHN": "1JN", "Isa": "ISA"}  # the only misspelt book codes in the pinned file
_BRACKET = re.compile(r"\[\d+\]")
_ZERO = re.compile(r"(?<![0-9A-Za-z])0(?=[A-Z])")
_SEE = re.compile(r"See(?: also)?\s+(.*)", re.DOTALL)
_SEGMENT = re.compile(r"(?:(\S+) )?(\d+)(?::(\d+[a-e]?(?:-\d+[a-e]?)?(?:,\d+[a-e]?(?:-\d+[a-e]?)?)*))?")
_VERSES = re.compile(r"(\d+)[a-e]?(?:-(\d+)[a-e]?)?")


class NaveError(ValueError):
    pass


@dataclass(frozen=True)
class Ref:
    """A verse range or a whole chapter by Nave's own book code; `first` and `last` are None for a chapter."""

    book: str
    chapter: int
    first: int | None
    last: int | None


@dataclass(frozen=True)
class Line:
    """The heading (index 0) or one line of its entry."""

    heading: str
    index: int
    depth: int
    parent: int | None
    text: str
    refs: tuple[Ref, ...]
    see: str | None
    row: int


@dataclass(frozen=True)
class Problem:
    """Something fixed or not read: its row, the heading, the reason and the text concerned."""

    line: int | None
    tag: str | None
    reason: str
    text: str


@dataclass(frozen=True)
class Patch:
    """A replacement entry for one heading, with where it came from (adr-014, adr-021).

    `entry` is in the CSV's own layout. `unread` lists what its source printed but did not make clear,
    so that the conversion can report it.
    """

    heading: str
    entry: str
    unread: tuple[str, ...]
    source_url: str
    fetched: str


def read_patch(path: Path = PATCH_FILE) -> Patch:
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        return Patch(data["heading"], data["entry"], tuple(data["unread"]), data["source_url"], data["fetched"])
    except (KeyError, TypeError, json.JSONDecodeError) as error:
        raise NaveError(f"{path} is not a Nave's patch file: {error!r}") from None


@dataclass(frozen=True)
class Parsed:
    lines: tuple[Line, ...]
    problems: tuple[Problem, ...]
    fixes: tuple[Problem, ...]


def _clean(text: str, row: int, heading: str, fixes: list[Problem]) -> str:
    for rule, reason in ((_BRACKET, "bracketed number removed"), (_ZERO, "zero read as the letter O")):
        fixed = rule.sub("" if rule is _BRACKET else "O", text)
        if fixed != text:
            fixes.append(Problem(row, heading, f"fixed: {reason}", text))
            text = fixed
    return text.strip()


def _refs(rest: str, codes: frozenset[str], row: int, heading: str, fixes: list[Problem]) -> tuple[list[Ref], str]:
    """Read `rest` as a `;` list; return the references read and the text of what was not."""
    refs: list[Ref] = []
    book = None
    unread = []
    for segment in rest.split(";"):
        segment = re.sub(r",\s+", ",", segment.strip()).removeprefix("with ").strip().rstrip(",")
        found = _SEGMENT.fullmatch(segment)
        code = found.group(1) if found else None
        if code is not None and code in CODE_FIXES:
            fixes.append(Problem(row, heading, f"fixed: book code {code} read as {CODE_FIXES[code]}", segment))
            code = CODE_FIXES[code]
        if not found or (code is not None and code not in codes) or (code is None and book is None):
            unread.append(segment)
            continue
        book = code or book
        chapter = int(found.group(2))
        if found.group(3) is None:
            refs.append(Ref(book, chapter, None, None))
            continue
        for part in found.group(3).split(","):
            first, last = _VERSES.fullmatch(part).groups()
            refs.append(Ref(book, chapter, int(first), int(last or first)))
    return refs, "; ".join(unread)


def parse(text: str, patches: Iterable[Patch] = ()) -> Parsed:
    csv.field_size_limit(2**31 - 1)
    rows = csv.reader(io.StringIO(text.removeprefix("\ufeff"), newline=""))
    if next(rows, None) != COLUMNS:
        raise NaveError(f"the file does not start with the columns {COLUMNS}")
    codes = ontology_books().codes("nave") | frozenset(CODE_FIXES)
    names = "|".join(sorted(map(re.escape, codes)))
    start = re.compile(rf"(?<![A-Za-z0-9])(?:{names}) \d+(?=[:;,\s-]|$)")
    lines: list[Line] = []
    problems: list[Problem] = []
    fixes: list[Problem] = []
    waiting = {patch.heading: patch for patch in patches}
    for number, columns in track(enumerate(rows, start=1), "[1/4] Nave: read rows"):
        if len(columns) != len(COLUMNS):
            problems.append(Problem(number, None, "row not read: it does not have three columns", ",".join(columns)))
            continue
        _, subject, entry = columns
        heading = _clean(subject, number, subject, fixes)
        lines.append(Line(heading, 0, 0, None, heading, (), None, number))
        patch = waiting.pop(heading, None)
        if patch is not None:
            entry = patch.entry
            fixes.append(
                Problem(
                    number, heading, "fixed: entry replaced by a patch", f"{patch.source_url}, fetched {patch.fetched}"
                )
            )
            for unread in patch.unread:
                reason = "reference not read: the patch's source does not say what it means"
                problems.append(Problem(number, heading, reason, unread))
        open_levels: list[tuple[int, int, int]] = [(-1, 0, 0)]  # (indent, index, depth) of the lines above
        for index, raw in enumerate(entry.split("\n"), start=1):
            indent = len(raw) - len(raw.lstrip(" "))
            body = raw.strip()
            if not body.startswith("-"):
                problems.append(Problem(number, heading, "line not read: no dash", raw.strip()))
                continue
            while open_levels[-1][0] >= indent:
                open_levels.pop()
            parent, depth = open_levels[-1][1], open_levels[-1][2] + 1
            open_levels.append((indent, index, depth))
            body = _clean(body[1:], number, heading, fixes)
            see = _SEE.fullmatch(body)
            if see:
                lines.append(Line(heading, index, depth, parent, "", (), see.group(1).strip(), number))
                continue
            found = start.search(body)
            label, refs = (body[: found.start()].strip(), []) if found else (body, [])
            if found:
                refs, unread = _refs(body[found.start() :], codes, number, heading, fixes)
                if unread:
                    problems.append(Problem(number, heading, "reference not read", unread))
            lines.append(Line(heading, index, depth, parent, label, tuple(refs), None, number))
    if waiting:
        raise NaveError(f"a patch names a heading the file lacks: {sorted(waiting)}")
    return Parsed(tuple(lines), tuple(problems), tuple(fixes))
