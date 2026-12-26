"""Evidence filtering (WI-040, TASK-165; design `docs/design/grag-church.md` section 6).

A pure function over the gather result and the plan layers that returns the kept fact and verse chunks and a drop
list, which `thinking_answer.build_evidence` then renders. No I/O, no text in the drop list: a drop holds a reason, a
part tag, a kind and an id (the node id of a fact, the reference of a verse).

Rules:
1. Tags. A plan-phase chunk is tagged with the parts named in its routes (`suggested by the model for L1: ...`). A code
   chunk is tagged with every part whose plan-phase chunks reach the same node or verse (the same fact node, or a
   plan fact whose links name the verse, or a verse the plan phase also read) and with `Q` (the whole question,
   counted as literal) otherwise. A chunk with several tags counts under each of them.
2. Duplicates (a plan-phase fact whose node is already held, a verse twice) and unrouted facts (links but no route) go first.
3. Over a cap the order is: theme chunks (plan-phase chunks that serve only underlying parts), fewest routes then last
   in Bible order, down to a quota per theme (4 verses and 1 fact); then literal plan-phase chunks; then today's
   order. So a theme never pushes out a literal or code chunk.
"""

import re
import urllib.parse
from collections.abc import Callable, Mapping
from dataclasses import dataclass

from bible_ontology.thinking_gather import Fact, GatherResult, Verse

REASONS = ("unrouted", "cap", "chars", "duplicate")
QUESTION = "Q"  # the tag of a chunk that serves no part in particular: the whole question, counted as literal
THEME_VERSE_QUOTA = 4
THEME_FACT_QUOTA = 1
_PART = re.compile(r"suggested by the model for ([^:]+):")

Size = Callable[[list[Fact], list[Verse]], int]  # the rendered characters of the chunks, given by the renderer


def fact_id(iri: str) -> str:
    """The node id of a fact: the IRI tail, percent-decoded (`TYPES%233` is `TYPES#3`)."""
    return urllib.parse.unquote(iri.rsplit("/", 1)[-1])


@dataclass(frozen=True)
class Drop:
    reason: str  # one of REASONS
    part: str  # a part id or `Q`
    kind: str  # fact or verse
    id: str  # the node id of a fact, the reference of a verse


@dataclass(frozen=True)
class FilterResult:
    facts: tuple[Fact, ...]
    verses: tuple[Verse, ...]  # in Bible order
    drops: tuple[Drop, ...]  # in the order the chunks were dropped

    def row(self) -> dict:
        """The `filter` stage row: per reason and per part the count and the ids; counts, ids and references only.

        A reason's `count` is the number of distinct chunks dropped; a part's `count` is per tag, so a chunk serving
        several parts counts once in the reason and once under each part, and the two can differ.
        """
        reasons: dict[str, dict] = {}
        for reason in REASONS:
            mine = [d for d in self.drops if d.reason == reason]
            parts: dict[str, dict] = {}
            for drop in mine:
                info = parts.setdefault(drop.part, {"count": 0, "ids": []})
                info["ids"].append(drop.id)
                info["count"] += 1
            reasons[reason] = {"count": len({(d.kind, d.id) for d in mine}), "parts": dict(sorted(parts.items()))}
        return {"tool": "filter", "facts": len(self.facts), "verses": len(self.verses), "reasons": reasons}


@dataclass(eq=False)
class _Item:
    chunk: Fact | Verse
    tags: tuple[str, ...]
    model: bool
    key: str  # the node id or the reference


def _plan_parts(routes: tuple[str, ...]) -> tuple[str, ...]:
    found: list[str] = []
    for route in routes:
        for part in _PART.findall(route):
            part = part.strip()
            if part not in found:
                found.append(part)
    return tuple(found)


def _mentions(text: str, reference: str) -> bool:
    return re.search(rf"(?<!\d){re.escape(reference)}(?!\d)", text) is not None


def filter_evidence(
    result: GatherResult,
    layers: Mapping[str, str] | None,
    *,
    fact_cap: int,
    max_chars: int,
    size: Size,
    unrouted_first: bool = True,
    tags_out: dict[int, tuple[str, ...]] | None = None,
) -> FilterResult:
    """Tag, drop the duplicates and the unrouted facts, then drop over `fact_cap` and `max_chars` in the design order.

    `layers` maps a part id to `literal` or `underlying` (None: no plan, so every plan-phase chunk counts as literal);
    `size(facts, verses)` is the rendered size of the kept chunks. `unrouted_first=False` keeps the unrouted facts (the
    offline replay compares both). `tags_out`, when given, is filled with `id(chunk)` -> part tags before any cap
    drop. Deterministic.
    """
    layers = layers or {}
    drops: list[Drop] = []

    def drop(reason: str, item: _Item, kind: str) -> None:
        drops.extend(Drop(reason, tag, kind, item.key) for tag in item.tags)

    facts_in = list(result.facts)
    verses_in = sorted(result.verses, key=lambda v: v.ordinal)
    # the plan-phase chunks of each part, for the tags of the code chunks
    part_nodes: dict[str, set[str]] = {}
    part_refs: dict[str, set[str]] = {}
    part_links: dict[str, str] = {}
    for f in facts_in:
        for part in _plan_parts(f.routes) if f.model else ():
            part_nodes.setdefault(part, set()).add(f.iri)
            part_links[part] = part_links.get(part, "") + " | " + " | ".join(f.links)
    for v in verses_in:
        for part in _plan_parts(v.routes) if v.model else ():
            part_refs.setdefault(part, set()).add(v.reference)

    def code_tags(own: set[str], links: str, reference: str | None) -> tuple[str, ...]:
        tags = []
        for part in sorted({*part_nodes, *part_refs}):
            hit = bool(own & part_nodes.get(part, set()))
            hit = hit or (reference is not None and reference in part_refs.get(part, set()))
            hit = hit or (reference is not None and _mentions(part_links.get(part, ""), reference))
            hit = hit or any(_mentions(links, ref) for ref in part_refs.get(part, ()))
            if hit:
                tags.append(part)
        return tuple(tags) or (QUESTION,)

    facts: list[_Item] = []
    seen_nodes: set[str] = set()
    for f in facts_in:
        tags = (_plan_parts(f.routes) or (QUESTION,)) if f.model else code_tags({f.iri}, " | ".join(f.links), None)
        item = _Item(f, tags, f.model, fact_id(f.iri))
        if f.model and f.iri in seen_nodes:  # only a plan-phase copy of a node already held; code facts stay as found
            drop("duplicate", item, "fact")
        elif unrouted_first and not f.model and not f.routes and f.links:
            drop("unrouted", item, "fact")
        else:
            seen_nodes.add(f.iri)
            facts.append(item)
    verses: list[_Item] = []
    seen_verses: set[int] = set()
    for v in verses_in:
        tags = (_plan_parts(v.routes) or (QUESTION,)) if v.model else code_tags(set(), "", v.reference)
        item = _Item(v, tags, v.model, v.reference)
        if v.ordinal in seen_verses:
            drop("duplicate", item, "verse")
        else:
            seen_verses.add(v.ordinal)
            verses.append(item)
    if tags_out is not None:  # the part tags of the chunks held so far, for the renderer's `serves:` headers
        tags_out.update({id(i.chunk): i.tags for i in (*facts, *verses)})

    def theme_only(item: _Item) -> bool:
        return item.model and all(layers.get(tag) == "underlying" for tag in item.tags)

    def over_quota(item: _Item, pool: list[_Item], quota: int) -> bool:
        return all(sum(1 for other in pool if other.model and tag in other.tags) > quota for tag in item.tags)

    def fewest_routes(pool: list[_Item]) -> _Item:
        return min(reversed(pool), key=lambda item: len(item.chunk.routes))

    def victim_verse(stage: int) -> _Item | None:
        if stage == 1:
            pool = [i for i in verses if theme_only(i) and over_quota(i, verses, THEME_VERSE_QUOTA)]
        else:
            pool = [i for i in verses if i.model and not theme_only(i)]
        return fewest_routes(pool) if pool else None

    def victim_fact(stage: int) -> _Item | None:
        if stage == 1:
            pool = [i for i in facts if theme_only(i) and over_quota(i, facts, THEME_FACT_QUOTA)]
        else:
            pool = [i for i in facts if i.model and not theme_only(i)]
        return pool[-1] if pool else None

    def rendered() -> int:
        return size([i.chunk for i in facts], [i.chunk for i in verses])  # type: ignore[misc]

    while len(facts) > fact_cap:
        item = victim_fact(1) or victim_fact(2) or facts[-1]  # then today's order: from the end
        facts.remove(item)
        drop("cap", item, "fact")
    while rendered() > max_chars and (facts or verses):
        item, kind = None, "verse"
        item = victim_verse(1)
        if item is None:
            item, kind = victim_fact(1), "fact"
        if item is None:
            item, kind = victim_verse(2), "verse"
        if item is None:
            item, kind = victim_fact(2), "fact"
        if item is None:  # today's order
            kind = "verse"
            chosen = [i for i in verses if i.model]
            second = [i for i in verses if i.chunk.round_two]  # type: ignore[union-attr]
            context = [i for i in verses if i.chunk.context]  # type: ignore[union-attr]
            if chosen:  # the model phase goes before everything the code gather found
                item = fewest_routes(chosen)
            elif facts and facts[-1].model:
                item, kind = facts[-1], "fact"
            elif second:  # round 2 goes first: the fewest routes, then the last in Bible order
                item = fewest_routes(second)
            elif context:
                item = context[-1]
            elif facts:
                item, kind = facts[-1], "fact"
            else:
                item = fewest_routes(verses)
        (facts if kind == "fact" else verses).remove(item)
        drop("chars", item, kind)
    return FilterResult(
        tuple(i.chunk for i in facts),  # type: ignore[arg-type]
        tuple(i.chunk for i in verses),  # type: ignore[arg-type]
        tuple(drops),
    )
