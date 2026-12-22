"""Write the OpenBible search topics and their arcs to passages (FR-010, adr-008, adr-011, adr-014).

A search topic is what people search for. It is its own class, `SearchTopic`, and is never merged
with a Nave's topic. Its `relevantTo` arcs carry the source's score on their claim, and the claim is
backed by the passage itself.
"""

from collections.abc import MutableMapping
from decimal import Decimal
from urllib.parse import quote

from rdflib import RDF, Graph, Literal, URIRef

from bible_ontology.claims import add_arc
from bible_ontology.passage import BASE, BO
from bible_ontology.pins import Source
from bible_ontology.topic_scores import Parsed
from bible_ontology.triples import add_passage


def search_topic_node(label: str) -> URIRef:
    """The topic's node, keyed by its trimmed label."""
    return URIRef(f"{BASE}id/searchtopic/{quote(label, safe='')}")


def add_search_topics(parsed: Parsed, source: Source, kinds: MutableMapping[str, Graph]) -> None:
    """Add the topics (kind `searchtopic`), a `relevantTo` arc for each row (kind `reference`) and the passages."""
    topics, arcs, passages = (kinds.setdefault(name, Graph()) for name in ("searchtopic", "reference", "passage"))
    for row in parsed.rows:
        node = search_topic_node(row.topic)
        topics.add((node, RDF.type, BO.SearchTopic))
        topics.add((node, BO.labelEn, Literal(row.topic)))
        there = add_passage(passages, row.passage)
        add_arc(arcs, source, node, BO.relevantTo, there, backed_by=[there], score=Decimal(row.score))
