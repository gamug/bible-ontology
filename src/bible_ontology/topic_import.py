"""Write the OpenBible search topics and their arcs to passages (FR-010, adr-008, adr-011, adr-014).

A search topic is what people search for. It is its own class, `SearchTopic`, and is never merged
with a Nave's topic. Its `relevantTo` arcs carry the source's score on their claim, and the claim is
backed by the passage itself.
"""

from collections import defaultdict
from collections.abc import Mapping, MutableMapping
from decimal import Decimal
from pathlib import Path
from urllib.parse import quote

from rdflib import RDF, Graph, Literal, URIRef

from bible_ontology.claims import add_arc
from bible_ontology.passage import BASE, BO
from bible_ontology.pins import Source
from bible_ontology.progress import track
from bible_ontology.report import Converted, reconcile
from bible_ontology.topic_scores import Parsed, parse, read
from bible_ontology.triples import add_passage


def search_topic_node(label: str) -> URIRef:
    """The topic's node, keyed by its trimmed label."""
    return URIRef(f"{BASE}id/searchtopic/{quote(label, safe='')}")


def add_search_topics(parsed: Parsed, source: Source, kinds: MutableMapping[str, Graph]) -> None:
    """Add the topics (kind `searchtopic`), a `relevantTo` arc for each row (kind `reference`) and the passages."""
    topics, arcs, passages = (kinds.setdefault(name, Graph()) for name in ("searchtopic", "reference", "passage"))
    for row in track(parsed.rows, "[1/4] topic scores: write rows"):
        node = search_topic_node(row.topic)
        topics.add((node, RDF.type, BO.SearchTopic))
        topics.add((node, BO.labelEn, Literal(row.topic)))
        there = add_passage(passages, row.passage)
        add_arc(arcs, source, node, BO.relevantTo, there, backed_by=[there], score=Decimal(row.score))


def convert(paths: Mapping[str, Path], source: Source) -> Converted:
    """Read the pinned zip and return the shard kinds with what was fixed or left out."""
    parsed = parse(read(paths["topic-scores.zip"]))
    kinds: dict[str, Graph] = defaultdict(Graph)
    add_search_topics(parsed, source, kinds)
    counts = reconcile(
        "OpenBible topic-score rows",
        read=len(parsed.rows),
        written=len(set(kinds["reference"].subjects(BO.claimPredicate, BO.relevantTo))),
        left_out=0,
    )
    return Converted(dict(kinds), [*parsed.problems, *counts])
