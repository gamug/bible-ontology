"""Turn Nave's lines into graph content (FR-008, adr-008, adr-011, adr-021).

`add_topics` writes a `Topic` for each heading and each line that has text, and a `parentTopic` arc
with its claim from every topic to the nearest topic above it. A line that only points elsewhere
(`See ...`) is no topic: its pointer belongs to the topic above it (TASK-055).
"""

from collections import defaultdict
from collections.abc import Mapping, MutableMapping
from pathlib import Path
from urllib.parse import quote

from rdflib import RDF, Graph, Literal, URIRef

from bible_ontology.claims import add_arc, add_unresolved
from bible_ontology.nave import Line, Parsed, Problem, Ref, parse, read_patch
from bible_ontology.passage import BASE, BO, Passage, PassageError, chapters, ontology_books
from bible_ontology.pins import Source
from bible_ontology.progress import track
from bible_ontology.report import Converted, Count, reconcile
from bible_ontology.triples import add_passage

_REPEATED = "heading not imported: an earlier row has the same heading"
_NO_TEXT = "line not imported: it has references but no text"
_EMPTY = "line not imported: it has no text, no reference and no pointer"
_DUPLICATE_REF = "reference not imported: the same topic already has this passage"
_DUPLICATE_SEE = "pointer not imported: the same topic already points to this heading"


def topic_tag(heading: str, index: int) -> str:
    """A heading is its own tag; a line adds its number within the entry."""
    return heading if index == 0 else f"{heading}#{index}"


def topic_node(heading: str, index: int) -> URIRef:
    return URIRef(f"{BASE}id/topic/{quote(topic_tag(heading, index), safe='')}")


def _is_topic(line: Line) -> bool:
    return line.see is None and bool(line.text.strip())


def _first_row(parsed: Parsed) -> dict[str, int]:
    """The row that first uses each heading; a later row with the same heading is left out."""
    first: dict[str, int] = {}
    for line in parsed.lines:
        first.setdefault(line.heading, line.row)
    return first


def _owners(parsed: Parsed) -> dict[tuple[str, int], int]:
    """For each line, the index of the topic it is or, if it is no topic, the nearest topic above it."""
    owner: dict[tuple[str, int], int] = {}
    first = _first_row(parsed)
    for line in parsed.lines:
        if first[line.heading] != line.row:
            continue
        above = owner[line.heading, line.parent] if line.parent is not None else None
        owner[line.heading, line.index] = line.index if _is_topic(line) or above is None else above
    return owner


def add_topics(parsed: Parsed, source: Source, kinds: MutableMapping[str, Graph]) -> list[Problem]:
    """Add the topics and their `parentTopic` arcs (kind `topic`)."""
    graph = kinds.setdefault("topic", Graph())
    owner, first = _owners(parsed), _first_row(parsed)
    problems: list[Problem] = []
    depth: dict[tuple[str, int], int] = {}
    for line in track(parsed.lines, "[1/4] Nave: write topics", "line"):
        if first[line.heading] != line.row:
            if line.index == 0:
                problems.append(Problem(line.row, line.heading, _REPEATED, ""))
            continue
        nearest = None if line.parent is None else owner[line.heading, line.parent]
        if not _is_topic(line):
            if line.see is None:
                problems.append(Problem(line.row, line.heading, _NO_TEXT if line.refs else _EMPTY, ""))
            continue
        depth[line.heading, line.index] = 1 if nearest is None else depth[line.heading, nearest] + 1
        node = topic_node(line.heading, line.index)
        graph.add((node, RDF.type, BO.Topic))
        graph.add((node, BO.sourceTag, Literal(topic_tag(line.heading, line.index))))
        graph.add((node, BO.labelEn, Literal(line.text)))
        graph.add((node, BO.depth, Literal(depth[line.heading, line.index])))
        if nearest is not None:
            add_arc(graph, source, node, BO.parentTopic, topic_node(line.heading, nearest), backed_by=[])
    return problems


def _written(ref: Ref) -> str:
    """The reference as the source writes it, for the report."""
    if ref.first is None:
        return f"{ref.book} {ref.chapter}"
    verses = str(ref.first) if ref.first == ref.last else f"{ref.first}-{ref.last}"
    return f"{ref.book} {ref.chapter}:{verses}"


def add_references(parsed: Parsed, source: Source, kinds: MutableMapping[str, Graph]) -> list[Problem]:
    """Add a `topicPassage` arc for each reference (kind `reference`) and the passages (kind `passage`).

    A line with no topic (a pointer or an empty line) has no references to write.
    """
    arcs, passages = (kinds.setdefault(name, Graph()) for name in ("reference", "passage"))
    books, problems, first = ontology_books(), [], _first_row(parsed)
    written: set[tuple[URIRef, URIRef]] = set()
    for line in track(parsed.lines, "[1/4] Nave: write references", "line"):
        if not _is_topic(line) or first[line.heading] != line.row:
            continue
        topic = topic_node(line.heading, line.index)
        for ref in line.refs:
            try:
                book = books.by_source("nave", ref.book)
                found = (
                    chapters(book, ref.chapter)
                    if ref.first is None
                    else Passage(book, ref.chapter, ref.first, ref.chapter, ref.last)
                )
            except PassageError as error:
                problems.append(Problem(line.row, line.heading, f"passage not written: {error}", _written(ref)))
                continue
            node = add_passage(passages, found)
            if (topic, node) in written:
                problems.append(Problem(line.row, line.heading, _DUPLICATE_REF, _written(ref)))
                continue
            written.add((topic, node))
            add_arc(arcs, source, topic, BO.topicPassage, node, backed_by=[node])
    return problems


def add_see_also(parsed: Parsed, source: Source, kinds: MutableMapping[str, Graph]) -> list[Problem]:
    """Add a `seeAlso` arc (kind `see`) from the topic above each pointer to the heading it names.

    A target matches a heading when the two are equal after trimming and upper-casing. Any other target
    is kept as raw text on a claim with no object (adr-021).
    """
    graph = kinds.setdefault("see", Graph())
    owner, first = _owners(parsed), _first_row(parsed)
    headings: dict[str, str] = {}
    for heading in first:
        headings.setdefault(heading.strip().upper(), heading)
    problems: list[Problem] = []
    pointed: set[tuple[URIRef, str]] = set()
    for line in track(parsed.lines, "[1/4] Nave: write see-also", "line"):
        if line.see is None or line.parent is None or first[line.heading] != line.row:
            continue
        here = topic_node(line.heading, owner[line.heading, line.parent])
        target = headings.get(line.see.strip().upper())
        if (here, line.see.strip()) in pointed:
            problems.append(Problem(line.row, line.heading, _DUPLICATE_SEE, line.see.strip()))
            continue
        pointed.add((here, line.see.strip()))
        if target is None:
            add_unresolved(graph, source, here, BO.seeAlso, line.see.strip())
        else:
            add_arc(graph, source, here, BO.seeAlso, topic_node(target, 0), backed_by=[])
    return problems


def _counts(parsed: Parsed, kinds: Mapping[str, Graph], left: Mapping[str, list[Problem]]) -> list[Count]:
    """What was read, written and left out of each unit, so that no line is lost without a count (adr-025)."""
    first = _first_row(parsed)
    repeated = sum(first[line.heading] != line.row for line in parsed.lines)
    emptied = sum(problem.reason in (_NO_TEXT, _EMPTY) for problem in left["topics"])
    topic_refs = sum(len(line.refs) for line in parsed.lines if _is_topic(line) and first[line.heading] == line.row)
    return [
        *reconcile(
            "Nave's lines",
            read=len(parsed.lines),
            written=len(set(kinds["topic"].subjects(RDF.type, BO.Topic))) + len(set(kinds["see"].subjects(BO.source))),
            left_out=repeated + emptied + len(left["see"]),
        ),
        Count("Nave's lines left out: an earlier row has the same heading", str(repeated)),
        *reconcile(
            "Nave's references",
            read=topic_refs,
            written=len(set(kinds["reference"].subjects(BO.claimPredicate, BO.topicPassage))),
            left_out=len(left["references"]),
        ),
    ]


def convert(paths: Mapping[str, Path], source: Source) -> Converted:
    """Read the pinned Nave's file with its patch and return every shard kind with what it skipped or fixed."""
    parsed = parse(paths["NavesTopicalDictionary.csv"].read_text(encoding="utf-8"), patches=[read_patch()])
    kinds: dict[str, Graph] = defaultdict(Graph)
    skipped: list = [*parsed.problems, *parsed.fixes]
    left = {}
    for name, step in (("topics", add_topics), ("references", add_references), ("see", add_see_also)):
        left[name] = step(parsed, source, kinds)
        skipped += left[name]
    return Converted(dict(kinds), skipped + _counts(parsed, kinds, left))
