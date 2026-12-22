"""Turn Nave's lines into graph content (FR-008, adr-008, adr-011, adr-021).

`add_topics` writes a `Topic` for each heading and each line that has text, and a `parentTopic` arc
with its claim from every topic to the nearest topic above it. A line that only points elsewhere
(`See ...`) is no topic: its pointer belongs to the topic above it (TASK-055).
"""

from collections.abc import MutableMapping
from urllib.parse import quote

from rdflib import RDF, Graph, Literal, URIRef

from bible_ontology.claims import add_arc
from bible_ontology.nave import Parsed, Problem
from bible_ontology.passage import BASE, BO
from bible_ontology.pins import Source

_REPEATED = "heading not imported: an earlier row has the same heading"
_EMPTY = "line not imported: it has no text, no reference and no pointer"


def topic_tag(heading: str, index: int) -> str:
    """A heading is its own tag; a line adds its number within the entry."""
    return heading if index == 0 else f"{heading}#{index}"


def topic_node(heading: str, index: int) -> URIRef:
    return URIRef(f"{BASE}id/topic/{quote(topic_tag(heading, index), safe='')}")


def add_topics(parsed: Parsed, source: Source, kinds: MutableMapping[str, Graph]) -> list[Problem]:
    """Add the topics and their `parentTopic` arcs (kind `topic`)."""
    graph = kinds.setdefault("topic", Graph())
    problems: list[Problem] = []
    above: dict[tuple[str, int], int] = {}  # a line's nearest topic above it, by (heading, index)
    depth: dict[tuple[str, int], int] = {}
    rows: dict[str, int] = {}  # the row that first used each heading
    for line in parsed.lines:
        if rows.setdefault(line.heading, line.row) != line.row:
            if line.index == 0:
                problems.append(Problem(line.row, line.heading, _REPEATED, ""))
            continue
        key = (line.heading, line.index)
        nearest = None if line.parent is None else above[line.heading, line.parent]
        if line.see is not None:
            above[key] = nearest  # type: ignore[assignment]
            continue
        if not line.text.strip():
            problems.append(Problem(line.row, line.heading, _EMPTY, ""))
            above[key] = nearest  # type: ignore[assignment]
            continue
        above[key] = line.index
        depth[key] = 1 if nearest is None else depth[line.heading, nearest] + 1
        node = topic_node(line.heading, line.index)
        graph.add((node, RDF.type, BO.Topic))
        graph.add((node, BO.sourceTag, Literal(topic_tag(line.heading, line.index))))
        graph.add((node, BO.labelEn, Literal(line.text)))
        graph.add((node, BO.depth, Literal(depth[key])))
        if nearest is not None:
            add_arc(graph, source, node, BO.parentTopic, topic_node(line.heading, nearest), backed_by=[])
    return problems
