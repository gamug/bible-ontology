"""The code-built evidence section and the related topics (design sections 8 and 9, TASK-168).

Code only, no model. `build_section` turns the ids an answer cites, by part, into an immutable structure made from the
evidence ledger (verse runs) and the fact lines alone: for the direct answer and then for each theme, the cited ids
rendered as their references with kinds and short routes, then the chunks the answer did not cite as references only.
The structure holds no verse text: `lines` prints the text in the console only, from the local Bible file, and `row`
is what the trace file and the run file hold. `related_topics` offers at most 8 graph nodes as directions for the next
question, read with at most 6 more local store queries that it counts.

The TVTMS note "numbered X in other Bibles" of a cited verse run (label `numbering`, TASK-176) is read by
`related_topics` after the related topics, with at most 10 more store queries of its own (so 16 structure reads in
all), and printed in the console section by `lines`. It is never sent to a model, and the trace holds its counts only.
The sub-topics of a topic seed that the gather's sub-topic route (TASK-174) already read come with the gather result
(`result.subtopics`) and cost no query here; the other reads (parent, `seeAlso`, family, tribe) are made here.

This module imports nothing of `thinking_answer`: the evidence is read through its `chunks`, `trace` and
`verse_ordinals` fields, so `thinking_answer` can build the section after an answer.
"""

from collections.abc import Callable, Iterable
from dataclasses import dataclass

from bible_ontology.alignment_note import numbered_as
from bible_ontology.answer_labels import label
from bible_ontology.bible_text import cite
from bible_ontology.evidence_filter import _plan_parts, fact_id
from bible_ontology.grag_agent import BO_NS
from bible_ontology.navigator_tools import span_ref

RELATED_MAX = 8  # related topics in all (design section 9)
RELATED_QUERIES = 6  # store queries for them, on top of the gather's
RELATED_SHARES = (3, 2, 1)  # queries each read group may use before the next one: topics, persons, cross-references
ALIGNMENT_QUERIES = 10  # store queries for the TVTMS notes of the cited verse runs (2 a run, so 5 runs)
STRUCTURE_QUERIES = RELATED_QUERIES + ALIGNMENT_QUERIES  # the structure reads of the answer in all (design section 9)
RELATED_LOOKUPS = 16  # label and passage reads of the candidates, a hard separate cap (each is read once)
RELATED_CROSS = 3  # cross-reference targets at most
RELATED_CROSS_LOOKED_AT = 6  # claims whose passage is looked up, at most
LABEL_CHARS = 60  # characters of a graph label in the section and the related topics (cut with an ellipsis)
SHOWN_ROUTES = 2  # routes of a chunk in its short form
ROUTE_CHARS = 48  # characters of one route in its short form
PARENT = BO_NS + "parentTopic"
SEE_ALSO = BO_NS + "seeAlso"
CROSS = BO_NS + "crossReference"
FAMILY = (BO_NS + "parentOf", BO_NS + "siblingOf", BO_NS + "partnerOf", BO_NS + "memberOfTribe")
ANSWER = "answer"  # the part id of the direct answer in the section
VERSE_LINES = 30  # verse lines printed under a verse run in the console

Redact = Callable[[str], str]


def _cut(text: str) -> str:
    return text if len(text) <= LABEL_CHARS else text[: LABEL_CHARS - 1] + "\u2026"


@dataclass(frozen=True)
class SectionPart:
    """One part of the evidence section; the tuples named `cited_*` and the ones aligned with them have one entry per id."""

    part_id: str  # `answer` (the direct answer) or the id of a theme
    layer: str  # literal or underlying
    cited_ids: tuple[str, ...]  # the evidence ids the answer cites for this part, in order of appearance
    references: tuple[str, ...]  # a verse run as `GEN 4:16-17`, a fact as `kind "label" (id)`
    routes: tuple[tuple[str, ...], ...]  # the full routes of each cited chunk (the short form is made when shown)
    kinds: tuple[str, ...]  # `verse` or the kind of the fact
    nodes: tuple[str, ...]  # the node id of a fact, empty for a verse run
    spans: tuple[tuple[int, int], ...]  # the ordinal span of a verse run, (0, 0) for a fact
    also_ids: tuple[str, ...]  # chunks the answer cited nowhere that serve this part
    also_references: tuple[str, ...]  # their references only
    title: str = ""  # the plan's text of a theme, console only (never in `row`); empty for the direct answer


def _short(routes: Iterable[str], redact: Redact | None) -> str:
    """The short form of a chunk's routes: the first two, each cut, and how many more."""
    found = [redact(route) if redact else route for route in routes]
    shown = [r if len(r) <= ROUTE_CHARS else r[: ROUTE_CHARS - 1] + "\u2026" for r in found[:SHOWN_ROUTES]]
    more = f" (+{len(found) - SHOWN_ROUTES})" if len(found) > SHOWN_ROUTES else ""
    return "; ".join(shown) + more


@dataclass(frozen=True)
class EvidenceSection:
    parts: tuple[SectionPart, ...]

    def row(self, redact: Redact | None = None) -> dict:
        """The structure for the trace file and the run file: ids, references, kinds and short routes, no verse text.

        `redact` is applied to every route first (the file hides the text of the model's items).
        """
        return {
            "tool": "evidence_section",
            "parts": [
                {
                    "part": p.part_id,
                    "layer": p.layer,
                    "cited": list(p.cited_ids),
                    "references": list(p.references),
                    "kinds": list(p.kinds),
                    "routes": [_short(r, redact) for r in p.routes],
                    "also": list(p.also_ids),
                    "also_references": list(p.also_references),
                }
                for p in self.parts
            ],
        }

    def lines(self, column: str = "es", bible=None, numbering: Iterable | None = None) -> list[str]:
        """The section for the console. With the local Bible file each verse run is followed by its text (console only).

        `numbering` is `RelatedTopics.numbering`: the TVTMS note of a verse run, printed under its reference.
        """
        noted = dict(numbering or ())
        out: list[str] = []
        for part in self.parts:
            if not (part.cited_ids or part.also_ids):
                continue
            head = label("answer", column) if part.part_id == ANSWER else f"{label('theme', column)} {part.part_id}"
            if part.title:
                head += f": {_cut(part.title)}"
            out.append(head)
            for number, reference in enumerate(part.references):
                routes = _short(part.routes[number], None)
                out.append(f"  - {reference}" + (f" | {routes}" if routes else ""))
                first, last = part.spans[number]
                if part.kinds[number] == "verse" and (first, last) in noted:
                    out.append(f"      {label('numbering', column)}: {', '.join(noted[(first, last)])}")
                if bible is not None and part.kinds[number] == "verse":
                    out.extend(f"      {cite(o)} {text}" for o, text in bible.range(first, last, VERSE_LINES))
            if part.also_ids:
                out.append(f"  {label('also', column)}: " + ", ".join(part.also_references))
        return [label("evidence", column), *out] if out else []


def build_section(evidence, cited: Iterable[tuple[str, Iterable[str]]], parts: Iterable = ()) -> EvidenceSection:
    """The evidence section from the ledger and the fact lines (`evidence.chunks`, `evidence.trace`) and the cited ids.

    `cited` is (part key, ids) for `answer` then each theme; `parts` the plan's parts (none without a plan, so the
    section has the direct answer alone). A chunk the answer cites nowhere is listed, as a reference, under the first
    part it serves (the direct answer for a literal part, a chunk that serves none, or without a plan).
    """
    parts = tuple(parts or ())
    cited = {key: tuple(ids) for key, ids in cited}
    info = {c.id: c for c in evidence.chunks}
    routes = {row["id"]: tuple(row["routes"]) for row in evidence.trace}
    themes = [(str(p.id), str(p.layer)) for p in parts if str(p.layer) == "underlying"]
    keys = [(ANSWER, "literal"), *themes]
    titles = {str(p.id): " ".join(str(getattr(p, "text", "")).split()) for p in parts}
    taken = {id_ for ids in cited.values() for id_ in ids}

    def home(chunk) -> str:
        serves = set(chunk.serves)
        for key, _ in themes:
            if key in serves and not any(str(p.layer) == "literal" and str(p.id) in serves for p in parts):
                return key
        return ANSWER

    def reference(chunk) -> str:
        return chunk.label if chunk.kind == "verse" else f'{chunk.kind} "{_cut(chunk.label)}" ({chunk.node})'

    out = []
    for key, layer in keys:
        chosen = [info[i] for i in cited.get(key, ()) if i in info]
        left = [c for c in evidence.chunks if c.id not in taken and home(c) == key]
        out.append(
            SectionPart(
                key,
                layer,
                tuple(c.id for c in chosen),
                tuple(reference(c) for c in chosen),
                tuple(routes.get(c.id, ()) for c in chosen),
                tuple(c.kind for c in chosen),
                tuple(c.node for c in chosen),
                tuple(c.span for c in chosen),
                tuple(c.id for c in left),
                tuple(reference(c) for c in left),
                titles.get(key, ""),
            )
        )
    return EvidenceSection(tuple(out))


# ---- the related topics (design section 9) -------------------------------------------------------------------------


@dataclass(frozen=True)
class RelatedTopic:
    group: int  # 1 topics, 2 persons, 3 cross-references, 4 themes' semantic hits (the order of design section 9)
    kind: str  # the kind of the node as the graph holds it (topic, searchtopic, person, ...), `passage` for a reference
    label: str  # the English label as the graph holds it, or the reference of a passage
    node: str
    voted: bool  # a user-voted OpenBible search topic


@dataclass(frozen=True)
class RelatedTopics:
    items: tuple[RelatedTopic, ...]
    queries: int  # the capped store queries made (structure reads)
    lookups: int  # label and passage reads of the nodes shown (each once, at most RELATED_LOOKUPS)
    numbering: tuple[tuple[tuple[int, int], tuple[str, ...]], ...] = ()  # TVTMS notes: verse run -> its references X
    alignment_queries: int = 0  # the capped store queries of those notes

    def row(self) -> dict:
        """The trace row: counts and ids only; the notes themselves (graph content) are console only."""
        return {
            "tool": "related",
            "queries": self.queries,
            "cap": RELATED_QUERIES,
            "alignment_queries": self.alignment_queries,
            "alignment_cap": ALIGNMENT_QUERIES,
            "reads": self.queries + self.alignment_queries,
            "reads_cap": STRUCTURE_QUERIES,
            "numbered": len(self.numbering),
            "lookups": self.lookups,
            "topics": [
                {"group": t.group, "kind": t.kind, "label": t.label, "node": t.node, "voted": t.voted}
                for t in self.items
            ],
        }

    def lines(self, column: str = "es") -> list[str]:
        out = []
        for topic in self.items:
            marks = []
            if topic.voted:
                marks.append(label("user_voted", column))
            if topic.kind != "passage":
                marks.append(label("graph_label", column))
            out.append(f'  - {topic.kind} "{topic.label}"' + (f" ({', '.join(marks)})" if marks else ""))
        return [label("related", column), *out] if out else []


def _kind(iri: str) -> str:
    rest = iri.split("/id/", 1)[1] if "/id/" in iri else ""
    return rest.split("/", 1)[0] if "/" in rest else "other"


class _Reads:
    """The capped store queries of the related topics; a group may spend its share and what earlier groups left."""

    def __init__(self, store) -> None:
        self.store, self.used, self.lookups, self.cap = store, 0, 0, 0
        self.aligned = 0  # store queries of the TVTMS notes, at most ALIGNMENT_QUERIES
        self.seen: dict[tuple, object] = {}

    def open(self, group: int) -> None:
        self.cap = min(RELATED_QUERIES, sum(RELATED_SHARES[:group]))

    @property
    def room(self) -> bool:
        return self.used < self.cap

    def query(self, name: str, *args, **kwargs):
        self.used += 1
        return getattr(self.store, name)(*args, **kwargs)

    def align(self, name: str, *args):
        """One store query of the TVTMS notes, inside their own 10 (counted with the structure reads); None past it."""
        if self.aligned >= ALIGNMENT_QUERIES:
            return None
        self.aligned += 1
        return getattr(self.store, name)(*args)

    def lookup(self, name: str, *args):
        """A label or passage read, once per node and at most `RELATED_LOOKUPS` in all; past the cap: None (skipped)."""
        if (name, *args) in self.seen:
            return self.seen[(name, *args)]
        if self.lookups >= RELATED_LOOKUPS:
            return None
        self.lookups += 1
        self.seen[(name, *args)] = found = getattr(self.store, name)(*args)
        return found


def related_topics(store, result, evidence, section: EvidenceSection | None, parts: Iterable = ()) -> RelatedTopics:
    """At most `RELATED_MAX` graph nodes to offer as directions, in the order of design section 9 (code, no model).

    Seeds are the facts of the gather that are in the evidence. A node whose facts the answer cites is left out.
    """
    parts = tuple(parts or ())
    reads = _Reads(store)
    items: list[RelatedTopic] = []
    kept = {c.node for c in evidence.chunks if c.node}
    # every node the answer cites is a chunk of the evidence, so `kept` already leaves out the cited nodes
    seen = set(kept)

    def full() -> bool:
        return len(items) >= RELATED_MAX

    def add(group: int, iri: str, name: str | None = None, kind: str | None = None) -> None:
        node = fact_id(iri)
        if full() or node in seen:
            return
        name = name if name is not None else reads.lookup("label", iri)
        if not name:
            return
        seen.add(node)
        kind = kind or _kind(iri)
        items.append(RelatedTopic(group, kind, _cut(name), node, kind == "searchtopic"))

    seeds = [f for f in result.facts if fact_id(f.iri) in kept]
    known = dict(getattr(result, "subtopics", ()) or ())  # topic node -> sub-topics the gather read
    # 1. topic seeds: the parent, the sub-topics (the reverse of parentTopic) and the seeAlso neighbours
    reads.open(1)
    for seed in (f for f in seeds if f.kind in ("topic", "searchtopic")):
        if full() or not reads.room:
            break
        edges = reads.query("neighbours", seed.iri, [PARENT, SEE_ALSO])
        children = list(known.get(seed.iri, ()))  # read by the gather's sub-topic route: no query here
        if seed.iri not in known and not full() and reads.room:  # a parent read with no child is not read again
            children = [c.subject for c in reads.query("claims_to_node", seed.iri, [PARENT], 50)]
        for iri in (
            *(e.object for e in edges if e.predicate == PARENT), *children,
            *(e.object for e in edges if e.predicate == SEE_ALSO),
        ):  # fmt: skip
            add(1, iri)
    # 2. person seeds: children, siblings, partners, parents (the reverse of parentOf), then the tribe
    reads.open(2)
    for seed in (f for f in seeds if f.kind == "person"):
        if full() or not reads.room:
            break
        edges = reads.query("neighbours", seed.iri, FAMILY)
        parents = []
        if not full() and reads.room:
            parents = [c.subject for c in reads.query("claims_to_node", seed.iri, [FAMILY[0]], 50)]

        by = {p: [e.object for e in edges if e.predicate == p] for p in FAMILY}
        for iri in (*by[FAMILY[0]], *by[FAMILY[1]], *by[FAMILY[2]], *parents, *by[FAMILY[3]]):
            add(2, iri)
    # 3. the strongest cross-reference targets of the cited verses that are not in the evidence
    reads.open(3)
    runs = list(
        dict.fromkeys(s for p in (section.parts if section else ()) for s, k in zip(p.spans, p.kinds) if k == "verse")
    )
    claims: list = []
    for first, last in runs:
        if full() or not reads.room:
            break
        claims += reads.query("claims_to_object", first, last, [CROSS], 50, inside=True)
    ordinals = set(evidence.verse_ordinals)
    added = 0
    for claim in sorted(claims, key=lambda c: (-(c.votes or 0), c.subject))[:RELATED_CROSS_LOOKED_AT]:
        if added >= RELATED_CROSS or full():
            break
        bounds = reads.lookup("passage_range", claim.subject)
        if bounds is None or any(bounds[0] <= o <= bounds[1] for o in ordinals):
            continue
        reference = span_ref(*bounds)
        if reference not in seen:
            seen.add(reference)
            items.append(RelatedTopic(3, "passage", reference, reference, False))
            added += 1
    # 4. nodes a theme's topics reached through semantic_search whose facts were not kept in the evidence
    themes = {str(p.id) for p in parts if str(p.layer) == "underlying"}
    for fact in result.facts:
        reached = any("semantic search" in r for r in fact.routes) and themes & set(_plan_parts(fact.routes))
        if fact.kind in ("topic", "searchtopic") and fact_id(fact.iri) not in kept and reached:
            add(4, fact.iri, fact.label, fact.kind)
    notes = _numbering(reads, section)
    return RelatedTopics(tuple(items), reads.used, reads.lookups, notes, reads.aligned)


def _numbering(reads: _Reads, section: EvidenceSection | None) -> tuple[tuple[tuple[int, int], tuple[str, ...]], ...]:
    """The TVTMS note of each cited verse run, in the order of the section, once per run (code, no model).

    A run with no alignment, a store without the data or a failing read gives no note and no error.
    """
    runs = dict.fromkeys(
        s for p in (section.parts if section else ()) for s, k in zip(p.spans, p.kinds) if k == "verse"
    )
    notes = []
    for span in runs:
        if reads.aligned >= ALIGNMENT_QUERIES:
            break
        try:
            found = numbered_as(span[0], span[1], reads.align, reads.lookup)
        except Exception:  # noqa: BLE001 - sqlite3.Error or a store without the reads: the answer is printed without
            break
        if found:
            notes.append((span, found.references))
    return tuple(notes)
