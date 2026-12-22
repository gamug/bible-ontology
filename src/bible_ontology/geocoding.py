"""Read the pinned OpenBible geocoding files into candidate locations (FR-011, adr-011, adr-014, adr-022).

`ancient.jsonl` has one place as the Bible mentions it for each line, with identifications; each has a
`score` and resolutions, and a resolution with a `lonlat` ("longitude,latitude") is one candidate location.
`modern.jsonl` tells where the coordinates of a modern place come from, and `source.jsonl` names the
sources, so that the Wikidata and TIPNR identifiers are found by the names of their sources and not by
ids that belong to the pinned version. Only coordinates, confidence and identifiers are read: no
geometry, image, name or description (adr-014). What cannot be used is reported (FR-014).
"""

import json
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path

from bible_ontology.openbible import Problem
from bible_ontology.progress import track

TIPNR_NAME = "Translators Individualised Proper Names"
WIKIDATA_NAME = "Wikidata"
FILES = ("ancient.jsonl", "modern.jsonl", "source.jsonl")


class GeocodingError(ValueError):
    """The files are not the ones this reader knows."""


@dataclass(frozen=True)
class Candidate:
    """One coordinate for an ancient place: a resolution of one of its identifications."""

    line: int
    place: str
    name: str
    identification: int
    resolution: int
    longitude: Decimal
    latitude: Decimal
    confidence: int
    wikidata: str | None
    tipnr: str | None
    coordinate_source: str | None  # the type of the source of the modern place's coordinates


@dataclass(frozen=True)
class Parsed:
    candidates: tuple[Candidate, ...]
    problems: tuple[Problem, ...]
    places: dict[str, str | None]  # every ancient place and its TIPNR tag, for the join


def read(folder: Path) -> tuple[str, str, str]:
    """The three files of a folder, as text."""
    return tuple((folder / name).read_text(encoding="utf-8") for name in FILES)  # type: ignore[return-value]


def _rows(text: str):
    for number, line in enumerate(text.splitlines(), start=1):
        if line.strip():
            yield number, line


def _source_id(sources: str, start: str) -> str:
    for _, line in _rows(sources):
        row = json.loads(line)
        if str(row.get("display_name", "")).startswith(start):
            return row["id"]
    raise GeocodingError(f"source.jsonl has no source named {start!r}")


def _linked(row: dict, source: str) -> str | None:
    value = (row.get("linked_data") or {}).get(source, {}).get("id")
    return value if isinstance(value, str) and value else None


def _coordinate(text: str) -> tuple[Decimal, Decimal]:
    parts = text.split(",")
    if len(parts) != 2:
        raise ValueError("not a pair")
    longitude, latitude = (Decimal(part.strip()) for part in parts)
    if not (longitude.is_finite() and latitude.is_finite()):
        raise ValueError("not a number")
    return longitude, latitude


def parse(ancient: str, modern: str, sources: str) -> Parsed:
    wikidata, tipnr = _source_id(sources, WIKIDATA_NAME), _source_id(sources, TIPNR_NAME)
    origin: dict[str, str | None] = {}
    for _, line in _rows(modern):
        place = json.loads(line)
        origin[place["id"]] = (place.get("coordinates_source") or {}).get("type")
    candidates: list[Candidate] = []
    problems: list[Problem] = []
    places: dict[str, str | None] = {}
    for number, line in track(list(_rows(ancient)), "[1/4] geocoding: read places"):
        try:
            row = json.loads(line)
            ident, name = row["id"], row.get("friendly_id") or row["id"]
        except (json.JSONDecodeError, KeyError, TypeError):
            problems.append(Problem(number, None, "line not read: it is not JSON", line[:80]))
            continue
        places[ident] = _linked(row, tipnr)
        for i, identification in enumerate(row.get("identifications") or []):
            total = (identification.get("score") or {}).get("time_total")
            if type(total) is not int:
                problems.append(
                    Problem(number, name, "identification not read: it has no time_total", f"identification {i + 1}")
                )
                continue
            for r, resolution in enumerate(identification.get("resolutions") or []):
                where = f"identification {i + 1}, resolution {r + 1}"
                if not resolution.get("lonlat"):
                    problems.append(Problem(number, name, "resolution not written: it has no coordinate", where))
                    continue
                try:
                    longitude, latitude = _coordinate(resolution["lonlat"])
                except (ValueError, InvalidOperation):
                    problems.append(Problem(number, name, "resolution not written: the coordinate is not read", where))
                    continue
                if not (-180 <= longitude <= 180 and -90 <= latitude <= 90):
                    problems.append(
                        Problem(number, name, "resolution not written: the coordinate is outside the globe", where)
                    )
                    continue
                candidates.append(
                    Candidate(
                        number,
                        ident,
                        name,
                        i,
                        r,
                        longitude,
                        latitude,
                        total,
                        _linked(row, wikidata),
                        places[ident],
                        origin.get(resolution.get("modern_basis_id")),
                    )
                )
    return Parsed(tuple(candidates), tuple(problems), places)
