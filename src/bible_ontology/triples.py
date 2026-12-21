"""Passages as triples: one node per key, and the same bytes on every run (adr-008, FR-016)."""

from collections.abc import Iterable

from rdflib import RDF, Graph, Literal, Namespace, URIRef

from bible_ontology.passage import BASE, BO, Passage

BOOK = Namespace(f"{BASE}id/book/")


def add_passage(graph: Graph, passage: Passage) -> URIRef:
    """Add the passage's node to the graph and return its IRI, for the arcs that point to it."""
    node = URIRef(passage.iri)
    graph.add((node, RDF.type, BO.Passage))
    graph.add((node, BO.book, BOOK[passage.book.usfm]))
    for name, value in (
        ("fromChapter", passage.from_chapter),
        ("fromVerse", passage.from_verse),
        ("toChapter", passage.to_chapter),
        ("toVerse", passage.to_verse),
        ("fromOrdinal", passage.from_ordinal),
        ("toOrdinal", passage.to_ordinal),
    ):
        graph.add((node, BO[name], Literal(value)))
    if passage.whole_chapter:
        graph.add((node, BO.wholeChapter, Literal(True)))
    return node


def passage_turtle(passages: Iterable[Passage]) -> str:
    graph = Graph()
    graph.bind("bo", BO)
    graph.bind("book", BOOK)
    for passage in passages:
        add_passage(graph, passage)
    return graph.serialize(format="turtle")
