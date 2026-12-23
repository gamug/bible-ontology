"""Link a Nave's heading to the TIPNR names that match it (FR-012, adr-012, adr-023).

The match is a deterministic comparison of normalised names and never identity. A heading with several
candidates keeps all of them, each marked ambiguous, and every heading that is ambiguous or has no
candidate is listed in the report. Only a heading is matched, never the text of a line, and verse overlap
is neither used nor recorded.
"""

import re
import unicodedata
from collections import defaultdict
from collections.abc import Iterable, Mapping, MutableMapping
from dataclasses import dataclass
from pathlib import Path

from rdflib import RDF, Graph, Literal, URIRef

from bible_ontology.claims import add_name_match
from bible_ontology.nave import Parsed as NaveParsed
from bible_ontology.nave import parse as parse_nave
from bible_ontology.nave import read_patch
from bible_ontology.nave_import import topic_node
from bible_ontology.passage import BO
from bible_ontology.pins import Source
from bible_ontology.progress import track
from bible_ontology.report import Converted, reconcile
from bible_ontology.tipnr import Parsed as TipnrParsed
from bible_ontology.tipnr import Record
from bible_ontology.tipnr import parse as parse_tipnr
from bible_ontology.tipnr_import import entity_classes, entity_label, entity_node

EXACT, ALIAS = "exact-normalised", "alias"
_ARTICLE = re.compile(r"(?:the|a|an)\s+(?=\S)")
_ALIAS_LINE = re.compile(r"(\d+\.\s*)?Also called\s+(.*)", re.DOTALL | re.IGNORECASE)
_SEPARATOR = re.compile(r",|\s+and\s+|\s+or\s+")
_CAPITALS = re.compile(r"[A-Z][A-Z'\-. ]*")
_NOT_CAPITALS = "alias not used: it is not written in capitals"
_NOT_HEADING = "alias not used: it belongs to a numbered sense or a line, not to the heading"
_AMBIGUOUS = "ambiguous: several TIPNR names match"
_UNMATCHED = "not matched: no TIPNR name matches"


def normalise(name: str) -> str:
    """Case-folded, diacritics removed, one leading article removed, `_` read as a space (adr-012)."""
    decomposed = unicodedata.normalize("NFKD", name)
    plain = "".join(c for c in decomposed if not unicodedata.combining(c))
    spaced = " ".join(plain.casefold().replace("_", " ").split())
    return _ARTICLE.sub("", spaced, count=1)


@dataclass(frozen=True)
class Candidate:
    record: Record
    method: str


@dataclass(frozen=True)
class Match:
    """A heading and every TIPNR name it may be, ordered by tag."""

    heading: str
    candidates: tuple[Candidate, ...]


@dataclass(frozen=True)
class Item:
    """Something for the report: a heading with its row, or a count with no line and no heading."""

    line: int | None
    tag: str | None
    reason: str
    text: str


def _aliases(nave: NaveParsed, first: dict[str, int]) -> tuple[dict[str, list[str]], list[Item]]:
    """The alias names directly under each heading, and the alias text that is not used."""
    found: dict[str, list[str]] = defaultdict(list)
    items: list[Item] = []
    for line in nave.lines:
        alias = _ALIAS_LINE.fullmatch(line.text)
        if alias is None or first[line.heading] != line.row:
            continue
        if alias.group(1) or line.parent != 0:
            items.append(Item(line.row, line.heading, _NOT_HEADING, line.text))
            continue
        for piece in (p.strip() for p in _SEPARATOR.split(alias.group(2))):
            if _CAPITALS.fullmatch(piece):
                found[line.heading].append(piece)
            elif piece:
                items.append(Item(line.row, line.heading, _NOT_CAPITALS, piece))
    return found, items


def find_matches(nave: NaveParsed, tipnr: TipnrParsed) -> tuple[list[Match], list[Item]]:
    """The matches in the order of the file, and the report items (counts, ambiguous and unmatched headings)."""
    names: dict[str, dict[str, Record]] = defaultdict(dict)
    excluded = 0
    for record in tipnr.records:
        if record.section == "EXCLUDED OTHER":
            excluded += 1
        else:
            names[normalise(entity_label(record))][record.tag] = record
    first: dict[str, int] = {}
    for line in nave.lines:
        first.setdefault(line.heading, line.row)
    aliases, items = _aliases(nave, first)

    matches: list[Match] = []
    counts = {"one": 0, "several": 0, "none": 0}
    for heading, row in track(first.items(), "[1/4] name-match: match headings", "heading"):
        found = {tag: Candidate(r, EXACT) for tag, r in names.get(normalise(heading), {}).items()}
        for alias in aliases.get(heading, []):
            for tag, record in names.get(normalise(alias), {}).items():
                found.setdefault(tag, Candidate(record, ALIAS))
        if not found:
            counts["none"] += 1
            items.append(Item(row, heading, _UNMATCHED, ""))
            continue
        ordered = tuple(found[tag] for tag in sorted(found))
        matches.append(Match(heading, ordered))
        if len(ordered) == 1:
            counts["one"] += 1
        else:
            counts["several"] += 1
            items.append(Item(row, heading, _AMBIGUOUS, "; ".join(c.record.tag for c in ordered)))
    for reason, count in (
        ("headings with one candidate", counts["one"]),
        ("headings with several candidates", counts["several"]),
        ("headings with no candidate", counts["none"]),
        ("TIPNR names left out: excluded", excluded),
    ):
        items.append(Item(None, None, reason, str(count)))
    return matches, items


def add_matches(matches: Iterable[Match], source: Source, kinds: MutableMapping[str, Graph]) -> None:
    """Add a claim for each candidate of each match (kind `match`) and the two ends it points at (kind `endpoint`).

    The ends repeat the type, `sourceTag`, `labelEn` and, for a topic, `depth` that their own sources
    write, so that the shards of this source are checked alone. Nothing links the two ends but the claim.
    """
    claims, ends = (kinds.setdefault(name, Graph()) for name in ("match", "endpoint"))
    for match in track(matches, "[1/4] name-match: write claims", "match"):
        topic = add_ends(ends, match.heading, *(c.record for c in match.candidates))
        for candidate in match.candidates:
            name = entity_node(candidate.record)
            add_name_match(claims, source, topic, name, method=candidate.method, candidate_count=len(match.candidates))


def add_ends(ends: Graph, heading: str, *records: Record) -> URIRef:
    """Write the topic of a heading and the TIPNR names given; return the topic's IRI."""
    topic = topic_node(heading, 0)
    ends.add((topic, RDF.type, BO.Topic))
    ends.add((topic, BO.sourceTag, Literal(heading)))
    ends.add((topic, BO.labelEn, Literal(heading)))
    ends.add((topic, BO.depth, Literal(1)))
    for record in records:
        name = entity_node(record)
        for cls in entity_classes(record):
            ends.add((name, RDF.type, cls))
        ends.add((name, BO.sourceTag, Literal(record.tag)))
        ends.add((name, BO.labelEn, Literal(entity_label(record))))
    return topic


def convert(paths: Mapping[str, Path], source: Source) -> Converted:
    """Read the two pinned files, the Nave's one with its patch as the Nave's converter reads it, and match them."""
    nave = parse_nave(paths["NavesTopicalDictionary.csv"].read_text(encoding="utf-8"), patches=[read_patch()])
    tipnr = parse_tipnr(paths["tipnr.txt"].read_text(encoding="utf-8"))
    matches, items = find_matches(nave, tipnr)
    kinds: dict[str, Graph] = {}
    add_matches(matches, source, kinds)
    claims = kinds["match"]
    counts = [
        *reconcile(
            "Nave's headings",
            read=len({line.heading for line in nave.lines}),
            written=len(set(claims.objects(None, BO.claimSubject))),
            left_out=sum(item.reason == _UNMATCHED for item in items),
        ),
        *reconcile(
            "TIPNR candidates",
            read=sum(len(match.candidates) for match in matches),
            written=len(set(claims.subjects(RDF.type, BO.NameMatch))),
            left_out=0,
        ),
    ]
    return Converted(kinds, [*items, *counts])
