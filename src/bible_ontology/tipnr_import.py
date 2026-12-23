"""Turn TIPNR records into names, name forms and locations (FR-007, adr-008, adr-011, adr-017, adr-018).

Each function adds triples to the graph of its shard kind and returns the records it could not
use, as `Problem`s for the coverage report (FR-014). Nothing here reads a file: `tipnr.parse` does.
"""

import hashlib
import json
from collections import defaultdict
from collections.abc import Mapping, MutableMapping
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote

from rdflib import RDF, Graph, Literal, URIRef

from bible_ontology.claims import add_arc, source_iri
from bible_ontology.passage import BASE, BO, Passage, PassageError, ontology_books
from bible_ontology.pins import Source
from bible_ontology.progress import track
from bible_ontology.report import Converted, Count, reconcile
from bible_ontology.tipnr import Form, Parsed, Problem, Record, ai_notes, parse
from bible_ontology.triples import add_passage


def _encoded(text: str) -> str:
    return quote(text, safe="")


def _kind(record: Record) -> tuple[str, tuple[URIRef, ...], bool | None]:
    """The IRI kind, the classes and the excluded flag of a record (adr-011, adr-017)."""
    if record.section == "EXCLUDED OTHER":
        return "other", (BO.OtherName,), True  # the flag belongs to OtherName, whatever the type
    if record.section == "PLACE":
        return "place", (BO.Place,), None
    if record.section == "PLACE+PERSON":
        return "place", (BO.Place, BO.Person), None
    if record.kind == "Group":
        return "group", (BO.Group,), None
    if record.section == "OTHER":
        return "other", (BO.OtherName,), False
    return "person", (BO.Person,), None


def entity_classes(record: Record) -> tuple[URIRef, ...]:
    """The classes of the node a record becomes."""
    return _kind(record)[1]


def entity_label(record: Record) -> str:
    """The English label of the node: the name before the `@` of the tag, `_` read as a space."""
    return record.tag.split("@")[0].replace("_", " ")


def entity_node(record: Record) -> URIRef:
    """The kind in the IRI follows the class, so it is stable only within one pinned version."""
    return URIRef(f"{BASE}id/{_kind(record)[0]}/{_encoded(record.tag)}")


def location_node(record: Record) -> URIRef:
    return URIRef(f"{BASE}id/location/{_encoded(record.tag)}")


def form_node(record: Record, form: Form) -> URIRef:
    """A form is keyed by what the source states about it, so its IRI never depends on line order."""
    key = [record.tag, form.significance, form.unique_name, form.dstrong, form.original, form.translated]
    return URIRef(f"{BASE}id/form/{hashlib.sha256(json.dumps(key).encode()).hexdigest()[:32]}")


def _importable(parsed: Parsed) -> tuple[list[tuple[Record, Form, URIRef]], list[Problem]]:
    """The forms that become nodes, and the problems of those that do not (adr-011, adr-017)."""
    found, problems, seen = [], [], set()
    for record in parsed.records:
        for form in record.forms:
            if not form.refs:
                reason = "form not imported: it has no verse outside the Septuagint"
                problems.append(Problem(form.line, record.tag, reason, form.unique_name))
                continue
            node = form_node(record, form)
            if node in seen:
                problems.append(Problem(form.line, record.tag, "form seen twice; the first is kept", form.unique_name))
                continue
            seen.add(node)
            found.append((record, form, node))
    return found, problems


def add_names(parsed: Parsed, source: Source, kinds: MutableMapping[str, Graph]) -> list[Problem]:
    """Add entities (kind `entity`), forms (`form`) and locations (`location`) to `kinds`."""
    entities, forms, locations = (kinds.setdefault(name, Graph()) for name in ("entity", "form", "location"))
    for record in track(parsed.records, "[1/4] TIPNR: write names", "record"):
        _, classes, excluded = _kind(record)
        node = entity_node(record)
        for cls in classes:
            entities.add((node, RDF.type, cls))
        entities.add((node, BO.sourceTag, Literal(record.tag)))
        entities.add((node, BO.labelEn, Literal(entity_label(record))))
        if record.kind:
            entities.add((node, BO.sourceType, Literal(record.kind)))
        if excluded is not None:
            entities.add((node, BO.excluded, Literal(excluded)))
        if record.latitude is not None:
            where = location_node(record)
            locations.add((where, RDF.type, BO.Location))
            locations.add((where, BO.latitude, Literal(record.latitude)))
            locations.add((where, BO.longitude, Literal(record.longitude)))
            locations.add((where, BO.source, source_iri(source)))
            add_arc(locations, source, node, BO.hasLocation, where, backed_by=[])

    importable, problems = _importable(parsed)
    for record, form, form_iri in track(importable, "[1/4] TIPNR: write name forms", "form"):
        forms.add((form_iri, RDF.type, BO.NameForm))
        for name, value in (
            ("originalText", form.original),
            ("translatedName", form.translated),
            ("dStrong", form.dstrong),
        ):
            if value is not None:
                forms.add((form_iri, BO[name], Literal(value)))
        add_arc(forms, source, entity_node(record), BO.hasForm, form_iri, backed_by=[])
    return problems


def add_occurrences(parsed: Parsed, source: Source, kinds: MutableMapping[str, Graph]) -> list[Problem]:
    """Add one `occursIn` arc per form and verse (kind `occurrence`) and the passages (kind `passage`)."""
    arcs, passages = (kinds.setdefault(name, Graph()) for name in ("occurrence", "passage"))
    books, problems = ontology_books(), []
    for record, form, form_iri in track(_importable(parsed)[0], "[1/4] TIPNR: write occurrences", "form"):
        for ref in form.refs:
            if ref.verse == 0:
                reason = "verse 0 (a psalm title) is outside the passage model"
                problems.append(Problem(form.line, record.tag, reason, f"{ref.book}.{ref.chapter}.0"))
                continue
            try:
                verse = Passage(books.by_source("tipnr", ref.book), ref.chapter, ref.verse, ref.chapter, ref.verse)
            except PassageError as error:
                reason = f"passage not written: {error}"
                problems.append(Problem(form.line, record.tag, reason, f"{ref.book}.{ref.chapter}.{ref.verse}"))
                continue
            node = add_passage(passages, verse)
            add_arc(arcs, source, form_iri, BO.occursIn, node, backed_by=[node])
    return problems


_MARKS = {"?": "?", "d": "d", "a": "a", "f": "f", "d?": "?"}  # TIPNR's d? is kept as ? (adr-017)
_ERA = "Early Patriarch"


def _merge(marks: list[str | None]) -> tuple[str | None, str | None]:
    """One marker for a link listed by several sides, and why the sides differ, if they do."""
    given = [_MARKS[m] for m in marks if m]
    kept = list(dict.fromkeys(given))
    if not kept:
        return None, None
    if len(kept) > 1:
        return kept[0], "markers differ; the first listed is kept"
    return kept[0], ("marker given by one side only" if len(given) < len(marks) else None)


def add_family(parsed: Parsed, source: Source, kinds: MutableMapping[str, Graph]) -> list[Problem]:
    """Add parent, ancestor, sibling and partner arcs (kind `family`) and report what has no home."""
    graph = kinds.setdefault("family", Graph())
    by_tag = {record.tag: record for record in parsed.records}
    problems: list[Problem] = []

    def reachable(owner: Record, tag: str) -> bool:
        """True when the far end is a person or a group; otherwise the link is reported."""
        other = by_tag.get(tag)
        if other is None:
            problems.append(Problem(owner.line, owner.tag, "family link not imported: no record has this tag", tag))
            return False
        if not {BO.Person, BO.Group} & set(_kind(other)[1]):
            kind = "a place" if BO.Place in _kind(other)[1] else "an other name"
            problems.append(Problem(owner.line, owner.tag, f"family link not imported: the other end is {kind}", tag))
            return False
        return True

    parents: dict[tuple[str, str], list[tuple[Record, str | None]]] = {}
    for record in parsed.records:  # the parents lists come first, so their marker is listed first
        for relation in record.parents:
            parents.setdefault((relation.tag, record.tag), []).append((record, relation.marker))
    for record in parsed.records:
        for relation in record.offspring:
            parents.setdefault((record.tag, relation.tag), []).append((record, relation.marker))
    for (parent_tag, child_tag), listed in parents.items():
        owner = listed[0][0]
        far = child_tag if owner.tag == parent_tag else parent_tag  # the owner is a person or group itself
        if not reachable(owner, far):
            continue
        marker, difference = _merge([m for _, m in listed])
        if difference:
            problems.append(Problem(owner.line, owner.tag, f"family link: {difference}", far))
        predicate = BO.ancestorOf if marker == "a" else BO.parentOf
        add_arc(
            graph,
            source,
            entity_node(by_tag[parent_tag]),
            predicate,
            entity_node(by_tag[child_tag]),
            backed_by=[],
            marker=marker,
        )

    for column, predicate in (("siblings", BO.siblingOf), ("partners", BO.partnerOf)):
        sides: dict[tuple[str, str], list[tuple[Record, str | None]]] = {}
        for record in parsed.records:
            for relation in getattr(record, column):
                sides.setdefault((record.tag, relation.tag), []).append((record, relation.marker))
        pairs: dict[frozenset[str], list[str | None]] = {}
        for (a, b), listed in sides.items():
            pairs.setdefault(frozenset((a, b)), []).extend(m for _, m in listed)
        told: set[frozenset[str]] = set()
        for (a, b), listed in sides.items():
            owner = listed[0][0]
            key = frozenset((a, b))
            if not reachable(owner, b):
                continue
            marker, difference = _merge(pairs[key])
            if marker not in (None, "?"):
                if key not in told:
                    told.add(key)
                    reason = f"family link not imported: marker {marker} does not fit a {column[:-1]} link"
                    problems.append(Problem(owner.line, owner.tag, reason, b))
                continue
            if difference and key not in told:
                told.add(key)
                problems.append(Problem(owner.line, owner.tag, f"family link: {difference}", b))
            add_arc(
                graph, source, entity_node(by_tag[a]), predicate, entity_node(by_tag[b]), backed_by=[], marker=marker
            )
    return problems


def add_tribes(parsed: Parsed, source: Source, kinds: MutableMapping[str, Graph]) -> list[Problem]:
    """Add a group for each tribe or nation value and a `memberOfTribe` arc for each person (kind `tribe`)."""
    graph = kinds.setdefault("tribe", Graph())
    problems: list[Problem] = []
    for record in track(parsed.records, "[1/4] TIPNR: write tribes", "record"):
        if record.tribe is None:
            continue
        value, marker = record.tribe, None
        if value.endswith("(?)"):
            value, marker = value[:-3].strip(), "?"
        if record.kind == "Group" or BO.Person not in _kind(record)[1]:
            reason = "tribe or nation not imported: only a person belongs to one"
        elif value == _ERA:
            reason = "tribe or nation not imported: the value names an era"
        elif not value or "@" in value:
            reason = "tribe or nation not imported: the value cannot be a name"
        else:
            group = URIRef(f"{BASE}id/group/{_encoded(value)}")
            graph.add((group, RDF.type, BO.Group))
            graph.add((group, BO.sourceTag, Literal(value)))
            graph.add((group, BO.labelEn, Literal(value)))
            add_arc(graph, source, entity_node(record), BO.memberOfTribe, group, backed_by=[], marker=marker)
            continue
        problems.append(Problem(record.line, record.tag, reason, record.tribe))
    return problems


AI_FIELDS = ("Briefest", "Brief", "Short", "Article")  # the order of the file; none is a column of the head line
UNKNOWN = "unknown"


def description_node(record: Record, field: str) -> URIRef:
    """One node per record and field, named by both so that it never depends on line order."""
    return URIRef(f"{BASE}id/description/{_encoded(record.tag)}/{field}")


def add_descriptions(
    parsed: Parsed, source: Source, kinds: MutableMapping[str, Graph], notes: Mapping[str, tuple[str, str]]
) -> dict[str, int]:
    """Add an `AiDescription` for each non-empty @Briefest, @Brief, @Short and @Article (kind `description`).

    The model and date are those the header states for the field, and `unknown` for any field it does not state
    (adr-013). Returns how many fields are empty per field name; they are reported as counts, not one line each.
    """
    graph = kinds.setdefault("description", Graph())
    empty = dict.fromkeys(AI_FIELDS, 0)
    for record in track(parsed.records, "[1/4] TIPNR: write descriptions", "record"):
        for field in AI_FIELDS:
            key = f"@{field}"
            if key not in record.fields:
                continue
            text = record.fields[key]
            if not text:
                empty[field] += 1
                continue
            model, date = notes.get(field, (UNKNOWN, UNKNOWN))
            node = description_node(record, field)
            graph.add((node, RDF.type, BO.AiDescription))
            graph.add((node, BO.aiGenerated, Literal(True)))
            graph.add((node, BO.aiField, Literal(field)))
            graph.add((node, BO.aiModel, Literal(model)))
            graph.add((node, BO.generatedOn, Literal(date)))
            graph.add((node, BO.descriptionText, Literal(text)))
            graph.add((node, BO.describes, entity_node(record)))
            graph.add((node, BO.source, source_iri(source)))
    return empty


@dataclass(frozen=True)
class NotImported:
    """A column or field of the file that the graph does not use; `line` is None for a whole column."""

    line: int | None
    tag: str | None
    reason: str
    text: str


_PLACE_LEFT_OUT = {2: "founder column of a place", 3: "people-living column of a place"}
_OTHER_LEFT_OUT = {2: "parents", 3: "siblings", 4: "partners", 5: "offspring", 6: "tribe or nation"}
_EVERYWHERE = (
    "OpenBible name and description columns",
    "generated summary sentence (column 8), left out by the change note",
    "significance, unique name and eStrong's number of each form line",
    "@Ambiguity link to the other record that shares the name",
)


def _not_imported(parsed: Parsed) -> list[NotImported]:
    """Every column that holds a value the graph leaves out, so the loss is on record (FR-014)."""
    items = [NotImported(None, None, f"not imported from any record: {what}", "") for what in _EVERYWHERE]
    for record in parsed.records:
        if record.section in ("PLACE", "PLACE+PERSON"):
            columns = _PLACE_LEFT_OUT
        elif record.section in ("OTHER", "EXCLUDED OTHER"):
            columns = _OTHER_LEFT_OUT
        else:
            continue
        for number, what in columns.items():
            value = record.columns[number].lstrip(">").strip()
            if value:
                items.append(NotImported(record.line, record.tag, f"not imported: {what}", value))
    return items


def _counts(
    parsed: Parsed, kinds: Mapping[str, Graph], left: Mapping[str, list[Problem]], empty: Mapping[str, int]
) -> list[Count]:
    """What was read, written and left out of each unit, so that no record is lost without a line (adr-025)."""

    def written(kind: str, predicate: URIRef) -> int:
        return len(set(kinds[kind].subjects(BO.claimPredicate, predicate)))

    importable = _importable(parsed)[0]
    return [
        *reconcile(
            "TIPNR records",
            read=len(parsed.records),
            written=len(set(kinds["entity"].subjects(BO.sourceTag, None))),
            left_out=0,
        ),
        *reconcile(
            "TIPNR name forms",
            read=sum(len(record.forms) for record in parsed.records),
            written=len(set(kinds["form"].subjects(RDF.type, BO.NameForm))),
            left_out=len(left["forms"]),
        ),
        *reconcile(
            "TIPNR verse references",
            read=sum(len(form.refs) for _, form, _ in importable),
            written=written("occurrence", BO.occursIn),
            left_out=len(left["occurrences"]),
        ),
        *reconcile(
            "TIPNR tribe or nation values",
            read=sum(record.tribe is not None for record in parsed.records),
            written=written("tribe", BO.memberOfTribe),
            left_out=len(left["tribes"]),
        ),
        *reconcile(
            "TIPNR AI description fields",
            read=sum(f"@{field}" in record.fields for record in parsed.records for field in AI_FIELDS),
            written=len(set(kinds["description"].subjects(RDF.type, BO.AiDescription))),
            left_out=sum(empty.values()),
        ),
        *(
            Count(f"TIPNR AI description fields left out: @{field} is empty", str(number))
            for field, number in empty.items()
            if number
        ),
    ]


def convert(paths: Mapping[str, Path], source: Source) -> Converted:
    """Read the pinned TIPNR file and return every shard kind with what could not be used."""
    text = paths["tipnr.txt"].read_text(encoding="utf-8")
    parsed = parse(text)
    kinds: dict[str, Graph] = defaultdict(Graph)
    skipped: list = list(parsed.problems)
    left = {"forms": _importable(parsed)[1]}
    for name, step in (
        ("names", add_names),
        ("occurrences", add_occurrences),
        ("family", add_family),
        ("tribes", add_tribes),
    ):
        left[name] = step(parsed, source, kinds)
        skipped += left[name]
    empty = add_descriptions(parsed, source, kinds, ai_notes(text))
    return Converted(dict(kinds), skipped + _not_imported(parsed) + _counts(parsed, kinds, left, empty))
