"""Link a geocoded place to the one unjoined TIPNR place of the same name (FR-023, adr-030, adr-022, adr-012).

`adr-022` joins a geocoded place to a TIPNR place by exact tag and writes no arc. Here only the places that
join left apart are compared: the name of a geocoded place is the text of its TIPNR tag before the `@`, and it
is compared, without case, with the names of the TIPNR places that no geocoded place joins. Exactly one such
place gives one `PlaceMatch` claim with method `name-match`; it is a match by the same name only and never an
identity. Several candidates, none, or no tag give no claim and are listed in the report with the reason, for
the AI step to look at. A geocoded place that joins by exact tag is left alone.
"""

from collections import defaultdict
from collections.abc import Iterable, Mapping, MutableMapping
from dataclasses import dataclass
from pathlib import Path

from rdflib import RDF, Graph, Literal, URIRef

from bible_ontology.claims import add_place_match
from bible_ontology.geocoding import FILES
from bible_ontology.geocoding import Parsed as GeocodingParsed
from bible_ontology.geocoding import parse as parse_geocoding
from bible_ontology.name_match import Item
from bible_ontology.passage import BO
from bible_ontology.pins import Source
from bible_ontology.progress import track
from bible_ontology.report import Converted, Count, reconcile
from bible_ontology.tipnr import Parsed as TipnrParsed
from bible_ontology.tipnr import Record
from bible_ontology.tipnr import parse as parse_tipnr
from bible_ontology.tipnr_import import entity_classes, entity_label, entity_node

PLACE_SECTIONS = ("PLACE", "PLACE+PERSON")
AMBIGUOUS = "ambiguous: several unjoined TIPNR places have the same name"
UNMATCHED = "not matched: no unjoined TIPNR place has the same name"
NO_TAG = "not matched: no tag; left to the AI step"
SHARED = "shared: several geocoded places match this TIPNR place"


@dataclass(frozen=True)
class PlaceMatch:
    """A geocoded place (its OpenBible id) and the one TIPNR place that has its name."""

    place_id: str
    record: Record


def name_of(tag: str) -> str:
    """The name of a tag: the text before the `@`, trimmed and with its case folded."""
    return tag.split("@", 1)[0].strip().casefold()


def unjoined_by_name(geocoding: GeocodingParsed, tipnr: TipnrParsed) -> tuple[set[str], dict[str, list[Record]]]:
    """The tags that a geocoded place joins by exact tag, and the TIPNR places left apart, by name (`name_of`)."""
    records = {r.tag: r for r in tipnr.records if r.section in PLACE_SECTIONS}
    joined = {tag for tag in geocoding.places.values() if tag in records}
    unjoined: dict[str, list[Record]] = defaultdict(list)
    for tag in sorted(set(records) - joined):
        unjoined[name_of(tag)].append(records[tag])
    return joined, unjoined


def find_place_matches(
    geocoding: GeocodingParsed, tipnr: TipnrParsed
) -> tuple[list[PlaceMatch], list[Item], dict[str, int]]:
    """The one-candidate matches by place id, the report items, and how many places fell in each group."""
    joined, unjoined = unjoined_by_name(geocoding, tipnr)

    matches: list[PlaceMatch] = []
    items: list[Item] = []
    counts = {"joined": 0, "one": 0, "several": 0, "none": 0, "no tag": 0}
    for place_id in track(sorted(geocoding.places), "[1/4] place-match: match places", "place"):
        tag = geocoding.places[place_id]
        if tag in joined:
            counts["joined"] += 1
        elif not tag:
            counts["no tag"] += 1
            items.append(Item(None, place_id, NO_TAG, ""))
        else:
            found = unjoined.get(name_of(tag), [])
            if len(found) == 1:
                counts["one"] += 1
                matches.append(PlaceMatch(place_id, found[0]))
            elif found:
                counts["several"] += 1
                items.append(Item(None, place_id, AMBIGUOUS, "; ".join(r.tag for r in found)))
            else:
                counts["none"] += 1
                items.append(Item(None, place_id, UNMATCHED, tag))
    # OpenBible may split one place into several ids, so one TIPNR place can be the target of several claims:
    # that is reported, not prevented, and it does not change a claim.
    by_target: dict[str, list[str]] = defaultdict(list)
    for match in matches:
        by_target[match.record.tag].append(match.place_id)
    shared = {tag: ids for tag, ids in by_target.items() if len(ids) > 1}
    items.extend(Item(None, tag, SHARED, "; ".join(sorted(ids))) for tag, ids in shared.items())
    counts["shared targets"] = len(shared)
    counts["shared claims"] = sum(len(ids) for ids in shared.values())
    return matches, items, counts


def add_end(ends: Graph, record: Record) -> URIRef:
    """Write the TIPNR place a claim points at, with its type, `sourceTag` and `labelEn`; return its node.

    The place repeats what the TIPNR source writes, so that the shards of a source are checked alone. Nothing links
    the two ends but the claim.
    """
    target = entity_node(record)
    for cls in entity_classes(record):
        ends.add((target, RDF.type, cls))
    ends.add((target, BO.sourceTag, Literal(record.tag)))
    ends.add((target, BO.labelEn, Literal(entity_label(record))))
    return target


def add_matches(matches: Iterable[PlaceMatch], source: Source, kinds: MutableMapping[str, Graph]) -> None:
    """Add a claim for each match (kind `match`) and the TIPNR place it points at (kind `endpoint`)."""
    claims, ends = (kinds.setdefault(name, Graph()) for name in ("match", "endpoint"))
    for match in track(sorted(matches, key=lambda m: m.place_id), "[1/4] place-match: write claims", "match"):
        add_place_match(claims, source, match.place_id, add_end(ends, match.record))


def convert(paths: Mapping[str, Path], source: Source) -> Converted:
    """Read the pinned TIPNR and geocoding files, and match the places that the exact-tag join leaves apart."""
    geocoding = parse_geocoding(*(paths[name].read_text(encoding="utf-8") for name in FILES))
    tipnr = parse_tipnr(paths["tipnr.txt"].read_text(encoding="utf-8"))
    matches, items, counts = find_place_matches(geocoding, tipnr)
    kinds: dict[str, Graph] = {}
    add_matches(matches, source, kinds)
    written = len(set(kinds["match"].subjects(RDF.type, BO.PlaceMatch))) if kinds else 0
    left_out = counts["joined"] + counts["several"] + counts["none"] + counts["no tag"]
    summary = [
        *reconcile("geocoded places", read=len(geocoding.places), written=written, left_out=left_out),
        Count("geocoded places joined by exact tag, left alone", str(counts["joined"])),
        Count("geocoded places with one same-name candidate", str(counts["one"])),
        Count("geocoded places with several candidates", str(counts["several"])),
        Count("geocoded places with no candidate", str(counts["none"])),
        Count("geocoded places with no tag", str(counts["no tag"])),
        Count("TIPNR places matched by more than one geocoded place", str(counts["shared targets"])),
        Count("geocoded places that match a shared TIPNR place", str(counts["shared claims"])),
    ]
    return Converted(kinds, [*sorted(items, key=lambda i: (i.reason, i.tag or "")), *summary])
