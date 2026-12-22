"""Read the pinned OpenBible topic scores into rows (FR-010, adr-008, adr-011, adr-014).

The file is a tab-separated table of `Topic`, `OSIS` and a score, with a header whose fourth cell carries
the licence line. The topic is what people search for; nothing is filtered, whatever the score. A trailing
space on a label is a scan artefact: it is removed and each label so fixed is reported once. A row that
cannot be read is reported, never dropped silently (FR-014). It reads no Bible text.
"""

import zipfile
from dataclasses import dataclass
from pathlib import Path

from bible_ontology.openbible import OpenBibleError, Problem, passage_from
from bible_ontology.passage import Passage, PassageError
from bible_ontology.progress import track

MEMBER = "topic-scores.txt"
_HEADER = ("Topic", "OSIS")


@dataclass(frozen=True)
class Row:
    line: int
    topic: str
    passage: Passage
    score: int


@dataclass(frozen=True)
class Parsed:
    rows: tuple[Row, ...]
    problems: tuple[Problem, ...]


def read(path: Path) -> str:
    """The table inside the pinned zip."""
    with zipfile.ZipFile(path) as archive:
        if MEMBER not in archive.namelist():
            raise OpenBibleError(f"{path.name} has no {MEMBER}")
        return archive.read(MEMBER).decode("utf-8")


def parse(text: str) -> Parsed:
    lines = text.splitlines()
    if not lines or tuple(lines[0].split("\t")[:2]) != _HEADER:
        raise OpenBibleError(f"the first line is not the header {'/'.join(_HEADER)}")
    rows: list[Row] = []
    problems: list[Problem] = []
    fixed: set[str] = set()
    for number, line in track(list(enumerate(lines[1:], start=2)), "[1/4] topic scores: read rows"):
        cells = line.split("\t")
        tag = cells[0]
        if len(cells) != 3:
            problems.append(Problem(number, tag, f"row not read: it has {len(cells)} columns, not 3", line))
            continue
        label = cells[0].strip()
        if not label:
            problems.append(Problem(number, tag, "row not read: the topic is empty", line))
            continue
        try:
            score = int(cells[2])
        except ValueError:
            problems.append(Problem(number, tag, "row not read: the score is not a whole number", line))
            continue
        try:
            first, _, last = cells[1].partition("-")
            found = passage_from(first, last or None)
        except PassageError as error:
            problems.append(Problem(number, tag, str(error), line))
            continue
        if label != cells[0] and label not in fixed:
            fixed.add(label)
            problems.append(Problem(number, label, "fixed: trailing space removed", cells[0]))
        rows.append(Row(number, label, found, score))
    return Parsed(tuple(rows), tuple(problems))
