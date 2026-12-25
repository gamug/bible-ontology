"""Gather-then-think agent, stage 1: the pivots of a question (FR-027, adr-039, WI-036, TASK-142).

Pure code with Spanish rules and no model call: `question_pivots` turns the question into the things stage 2 searches
for. Everything is deterministic and in question order. See `docs/design/grag-thinking.md` section 3.1.

TASK-143 adds stage 2 and 3: `gather` runs the graph and text steps of section 3.2 through the eight navigator tools
(`make_tools`), ranks the passages as in section 3.3 and reads the chosen verses into the session ledger. No network, no
model and no Strands import: the only outside object is the retriever the caller hands over.
"""

import copy
import re
import unicodedata
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import NamedTuple

from bible_ontology.bible_text import Bible, cite
from bible_ontology.grag_agent import _REFERENCE, BO_NS, default_books, parse_references
from bible_ontology.graph_store import GraphStore, fold
from bible_ontology.navigator_tools import STOPWORDS, Session, make_tools, span_ref
from bible_ontology.text_search import _NUMBER

MIN_WINDOW = 2  # words of the shortest content-word window (a proposal, design section 3.1)
MAX_WINDOW = 4  # words of the longest window
MIN_WORD = 5  # letters of a single content word searched alone
MIN_CONTENT = 3  # letters of a content word at the end of a window
QUESTION_WORDS = frozenset(
    [
        "que",
        "quien",
        "quienes",
        "cual",
        "cuales",
        "cuando",
        "donde",
        "adonde",
        "cuanto",
        "cuanta",
        "cuantos",
        "cuantas",
        "como",
        "por",
    ]
)

_WORD = re.compile(r"[^\W\d_]+")
_QUOTE = re.compile(r'"([^"]+)"|\u201c([^\u201d]+)\u201d|\u00ab([^\u00bb]+)\u00bb')
_STOP_PUNCT = re.compile(r"[.?!;\u00bf\u00a1\n]")


class Pivots(NamedTuple):
    """What stage 2 searches for, each tuple in question order and without repeats.

    references: ordinal ranges `(first, last)` of the book-chapter-verse references in the question.
    numbers: number tokens as written (`144.000`, `1200`), references excluded.
    quotes: the text between straight, curly or angle quotes.
    names: capitalised words (joined when adjacent) that do not open a sentence; the first word of the question counts
        when it is neither a stopword nor a question word.
    windows: runs of 2 to 4 consecutive words that start and end with a content word, longest first.
    words: single content words of at least 5 letters.
    """

    references: tuple[tuple[int, int], ...]
    numbers: tuple[str, ...]
    quotes: tuple[str, ...]
    names: tuple[str, ...]
    windows: tuple[str, ...]
    words: tuple[str, ...]


def _unique(items: list) -> tuple:
    return tuple(dict.fromkeys(items))


def _is_content(word: str) -> bool:
    return len(word) >= MIN_CONTENT and fold(word) not in STOPWORDS


def _reference_spans(question: str, books: Mapping[str, int]) -> list[tuple[int, int]]:
    """Character spans of the references that resolve to a book, starting at the book's own first word."""
    spans = []
    for match in _REFERENCE.finditer(question):
        words = list(_WORD.finditer(match["book"]))
        digits = question[match.end("book") : match.end()]
        for word in reversed(words):  # the shortest tail that still names a book
            start = match.start("book") + word.start()
            if parse_references(question[start : match.end("book")] + digits, books):
                spans.append((start, match.end()))
                break
    return spans


def _inside(position: int, spans: list[tuple[int, int]]) -> bool:
    return any(start <= position < end for start, end in spans)


def _names(question: str, spans: list[tuple[int, int]]) -> list[str]:
    names: list[str] = []
    current: list[str] = []
    previous_end = -1
    sentence_start = True
    first = True
    for match in _WORD.finditer(question):
        word = match.group()
        gap = question[previous_end : match.start()] if previous_end >= 0 else ""
        if _STOP_PUNCT.search(gap) or previous_end < 0:
            sentence_start = True
        capital = word[0].isupper() and not _inside(match.start(), spans)
        if capital and sentence_start:
            capital = first and fold(word) not in STOPWORDS and fold(word) not in QUESTION_WORDS
        if capital and current and gap.strip() == "":
            current.append(word)
        else:
            if current:
                names.append(" ".join(current))
            current = [word] if capital else []
        sentence_start = False
        first = False
        previous_end = match.end()
    if current:
        names.append(" ".join(current))
    return names


def _mask(text: str, spans: list[tuple[int, int]]) -> str:
    """The text with each reference span replaced by a sentence break, so no window crosses a reference."""
    for start, end in sorted(spans, reverse=True):
        text = text[:start] + " . " + text[end:]
    return text


def _windows(question: str) -> list[str]:
    found: dict[int, list[str]] = {size: [] for size in range(MIN_WINDOW, MAX_WINDOW + 1)}
    for segment in _STOP_PUNCT.split(question):
        words = _WORD.findall(segment)
        for size in range(MIN_WINDOW, MAX_WINDOW + 1):
            for start in range(len(words) - size + 1):
                run = words[start : start + size]
                if _is_content(run[0]) and _is_content(run[-1]):
                    found[size].append(" ".join(run))
    return [window for size in range(MAX_WINDOW, MIN_WINDOW - 1, -1) for window in found[size]]


def question_pivots(question: str, books: Mapping[str, int]) -> Pivots:
    """The pivots of the question; `books` is the book table `grag_agent.default_books` returns."""
    text = unicodedata.normalize("NFC", question or "")
    spans = _reference_spans(text, books)
    masked = _mask(text, spans)
    numbers = [m.group() for m in _NUMBER.finditer(text) if not _inside(m.start(), spans)]
    quotes = [next(g for g in m.groups() if g).strip() for m in _QUOTE.finditer(text)]
    words = [w for w in _WORD.findall(masked) if len(w) >= MIN_WORD and fold(w) not in STOPWORDS | QUESTION_WORDS]
    return Pivots(
        references=_unique(parse_references(text, books)),
        numbers=_unique(numbers),
        quotes=_unique([q for q in quotes if q]),
        names=_unique(_names(text, spans)),
        windows=_unique(_windows(masked)),
        words=_unique(words),
    )


# --- stage 2 and 3: gather, rank, read (design sections 3.2, 3.3 and 5; every number is a proposal)

GATHER_SEARCH_CALLS = 12  # search_text calls; the testament split counts
GATHER_LOOKUP_CALLS = 8  # lookup_name calls
GATHER_SEMANTIC_CALLS = 3  # semantic_search calls: the question and up to two quoted phrases
GATHER_DESCRIBE_CALLS = 6  # describe_node calls
GATHER_PASSAGE_CALLS = 12  # node_passages calls
GATHER_CROSS_CALLS = 8  # cross_references calls
GATHER_MAX_VERSES = 120  # verses chosen by round 1 (the owner's number)
GATHER_ROUND2_VERSES = 60  # verse slots of round 2, on top of round 1 (design section 14.4)
GATHER_TOTAL_VERSES = GATHER_MAX_VERSES + GATHER_ROUND2_VERSES  # verses in the evidence, the Session verse cap
GATHER_READ_BUDGET = GATHER_TOTAL_VERSES  # read_verses calls: one per run, at most one per chosen verse (local reads)
GATHER_ROUND2_SEMANTIC_CALLS = 3  # semantic_search calls of round 2, on zero-hit windows only
GATHER_ROUND2_SEEDS = 10  # new seeds of round 2, each with one node_passages call
GATHER_ROUND2_CROSS_CALLS = 8  # cross_references calls of round 2
GATHER_ROUND2_PRECISE = 12  # precise hits used by round 2
GATHER_PRECISE_MAX = 5  # distinct verses at most in a search_text call whose hits are precise
GATHER_ENCLOSING_MAX = 10  # verses at most in a topic passage read whole around a precise hit
GATHER_MODEL_SEARCH_CALLS = 6  # search_text calls for the phrases of the understanding call (section 15.14.3)
GATHER_MODEL_LOOKUP_CALLS = 4  # lookup_name calls for its names
GATHER_MODEL_SEMANTIC_CALLS = 3  # semantic_search calls, one per topic phrase
GATHER_MODEL_SEEDS = 6  # seeds from its items, in all (the names, the phrase bridge and the topics share them)
GATHER_MODEL_NAME_SEEDS = 2  # seeds one model name keeps
GATHER_MODEL_PASSAGE_CALLS = 6  # node_passages calls for those seeds
GATHER_MODEL_CROSS_CALLS = 4  # cross_references calls on the text hits of the model phrases
GATHER_MODEL_BRIDGE_QUERIES = 80  # store queries of the bridge of the model phrases (its own allowance)
GATHER_MODEL_VERSES = 20  # verse slots of the model phase, on top of the code evidence (the owner, 2026-12-24)
GATHER_MODEL_FACTS = 6  # fact chunks of the model phase, on top of the code facts
GATHER_MODEL_READ_BUDGET = GATHER_MODEL_VERSES  # read_verses calls of the model phase: at most one per verse (local)
GATHER_MODEL_CALLS = (
    GATHER_MODEL_SEARCH_CALLS
    + GATHER_MODEL_LOOKUP_CALLS
    + GATHER_MODEL_SEMANTIC_CALLS
    + GATHER_MODEL_PASSAGE_CALLS
    + GATHER_MODEL_CROSS_CALLS
)  # 23, all local; its reads are on top (the session grows by GATHER_MODEL_READ_BUDGET when the phase starts)
GATHER_MAX_CALLS = (
    GATHER_SEARCH_CALLS
    + GATHER_LOOKUP_CALLS
    + GATHER_SEMANTIC_CALLS
    + GATHER_DESCRIBE_CALLS
    + GATHER_PASSAGE_CALLS
    + GATHER_CROSS_CALLS
    + GATHER_ROUND2_SEMANTIC_CALLS
    + GATHER_ROUND2_SEEDS
    + GATHER_ROUND2_CROSS_CALLS
    + GATHER_READ_BUDGET
    + GATHER_MODEL_CALLS
)  # 273, the Session budget: 49 for round 1, 21 for round 2, 180 for the reads, 23 for the model phase
GATHER_MAX_FACTS = 80  # fact chunks
GATHER_MAX_SEEDS = 12  # nodes kept as seeds
GATHER_SEMANTIC_SEEDS = 5  # seeds taken from each class of a semantic result
GATHER_RESERVE_REVERSE = 3  # seed slots the name steps leave free for reverse topics
GATHER_RESERVE_SEMANTIC = 2  # seed slots the name steps leave free for the semantic search
GATHER_BRIDGE_PIVOTS = 4  # pivots whose hits are bridged to graph nodes
GATHER_BRIDGE_HITS = 20  # hit verses looked at per bridged pivot
GATHER_BRIDGE_QUERIES = 80  # store queries of the bridge
GATHER_BRIDGE_SHARE = 0.5  # share of the hit verses a person must occur in
GATHER_BRIDGE_MIN_HITS = 2  # and at least this many
GATHER_REVERSE_VERSES = 12  # verses whose topics are fetched, once per source
GATHER_REVERSE_CLAIMS = 5  # claims per verse and source
GATHER_FACT_LINKS = 8  # links kept per fact
GATHER_CONTEXT = 1  # verses of context on each side of a text hit, inside its chapter
GATHER_MAX_RANGE = 30  # verses of one range

ROUTE_WEIGHTS = {  # design section 3.3
    "reference": 100,
    "number": 50,
    "quote": 40,
    "window": 30,
    "seed2": 25,
    "seed": 15,
    "name": 10,
    "word": 10,
    "mname": 10,  # a name suggested by the model: the weight of a name hit (section 15.5)
    "mphrase": 30,  # a phrase suggested by the model: the weight of a window hit
}
_MODEL_KINDS = frozenset({"mname", "mphrase", "mtopic"})  # the pivot kinds of the model phase
_MODEL_ROUTE = "suggested by the model"
CROSS_MAX = 20  # cross-reference weight is votes / 2 in round 1 and the votes in round 2, at most this
ENCLOSING_WEIGHT = 20  # weight of a topic passage that encloses a precise hit (round 2)
EXTRA_ROUTE = 5  # for each extra distinct route
_TOPIC_PREDICATES = {"topicPassage": "Nave's topic", "relevantTo": "OpenBible search topic"}


def gather_session(store: GraphStore, bible: Bible, retriever, *, max_verses: int = GATHER_TOTAL_VERSES) -> Session:
    """A `Session` with the gather budget (273 tool calls, 180 verses); the navigator's constants are untouched.

    An `ok` understanding adds the model phase's 20 verses and its 20 reads when the phase starts (design 15.14.3).
    """
    return Session(store, bible, retriever, max_calls=GATHER_MAX_CALLS, max_verses=max_verses)


@dataclass(frozen=True)
class Verse:
    """One verse of the evidence. The text is held in memory only and kept out of `repr`."""

    reference: str  # `BOOK C:V`
    ordinal: int
    text: str = field(repr=False)
    routes: tuple[str, ...]  # the routes that reached it, empty for a context verse
    context: bool  # read only as the neighbour of a text hit
    round_two: bool = False  # round 2 chose it; its routes start with "round 2"; dropped first over the character cap
    model: bool = False  # the model phase chose it; its routes start with "suggested by the model"; dropped before all


@dataclass(frozen=True)
class Fact:
    """One graph fact chunk: labels, ids and graph claims only (no description written by the retriever)."""

    iri: str
    label: str
    kind: str  # person, place, group, topic, searchtopic or other
    parent: str | None  # label of the parent topic
    source: str | None  # source name (Nave's Topical Bible, OpenBible, ...)
    links: tuple[str, ...]  # `predicate object` strings, e.g. `parentOf Aaron`, `topicPassage HEB 8:2`
    marks: tuple[str, ...]  # `likely` (a name bridged through the text), `ambiguous` (a name match)
    routes: tuple[str, ...]  # how the gather reached it
    model: bool = False  # the model phase made it; it goes after the code facts and is dropped first


@dataclass(frozen=True)
class GatherResult:
    """What stages 2 and 3 hand to the evidence builder (TASK-144). Never mutate it."""

    verses: tuple[Verse, ...]  # Bible order, every one read through `read_verses`
    facts: tuple[Fact, ...]  # in the order the gather found them, at most `GATHER_MAX_FACTS`
    notes: tuple[str, ...]  # a budget that stopped, a missing retriever, a dropped route
    trace: tuple[dict, ...]  # the session trace rows (references only, no text)
    counts: tuple[tuple[str, int], ...]  # calls per tool, then `verses`, `facts`, `seeds`
    round_two: tuple[
        tuple[str, int], ...
    ] = ()  # round 2 only: calls per tool, `new_seeds`, `precise_hits`, `verses_added`
    model_phase: bool = False  # the understanding was `ok`: the evidence may hold 200 verses and 86 facts


@dataclass
class _Cand:
    routes: dict[str, int] = field(default_factory=dict)
    pivots: set[str] = field(default_factory=set)
    hit_pivots: set[str] = field(default_factory=set)  # the pivots whose own text hit or reference this is
    hit: bool = False  # a text hit or a reference of the question (an anchor for reverse topics and cross-references)

    @property
    def score(self) -> int:
        return max(self.routes.values(), default=0) + EXTRA_ROUTE * max(len(self.routes) - 1, 0)


@dataclass
class _Seed:
    routes: list[str] = field(default_factory=list)
    pivots: set[str] = field(default_factory=set)


@dataclass
class _Fact:
    label: str
    kind: str
    parent: str | None = None
    source: str | None = None
    links: list[str] = field(default_factory=list)
    marks: list[str] = field(default_factory=list)
    routes: list[str] = field(default_factory=list)


def _tail(iri: str | None) -> str:
    return re.split(r"[/#]", iri.rstrip("/"))[-1] if iri else ""


def _kind(iri: str) -> str:
    rest = iri.split("/id/", 1)[1] if "/id/" in iri else ""
    return rest.split("/", 1)[0] if "/" in rest else "other"


def _add_once(items: list[str], value: str, limit: int | None = None) -> None:
    if value and value not in items and (limit is None or len(items) < limit):
        items.append(value)


class _Gather:
    def __init__(self, found: Pivots, session: Session, retriever, question: str, understanding=None) -> None:
        self.pivots, self.session, self.retriever, self.question = found, session, retriever, question
        self.used_model: dict[str, int] = {}  # calls by tool of the model phase, their own budgets
        self.model = _model_items(found, understanding, session.bible)
        self.mseeds: dict[str, _Seed] = {}  # the model phase's own state: it never touches the code gather's
        self.mfacts: dict[str, _Fact] = {}
        self.mcands: dict[tuple[int, int], _Cand] = {}
        self.mhits: dict[str, list[int]] = {}  # model phrase pivot -> its text hits, in order
        self.store, self.bible = session.store, session.bible
        self.tools = make_tools(session)
        self.cands: dict[tuple[int, int], _Cand] = {}
        self.seeds: dict[str, _Seed] = {}
        self.facts: dict[str, _Fact] = {}
        self.notes: list[str] = []
        self.used: dict[str, int] = {}
        self.queries = 0
        self.hits: dict[str, list[int]] = {}  # pivot id -> first ordinals of its text hits, in order
        self.zero_windows: list[str] = []  # windows searched without a hit, longest first
        self.precise: list[tuple[str, int]] = []  # (pivot id, ordinal) of the hits of calls with 1 to 5 distinct verses
        self.crossed: set[str] = set()  # references whose cross-references round 1 asked for
        self.used2: dict[str, int] = {}  # calls of round 2 by tool
        self.cands2: dict[tuple[int, int], _Cand] = {}
        self.seeds2: dict[str, _Seed] = {}

    # -- bookkeeping

    def note(self, text: str) -> None:
        _add_once(self.notes, text)

    def call(self, tool: str, cap_name: str, *, round_two: bool = False, **arguments) -> dict | None:
        """One tool call inside its own cap (read at call time); None when the cap is spent or the call failed."""
        cap = globals()[cap_name]
        used = self.used2 if round_two else self.used
        if used.get(tool, 0) >= cap:
            self.note(f"{'round 2 ' if round_two else ''}{tool}: budget of {cap} calls reached")
            return None
        used[tool] = used.get(tool, 0) + 1
        result = self.tools[tool](**arguments)
        if "error" in result and round_two:
            self.note(f"round 2 {tool}: call failed")
        return None if "error" in result else result

    def model_call(self, tool: str, cap_name: str, **arguments) -> dict | None:
        """One tool call of a model pivot inside its own cap; None when the cap is spent or the call failed."""
        cap = globals()[cap_name]
        if self.used_model.get(tool, 0) >= cap:
            self.note(f"model {tool}: budget of {cap} calls reached")
            return None
        self.used_model[tool] = self.used_model.get(tool, 0) + 1
        result = self.tools[tool](**arguments)
        return None if "error" in result else result

    def add(self, span: tuple[int, int], route: str, weight: int, pivots: set[str], hit: bool = False) -> None:
        cand = self.cands.setdefault(span, _Cand())
        cand.routes[route] = max(cand.routes.get(route, 0), weight)
        cand.pivots |= pivots
        cand.hit = cand.hit or hit
        if hit:
            cand.hit_pivots |= pivots

    def fact(self, iri: str) -> _Fact:
        """The fact chunk of the node; past the cap a detached chunk is returned and never stored."""
        if iri not in self.facts:
            made = _Fact(self.store.label(iri) or _tail(iri), _kind(iri))
            if len(self.facts) >= GATHER_MAX_FACTS:
                self.note(f"facts: budget of {GATHER_MAX_FACTS} fact chunks reached")
                return made
            self.facts[iri] = made
        return self.facts[iri]

    def seed(self, iri: str, route: str, pivots: set[str], marks: tuple[str, ...] = (), reserve: int = 0) -> None:
        """Keep a node as a seed; `reserve` slots of the cap stay free for the later steps."""
        if iri not in self.seeds and len(self.seeds) >= GATHER_MAX_SEEDS - reserve:
            self.note(f"seeds: budget of {GATHER_MAX_SEEDS - reserve} reached")
            return
        fact = self.fact(iri)
        _add_once(fact.routes, route)
        for mark in marks:
            _add_once(fact.marks, mark)
        seed = self.seeds.setdefault(iri, _Seed())
        _add_once(seed.routes, route)
        seed.pivots |= pivots

    def query(self, left: list[int]) -> bool:
        """Spend one store query of the bridge from the share of one pivot (`left` holds what remains)."""
        if left[0] <= 0:
            self.note(f"bridge: budget of {GATHER_BRIDGE_QUERIES} store queries reached")
            return False
        left[0] -= 1
        self.queries += 1
        return True

    def safe(self, name: str, *arguments) -> list:
        """A direct store query; a failing store gives a note and an empty list, as the tools do."""
        try:
            return getattr(self.store, name)(*arguments)
        except Exception as error:  # noqa: BLE001 - sqlite3.Error and anything else the store raises
            self.note(f"store: {name} failed: {type(error).__name__}")
            return []

    # -- step 1 and 2: references and the text

    def references(self) -> None:
        for first, last in self.pivots.references:
            label = span_ref(first, last)
            self.add(
                (first, last),
                "reference written in the question",
                ROUTE_WEIGHTS["reference"],
                {f"reference:{label}"},
                True,
            )

    def _search(self, kind: str, text: str, **extra) -> list[int] | None:
        result = self.call("search_text", "GATHER_SEARCH_CALLS", query=text, **extra)
        if result is None:
            return None
        found = []
        for hit in result["hits"]:
            span = self.session.span(hit["reference"])
            if isinstance(span, tuple):
                found.append(span[0])
        pivot = f"{kind}:{text}"
        distinct = list(dict.fromkeys(found))
        if 1 <= len(distinct) <= GATHER_PRECISE_MAX:
            self.precise.extend((pivot, ordinal) for ordinal in distinct)
        if kind == "window" and not found and not extra:
            self.zero_windows.append(text)
        route = f"text search of {kind} {text}" + (" (from MAT on)" if extra else "")
        for ordinal in found:
            self.add((ordinal, ordinal), route, ROUTE_WEIGHTS[kind], {pivot}, True)
        self.hits.setdefault(pivot, []).extend(found)
        if result.get("truncated") and kind in ("word", "name") and not extra:
            self._search(kind, text, book_from="MAT")
        return found

    def text(self) -> None:
        for number in self.pivots.numbers:
            self._search("number", number)
        for quote in self.pivots.quotes:
            self._search("quote", quote)
        hit_windows: list[str] = []
        for window in self.pivots.windows:  # longest first; one inside a window that hit is not searched
            if any(fold(window) in fold(longer) for longer in hit_windows):
                continue
            if self._search("window", window):
                hit_windows.append(window)
        for name in self.pivots.names:
            self._search("name", name)
        for word in self.pivots.words:
            self._search("word", word)

    # -- step 3: the bridge through the text

    def bridge(self) -> None:
        order = [("name", self.pivots.names)] + [
            (kind, getattr(self.pivots, attr))
            for kind, attr in (("quote", "quotes"), ("window", "windows"), ("word", "words"))
        ]
        chosen = [(kind, text) for kind, texts in order for text in texts if self.hits.get(f"{kind}:{text}")]
        chosen = chosen[:GATHER_BRIDGE_PIVOTS]
        share = GATHER_BRIDGE_QUERIES // max(len(chosen), 1)  # one pivot cannot starve the others
        for kind, text in chosen:
            self._bridge_one(kind, text, [share])

    def _bridge_one(self, kind: str, text: str, left: list[int]) -> None:
        pivot = f"{kind}:{text}"
        verses = list(dict.fromkeys(self.hits[pivot]))[:GATHER_BRIDGE_HITS]
        if kind == "name":
            self._bridge_persons(pivot, text, verses, left)
        else:
            self._bridge_topics(pivot, text, verses, left)

    def _passes(self, count: int, total: int) -> bool:
        return count >= GATHER_BRIDGE_MIN_HITS and count >= total * GATHER_BRIDGE_SHARE

    def _bridge_persons(self, pivot: str, text: str, verses: list[int], left: list[int]) -> None:
        forms_by_verse: dict[int, set[str]] = {}
        for ordinal in verses:
            if not self.query(left):
                return
            claims = self.safe("claims_to_range", ordinal, ordinal, [BO_NS + "occursIn"], 50)
            forms_by_verse[ordinal] = {c.subject for c in claims}
        occurrences: dict[str, int] = {}
        for forms in forms_by_verse.values():
            for form in forms:
                occurrences[form] = occurrences.get(form, 0) + 1
        owners: dict[str, set[str]] = {}
        for form in sorted(occurrences, key=lambda f: (-occurrences[f], f)):  # the most frequent forms first
            if not self.query(left):
                break
            owners[form] = {
                c.subject
                for c in self.safe("claims_to_node", form, [BO_NS + "hasForm"], 50)
                if _kind(c.subject) == "person"
            }
        counts: dict[str, int] = {}
        for forms in forms_by_verse.values():
            for person in set().union(*(owners.get(f, set()) for f in forms)) if forms else ():
                counts[person] = counts.get(person, 0) + 1
        for person, count in sorted(counts.items(), key=lambda item: (-item[1], item[0])):
            if self._passes(count, len(verses)):
                route = f"bridge of the name {text}: likely this person ({count} of {len(verses)} hits)"
                self.seed(person, route, {pivot}, ("likely",), GATHER_RESERVE_REVERSE + GATHER_RESERVE_SEMANTIC)

    def _bridge_topics(self, pivot: str, text: str, verses: list[int], left: list[int]) -> None:
        for predicate in _TOPIC_PREDICATES:
            cited: dict[str, set[int]] = {}
            for ordinal in verses:
                if not self.query(left):
                    return
                for claim in self.safe("claims_to_range", ordinal, ordinal, [BO_NS + predicate], 50):
                    cited.setdefault(claim.subject, set()).add(ordinal)
            for topic, found in sorted(cited.items(), key=lambda item: (-len(item[1]), item[0])):
                if len(found) >= GATHER_BRIDGE_MIN_HITS:
                    route = f"bridge of {pivot}: topic cited by {len(found)} of {len(verses)} hit verses"
                    if kind_is_model(pivot):
                        self._model_seed(topic, f"{_MODEL_ROUTE}: {route}", pivot)
                    else:
                        self.seed(topic, route, {pivot}, (), GATHER_RESERVE_REVERSE + GATHER_RESERVE_SEMANTIC)

    # -- step 4 and 5: names in the graph, semantic search

    def names(self) -> None:
        for kind, texts in (("name", self.pivots.names), ("word", self.pivots.words)):
            for text in texts:
                result = self.call("lookup_name", "GATHER_LOOKUP_CALLS", text=text)
                for row in (result or {}).get("nodes", []):
                    marks = ("ambiguous",) if any(m["ambiguous"] for m in row["name_matches"]) else ()
                    self.seed(
                        row["iri"],
                        f"name lookup of {text}",
                        {f"{kind}:{text}"},
                        marks,
                        GATHER_RESERVE_REVERSE + GATHER_RESERVE_SEMANTIC,
                    )

    def semantic(self) -> None:
        queries = ([self.question] if self.question.strip() else []) + list(self.pivots.quotes)
        if not queries:
            return
        if self.retriever is None:
            self.note("semantic_search: no retriever, so no semantic search")
            return
        for query in queries[:GATHER_SEMANTIC_CALLS]:
            result = (
                self.tools["semantic_search"](query=query, top=5)
                if self._room("semantic_search", "GATHER_SEMANTIC_CALLS")
                else None
            )
            if result is None:
                break
            if "error" in result:
                self.note(f"semantic_search: {result['error']}")
                break
            label = "the question" if query == self.question else f"the phrase {query[:40]}"
            for rows in result.values():
                for row in rows[:GATHER_SEMANTIC_SEEDS]:
                    if self.store.label(row["iri"]) is not None:
                        # the retriever's AI-written description (row["text"]) is deliberately not kept: owner
                        # decision 10 of the design is open, so a fact holds only the label, ids and graph claims
                        self.seed(
                            row["iri"], f"semantic search of {label}", {f"semantic:{query}"}, (), GATHER_RESERVE_REVERSE
                        )
        if self.used.get("semantic_search", 0) >= GATHER_SEMANTIC_CALLS and len(queries) > GATHER_SEMANTIC_CALLS:
            self.note(f"semantic_search: budget of {GATHER_SEMANTIC_CALLS} calls reached")

    def _room(self, tool: str, cap_name: str) -> bool:
        cap = globals()[cap_name]
        if self.used.get(tool, 0) >= cap:
            self.note(f"{tool}: budget of {cap} calls reached")
            return False
        self.used[tool] = self.used.get(tool, 0) + 1
        return True

    # -- step 6: reverse topics, per source

    def _pivot_rank(self, pivot: str) -> tuple:
        """Stronger pivots first: the route weight of the kind, then more hits, then the text."""
        kind, _, text = pivot.partition(":")
        return (-ROUTE_WEIGHTS.get(kind, 0), -len(self.hits.get(pivot, ())), text)

    def anchors(self) -> list[tuple[int, int]]:
        """The text-hit and reference spans, best first, taking turns between the pivots (the strongest pivot first)."""
        by_pivot: dict[str, list[tuple[int, int]]] = {}
        for span, cand in sorted(self.cands.items(), key=lambda item: (-item[1].score, item[0])):
            for pivot in cand.hit_pivots:
                by_pivot.setdefault(pivot, []).append(span)
        ranked = sorted(by_pivot, key=self._pivot_rank)
        order: list[tuple[int, int]] = []
        for rank in range(max((len(v) for v in by_pivot.values()), default=0)):
            for pivot in ranked:
                if rank < len(by_pivot[pivot]) and by_pivot[pivot][rank] not in order:
                    order.append(by_pivot[pivot][rank])
        return order

    def reverse(self) -> None:
        for span in self.anchors()[:GATHER_REVERSE_VERSES]:
            where = span_ref(*span)
            pivots = self.cands[span].pivots
            for predicate, source_name in _TOPIC_PREDICATES.items():
                for claim in self.safe("claims_to_range", *span, [BO_NS + predicate], GATHER_REVERSE_CLAIMS):
                    self._topic_fact(claim, predicate, source_name, where)
                    self.seed(claim.subject, f"reverse topics of {where}", set(pivots))

    def _topic_fact(self, claim, predicate: str, source_name: str, where: str) -> _Fact:
        fact = self.fact(claim.subject)
        parents = self.safe("neighbours", claim.subject, [BO_NS + "parentTopic"])
        if parents and fact.parent is None:
            fact.parent = self.store.label(parents[0].object)
        self._source(fact, claim.source)
        if fact.source is None:
            fact.source = source_name
        detail = f"votes {claim.votes}" if claim.votes is not None else f"score {claim.score}"
        _add_once(fact.links, f"{predicate} {where} ({detail})", GATHER_FACT_LINKS)
        return fact

    def _source(self, fact: _Fact, iri: str | None) -> None:
        found = self.store.source(iri) if iri else None
        if found and fact.source is None:
            fact.source = found.name

    # -- step 7: expansion of the seeds

    def expand(self) -> None:
        for iri in list(self.seeds):
            result = self.call("describe_node", "GATHER_DESCRIBE_CALLS", iri=iri)
            if result is None:
                continue
            fact = self.fact(iri)
            if result.get("parent_topic") and fact.parent is None:
                fact.parent = result["parent_topic"]["label"]
            for edge in result["edges"]:
                _add_once(
                    fact.links, f"{edge['predicate']} {edge['label'] or _tail(edge['object'])}", GATHER_FACT_LINKS
                )
            for child in result["children"]:
                _add_once(fact.links, f"subtopic {child['label'] or _tail(child['iri'])}", GATHER_FACT_LINKS)
        for iri, seed in list(self.seeds.items()):
            result = self.call("node_passages", "GATHER_PASSAGE_CALLS", iri=iri)
            if result is None:
                continue
            fact = self.fact(iri)
            weight = ROUTE_WEIGHTS["seed2" if len(seed.routes) >= 2 else "seed"]
            for row in result["passages"]:
                span = self.session.span(row["reference"])
                if not isinstance(span, tuple):
                    continue
                self.add(span, f"passage of {fact.label}", weight, set(seed.pivots))
                _add_once(fact.links, f"{row['predicate']} {row['reference']}", GATHER_FACT_LINKS)
                if fact.source is None:
                    fact.source = row["source"]

    # -- step 8: cross-references

    def cross(self) -> None:
        for span in self.anchors():
            where = span_ref(*span)
            result = self.call("cross_references", "GATHER_CROSS_CALLS", reference=where)
            if result is None:
                if self.used.get("cross_references", 0) >= GATHER_CROSS_CALLS:
                    return
                continue
            self.crossed.add(where)
            for row in result["references"]:
                other = self.session.span(row["from"] if row["direction"] == "incoming" else row["to"])
                if isinstance(other, tuple):
                    weight = min(CROSS_MAX, row["votes"] // 2)
                    self.add(
                        other,
                        f"cross-reference of {where} ({row['votes']} votes)",
                        weight,
                        set(self.cands[span].pivots),
                    )

    # -- stage 3: select and read

    def _ordinals(self, span: tuple[int, int]) -> list[int]:
        return [o for o, _ in self.bible.range(*span, limit=GATHER_MAX_RANGE)]

    def select(self) -> tuple[dict[int, None], dict[int, bool]]:
        """The chosen ordinals in the order of the selection (a dict used as an ordered set), and the context ones."""
        cap = min(GATHER_MAX_VERSES, self.session.max_verses)
        chosen: dict[int, None] = {}
        order = sorted(self.cands.items(), key=lambda item: (-item[1].score, item[0]))
        units = {span: self._ordinals(span) for span, _ in order}

        def take(span: tuple[int, int]) -> int:
            added = 0
            for ordinal in units[span]:
                if ordinal not in chosen and len(chosen) < cap:
                    chosen[ordinal] = None
                    added += 1
            return added

        pivots = sorted({p for _, c in order for p in c.pivots})
        share = max(1, cap // max(len(pivots), 1))
        for pivot in pivots:  # pass 1: every pivot gets an equal share of the slots for its own best passages
            used = 0
            for span, cand in order:
                if used >= share:
                    break
                if pivot in cand.pivots and units[span]:
                    used += take(span)  # only the verses newly chosen count against the share
        context: dict[int, bool] = {}
        for span, cand in order:  # pass 2: one verse of context around the text hits already chosen
            if cand.hit and span[0] == span[1] and span[0] in chosen:
                for neighbour in self._neighbours(span[0]):
                    if neighbour not in chosen and len(chosen) < cap:
                        chosen[neighbour] = None
                        context[neighbour] = True
        for span, _ in order:  # pass 3: the rest by score
            take(span)
        if any(not set(units[s]) <= set(chosen) for s, _ in order):
            self.note(f"verses: evidence cap of {cap} verses reached")
        return chosen, context

    def _neighbours(self, ordinal: int) -> list[int]:
        found = []
        for step in range(1, GATHER_CONTEXT + 1):
            if ordinal % 1000 > step and self.bible.verse(ordinal - step) is not None:
                found.append(ordinal - step)
            if self.bible.verse(ordinal + step) is not None and (ordinal + step) // 1000 == ordinal // 1000:
                found.append(ordinal + step)
        return found

    def runs(self, ordinals: list[int]) -> list[tuple[int, int]]:
        runs: list[list[int]] = []
        for ordinal in ordinals:
            last = runs[-1][-1] if runs else None
            joined = (
                last is not None
                and last // 1_000_000 == ordinal // 1_000_000
                and not self.bible.range(last + 1, ordinal - 1, limit=1)
                and len(runs[-1]) < GATHER_MAX_RANGE
            )
            if joined:
                runs[-1].append(ordinal)
            else:
                runs.append([ordinal])
        return [(run[0], run[-1]) for run in runs]

    def read_texts(self, chosen: dict[int, None], model: bool = False) -> dict[int, str]:
        """Read the chosen runs, the run of the best-selected verse first; the evidence is still in Bible order."""
        rank = {ordinal: index for index, ordinal in enumerate(chosen)}
        runs = self.runs(sorted(chosen))  # runs join consecutive verses whatever the read order
        runs.sort(key=lambda run: min(rank[o] for o in chosen if run[0] <= o <= run[1]))
        verses: dict[int, str] = {}
        for first, last in runs:
            if model:
                result = self.model_call("read_verses", "GATHER_MODEL_READ_BUDGET", reference=span_ref(first, last))
            else:
                result = self.call("read_verses", "GATHER_READ_BUDGET", reference=span_ref(first, last))
            if result is None:
                if (self.used_model if model else self.used).get("read_verses", 0) >= (
                    GATHER_MODEL_READ_BUDGET if model else GATHER_READ_BUDGET
                ):
                    break
                continue
            for row in result["verses"]:
                span = self.session.span(row["reference"])
                if isinstance(span, tuple):
                    verses[span[0]] = row["text"]
        return verses

    @staticmethod
    def _route_lists(cands: dict[tuple[int, int], _Cand], ordinals: list[int], units) -> dict[int, list[str]]:
        routes: dict[int, list[str]] = {o: [] for o in ordinals}
        for span, cand in sorted(cands.items()):
            for ordinal in units(span):
                if ordinal in routes:
                    routes[ordinal] += [
                        r for r in sorted(cand.routes, key=lambda r: (-cand.routes[r], r)) if r not in routes[ordinal]
                    ]
        return routes

    def build(self, texts: dict[int, str], texts2: dict[int, str], context: dict[int, bool]) -> tuple[Verse, ...]:
        """Round 1 and round 2 verses in one Bible-order list; a round 2 verse lists its round 2 routes first."""
        ordinals = sorted(texts | texts2)
        first = self._route_lists(self.cands, ordinals, self._ordinals)
        second = self._route_lists(self.cands2, ordinals, self._ordinals)
        out = []
        for ordinal in ordinals:
            if ordinal in texts2 and ordinal not in texts:
                routes = tuple(second[ordinal] + [r for r in first[ordinal] if r not in second[ordinal]])
                out.append(Verse(cite(ordinal), ordinal, texts2[ordinal], routes, False, True))
            else:
                routes = tuple(first[ordinal])
                out.append(
                    Verse(cite(ordinal), ordinal, texts[ordinal], routes, bool(context.get(ordinal) and not routes))
                )
        return tuple(out)

    # -- round 2 (design section 14.3 and 14.4): once, from the round 1 results, after the selection is final

    def add2(self, span: tuple[int, int], route: str, weight: int, pivot: str) -> None:
        cand = self.cands2.setdefault(span, _Cand())
        cand.routes[route] = max(cand.routes.get(route, 0), weight)
        cand.pivots.add(pivot)

    def round_two_semantic(self) -> None:
        windows = self.zero_windows[:GATHER_ROUND2_SEMANTIC_CALLS]
        if not windows:
            return
        if self.retriever is None:
            self.note("round 2 semantic_search: no retriever, so no semantic search")
            return
        lists: list[tuple[str, list[dict]]] = []  # one list per window and class, the best row first
        for window in windows:
            result = self.call("semantic_search", "GATHER_ROUND2_SEMANTIC_CALLS", round_two=True, query=window, top=5)
            if result is None:
                if window != windows[-1]:
                    self.note("round 2 semantic_search: the windows after the failed one were not searched")
                break
            lists += [(window, rows[:GATHER_SEMANTIC_SEEDS]) for rows in result.values()]
        for rank in range(GATHER_SEMANTIC_SEEDS):  # round robin: the best row of every window and class first
            for window, rows in lists:
                if rank >= len(rows):
                    continue
                iri = rows[rank]["iri"]
                if iri in self.seeds or iri in self.seeds2 or self.store.label(iri) is None:
                    continue
                if len(self.seeds2) >= GATHER_ROUND2_SEEDS:
                    self.note(f"round 2 seeds: budget of {GATHER_ROUND2_SEEDS} reached")
                    return
                fact = self.fact(iri)
                route = f"round 2 semantic search of the window {window[:40]}"
                _add_once(fact.routes, route)
                self.seeds2[iri] = _Seed([route], {f"seed:{iri}"})

    def round_two_passages(self) -> None:
        for iri in self.seeds2:
            result = self.call("node_passages", "GATHER_ROUND2_SEEDS", round_two=True, iri=iri)
            if result is None:
                continue
            fact = self.fact(iri)
            for row in result["passages"]:
                span = self.session.span(row["reference"])
                if not isinstance(span, tuple):
                    continue
                self.add2(span, f"round 2 passage of {fact.label}", ROUTE_WEIGHTS["seed"], f"seed:{iri}")
                _add_once(fact.links, f"{row['predicate']} {row['reference']}", GATHER_FACT_LINKS)
                if fact.source is None:
                    fact.source = row["source"]

    def round_two_neighbours(self) -> int:
        """Cross-references and enclosing topic passages of the precise hits; returns how many hits were used."""
        hits = list(dict.fromkeys(ordinal for _, ordinal in self.precise))[:GATHER_ROUND2_PRECISE]
        for ordinal in hits:
            where, pivot = span_ref(ordinal, ordinal), f"precise:{ordinal}"
            if where not in self.crossed:
                result = self.call("cross_references", "GATHER_ROUND2_CROSS_CALLS", round_two=True, reference=where)
                for row in (result or {}).get("references", []):
                    other = self.session.span(row["from"] if row["direction"] == "incoming" else row["to"])
                    if isinstance(other, tuple):
                        route = f"round 2 cross-reference of {where} ({row['votes']} votes)"
                        self.add2(other, route, min(CROSS_MAX, row["votes"]), pivot)
            claims = self.safe("claims_to_range", ordinal, ordinal, [BO_NS + p for p in _TOPIC_PREDICATES], 50)
            for claim in claims:  # one store query per precise hit, both sources, at most 50 claims (the store's cap)
                span = self.store.passage_range(claim.object) if claim.object else None
                if span is None or not span[0] <= ordinal <= span[1]:
                    continue
                if len(self.bible.range(*span, limit=GATHER_ENCLOSING_MAX + 1)) > GATHER_ENCLOSING_MAX:
                    continue
                predicate = _tail(claim.predicate)
                fact = self._topic_fact(claim, predicate, _TOPIC_PREDICATES.get(predicate, predicate), where)
                route = f"round 2 passage of {fact.label} that encloses {where}"
                _add_once(fact.routes, route)
                self.add2(span, route, ENCLOSING_WEIGHT, pivot)
        return len(hits)

    def select_two(self, chosen: dict[int, None], room: int) -> dict[int, None]:
        """Round 2 slots: an equal share per round 2 pivot for its best verses, then by score, ties by Bible order."""
        found: dict[int, None] = {}
        merged: dict[tuple[int, int], _Cand] = {}
        for span, cand in self.cands2.items():
            routes = dict(cand.routes)  # promotion: the round 1 routes of the verses it reaches again count too
            for other, earlier in self.cands.items():
                if span[0] <= other[0] and other[1] <= span[1]:
                    for route, weight in earlier.routes.items():
                        routes[route] = max(routes.get(route, 0), weight)
            merged[span] = _Cand(routes=routes, pivots=cand.pivots)
        units = {span: [o for o in self._ordinals(span) if o not in chosen] for span in merged}
        order = sorted((s for s in merged if units[s]), key=lambda s: (-merged[s].score, s))

        def take(span: tuple[int, int], limit: int = room) -> int:
            added = 0
            for ordinal in units[span]:
                if ordinal not in found and len(found) < room and added < limit:
                    found[ordinal] = None
                    added += 1
            return added

        pivots = sorted({p for s in order for p in merged[s].pivots})
        share = max(1, room // max(len(pivots), 1))
        for pivot in pivots:
            used = 0
            for span in order:
                if used >= share or len(found) >= room:
                    break
                if pivot in merged[span].pivots:
                    used += take(span, share - used)  # a passage cannot take more than what is left of the share
        for span in order:
            take(span)
        if any(not set(units[s]) <= set(found) for s in order):
            self.note(f"round 2 verses: cap of {room} verse slots reached")
        return found

    def round_two(self, chosen: dict[int, None]) -> tuple[dict[int, None], int, int]:
        """Round 2; the verses it chooses, then the number of round 2 seeds and of precise hits used."""
        room = min(GATHER_ROUND2_VERSES, self.session.max_verses - len(chosen))
        if room <= 0:
            return {}, 0, 0
        self.round_two_semantic()
        self.round_two_passages()
        hits = self.round_two_neighbours()
        return self.select_two(chosen, room), len(self.seeds2), hits

    def guarded_round_two(self, chosen: dict[int, None]) -> tuple[dict[int, None], int, int]:
        """Round 2, or round 1 alone when round 2 fails: its facts, candidates and seeds are undone, nothing is read."""
        saved = copy.deepcopy(self.facts)
        try:
            return self.round_two(chosen)
        except Exception as error:  # noqa: BLE001 - any store or bible failure; round 1 must survive it
            self.facts = saved
            self.cands2.clear()
            self.seeds2.clear()
            self.note(f"round 2 cut short by {type(error).__name__}; only the round 1 evidence is kept")
            return {}, 0, 0

    # -- the model phase (design section 15.14.3): once, after round 2, with its own state, seeds, slots and budgets

    def _model_seed(self, iri: str, route: str, pivot: str, marks: tuple[str, ...] = ()) -> bool:
        """Keep a node as a model seed (at most GATHER_MODEL_SEEDS in all); False when the cap refuses a new one."""
        if iri not in self.mseeds:
            if len(self.mseeds) >= GATHER_MODEL_SEEDS:
                self.note(f"model seeds: budget of {GATHER_MODEL_SEEDS} reached")
                return False
            self.mseeds[iri] = _Seed()
            if iri not in self.facts and len(self.mfacts) < GATHER_MODEL_FACTS:  # a code fact is not added again
                self.mfacts[iri] = _Fact(self.store.label(iri) or _tail(iri), _kind(iri))
        seed = self.mseeds[iri]
        _add_once(seed.routes, route)
        seed.pivots.add(pivot)
        if iri in self.mfacts:
            _add_once(self.mfacts[iri].routes, route)
            for mark in marks:
                _add_once(self.mfacts[iri].marks, mark)
        return True

    @staticmethod
    def _lookup_rank(iri: str) -> int:
        """Search topics first, then Nave's sub-topics (an id with `#`), then the rest, persons last."""
        kind = _kind(iri)
        if kind == "searchtopic":
            return 0
        if "#" in iri or "%23" in iri:
            return 1
        return 3 if kind == "person" else 2

    def model_names(self) -> None:
        """Each model name goes to `lookup_name` only (not to the text); at most 2 new seeds per name."""
        for text in self.model.names:
            result = self.model_call("lookup_name", "GATHER_MODEL_LOOKUP_CALLS", text=text)
            rows = sorted((result or {}).get("nodes", []), key=lambda row: self._lookup_rank(row["iri"]))
            kept = 0
            for row in rows:
                if kept >= GATHER_MODEL_NAME_SEEDS:
                    break
                if row["iri"] in self.seeds or row["iri"] in self.seeds2 or row["iri"] in self.mseeds:
                    continue  # not a new seed: a code seed (its passages are already code candidates) or one kept before
                marks = ("ambiguous",) if any(m["ambiguous"] for m in row["name_matches"]) else ()
                if not self._model_seed(row["iri"], f"{_MODEL_ROUTE}: name lookup of {text}", f"mname:{text}", marks):
                    return
                kept += 1

    def model_phrases(self) -> None:
        """Each model phrase goes to `search_text`; its hits are candidates and anchors of the model phase."""
        for text in self.model.phrases:
            result = self.model_call("search_text", "GATHER_MODEL_SEARCH_CALLS", query=text)
            if result is None:
                continue
            pivot = f"mphrase:{text}"
            found = []
            for hit in result["hits"]:
                span = self.session.span(hit["reference"])
                if isinstance(span, tuple):
                    found.append(span[0])
            route = f"{_MODEL_ROUTE}: phrase {text}"
            for ordinal in found:
                cand = self.mcands.setdefault((ordinal, ordinal), _Cand())
                cand.routes[route] = max(cand.routes.get(route, 0), ROUTE_WEIGHTS["mphrase"])
                cand.pivots.add(pivot)
                cand.hit = True
            self.mhits[pivot] = found

    def model_bridge(self) -> None:
        """The phrases with hits are bridged to topics, with the model phase's own store queries."""
        chosen = [text for text in self.model.phrases if self.mhits.get(f"mphrase:{text}")][:GATHER_BRIDGE_PIVOTS]
        for text in chosen:
            pivot = f"mphrase:{text}"
            verses = list(dict.fromkeys(self.mhits[pivot]))[:GATHER_BRIDGE_HITS]
            self._bridge_topics(pivot, text, verses, [GATHER_MODEL_BRIDGE_QUERIES // len(chosen)])

    def model_topics(self) -> None:
        """One semantic search per topic phrase, 5 rows per class; they only take the seeds the names left."""
        if not self.model.topics:
            return
        if self.retriever is None:
            self.note("semantic_search: no retriever, so no semantic search of the model topics")
            return
        for topic in self.model.topics:
            if len(self.mseeds) >= GATHER_MODEL_SEEDS:
                self.note(f"model seeds: budget of {GATHER_MODEL_SEEDS} reached, so no more model topics were searched")
                return
            result = self.model_call("semantic_search", "GATHER_MODEL_SEMANTIC_CALLS", query=topic, top=5)
            if result is None:
                if self.used_model.get("semantic_search", 0) < GATHER_MODEL_SEMANTIC_CALLS:
                    self.note("model semantic_search: call failed")
                break
            for rows in result.values():
                for row in rows[:GATHER_SEMANTIC_SEEDS]:
                    if self.store.label(row["iri"]) is not None:
                        route = f"{_MODEL_ROUTE}: semantic search of topic {topic[:40]}"
                        if not self._model_seed(row["iri"], route, f"mtopic:{topic}"):
                            return

    def model_passages(self) -> None:
        for iri, seed in self.mseeds.items():
            result = self.model_call("node_passages", "GATHER_MODEL_PASSAGE_CALLS", iri=iri)
            if result is None:
                continue
            fact = self.mfacts.get(iri) or _Fact(self.store.label(iri) or _tail(iri), _kind(iri))
            weight = ROUTE_WEIGHTS["seed2" if len(seed.routes) >= 2 else "seed"]
            for row in result["passages"]:
                span = self.session.span(row["reference"])
                if not isinstance(span, tuple):
                    continue
                cand = self.mcands.setdefault(span, _Cand())
                route = f"{_MODEL_ROUTE}: passage of {fact.label}"
                cand.routes[route] = max(cand.routes.get(route, 0), weight)
                cand.pivots |= seed.pivots
                _add_once(fact.links, f"{row['predicate']} {row['reference']}", GATHER_FACT_LINKS)
                if fact.source is None:
                    fact.source = row["source"]

    def model_cross(self) -> None:
        """Cross-references of the model text hits: the most agreed, then the best scored, first."""
        hits = [(span, cand) for span, cand in self.mcands.items() if cand.hit]
        for span, cand in sorted(hits, key=lambda item: (-len(item[1].pivots), -item[1].score, item[0])):
            where = span_ref(*span)
            if where in self.crossed:
                continue
            result = self.model_call("cross_references", "GATHER_MODEL_CROSS_CALLS", reference=where)
            if result is None:
                if self.used_model.get("cross_references", 0) >= GATHER_MODEL_CROSS_CALLS:
                    return
                continue
            for row in result["references"]:
                other = self.session.span(row["from"] if row["direction"] == "incoming" else row["to"])
                if isinstance(other, tuple):
                    route = f"{_MODEL_ROUTE}: cross-reference of {where} ({row['votes']} votes)"
                    target = self.mcands.setdefault(other, _Cand())
                    weight = min(CROSS_MAX, row["votes"] // 2)
                    target.routes[route] = max(target.routes.get(route, 0), weight)
                    target.pivots |= cand.pivots

    def model_select(self, taken: set[int], room: int) -> dict[int, None]:
        """The verses the code evidence lacks, by distinct model items, then score, then Bible order; no equal share."""
        items: dict[int, set[str]] = {}
        score: dict[int, int] = {}
        for span, cand in self.mcands.items():
            for ordinal in self._ordinals(span):
                if ordinal not in taken:
                    items.setdefault(ordinal, set()).update(cand.pivots)
                    score[ordinal] = max(score.get(ordinal, 0), cand.score)
        ranked = sorted(items, key=lambda o: (-len(items[o]), -score[o], o))
        if len(ranked) > room:
            self.note(f"model verses: cap of {room} verse slots reached")
        return dict.fromkeys(ranked[: max(room, 0)])

    def _model_phase(self, taken: set[int]) -> tuple[tuple[Verse, ...], tuple[Fact, ...]]:
        self.session.max_verses += GATHER_MODEL_VERSES  # the 200 verses of an `ok` understanding
        self.session.max_calls += GATHER_MODEL_READ_BUDGET  # its reads, on top of the 273 calls
        self.model_names()
        self.model_phrases()
        self.model_bridge()
        self.model_topics()
        self.model_passages()
        self.model_cross()
        chosen = self.model_select(taken, min(GATHER_MODEL_VERSES, self.session.max_verses - len(taken)))
        texts = self.read_texts(chosen, model=True)
        routes = self._route_lists(self.mcands, sorted(texts), self._ordinals)
        verses = tuple(Verse(cite(o), o, texts[o], tuple(routes[o]), False, False, True) for o in sorted(texts))
        facts = tuple(
            Fact(iri, f.label, f.kind, f.parent, f.source, tuple(f.links), tuple(f.marks), tuple(f.routes), True)
            for iri, f in self.mfacts.items()
        )
        return verses, facts

    def model_phase(self, taken: set[int]) -> tuple[tuple[Verse, ...], tuple[Fact, ...]]:
        """The model verses and facts; none when the understanding is not `ok` or the phase fails (a note)."""
        if not self.model.active:
            return (), ()
        try:
            return self._model_phase(taken)
        except Exception as error:  # noqa: BLE001 - any store or bible failure; the code evidence must survive it
            self.note(f"model phase cut short by {type(error).__name__}; only the code evidence is kept")
            return (), ()

    def run(self) -> GatherResult:
        self.references()
        self.text()
        self.bridge()
        self.names()
        self.semantic()
        self.reverse()
        self.expand()
        self.cross()
        chosen, context = self.select()
        texts = self.read_texts(chosen)
        reads_before = self.used.get("read_verses", 0)
        chosen2, new_seeds, precise = self.guarded_round_two(chosen)
        texts2 = self.read_texts(chosen2)
        verses = self.build(texts, texts2, context)
        facts = tuple(
            Fact(iri, f.label, f.kind, f.parent, f.source, tuple(f.links), tuple(f.marks), tuple(f.routes))
            for iri, f in self.facts.items()
        )
        model_verses, model_facts = self.model_phase(set(texts) | set(texts2))
        verses = tuple(sorted(verses + model_verses, key=lambda v: v.ordinal))
        facts += model_facts
        total = dict(self.used)
        for tool, count in [*self.used2.items(), *self.used_model.items()]:
            total[tool] = total.get(tool, 0) + count
        counts = tuple(sorted(total.items())) + (
            ("verses", len(verses)),
            ("facts", len(facts)),
            ("seeds", len(self.seeds)),
        )
        second_calls = dict(self.used2)
        if reads := self.used.get("read_verses", 0) - reads_before:
            second_calls["read_verses"] = reads
        round_two = tuple(sorted(second_calls.items())) + (
            ("new_seeds", new_seeds),
            ("precise_hits", precise),
            ("verses_added", sum(v.round_two for v in verses)),
        )
        return GatherResult(
            verses, facts, tuple(self.notes), tuple(self.session.trace), counts, round_two, self.model.active
        )


class _ModelItems(NamedTuple):
    names: tuple[str, ...] = ()
    phrases: tuple[str, ...] = ()
    topics: tuple[str, ...] = ()
    active: bool = False  # the understanding is `ok`: the model phase runs and the caps are 200 verses and 86 facts


def kind_is_model(pivot: str) -> bool:
    return pivot.partition(":")[0] in _MODEL_KINDS


def _model_items(found: Pivots, understanding, bible: Bible) -> _ModelItems:
    """The items of an `ok` understanding that no code pivot already holds, reference-like ones dropped (section 15.5).

    The understanding call returns no reference; an item that still reads as one is dropped here as well, so no verse
    ever enters because the model named it. `about` is only recorded in the trace: it orders nothing (section 15.14.3).
    """
    if understanding is None or str(getattr(understanding, "status", "")) != "ok":
        return _ModelItems()
    books = default_books(bible)  # the book names of the local Bible file as well as the codes

    def clean(items, held: tuple[str, ...]) -> tuple[str, ...]:
        seen = {fold(h) for h in held}
        kept = []
        for item in items:
            if isinstance(item, str) and item.strip() and fold(item) not in seen and not parse_references(item, books):
                seen.add(fold(item))
                kept.append(item.strip())
        return tuple(kept)

    names = clean(understanding.names, found.names)
    phrases = clean(understanding.phrases, found.windows + found.quotes + found.words + found.names)
    topics = clean(understanding.topics, ())
    return _ModelItems(names, phrases, topics, True)


def gather(found: Pivots, session: Session, retriever, *, question: str = "", understanding=None) -> GatherResult:
    """Gather the evidence for the pivots (stage 2) and select and read it (stage 3).

    `session` comes from `gather_session`; `retriever` is the semantic retriever or None (a note, no crash); `question`
    is the text sent to the semantic search. The result is the same on every run for the same pivots, retriever output
    and index. `understanding` is an optional `Understanding` (`thinking_understand`); with none, or a status other than
    `ok`, the evidence is exactly today's. With an `ok` one the code evidence is the same and the model phase adds at most 20 verses and 6 facts of its own. Its names, phrases and topics become pivots of their own kinds with their
    own budgets in a model phase after round 2 (design section 15.14.3); the gather never makes the call. The 60,000-character limit of the evidence is not enforced here: TASK-144 (the evidence formatting) does.
    """
    return _Gather(found, session, retriever, question, understanding).run()
