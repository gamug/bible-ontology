"""Write the OpenBible geocoding candidates as `Location` nodes (FR-011, adr-011, adr-014, adr-022).

Each candidate is one `Location` with its coordinate, its confidence as the source states it, and
the Wikidata and TIPNR identifiers where the data gives them. No place is asserted and no
precedence is set between candidates. A coordinate whose modern place takes it from OpenStreetMap
is share-alike data and is refused and reported, and none of its values is written (adr-014).
"""

from collections import defaultdict
from collections.abc import Mapping, MutableMapping
from decimal import Decimal
from pathlib import Path
from urllib.parse import quote

from rdflib import RDF, Graph, Literal, URIRef

from bible_ontology.claims import source_iri
from bible_ontology.fetch import CACHE, fetch
from bible_ontology.geocoding import FILES, Parsed, parse
from bible_ontology.openbible import Problem
from bible_ontology.passage import BASE, BO
from bible_ontology.pins import Source, load_pins
from bible_ontology.progress import track
from bible_ontology.report import Converted, reconcile
from bible_ontology.tipnr import parse as parse_tipnr

REFUSED = "location refused: its coordinate comes from OpenStreetMap (ODbL, adr-014)"
OPENSTREETMAP = "osm"


def location_node(place: str, identification: int, resolution: int) -> URIRef:
    """The IRI follows the place's id and the positions of the identification and resolution."""
    return URIRef(f"{BASE}id/location/{quote(f'openbible-{place}-{identification}-{resolution}', safe='')}")


def add_locations(parsed: Parsed, source: Source, kinds: MutableMapping[str, Graph]) -> list[Problem]:
    """Add a `Location` for each candidate (kind `location`) and report each refused coordinate."""
    graph = kinds.setdefault("location", Graph())
    problems: list[Problem] = []
    for c in track(parsed.candidates, "[1/4] geocoding: write locations", "resolution"):
        if c.coordinate_source == OPENSTREETMAP:
            where = f"identification {c.identification + 1}, resolution {c.resolution + 1}"
            problems.append(Problem(c.line, c.name, REFUSED, where))
            continue
        node = location_node(c.place, c.identification, c.resolution)
        graph.add((node, RDF.type, BO.Location))
        graph.add((node, BO.longitude, Literal(c.longitude)))
        graph.add((node, BO.latitude, Literal(c.latitude)))
        graph.add((node, BO.confidence, Literal(Decimal(c.confidence))))
        if c.wikidata:
            graph.add((node, BO.wikidataId, Literal(c.wikidata)))
        if c.tipnr:
            graph.add((node, BO.tipnrTag, Literal(c.tipnr)))
        graph.add((node, BO.source, source_iri(source)))
    return problems


def tipnr_places(text: str) -> set[str]:
    """The tags of the places of the pinned TIPNR file, for the join."""
    return {r.tag for r in parse_tipnr(text).records if r.section in ("PLACE", "PLACE+PERSON")}


def report_join(parsed: Parsed, tipnr: set[str]) -> list[Problem]:
    """The join with TIPNR is a lookup on `tipnrTag`: no arc is written, and each side's unmatched are reported."""
    tags = {tag for tag in parsed.places.values() if tag}
    matched = {tag for tag in tags if tag in tipnr}
    geocoded = sum(1 for tag in parsed.places.values() if tag in tipnr)
    summary = (
        f"{geocoded} of {len(parsed.places)} geocoded places have a TIPNR place; "
        f"{len(matched)} of {len(tipnr)} TIPNR places have a geocoded place"
    )
    out = [Problem(None, None, "join coverage", summary)]
    for place, tag in parsed.places.items():
        if tag is None:
            out.append(Problem(None, place, "join: the geocoded place has no TIPNR tag", ""))
        elif tag not in tipnr:
            out.append(Problem(None, place, "join: the geocoded place has no TIPNR place", tag))
    out.extend(Problem(None, tag, "join: the TIPNR place has no geocoded place", "") for tag in sorted(tipnr - matched))
    return out


def pinned_tipnr() -> str:
    """The text of the pinned TIPNR file, for the join."""
    return fetch(load_pins()["tipnr"], CACHE)["tipnr.txt"].read_text(encoding="utf-8")


def convert(paths: Mapping[str, Path], source: Source) -> Converted:
    """Read the pinned files and return the locations with what was refused, left out or unmatched."""
    parsed = parse(*(paths[name].read_text(encoding="utf-8") for name in FILES))
    kinds: dict[str, Graph] = defaultdict(Graph)
    refused = add_locations(parsed, source, kinds)
    skipped = [*parsed.problems, *refused]
    skipped += reconcile(
        "OpenBible geocoding resolutions",
        read=len(parsed.candidates),
        written=len(set(kinds["location"].subjects(RDF.type, BO.Location))),
        left_out=len(refused),
    )
    skipped += report_join(parsed, tipnr_places(pinned_tipnr()))
    return Converted(dict(kinds), skipped)
