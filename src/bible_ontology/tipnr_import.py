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
from bible_ontology.passage import BASE, BO
from bible_ontology.pins import Source
from bible_ontology.tipnr import Form, Parsed, Problem, Record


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


def add_names(parsed: Parsed, source: Source, kinds: MutableMapping[str, Graph]) -> list[Problem]:
    """Add entities (kind `entity`), forms (`form`) and locations (`location`) to `kinds`."""
    entities, forms, locations = (kinds.setdefault(name, Graph()) for name in ("entity", "form", "location"))
    problems: list[Problem] = []
    seen: set[URIRef] = set()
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

        for form in record.forms:
            if not form.refs:
                reason = "form not imported: it has no verse outside the Septuagint"
                problems.append(Problem(form.line, record.tag, reason, form.unique_name))
                continue
            form_iri = form_node(record, form)
            if form_iri in seen:
                problems.append(Problem(form.line, record.tag, "form seen twice; the first is kept", form.unique_name))
                continue
            seen.add(form_iri)
            forms.add((form_iri, RDF.type, BO.NameForm))
            for name, value in (
                ("originalText", form.original),
                ("translatedName", form.translated),
                ("dStrong", form.dstrong),
            ):
                if value is not None:
                    forms.add((form_iri, BO[name], Literal(value)))
            add_arc(forms, source, node, BO.hasForm, form_iri, backed_by=[])

        if record.latitude is not None:
            where = location_node(record)
            locations.add((where, RDF.type, BO.Location))
            locations.add((where, BO.latitude, Literal(record.latitude)))
            locations.add((where, BO.longitude, Literal(record.longitude)))
            locations.add((where, BO.source, source_iri(source)))
            add_arc(locations, source, node, BO.hasLocation, where, backed_by=[])
    return problems
