"""Source nodes, and each arc as a shortcut triple plus the claim that records it (adr-008, adr-010)."""

import hashlib
import json
from collections.abc import Iterable
from decimal import Decimal

from rdflib import RDF, Graph, Literal, URIRef

from bible_ontology.passage import BASE, BO
from bible_ontology.pins import Source

SUGGESTED = "ai-suggested"  # the method of a suggestion written by a language model (adr-028)
MATCH_METHODS = ("exact-normalised", "alias")  # how a name match was found (adr-012)
NUMBERINGS = ("hebrew", "latin", "greek")  # the traditions an English-numbered passage is aligned to (adr-024)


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
    if predicate == BO.alignsTo:
        raise ClaimError("an alignment names its numbering, so it is written by add_alignment")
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
        (claim, RDF.type, BO.Claim),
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


def add_name_match(
    graph: Graph, source: Source, topic: URIRef, target: URIRef, *, method: str, candidate_count: int
) -> URIRef:
    """Add a `NameMatch` claim from a Nave's topic to a TIPNR name and return its IRI (adr-012, adr-023).

    A match is no shortcut and no identity: there is no triple between the two nodes, only the claim.
    `ambiguous` is true when there are several candidates. The source gives no verse for it.
    """
    for term in (topic, target):
        if not isinstance(term, URIRef):
            raise ClaimError(f"a name match links two IRIs, got {term!r}")
    if method not in MATCH_METHODS:
        raise ClaimError(f"a name match is found by one of {MATCH_METHODS}, got {method!r}")
    if type(candidate_count) is not int or candidate_count < 1:
        raise ClaimError(f"a match has 1 or more candidates, got {candidate_count!r}")
    claim = _claim_iri(source, BO.nameMatchTarget, topic, str(target))
    triples = {
        (claim, RDF.type, BO.NameMatch),
        (claim, BO.claimSubject, topic),
        (claim, BO.nameMatchTarget, target),
        (claim, BO.source, source_iri(source)),
        (claim, BO.method, Literal(method)),
        (claim, BO.ambiguous, Literal(candidate_count > 1)),
        (claim, BO.candidateCount, Literal(candidate_count)),
        (claim, BO.noVerseInSource, Literal(True)),
    }
    recorded = set(graph.triples((claim, None, None)))
    if recorded and recorded != triples:
        raise ClaimError(f"the match of {topic} to {target} is stated twice, differently")
    for triple in triples:
        graph.add(triple)
    return claim


def add_suggested_match(
    graph: Graph,
    source: Source,
    topic: URIRef,
    target: URIRef,
    *,
    candidate_count: int,
    model: str,
    date: str,
    reason: str,
) -> URIRef:
    """Add the claim that a language model suggests `topic` may mean `target` (adr-028); it is never an identity.

    It is a `NameMatch` with method `ai-suggested`, marked AI-generated, with the model, the date and the model's
    reason. It has no verse, and the heading had several candidates, so it is ambiguous.
    """
    for term in (topic, target):
        if not isinstance(term, URIRef):
            raise ClaimError(f"a name match links two IRIs, got {term!r}")
    if type(candidate_count) is not int or candidate_count < 2:
        raise ClaimError(f"a suggestion is for a heading with 2 or more candidates, got {candidate_count!r}")
    for name, value in (("model", model), ("date", date), ("reason", reason)):
        if not isinstance(value, str) or not value.strip():
            raise ClaimError(f"a suggestion has a non-blank {name}, got {value!r}")
    claim = _claim_iri(source, BO.nameMatchTarget, topic, str(target))
    triples = {
        (claim, RDF.type, BO.NameMatch),
        (claim, BO.claimSubject, topic),
        (claim, BO.nameMatchTarget, target),
        (claim, BO.source, source_iri(source)),
        (claim, BO.method, Literal(SUGGESTED)),
        (claim, BO.ambiguous, Literal(True)),
        (claim, BO.candidateCount, Literal(candidate_count)),
        (claim, BO.noVerseInSource, Literal(True)),
        (claim, BO.aiGenerated, Literal(True)),
        (claim, BO.aiModel, Literal(model)),
        (claim, BO.generatedOn, Literal(date)),
        (claim, BO.aiReason, Literal(reason)),
    }
    recorded = set(graph.triples((claim, None, None)))
    if recorded and recorded != triples:
        raise ClaimError(f"the suggestion of {topic} to {target} is stated twice, differently")
    for triple in triples:
        graph.add(triple)
    return claim


def add_alignment(graph: Graph, source: Source, english: URIRef, other: URIRef, *, object_numbering: str) -> URIRef:
    """Add the claim that `other`, numbered in a tradition, is the text of the English-numbered `english` (adr-024).

    The claim is backed by both passages and the shortcut `alignsTo` is written with it. The numbering
    is part of the claim's IRI, so the same two passages in two traditions are two claims.
    """
    for term in (english, other):
        if not isinstance(term, URIRef):
            raise ClaimError(f"an alignment links two passage IRIs, got {term!r}")
    if object_numbering not in NUMBERINGS:
        raise ClaimError(f"the other end is numbered in one of {NUMBERINGS}, got {object_numbering!r}")
    claim = _claim_iri(source, BO.alignsTo, english, f"{object_numbering}:{other}")
    triples = {
        (claim, RDF.type, BO.AlignmentClaim),
        (claim, BO.claimSubject, english),
        (claim, BO.claimPredicate, BO.alignsTo),
        (claim, BO.claimObject, other),
        (claim, BO.source, source_iri(source)),
        (claim, BO.subjectNumbering, Literal("english")),
        (claim, BO.objectNumbering, Literal(object_numbering)),
        (claim, BO.backedBy, english),
        (claim, BO.backedBy, other),
    }
    for triple in triples:
        graph.add(triple)
    graph.add((english, BO.alignsTo, other))
    return claim
