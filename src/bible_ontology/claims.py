"""Source nodes, and each arc as a shortcut triple plus the claim that records it (adr-008, adr-010)."""

import hashlib
import json
from collections.abc import Iterable
from decimal import Decimal

from rdflib import RDF, Graph, Literal, URIRef

from bible_ontology.passage import BASE, BO
from bible_ontology.pins import Source


class ClaimError(ValueError):
    """An arc that cannot be recorded as given; it is reported, never merged or guessed."""


def source_iri(source: Source) -> URIRef:
    return URIRef(f"{BASE}id/source/{source.id}")


def add_source(graph: Graph, source: Source) -> URIRef:
    node = source_iri(source)
    graph.add((node, RDF.type, BO.Source))
    for name, value in (
        ("sourceName", source.name),
        ("pinnedVersion", source.version),
        ("licence", source.licence),
        ("attribution", source.attribution),
        ("sourceUrl", source.source_url),
        ("changeNote", source.change_note),
    ):
        graph.add((node, BO[name], Literal(value)))
    return node


def _claim_iri(source: Source, predicate: URIRef, subject: URIRef, obj: str) -> URIRef:
    key = json.dumps([source.id, str(predicate), str(subject), str(obj), source.version])
    return URIRef(f"{BASE}id/claim/{hashlib.sha256(key.encode()).hexdigest()}")


def add_arc(
    graph: Graph,
    source: Source,
    subject: URIRef,
    predicate: URIRef,
    obj: URIRef,
    *,
    backed_by: Iterable[URIRef],
    marker: str | None = None,
    descent_kind: str | None = None,
    votes: int | None = None,
    score: Decimal | None = None,
) -> URIRef:
    """Add the arc and its claim, and return the claim's IRI.

    `backed_by` is the passages the source gives for the arc; an empty list records that it gives
    none. Signals are kept as the source states them. The Source node is added by `add_source`.
    """
    if isinstance(backed_by, str):
        raise ClaimError(f"backed_by is a list of passages, got {backed_by!r}")
    passages = set(backed_by)
    for term in (subject, predicate, obj, *passages):
        if not isinstance(term, URIRef):
            raise ClaimError(f"an arc, its predicate and its passages are IRIs, got {term!r}")
    signals = (
        ("marker", marker, str),
        ("descentKind", descent_kind, str),
        ("votes", votes, int),
        ("score", score, Decimal),
    )
    claim = _claim_iri(source, predicate, subject, obj)
    triples = {
        (claim, RDF.type, BO.AlignmentClaim if predicate == BO.alignsTo else BO.Claim),
        (claim, BO.claimSubject, subject),
        (claim, BO.claimPredicate, predicate),
        (claim, BO.claimObject, obj),
        (claim, BO.source, source_iri(source)),
    }
    for name, value, kind in signals:
        if value is None:
            continue
        if type(value) is not kind:
            raise ClaimError(f"{name} is a {kind.__name__}, got {value!r}")
        triples.add((claim, BO[name], Literal(value)))
    triples |= {(claim, BO.backedBy, passage) for passage in passages}
    if not passages:
        triples.add((claim, BO.noVerseInSource, Literal(True)))

    recorded = set(graph.triples((claim, None, None)))
    if recorded and recorded != triples:
        raise ClaimError(f"the source states {subject} {predicate} {obj} twice, differently")
    for triple in triples:
        graph.add(triple)
    graph.add((subject, predicate, obj))
    return claim


def add_unresolved(graph: Graph, source: Source, subject: URIRef, predicate: URIRef, text: str) -> URIRef:
    """Record that the source points from `subject` to something that is no node, keeping its raw text.

    There is no object and so no shortcut triple. The source gives no verse for it.
    """
    for term in (subject, predicate):
        if not isinstance(term, URIRef):
            raise ClaimError(f"an arc and its predicate are IRIs, got {term!r}")
    if not text.strip():
        raise ClaimError("an unresolved target needs its text")
    claim = _claim_iri(source, predicate, subject, f"unresolved:{text}")
    triples = {
        (claim, RDF.type, BO.Claim),
        (claim, BO.claimSubject, subject),
        (claim, BO.claimPredicate, predicate),
        (claim, BO.source, source_iri(source)),
        (claim, BO.unresolvedTarget, Literal(text)),
        (claim, BO.noVerseInSource, Literal(True)),
    }
    recorded = set(graph.triples((claim, None, None)))
    if recorded and recorded != triples:
        raise ClaimError(f"the source states {subject} {predicate} {text!r} twice, differently")
    for triple in triples:
        graph.add(triple)
    return claim
