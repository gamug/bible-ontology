"""Turn TIPNR records into names, name forms and locations (FR-007, adr-008, adr-011, adr-017, adr-018).

Each function adds triples to the graph of its shard kind and returns the records it could not
use, as `Problem`s for the coverage report (FR-014). Nothing here reads a file: `tipnr.parse` does.
"""

import hashlib
import json
from collections.abc import MutableMapping
from urllib.parse import quote

from rdflib import RDF, Graph, Literal, URIRef

from bible_ontology.claims import add_arc, source_iri
from bible_ontology.passage import BASE, BO, Passage, PassageError, ontology_books
from bible_ontology.pins import Source
from bible_ontology.tipnr import Form, Parsed, Problem, Record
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
    for record in parsed.records:
        _, classes, excluded = _kind(record)
        node = entity_node(record)
        for cls in classes:
            entities.add((node, RDF.type, cls))
        entities.add((node, BO.sourceTag, Literal(record.tag)))
        entities.add((node, BO.labelEn, Literal(record.tag.split("@")[0].replace("_", " "))))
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
    for record, form, form_iri in importable:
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
    for record, form, form_iri in _importable(parsed)[0]:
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
