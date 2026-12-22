"""What a conversion could not use, as a report beside its output (FR-014).

An importer returns its graphs together with every record, line or column it skipped and why, so
that nothing is dropped silently. The report is a text file in the output folder, not graph
content, so it never goes through the shape checks or the text guard.
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Protocol

from rdflib import Graph


class Skipped(Protocol):
    """Anything with a source line, the record's tag, a reason and the text that was not used."""

    line: int | None
    tag: str | None
    reason: str
    text: str


@dataclass(frozen=True)
class Converted:
    kinds: Mapping[str, Graph]
    skipped: Sequence[Skipped] = ()


def _cell(value: object) -> str:
    text = "" if value is None else str(value)
    return text.replace("\\", "\\\\").replace("\t", "\\t").replace("\n", "\\n").replace("\r", "\\r")


def report_text(skipped: Iterable[Skipped]) -> str:
    """A tab-separated table, one row per item, in an order that does not depend on the importer's."""
    rows = sorted((_cell(item.line), _cell(item.tag), _cell(item.reason), _cell(item.text)) for item in skipped)
    rows.sort(key=lambda row: (int(row[0]) if row[0] else -1, row[1], row[2], row[3]))
    return "\n".join("\t".join(row) for row in [("line", "record", "reason", "text"), *rows]) + "\n"
