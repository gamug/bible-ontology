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
class Count:
    """A count line of the report: no source line and no record, only what was counted."""

    reason: str
    text: str
    line: int | None = None
    tag: str | None = None


def reconcile(unit: str, *, read: int, written: int, left_out: int) -> list[Count]:
    """The lines that say how many of a unit were read, written and left out; read is written plus left out.

    A unit left out is listed on its own line or counted in a named line; this only proves the arithmetic.
    """
    for name, value in (("read", read), ("written", written), ("left out", left_out)):
        if type(value) is not int or value < 0:
            raise ValueError(f"{unit} {name} is a count of 0 or more, got {value!r}")
    if read != written + left_out:
        raise ValueError(f"{unit}: {read} read is not {written} written plus {left_out} left out")
    return [
        Count(f"{unit} {name}", str(value))
        for name, value in (("read", read), ("written", written), ("left out", left_out))
    ]


@dataclass(frozen=True)
class Converted:
    kinds: Mapping[str, Graph]
    skipped: Sequence[Skipped] = ()


def _cell(value: object) -> str:
    text = "" if value is None else str(value)
    return text.replace("\\", "\\\\").replace("\t", "\\t").replace("\n", "\\n").replace("\r", "\\r")


TEXT_LIMIT = 200  # characters of source text kept in a report line (adr-025: no stretch of the source)


def _excerpt(value: object) -> str:
    text = "" if value is None else str(value)
    if len(text) <= TEXT_LIMIT:
        return text
    return f"{text[:TEXT_LIMIT]}... ({len(text) - TEXT_LIMIT} more characters)"


def report_text(skipped: Iterable[Skipped]) -> str:
    """A tab-separated table, one row per item, in an order that does not depend on the importer's."""
    rows = sorted(
        (_cell(item.line), _cell(item.tag), _cell(item.reason), _cell(_excerpt(item.text))) for item in skipped
    )
    rows.sort(key=lambda row: (int(row[0]) if row[0] else -1, row[1], row[2], row[3]))
    return "\n".join("\t".join(row) for row in [("line", "record", "reason", "text"), *rows]) + "\n"
