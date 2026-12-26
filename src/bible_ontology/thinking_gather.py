"""Gather-then-think agent, stage 1: the pivots of a question (FR-027, adr-039, WI-036, TASK-142).

Pure code with Spanish rules and no model call: `question_pivots` turns the question into the things stage 2 searches
for. Everything is deterministic and in question order. See `docs/design/grag-thinking.md` section 3.1.

TASK-143 adds stage 2 and 3: `gather` runs the graph and text steps of section 3.2 through the eight navigator tools
(`make_tools`), ranks the passages as in section 3.3 and reads the chosen verses into the session ledger. No network, no
model and no Strands import: the only outside object is the retriever the caller hands over.
"""

import copy
import re
import types
import unicodedata
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import NamedTuple

from bible_ontology.alignment_note import numbered_as
from bible_ontology.bible_text import Bible, cite
from bible_ontology.grag_agent import _REFERENCE, BO_NS, default_books, parse_references
from bible_ontology.graph_store import GraphStore, Location, PlaceMatches, fold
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
# The plan phase (design section 5): one run per part after round 2, literal parts first, each in its own budget.
GATHER_LITERAL_SEARCH_CALLS = 3  # search_text calls for the phrases of a literal part
GATHER_LITERAL_LOOKUP_CALLS = 2  # lookup_name calls for its names
GATHER_LITERAL_SEMANTIC_CALLS = 1  # semantic_search calls for its topics
GATHER_LITERAL_SEEDS = 3  # seeds a literal part keeps (the names, the phrase bridge and the topics share them)
GATHER_LITERAL_PASSAGE_CALLS = 3  # node_passages calls for those seeds
GATHER_LITERAL_CROSS_CALLS = 2  # cross_references calls on the text hits of its phrases
GATHER_THEME_SEARCH_CALLS = 1  # the same six budgets for an underlying theme, which reaches the graph through topics
GATHER_THEME_LOOKUP_CALLS = 1
GATHER_THEME_SEMANTIC_CALLS = 2
GATHER_THEME_SEEDS = 2
GATHER_THEME_PASSAGE_CALLS = 2
GATHER_THEME_CROSS_CALLS = 1
GATHER_LONE_SEARCH_CALLS = 12  # a lone literal part (no other part, no theme) has the whole 43-call plan budget
GATHER_LONE_LOOKUP_CALLS = 8
GATHER_LONE_SEMANTIC_CALLS = 6
GATHER_LONE_SEEDS = 8
GATHER_LONE_PASSAGE_CALLS = 8
GATHER_LONE_CROSS_CALLS = 9  # 12 + 8 + 6 + 8 + 9 = 43
GATHER_MODEL_NAME_SEEDS = 2  # seeds one model name keeps
GATHER_MODEL_BRIDGE_QUERIES = 80  # store queries of the bridge of the phrases of one part (its own allowance)
GATHER_PLAN_VERSES = 40  # verse slots of the plan phase, on top of the code evidence (decision 4)
GATHER_PLAN_FACTS = 12  # fact chunks of the plan phase, on top of the code facts
GATHER_LITERAL_VERSES = 20  # verse slots the literal parts own at least (shared equally); the themes share the rest
GATHER_LITERAL_FACTS = 6  # fact chunks the literal parts own at least
GATHER_PLAN_READ_BUDGET = GATHER_PLAN_VERSES  # read_verses calls of the plan phase: at most one per verse (local)
GATHER_PLAN_CALLS = 2 * (
    GATHER_LITERAL_SEARCH_CALLS
    + GATHER_LITERAL_LOOKUP_CALLS
    + GATHER_LITERAL_SEMANTIC_CALLS
    + GATHER_LITERAL_PASSAGE_CALLS
    + GATHER_LITERAL_CROSS_CALLS
) + 3 * (
    GATHER_THEME_SEARCH_CALLS
    + GATHER_THEME_LOOKUP_CALLS
    + GATHER_THEME_SEMANTIC_CALLS
    + GATHER_THEME_PASSAGE_CALLS
    + GATHER_THEME_CROSS_CALLS
)  # 2 x 11 + 3 x 7 = 43, all local; its reads are on top (the session grows by GATHER_PLAN_READ_BUDGET at the start)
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
    + GATHER_PLAN_CALLS
)  # 293, the Session budget: 49 for round 1, 21 for round 2, 180 for the reads, 43 for the plan phase
GATHER_MAX_FACTS = 80  # fact chunks
GATHER_MAX_SEEDS = 12  # nodes kept as seeds
GATHER_SEMANTIC_SEEDS = 5  # seeds taken from each class of a semantic result
GATHER_RESERVE_REVERSE = 3  # seed slots the name steps leave free for reverse topics
GATHER_RESERVE_SEMANTIC = 2  # seed slots the name steps leave free for the semantic search
GATHER_BRIDGE_PIVOTS = 4  # pivots whose hits are bridged to graph nodes
GATHER_BRIDGE_HITS = 20  # hit verses looked at per bridged pivot
GATHER_BRIDGE_QUERIES = 80  # store queries of the bridge
# local store queries of the plan-phase routes per question, outside GATHER_MAX_CALLS (design 5.1)
ROUTE_STORE_QUERIES = 26
# route store queries of one literal part (an underlying theme makes none here). A documented ceiling of design 5.1:
# the route caps below add up to 2 + 1 + 4 = 7, so today it never binds; it guards a later route or a raised cap.
GATHER_ROUTE_PART_QUERIES = 10
GATHER_ROUTE_THEME_QUERIES = 2  # an underlying theme: its sub-topic reads only
ROUTE_SUBTOPIC_QUERIES = 2  # per part: one `parentTopic` reverse read per topic seed (TASK-174)
ROUTE_SUBTOPIC_KIDS = 10  # sub-topics read per topic seed
ROUTE_TRIBE_QUERIES = 2  # per part: one per person or group node
ROUTE_PARENT_QUERIES = 1  # per part: one per person node
ROUTE_PASSAGE_QUERIES = 4  # per part: the `hasForm` query, then one `occursIn` query per form
ROUTE_LOCATION_QUERIES = (
    3  # per part: `hasLocation`, then the location or the tag join, then the place match (TASK-175)
)
GATHER_DESCRIPTION_HITS = 2  # description hits a part keeps as seeds, 1 `described_node` query each (TASK-177)
ROUTE_ALIGNMENT_QUERIES = 2  # per part: `passages_in` then `claims_from(passage, alignsTo)` (TASK-176)
ROUTE_LOCATIONS = 3  # geocoded locations or matched locations read for one place
ROUTE_FORMS = 3  # name forms read by the passages route
ROUTE_MEMBERS = 10  # members of a tribe, parents of a person: rows and links kept
ROUTE_FACTS = 2  # facts one route gives one part
ROUTE_PASSAGE_WEIGHT = 15  # the weight of a verse the passages route found (a node passage seed has the same)
_ROUTE_TRIBE_KINDS = frozenset({"person", "group"})
_ROUTE_NODE_KINDS = frozenset({"person", "place", "group"})
_SUBTOPIC_KINDS = frozenset({"topic", "event"})  # the literal kinds that read sub-topics (every theme does)
_TOPIC_NODE_KINDS = frozenset({"topic", "searchtopic"})
_PARENT_TOPIC = BO_NS + "parentTopic"
# The `TBox` hint table (design section 5.1): the local name of the ontology term a `semantic_search` hit names -> the
# routes it turns on for the part.
TBOX_ROUTES = {
    "memberOfTribe": ("tribe",),
    "parentOf": ("parents",),
    "Person": ("passages",),
    "Place": ("passages",),
    "Group": ("tribe", "passages"),
    "hasLocation": ("location",),
    "alignsTo": ("alignment",),
}
_DESCRIPTION_CLASSES = ("AiDescription",)  # the class key of a description hit in the retrieval dataset (section 3.5)
# The routes a node a description hit led to turns on for the part, by the kind of the node (design section 5.1).
_DESCRIPTION_ROUTES = {
    "person": ("tribe", "parents", "passages"),
    "place": ("location", "passages"),
    "group": ("tribe", "passages"),
}
# Token sharing of the sub-topic rule: lowercase, split on non-letters, tokens of fewer than 3 characters and these
# Spanish and English stop words ignored; a sub-topic whose label shares one token with an item of the part is a seed.
_STOP_WORDS = frozenset(
    [
        "the",
        "and",
        "for",
        "with",
        "from",
        "that",
        "this",
        "into",
        "over",
        "under",
        "about",
        "not",
        "are",
        "was",
        "were",
        "his",
        "her",
        "their",
        "its",
        "our",
        "your",
        "you",
        "who",
        "whom",
        "los",
        "las",
        "del",
        "una",
        "uno",
        "unos",
        "unas",
        "con",
        "por",
        "para",
        "que",
        "como",
        "sus",
        "sobre",
        "entre",
        "hacia",
        "desde",
        "muy",
        "mas",
        "pero",
        "sin",
        "son",
        "fue",
        "ser",
    ]
)
GATHER_BRIDGE_SHARE = 0.5  # share of the hit verses a person must occur in
GATHER_BRIDGE_MIN_HITS = 2  # and at least this many
GATHER_REVERSE_VERSES = 12  # verses whose topics are fetched, once per source
GATHER_REVERSE_CLAIMS = 5  # claims per verse and source
GATHER_FACT_LINKS = 8  # links kept per fact
GATHER_CONTEXT = 1  # verses of context on each side of a text hit, inside its chapter
GATHER_MAX_RANGE = 30  # verses of one range

SAME_LABEL_SEED = (
    False  # design section 3.4, decision 16: built only if the offline replay of 13 questions loses nothing
)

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
    """A `Session` with the gather budget (293 tool calls, 180 verses); the navigator's constants are untouched.

    An `ok` plan adds the plan phase's 40 verses and its 40 reads when the phase starts (design section 5).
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
    subtopics: tuple[tuple[str, tuple[str, ...]], ...] = ()  # (topic node, its sub-topics) read by the sub-topic route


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


def _unquoted(text: str) -> str:
    """The text with its `%XX` escapes decoded (the tail of a TIPNR place IRI is its percent-encoded tag)."""
    return re.sub(
        r"(?:%[0-9A-Fa-f]{2})+", lambda m: bytes.fromhex(m.group().replace("%", "")).decode("utf-8", "replace"), text
    )


def _kind(iri: str) -> str:
    rest = iri.split("/id/", 1)[1] if "/id/" in iri else ""
    return rest.split("/", 1)[0] if "/" in rest else "other"


def _tokens(text: str) -> set[str]:
    return {t for t in re.findall(r"[^\W\d_]+", text.lower()) if len(t) >= 3 and t not in _STOP_WORDS}


def shares_token(label: str, items) -> bool:
    """True when the label shares a token (see `_STOP_WORDS`) with at least one of the items."""
    mine = _tokens(label)
    return any(mine & _tokens(item) for item in items)


def _add_once(items: list[str], value: str, limit: int | None = None) -> None:
    if value and value not in items and (limit is None or len(items) < limit):
        items.append(value)


REFUSED = object()  # what `RouteAllowance.call` returns when the allowance is spent (a real answer is never this)


class RouteAllowance:
    """The route store queries of one question: at most `ROUTE_STORE_QUERIES`, counted like the bridge's `left`."""

    def __init__(self) -> None:
        self.used = 0
        self._told = False

    def spend(self, note) -> bool:
        """Spend one query; when none is left refuse it and tell `note` once."""
        if self.used >= ROUTE_STORE_QUERIES:
            if not self._told:
                self._told = True
                note(f"routes: budget of {ROUTE_STORE_QUERIES} store queries reached")
            return False
        self.used += 1
        return True

    def call(self, note, query, *arguments):
        """Run one store query (`location`, `described_node`, `claims_from`, ...) inside the allowance, else REFUSED."""
        return query(*arguments) if self.spend(note) else REFUSED


class _Gather:
    def __init__(self, found: Pivots, session: Session, retriever, question: str, understanding=None) -> None:
        self.pivots, self.session, self.retriever, self.question = found, session, retriever, question
        self.used_model: dict[str, int] = {}  # calls by tool of the whole plan phase (the counts row)
        self.plan = _plan_items(found, understanding, session.bible)
        self.cur = _PartRun(
            _PartItems("", "literal")
        )  # the part being run; the plan phase never touches the code state
        self.answers: dict[tuple, dict] = {}  # answers of the plan phase's calls, shared by the parts that repeat one
        self.store, self.bible = session.store, session.bible
        self.tools = make_tools(session)
        self.cands: dict[tuple[int, int], _Cand] = {}
        self.seeds: dict[str, _Seed] = {}
        self.facts: dict[str, _Fact] = {}
        self.notes: list[str] = []
        self.used: dict[str, int] = {}
        self.queries = 0
        self.routes = RouteAllowance()  # the route store queries of the question (TASK-173)
        self.subtopics: dict[str, tuple[str, ...]] = {}  # topic node -> its sub-topics, for the related topics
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

    def model_call(self, tool: str, **arguments) -> dict | None:
        """One tool call of the current part inside its own cap; None when the cap is spent or the call failed.

        `read_verses` has the budget of the whole plan phase; every other tool the budget of the part's layer.
        """
        part = self.cur
        if tool == "read_verses":
            cap, used = GATHER_PLAN_READ_BUDGET, self.used_model
        else:
            cap, used = _part_cap(part.item, tool), part.used
        if used.get(tool, 0) >= cap:
            self.note(f"model {tool}{f' of {part.item.id}' if part.item.id else ''}: budget of {cap} calls reached")
            return None
        used[tool] = used.get(tool, 0) + 1  # the call counts against this part even when it is not made
        key = (tool, tuple(sorted(arguments.items())))
        if key not in self.answers:
            before = self.session.duplicates
            self.session.duplicates = -1_000_000  # a duplicate here must never reach the 10 that stop the whole phase
            answer = self.tools[tool](**arguments)
            repeated, self.session.duplicates = self.session.duplicates > -1_000_000, before
            if repeated:
                # the code gather (or an earlier call) already made this exact call; its evidence is already held
                self.note(f"model {tool}: call already made by the code gather, skipped")
                return None
            if used is not self.used_model:
                self.used_model[tool] = self.used_model.get(tool, 0) + 1
            self.answers[key] = answer
        result = self.answers[key]  # a later part that asks the same call gets the shared answer, not a session call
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

    def _make_room(self, iri: str) -> None:
        """A routed fact never loses its slot to an unrouted one: with the cap full, the last-added unrouted fact makes
        room for the node about to get a route (design section 6, decision 3 of 2026-12-25)."""
        if iri in self.facts or len(self.facts) < GATHER_MAX_FACTS:
            return
        for held in reversed(list(self.facts)):
            if not self.facts[held].routes:
                del self.facts[held]
                return

    def seed(self, iri: str, route: str, pivots: set[str], marks: tuple[str, ...] = (), reserve: int = 0) -> None:
        """Keep a node as a seed; `reserve` slots of the cap stay free for the later steps."""
        if iri not in self.seeds and len(self.seeds) >= GATHER_MAX_SEEDS - reserve:
            self.note(f"seeds: budget of {GATHER_MAX_SEEDS - reserve} reached")
            return
        self._make_room(iri)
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
                if SAME_LABEL_SEED:
                    self._same_label_seed(person, pivot, left)

    def _same_label_seed(self, person: str, pivot: str, left: list[int]) -> None:
        """Also seed the search topic whose label equals the person's label, counted with the reserved seed slots."""
        label = self.store.label(person)
        if not label or person not in self.seeds or not self.query(left):
            return
        for match in self.safe("find_labels", label, ["searchtopic"], 50):
            if fold(match.label) == fold(label):  # the label only, never a longer label that holds it
                route = f"bridge of the name: search topic of the same label as the likely person {label}"
                self.seed(match.iri, route, {pivot}, (), GATHER_RESERVE_REVERSE + GATHER_RESERVE_SEMANTIC)
                break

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
                    if claim.subject in self.seeds or len(self.seeds) < GATHER_MAX_SEEDS:  # it will be seeded
                        self._make_room(claim.subject)  # so the chunk below is built attached, not detached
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
                result = self.model_call("read_verses", reference=span_ref(first, last))
            else:
                result = self.call("read_verses", "GATHER_READ_BUDGET", reference=span_ref(first, last))
            if result is None:
                if (self.used_model if model else self.used).get("read_verses", 0) >= (
                    GATHER_PLAN_READ_BUDGET if model else GATHER_READ_BUDGET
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
                self._make_room(iri)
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
                self._make_room(claim.subject)  # this fact is about to get a route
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

    # -- the plan phase (design section 5): once per part after round 2, literal parts first, each with its own state,
    # seeds and budgets; the code gather's state is never touched

    def _route(self, text: str) -> str:
        """A route of the current part: `suggested by the model for L1: <text>`."""
        return f"{_MODEL_ROUTE} for {self.cur.item.id}: {text}"

    def _model_seed(self, iri: str, route: str, pivot: str, marks: tuple[str, ...] = ()) -> bool:
        """Keep a node as a seed of the current part (at most its layer's cap); False when the cap refuses a new one."""
        part = self.cur
        cap = _part_seeds(part.item)
        if iri not in part.seeds:
            if len(part.seeds) >= cap:
                self.note(f"model seeds of {part.item.id}: budget of {cap} reached")
                return False
            part.seeds[iri] = _Seed()
            if (
                iri not in self.facts
            ):  # a code fact is not added again; `share_slots` keeps one chunk per node across parts
                part.facts[iri] = _Fact(self.store.label(iri) or _tail(iri), _kind(iri))
        seed = part.seeds[iri]
        _add_once(seed.routes, route)
        seed.pivots.add(pivot)
        if iri in part.facts:
            _add_once(part.facts[iri].routes, route)
            for mark in marks:
                _add_once(part.facts[iri].marks, mark)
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
        """Each name of the part goes to `lookup_name` only (not to the text); at most 2 new seeds per name."""
        part = self.cur
        for text in part.item.names:
            result = self.model_call("lookup_name", text=text)
            rows = sorted((result or {}).get("nodes", []), key=lambda row: self._lookup_rank(row["iri"]))
            for row in rows:
                if _kind(row["iri"]) in _ROUTE_NODE_KINDS:
                    _add_once(part.nodes, row["iri"])  # the routes read these nodes, held as seeds or not
            kept = 0
            for row in rows:
                if kept >= GATHER_MODEL_NAME_SEEDS:
                    break
                if row["iri"] in self.seeds or row["iri"] in self.seeds2 or row["iri"] in part.seeds:
                    continue  # not a new seed: a code seed (its passages are already code candidates) or one kept before
                marks = ("ambiguous",) if any(m["ambiguous"] for m in row["name_matches"]) else ()
                if not self._model_seed(row["iri"], self._route(f"name lookup of {text}"), f"mname:{text}", marks):
                    return
                kept += 1

    def model_phrases(self) -> None:
        """Each phrase of the part goes to `search_text`; its hits are candidates and anchors of the part."""
        part = self.cur
        for text in part.item.phrases:
            result = self.model_call("search_text", query=text)
            if result is None:
                continue
            pivot = f"mphrase:{text}"
            found = []
            for hit in result["hits"]:
                span = self.session.span(hit["reference"])
                if isinstance(span, tuple):
                    found.append(span[0])
            route = self._route(f"phrase {text}")
            for ordinal in found:
                cand = part.cands.setdefault((ordinal, ordinal), _Cand())
                cand.routes[route] = max(cand.routes.get(route, 0), ROUTE_WEIGHTS["mphrase"])
                cand.pivots.add(pivot)
                cand.hit = True
            part.hits[pivot] = found

    def model_bridge(self) -> None:
        """The phrases with hits are bridged to topics, with the part's own store queries."""
        part = self.cur
        chosen = [text for text in part.item.phrases if part.hits.get(f"mphrase:{text}")][:GATHER_BRIDGE_PIVOTS]
        for text in chosen:
            pivot = f"mphrase:{text}"
            verses = list(dict.fromkeys(part.hits[pivot]))[:GATHER_BRIDGE_HITS]
            self._bridge_topics(pivot, text, verses, [GATHER_MODEL_BRIDGE_QUERIES // len(chosen)])

    def model_topics(self) -> None:
        """One semantic search per topic of the part, 5 rows per class; they only take the seeds the names left."""
        part = self.cur
        if not part.item.topics:
            return
        if self.retriever is None:
            self.note("semantic_search: no retriever, so no semantic search of the model topics")
            return
        cap = _part_seeds(part.item)
        for topic in part.item.topics:
            if len(part.seeds) >= cap:
                self.note(f"model seeds of {part.item.id}: budget of {cap} reached, so no more topics were searched")
                return
            result = self.model_call("semantic_search", query=topic, top=5)
            if result is None:
                if part.used.get("semantic_search", 0) < _part_cap(part.item, "semantic_search"):
                    self.note("model semantic_search: call failed")
                break
            self._tbox(result.get("TBox", ()))
            descriptions = self._descriptions(result)
            for name, rows in result.items():
                if name == "TBox" or name in _DESCRIPTION_CLASSES:
                    continue  # an ontology term only chooses routes; a description is read by `_describe` alone
                for row in rows[:GATHER_SEMANTIC_SEEDS]:
                    route = self._route(f"semantic search of topic {topic}")
                    if self.store.label(row["iri"]) is not None and not self._model_seed(
                        row["iri"], route, f"mtopic:{topic}"
                    ):
                        return
            self._describe(descriptions)

    @staticmethod
    def _descriptions(result: dict) -> list[str]:
        """The IRIs of the description hits of a semantic result, and nothing else: the text is dropped here.

        The row of a description hit is replaced by its IRI alone in the shared answer, so no later step, part or
        record can read, keep or send the description text (decision 18).
        """
        found: list[str] = []
        for name in _DESCRIPTION_CLASSES:
            if name in result:
                found += [row["iri"] for row in result[name]]
                result[name] = [{"iri": row["iri"]} for row in result[name]]
        return found

    def _describe(self, iris: list[str]) -> None:
        """A description hit of a literal part is a seed of the node it describes: at most 2 hits and 1 query each.

        The query goes through the route allowance; a description whose node is not found, or has no label, gives no
        seed and no error. The seed keeps the node's own label and runs the routes of its kind (`_DESCRIPTION_ROUTES`).
        """
        part = self.cur
        if part.item.layer != "literal" or not part.item.kind:
            return
        for iri in iris:
            if iri in part.description_hits:
                continue
            if len(part.description_hits) >= GATHER_DESCRIPTION_HITS:
                break
            before = part.route_queries.get("description", 0)
            node = self._route_query("description", GATHER_DESCRIPTION_HITS, "described_node", iri)
            if part.route_queries.get("description", 0) == before:
                return  # refused: the allowance or the part's budget is spent (the note says which)
            part.description_hits.append(iri)
            if node is None or self.store.label(node) is None:
                continue
            if not self._model_seed(node, self._route("description"), f"mdescription:{iri}"):
                break
            part.described.update(_DESCRIPTION_ROUTES.get(_kind(node), ()))

    def _describe_note(self) -> None:
        """Counts only: `description L1: 2 hits, 1 seed`."""
        part = self.cur
        if not part.description_hits:
            return
        seeds = sum(1 for s in part.seeds.values() if any(r.endswith(": description") for r in s.routes))
        hit_word = "hit" if len(part.description_hits) == 1 else "hits"
        self.note(
            f"description {part.item.id}: {len(part.description_hits)} {hit_word}, {seeds} {'seed' if seeds == 1 else 'seeds'}"
        )

    def _tbox(self, rows) -> None:
        """Turn on the routes of the `TBox` terms the part's own semantic search hit (a fixed table, 0 extra queries)."""
        for row in rows:
            term = str(row.get("iri", "")).rsplit("#", 1)[-1].rsplit("/", 1)[-1]
            self.cur.hints.update(TBOX_ROUTES.get(term, ()))

    def model_subtopics(self) -> None:
        """The sub-topics of the part's topic seeds (the reverse of `parentTopic`), at most 2 queries a part.

        A sub-topic whose label shares a token with the part's items becomes a seed inside the part's seed cap, so it
        fills only this part's shares (a theme's never takes a literal slot); the others, and those the cap refuses,
        are kept for the related topics of the answer.
        """
        part = self.cur
        if part.item.layer == "literal" and part.item.kind not in _SUBTOPIC_KINDS:
            return
        items = [*part.item.names, *part.item.phrases, *part.item.topics]
        for parent in [iri for iri in part.seeds if _kind(iri) in _TOPIC_NODE_KINDS]:
            rows = self._route_query(
                "subtopics", ROUTE_SUBTOPIC_QUERIES, "claims_to_node", parent, [_PARENT_TOPIC], ROUTE_SUBTOPIC_KIDS
            )
            if rows is None:
                break
            children = tuple(dict.fromkeys(c.subject for c in rows))
            # every parent read is recorded, even with no child, so the related topics never read it again; no cap is
            # needed: the reads are at most 2 per part and 26 in all (the route allowance)
            self.subtopics.setdefault(parent, children)
            route = self._route(f"sub-topic of {self._label(parent)}")
            for child in children:
                if shares_token(self._label(child), items):
                    for pivot in sorted(part.seeds[parent].pivots) or [f"msub:{parent}"]:
                        if not self._model_seed(child, route, pivot):
                            break

    def model_passages(self) -> None:
        part = self.cur
        for iri, seed in part.seeds.items():
            result = self.model_call("node_passages", iri=iri)
            if result is None:
                continue
            fact = part.facts.get(iri) or _Fact(self.store.label(iri) or _tail(iri), _kind(iri))
            weight = ROUTE_WEIGHTS["seed2" if len(seed.routes) >= 2 else "seed"]
            for row in result["passages"]:
                span = self.session.span(row["reference"])
                if not isinstance(span, tuple):
                    continue
                cand = part.cands.setdefault(span, _Cand())
                route = self._route(f"passage of {fact.label}")
                cand.routes[route] = max(cand.routes.get(route, 0), weight)
                cand.pivots |= seed.pivots
                _add_once(fact.links, f"{row['predicate']} {row['reference']}", GATHER_FACT_LINKS)
                if fact.source is None:
                    fact.source = row["source"]

    def model_cross(self) -> None:
        """Cross-references of the part's text hits: the most agreed, then the best scored, first."""
        part = self.cur
        cap = _part_cap(part.item, "cross_references")
        hits = [(span, cand) for span, cand in part.cands.items() if cand.hit]
        for span, cand in sorted(hits, key=lambda item: (-len(item[1].pivots), -item[1].score, item[0])):
            where = span_ref(*span)
            if where in self.crossed:
                continue
            result = self.model_call("cross_references", reference=where)
            if result is None:
                if part.used.get("cross_references", 0) >= cap:
                    return
                continue
            for row in result["references"]:
                other = self.session.span(row["from"] if row["direction"] == "incoming" else row["to"])
                if isinstance(other, tuple):
                    route = self._route(f"cross-reference of {where} ({row['votes']} votes)")
                    target = part.cands.setdefault(other, _Cand())
                    weight = min(CROSS_MAX, row["votes"] // 2)
                    target.routes[route] = max(target.routes.get(route, 0), weight)
                    target.pivots |= cand.pivots

    def _ranked(self, part: "_PartRun", taken: set[int]) -> list[int]:
        """The part's verses the code evidence lacks: distinct items, then score, then Bible order."""
        items: dict[int, set[str]] = {}
        score: dict[int, int] = {}
        for span, cand in part.cands.items():
            for ordinal in self._ordinals(span):
                if ordinal not in taken:
                    items.setdefault(ordinal, set()).update(cand.pivots)
                    score[ordinal] = max(score.get(ordinal, 0), cand.score)
        return sorted(items, key=lambda o: (-len(items[o]), -score[o], o))

    def _run_part(self, part: "_PartRun") -> None:
        self.cur = part
        steps = (
            (self.model_names, self.model_phrases, self.model_bridge, self.model_topics)
            if part.item.layer == "literal"
            else (self.model_topics, self.model_names, self.model_phrases, self.model_bridge)
        )  # a theme reaches the graph through topics first, a literal part through names first
        for step in steps:
            step()
        self.model_subtopics()
        self.model_passages()
        self.model_cross()
        self.model_routes()

    # -- the subgraph routes (design section 5.1, TASK-173): code, direct store queries, no request, no new slot

    def _route_query(self, route: str, cap: int, name: str, *arguments) -> list | None:
        """One route store query inside the route's cap, the part's cap and the question's allowance; None if refused."""
        part = self.cur
        limit = GATHER_ROUTE_PART_QUERIES if part.item.layer == "literal" else GATHER_ROUTE_THEME_QUERIES
        if part.route_queries.get(route, 0) >= cap:
            return None
        if sum(part.route_queries.values()) >= limit:
            self.note(f"route queries of {part.item.id}: budget of {limit} reached")
            return None

        def query(*given) -> list:
            try:
                return getattr(self.store, name)(*given)
            except Exception as error:  # noqa: BLE001 - sqlite3.Error and anything else the store raises
                self.note(f"store: {name} failed: {type(error).__name__}")
                return []

        answer = self.routes.call(self.note, query, *arguments)
        if answer is REFUSED:
            return None
        part.route_queries[route] = part.route_queries.get(route, 0) + 1
        return answer

    def _route_nodes(self, kinds: frozenset[str]) -> list[str]:
        """The part's nodes of these kinds: its name lookups first, then its seeds, once each."""
        part = self.cur
        return [iri for iri in dict.fromkeys([*part.nodes, *part.seeds]) if _kind(iri) in kinds]

    def _route_fact(self, iri: str, route: str, links: list[str], source: str | None) -> bool:
        """Give the node a fact in the part's share, with the route text and the links; False when none is made.

        A node the code gather already holds as a fact gets none (the code evidence stays as it is); at most
        `ROUTE_FACTS` per route and part; the fact joins the part's own facts, so it takes no slot of another part.
        """
        part = self.cur
        if iri in self.facts or not links or part.route_fact_count.get(route, 0) >= ROUTE_FACTS:
            return False
        fact = part.facts.get(iri)
        if fact is None:
            fact = part.facts[iri] = _Fact(self.store.label(iri) or _tail(iri), _kind(iri))
        _add_once(fact.routes, self._route(route))
        for link in links:
            _add_once(fact.links, link, ROUTE_MEMBERS)
        self._source(fact, source)
        _add_once(part.route_facts, iri)
        part.route_fact_count[route] = part.route_fact_count.get(route, 0) + 1
        return True

    def _label(self, iri: str) -> str:
        return self.store.label(iri) or _tail(iri)

    def route_tribe(self) -> None:
        """`memberOfTribe` read from a person (its tribe) or a group (at most 10 members); 1 query per node, 2 per part."""
        for iri in self._route_nodes(_ROUTE_TRIBE_KINDS):
            if _kind(iri) == "group":
                rows = self._route_query(
                    "tribe", ROUTE_TRIBE_QUERIES, "claims_to_node", iri, [BO_NS + "memberOfTribe"], ROUTE_MEMBERS
                )
                links = [f"member {self._label(c.subject)}" for c in rows or ()]
            else:
                rows = self._route_query(
                    "tribe", ROUTE_TRIBE_QUERIES, "claims_from", iri, [BO_NS + "memberOfTribe"], ROUTE_MEMBERS
                )
                links = [f"memberOfTribe {self._label(c.object)}" for c in rows or () if c.object]
            if rows is None:
                return
            self._route_fact(iri, "tribe", links, next((c.source for c in rows if c.source), None))

    def route_parents(self) -> None:
        """The parents of a person: the reverse of `parentOf`; 1 query per node, 1 per part."""
        for iri in self._route_nodes(frozenset({"person"})):
            rows = self._route_query(
                "parents", ROUTE_PARENT_QUERIES, "claims_to_node", iri, [BO_NS + "parentOf"], ROUTE_MEMBERS
            )
            if rows is None:
                return
            links = [f"parent {self._label(c.subject)} (reverse of parentOf)" for c in rows]
            self._route_fact(iri, "parents", links, next((c.source for c in rows if c.source), None))

    def route_passages(self) -> None:
        """The verses of a node through its name forms: `hasForm`, then `occursIn` of at most 3 forms (4 queries a part).

        Verses are ranked by the number of forms that reach them, then Bible order; the best fill the part's share.
        """
        part = self.cur
        kinds = frozenset({"place"}) if part.item.kind == "place" else _ROUTE_TRIBE_KINDS
        if part.item.kind != "place" and "location" in part.described:
            kinds |= {"place"}  # a place a description hit led to runs the routes of its kind (TASK-177)
        for iri in self._route_nodes(kinds):
            forms = self._route_query(
                "passages", ROUTE_PASSAGE_QUERIES, "claims_from", iri, [BO_NS + "hasForm"], ROUTE_FORMS
            )
            if forms is None:
                return
            reached: dict[tuple[int, int], set[str]] = {}
            for form in [c.object for c in forms[:ROUTE_FORMS] if c.object]:
                rows = self._route_query(
                    "passages", ROUTE_PASSAGE_QUERIES, "claims_from", form, [BO_NS + "occursIn"], 500
                )
                if rows is None:
                    break
                for row in rows:
                    span = self.store.passage_range(row.object) if row.object else None
                    if span:
                        reached.setdefault(span, set()).add(form)
            route = self._route("passages")
            best = sorted(reached.items(), key=lambda item: (-len(item[1]), item[0]))[:GATHER_PLAN_VERSES]
            for span, found in best:
                cand = part.cands.setdefault(span, _Cand())
                cand.routes[route] = max(cand.routes.get(route, 0), ROUTE_PASSAGE_WEIGHT)
                cand.pivots |= {f"mroute:{form}" for form in found}
            if best:
                return  # the first node with a form that occurs fills the part's share; the other nodes are not read

    def route_alignment(self) -> None:
        """The numbering "numbered X in other Bibles" of the passage a reference of the question is (TVTMS).

        `passages_in`, then `claims_from(passage, alignsTo)`: at most 2 queries and 1 fact per part, through the route
        allowance. The first reference that has an alignment gives the fact; the passage is the node of the fact.
        """
        read = lambda name, *args: self._route_query("alignment", ROUTE_ALIGNMENT_QUERIES, name, *args)
        # The `passage_range` lookups of `numbered_as` are uncounted by design: the design counts only the structure
        # reads. Their bound is in `numbered_as`: at most ALIGN_SCAN (4) subject lookups and ALIGN_REFS (2) reference ones.
        lookup = lambda name, *args: getattr(self.store, name)(*args)
        for first, last in self.pivots.references:
            found = numbered_as(first, last, read, lookup)
            if found is None:
                if self.cur.route_queries.get("alignment", 0) >= ROUTE_ALIGNMENT_QUERIES:
                    return
                continue
            links = [f"numbered {', '.join(found.references)} in other Bibles"]
            if self._route_fact(found.subject, "alignment", links, found.source):
                self.cur.facts[found.subject].label = span_ref(first, last)
            return

    @staticmethod
    def _coordinates(where: Location) -> str:
        return f"coordinates {where.latitude}, {where.longitude}"

    def _located(self, where: Location, mark: str) -> str:
        confidence = "" if where.confidence is None else f" (confidence {where.confidence:g})"
        return f"{mark}: {self._coordinates(where)}{confidence}"

    def _location_links(self, iri: str) -> tuple[list[str], str | None, str | None] | None:
        """The coordinates of a place and the source IRI, by the three cases in order; None when a query is refused."""
        read = lambda *args: self._route_query("location", ROUTE_LOCATION_QUERIES, *args)
        claims = read("claims_from", iri, [BO_NS + "hasLocation"], 2)
        if claims is None:
            return None
        for held in [c for c in claims if c.object][:1]:
            where = read("location", held.object)
            if where is None:
                return None
            if isinstance(where, Location):
                return [self._coordinates(where)], held.source, None
        tag = _unquoted(_tail(iri))
        found = read("locations_by_tag", tag, ROUTE_LOCATIONS) if tag else []
        if found is None:
            return None
        if found:
            source = self.store.location_source(found[0].iri)
            return [self._located(w, "other identification") for w in found], source.iri if source else None, None
        matched = read("place_match_locations", iri, ROUTE_LOCATIONS)
        if matched is None:
            return None
        if not isinstance(matched, PlaceMatches):  # the store failed: the note says so
            return [], None, None
        if matched.claims == 0:  # the one counted query found no claim of the local `place-match` source
            if not self.cur.place_match_told:
                self.cur.place_match_told = True
                self.note(f"routes {self.cur.item.id} place-match: skipped, 0 claims")
            return [], None, None
        if not matched.locations:
            return [], None, None
        source = self.store.location_source(matched.locations[0].iri)
        links = [self._located(w, "matched by the same name only") for w in matched.locations]
        return links, source.iri if source else None, matched.source

    def route_location(self) -> None:
        """The coordinates of a place: the TIPNR location, else the geocoded ones of its tag, else a place match.

        At most 3 store queries and 2 facts per part; the place match step reads only the local `place-match` source.
        """
        for iri in self._route_nodes(frozenset({"place"})):
            if self.cur.route_fact_count.get("location", 0) >= ROUTE_FACTS:
                return
            built = self._location_links(iri)
            if built is None:
                return
            links, source, also = built
            if self._route_fact(iri, "location", links, source) and also:
                found = self.store.source(also)  # the matched fact cites the place-match source as well
                fact = self.cur.facts[iri]
                if found and found.name not in (fact.source or ""):
                    fact.source = f"{fact.source}; {found.name}" if fact.source else found.name

    def model_routes(self) -> None:
        """Run the routes whose kinds fit the part, or that a `TBox` hint turned on; the fallback plan (no kind) runs none."""
        part = self.cur
        kind = part.item.kind
        if part.item.layer != "literal" or not kind:
            return
        self._describe_note()
        routes = [
            (self.route_tribe, "tribe", kind in _ROUTE_TRIBE_KINDS),
            (self.route_parents, "parents", kind == "person"),
            (self.route_passages, "passages", kind in _ROUTE_NODE_KINDS),
            (self.route_location, "location", kind == "place"),
            (self.route_alignment, "alignment", kind == "passage"),
        ]
        hinted = [name for _, name, fits in routes if name in part.hints and not fits]
        if hinted:
            self.note(f"tbox {part.item.id}: {', '.join(hinted)}")
        for run, name, fits in routes:
            if not (fits or name in part.hints or name in part.described):
                continue
            before = (part.route_queries.get(name, 0), part.route_fact_count.get(name, 0))
            run()
            made, facts = part.route_queries.get(name, 0) - before[0], part.route_fact_count.get(name, 0) - before[1]
            if made:
                self.note(
                    f"routes {part.item.id} {name}: {made} {'query' if made == 1 else 'queries'}, {facts} {'fact' if facts == 1 else 'facts'}"
                )

    @staticmethod
    def _fact_order(run: "_PartRun") -> list[str]:
        """The part's fact nodes: the route facts first (they answer "who" and "where"), then its topic facts."""
        first = [iri for iri in run.route_facts if iri in run.facts]
        return [*first, *(iri for iri in run.facts if iri not in first)]

    def _model_phase(self, taken: set[int]) -> tuple[tuple[Verse, ...], tuple[Fact, ...]]:
        self.session.max_verses += GATHER_PLAN_VERSES  # the 220 verses of an `ok` plan
        self.session.max_calls += GATHER_PLAN_READ_BUDGET  # its reads, on top of the 293 calls
        runs = [_PartRun(item) for item in self.plan.parts]
        for run in runs:
            self._run_part(run)
        literal = [r for r in runs if r.item.layer == "literal"]
        themes = [r for r in runs if r.item.layer != "literal"]
        room = max(min(GATHER_PLAN_VERSES, self.session.max_verses - len(taken)), 0)
        ranked = {id(r): self._ranked(r, taken) for r in runs}
        if len({o for r in runs for o in ranked[id(r)]}) > room:
            self.note(f"model verses: cap of {room} verse slots reached")
        kept = share_slots(
            [ranked[id(r)] for r in literal], [ranked[id(r)] for r in themes], room, GATHER_LITERAL_VERSES
        )
        chosen: dict[int, None] = {}
        owner: dict[int, _PartRun] = {}
        for run, picked in zip([*literal, *themes], kept, strict=True):
            for ordinal in picked:
                chosen[ordinal] = None
                owner[ordinal] = run
        texts = self.read_texts(chosen, model=True)
        routes: dict[int, list[str]] = {}
        for run in runs:
            mine = sorted(o for o in texts if owner.get(o) is run)
            routes |= self._route_lists(run.cands, mine, self._ordinals)
        verses = tuple(Verse(cite(o), o, texts[o], tuple(routes[o]), False, False, True) for o in sorted(texts))
        facts_kept = share_slots(
            [self._fact_order(r) for r in literal],
            [self._fact_order(r) for r in themes],
            GATHER_PLAN_FACTS,
            GATHER_LITERAL_FACTS,
        )
        facts = tuple(
            Fact(iri, f.label, f.kind, f.parent, f.source, tuple(f.links), tuple(f.marks), tuple(f.routes), True)
            for run, picked in zip([*literal, *themes], facts_kept, strict=True)
            for iri in picked
            for f in (run.facts[iri],)
        )
        return verses, facts

    def model_phase(self, taken: set[int]) -> tuple[tuple[Verse, ...], tuple[Fact, ...]]:
        """The plan verses and facts; none when the plan is not `ok` or the phase fails (a note)."""
        if not self.plan.active:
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
            verses,
            facts,
            tuple(self.notes),
            tuple(self.session.trace),
            counts,
            round_two,
            self.plan.active,
            tuple(self.subtopics.items()),
        )


class _PartItems(NamedTuple):
    """The cleaned items of one part, ready to search."""

    id: str
    layer: str  # `literal` or `underlying`
    names: tuple[str, ...] = ()
    phrases: tuple[str, ...] = ()
    topics: tuple[str, ...] = ()
    lone: bool = False  # the only part of the plan and literal: it takes the whole plan budget (design section 5)
    kind: str = ""  # the kind of a literal part (`person`, `place`, ...); empty for a theme and the fallback plan


class _PlanItems(NamedTuple):
    parts: tuple[_PartItems, ...] = ()  # literal parts first, then the themes, each in plan order
    active: bool = False  # the plan is `ok`: the plan phase runs and the caps are 220 verses and 92 facts


@dataclass
class _PartRun:
    """The state of one part of the plan phase: its own calls, seeds, facts, candidates and text hits."""

    item: _PartItems
    used: dict[str, int] = field(default_factory=dict)
    seeds: dict[str, _Seed] = field(default_factory=dict)
    facts: dict[str, _Fact] = field(default_factory=dict)
    cands: dict[tuple[int, int], _Cand] = field(default_factory=dict)
    hits: dict[str, list[int]] = field(default_factory=dict)  # phrase pivot -> its text hits, in order
    nodes: list[str] = field(default_factory=list)  # person, place and group nodes its name lookups found (routes)
    route_queries: dict[str, int] = field(default_factory=dict)  # store queries of each route (design section 5.1)
    route_facts: list[str] = field(default_factory=list)  # nodes with a route fact, in order: they rank first
    route_fact_count: dict[str, int] = field(default_factory=dict)  # route facts of each route
    place_match_told: bool = False  # the part's trace already says the place-match step was skipped
    hints: set[str] = field(default_factory=set)  # routes a `TBox` hit of the part's semantic searches turned on
    described: set[str] = field(default_factory=set)  # routes the nodes of its description hits turned on (no note)
    description_hits: list[str] = field(default_factory=list)  # description IRIs kept (at most 2): ids only, no text


_CAP_NAMES = {
    "search_text": "SEARCH_CALLS",
    "lookup_name": "LOOKUP_CALLS",
    "semantic_search": "SEMANTIC_CALLS",
    "node_passages": "PASSAGE_CALLS",
    "cross_references": "CROSS_CALLS",
}


def _part_cap(item: "_PartItems", tool: str) -> int:
    """The call cap of a tool for this part (read at call time); a lone literal part has the whole plan budget."""
    kind = "LONE" if item.lone else "LITERAL" if item.layer == "literal" else "THEME"
    return globals()[f"GATHER_{kind}_{_CAP_NAMES[tool]}"]


def _part_seeds(item: "_PartItems") -> int:
    return GATHER_LONE_SEEDS if item.lone else GATHER_LITERAL_SEEDS if item.layer == "literal" else GATHER_THEME_SEEDS


def _split(count: int, parts: int) -> list[int]:
    """`count` slots over `parts` parts: equal, the remainder one slot each in order."""
    return [count // parts + (1 if index < count % parts else 0) for index in range(parts)]


def share_slots(literal: list[list], themes: list[list], total: int, guaranteed: int) -> list[list]:
    """Choose from the ranked candidates of each part (literal parts first, then themes) within `total` slots.

    The literal parts own `guaranteed` slots (shared equally) and the themes the rest (`rest // t` each, the remainder
    one slot each in plan order); with no theme the literal parts own all of `total`. A candidate chosen by an earlier
    part is never chosen again. Slots the literal parts cannot fill go to the themes first, slots a theme cannot fill
    to the literal parts first; routes add candidates to a part's list and so only fill that part's share. Pure and
    deterministic; returns the chosen candidates per part, in the order of `literal + themes`.
    """
    if not literal:
        raise ValueError("share_slots needs at least one literal part")
    parts = [*literal, *themes]
    guaranteed = min(guaranteed, total)
    quota = (
        _split(total, len(literal))
        if not themes
        else _split(guaranteed, len(literal)) + _split(total - guaranteed, len(themes))
    )
    chosen: list[list] = [[] for _ in parts]
    taken: set = set()

    def take(index: int, room: int) -> int:
        made = 0
        for candidate in parts[index]:
            if made >= room:
                break
            if candidate not in taken:
                taken.add(candidate)
                chosen[index].append(candidate)
                made += 1
        return made

    for index, room in enumerate(quota):
        take(index, room)
    split = len(literal)
    free_literal = sum(quota[:split]) - sum(len(c) for c in chosen[:split])
    free_themes = sum(quota[split:]) - sum(len(c) for c in chosen[split:])
    for free, order in (
        (free_themes, [*range(split), *range(split, len(parts))]),  # a theme's free slots: the literal parts first
        (free_literal, [*range(split, len(parts)), *range(split)]),  # a literal part's free slots: the themes first
    ):
        for index in order:
            if free <= 0:
                break
            free -= take(index, free)
    return chosen


def kind_is_model(pivot: str) -> bool:
    return pivot.partition(":")[0] in _MODEL_KINDS


def _plan_items(found: Pivots, understanding, bible: Bible) -> _PlanItems:
    """The items of an `ok` plan that no code pivot already holds, reference-like ones dropped, per part.

    The plan returns no reference; an item that still reads as one is dropped here as well, so no verse ever enters
    because the model named it. A part's `text` and `reason` are never read. A saved understanding of WI-038 (no parts)
    is one literal part `L1`. Literal parts come first, then the themes, each in plan order.
    """
    if understanding is None or str(getattr(understanding, "status", "")) != "ok":
        return _PlanItems()
    books = default_books(bible)  # the book names of the local Bible file as well as the codes

    def clean(items, held: tuple[str, ...]) -> tuple[str, ...]:
        seen = {fold(h) for h in held}
        kept = []
        for item in items:
            if isinstance(item, str) and item.strip() and fold(item) not in seen and not parse_references(item, books):
                seen.add(fold(item))
                kept.append(item.strip())
        return tuple(kept)

    raw = getattr(understanding, "parts", ()) or (
        types.SimpleNamespace(
            id="L1",
            layer="literal",
            names=understanding.names,
            phrases=understanding.phrases,
            topics=understanding.topics,
        ),
    )
    parts = [
        _PartItems(
            part.id,
            "literal" if part.layer == "literal" else "underlying",
            clean(part.names, found.names),
            clean(part.phrases, found.windows + found.quotes + found.words + found.names),
            clean(part.topics, ()),
            kind=str(getattr(part, "kind", "") or "") if part.layer == "literal" else "",
        )
        for part in raw
    ]
    if len(parts) == 1 and parts[0].layer == "literal":
        parts[0] = parts[0]._replace(lone=True)
    parts.sort(key=lambda part: part.layer != "literal")  # stable: plan order inside each layer
    return _PlanItems(tuple(parts), True)


def gather(found: Pivots, session: Session, retriever, *, question: str = "", understanding=None) -> GatherResult:
    """Gather the evidence for the pivots (stage 2) and select and read it (stage 3).

    `session` comes from `gather_session`; `retriever` is the semantic retriever or None (a note, no crash); `question`
    is the text sent to the semantic search. The result is the same on every run for the same pivots, retriever output
    and index. `understanding` is an optional `Understanding` (`thinking_understand`); with none, or a status other than
    `ok`, the evidence is exactly today's. With an `ok` one the code evidence is the same and the model phase adds at most 20 verses and 6 facts of its own. Its names, phrases and topics become pivots of their own kinds with their
    own budgets in a model phase after round 2 (design section 15.14.3); the gather never makes the call. The 60,000-character limit of the evidence is not enforced here: TASK-144 (the evidence formatting) does.
    """
    return _Gather(found, session, retriever, question, understanding).run()
