"""The tool layer of the graph-navigating agent (FR-027, adr-038, WI-035, TASK-137).

`Session` holds the per-question guards (call budget, duplicate guard, verse ledger, token count, fence token and an
in-memory trace); `make_tools(session)` returns the eight tools as plain functions with docstrings and type hints.
No Strands import here: a later layer wraps these functions. Every tool returns a JSON-serialisable dict of at most
4,000 characters (a cut result carries `"truncated": true`) and reports a problem as `{"error": ..., "hint": ...}`;
only `BudgetError`, the hard stop, is raised.

Every call, a malformed one included, goes through `Session.call`: the duplicate check comes first (a repeat is
answered with an error and counted apart: never charged against the calls, and the eleventh raises), then the budget
check.
"""

import functools
import inspect
import json
import re
import secrets
from collections.abc import Callable, Iterable

from bible_ontology import text_search as text_search_module
from bible_ontology.bible_text import Bible, cite
from bible_ontology.grag_agent import BO_NS, ROUTE_PREDICATES, default_books, parse_references
from bible_ontology.graph_store import GraphStore, fold

_STOPWORD_TEXT = (
    "el la los las un una unos unas de del al y e o u a en con por para que se su sus es "
    "son fue lo le les mi tu me te no ni si como mas pero sin sobre entre este esta ese esa hay ser the and for with"
)
MAX_RESULT_CHARS = 4000
MAX_CALLS = 14  # tool calls per question
MAX_VERSES = 120  # verses read per question
MAX_INPUT_TOKENS = 60_000  # soft cap on the input tokens summed over the loop
PASSAGE_SCAN = 2000  # passages looked at for the outgoing side; a saturated scan sets truncated
FETCH = 50  # the most claims the store returns in one query
MAX_DUPLICATES = 10  # duplicate calls answered per question; the next one raises BudgetError
HARD_STOP_AFTER = 3  # calls past the budget that still get the budget error; the next one raises
DUPLICATE = {"error": "already called; use the earlier result"}
BUDGET = {"error": "budget exhausted; write the answer now"}
STOPWORDS = frozenset(_STOPWORD_TEXT.split())
PARENT = BO_NS + "parentTopic"
CHILD = BO_NS + "hasSubtopic"
CROSS = BO_NS + "crossReference"


class BudgetError(Exception):
    """The model went on calling tools after the budget error: stop the loop."""


def _tail(iri: str | None) -> str:
    return re.split(r"[/#]", iri.rstrip("/"))[-1] if iri else ""


def _kind(iri: str) -> str:
    rest = iri.split("/id/", 1)[1] if "/id/" in iri else ""
    return rest.split("/", 1)[0] if "/" in rest else "other"


def _error(message: str, hint: str = "") -> dict:
    return {"error": message, "hint": hint} if hint else {"error": message}


def _size(result) -> int:
    return len(json.dumps(result, ensure_ascii=False))


def _clamp(value, low: int, high: int, name: str):
    """The value kept between low and high; None when it is not a whole number."""
    if isinstance(value, bool) or not isinstance(value, int):
        return None, _error(f"{name} must be a whole number {low} to {high}")
    return max(low, min(high, value)), None


def _fit(result: dict, on_cut: Callable[[dict], None] | None = None) -> dict:
    """Cut the longest list of the result from its end until it serialises to 4,000 characters or less."""
    while _size(result) > MAX_RESULT_CHARS:
        lists = [(len(v), k) for k, v in result.items() if isinstance(v, list) and v]
        if not lists:
            return {"error": "the result is too large", "truncated": True}
        _, key = max(lists)
        result[key].pop()
        result["truncated"] = True
        if on_cut:
            on_cut(result)
    return result


def span_ref(first: int, last: int) -> str:
    """A reference text for an ordinal range, in a form the tools accept back: `GEN 1:2-3`, `GEN 3`."""
    if first == last:
        return cite(first)
    (book1, rest1), (book2, rest2) = divmod(first, 1_000_000), divmod(last, 1_000_000)
    (chapter1, verse1), (chapter2, verse2) = divmod(rest1, 1000), divmod(rest2, 1000)
    start = cite(first)
    if book1 != book2:
        return f"{start} - {cite(last)}"
    name = start.split(" ")[0]
    if verse1 == 1 and verse2 == 999:
        return f"{name} {chapter1}" if chapter1 == chapter2 else f"{name} {chapter1}-{chapter2}"
    if chapter1 == chapter2:
        return f"{start}-{verse2}"
    return f"{start}-{chapter2}:{verse2}"


def _normalise(value):
    if isinstance(value, str):
        return " ".join(value.split()).casefold()
    if isinstance(value, (list, tuple)):
        items = [_normalise(v) for v in value]
        return sorted(items, key=str)
    return value


class Session:
    """The guards and the record of one question."""

    def __init__(
        self,
        store: GraphStore,
        bible: Bible,
        retriever,
        *,
        max_calls: int = MAX_CALLS,
        max_verses: int = MAX_VERSES,
        max_input_tokens: int = MAX_INPUT_TOKENS,
    ) -> None:
        self.store = store
        self.bible = bible
        self._retriever = retriever
        self.max_calls = max_calls
        self.max_verses = max_verses
        self.max_input_tokens = max_input_tokens
        self.books = default_books(bible)
        self.token = secrets.token_hex(8)
        self.calls = 0
        self.duplicates = 0
        self.input_tokens = 0
        self.read_references: list[str] = []
        self._read: set[str] = set()
        self._seen: set[str] = set()
        self._past_budget = 0
        self.trace: list[dict] = []

    @property
    def verses_read(self) -> int:
        return len(self._read)

    @property
    def token_cap_reached(self) -> bool:
        return self.input_tokens >= self.max_input_tokens

    def add_usage(self, tokens: int | None, chars: int = 0) -> None:
        """Count the input of one model turn: the usage the model reported, else the characters sent divided by 4."""
        self.input_tokens += tokens if tokens is not None else chars // 4

    def fence(self, text: str) -> str:
        """Wrap data for the model; the token is removed from the data first so no text can close the block."""
        while self.token in text:  # one pass can join the pieces around a cut into the token again
            text = text.replace(self.token, "")
        return f"<<<DATA-{self.token}\n{text}\nDATA-{self.token}>>>"

    def add_verses(self, references: Iterable[str]) -> None:
        for reference in references:
            if reference not in self._read:
                self._read.add(reference)
                self.read_references.append(reference)

    def _record(self, tool: str, arguments: dict, result: dict, references: list[str]) -> None:
        hits = sum(len(v) for v in result.values() if isinstance(v, list))
        self.trace.append(
            {
                "tool": tool,
                "arguments": json.loads(json.dumps(arguments, default=str)),
                "references": list(references),
                "result_chars": _size(result),
                "hits": hits,
            }
        )

    def call(self, tool: str, arguments: dict, run: Callable[[], tuple[dict, list[str]]]) -> dict:
        """Run one tool call through the duplicate guard, then the budget, and the trace; a repeat is never charged."""
        key = json.dumps([tool, {k: _normalise(v) for k, v in arguments.items()}], sort_keys=True, default=str)
        if key in self._seen:  # a counter, not a trace row, so a looping caller cannot grow the trace
            self.duplicates += 1
            if self.duplicates > MAX_DUPLICATES:
                raise BudgetError(f"{self.duplicates} duplicate tool calls")
            return dict(DUPLICATE)
        if self.calls >= self.max_calls:
            self._past_budget += 1
            if self._past_budget > HARD_STOP_AFTER:
                raise BudgetError(f"{self._past_budget} tool calls past the budget of {self.max_calls}")
            self._record(tool, arguments, BUDGET, [])
            return dict(BUDGET)
        self._seen.add(key)
        self.calls += 1
        try:
            result, references = run()
            result = _fit(result)
        except Exception as error:  # noqa: BLE001 - a tool never raises into the model loop
            result, references = _error(f"{tool} failed: {type(error).__name__}", "check the arguments"), []
        self._record(tool, arguments, result, references)
        return result

    def span(self, reference) -> tuple[int, int] | dict:
        """The ordinal range of one reference, or the error dict (none found, or several)."""
        spans = parse_references(reference, self.books) if isinstance(reference, str) and reference.strip() else []
        if len(spans) > 1:
            return _error("give one reference per call", "call the tool once for each reference")
        return spans[0] if spans else _error(*BAD_REFERENCE)

    def passage_ref(self, passage: str | None) -> str:
        span = self.store.passage_range(passage) if passage else None
        return span_ref(*span) if span else _tail(passage)


def _words(text: str) -> list[str]:
    """The words of a name query without Spanish stopwords and words shorter than 3 characters."""
    return [w for w in re.findall(r"[^\W_]+", str(text)) if len(w) >= 3 and fold(w) not in STOPWORDS]


BAD_REFERENCE = ("not a reference", "write BOOK C:V, BOOK C:V-V or BOOK C:V-C:V, e.g. LUK 23:43 or Lucas 23:43")
NEEDS_IRI = ("an iri is needed", "take the iri from lookup_name, semantic_search or topics_for_passage")


def make_tools(session: Session) -> dict[str, Callable]:
    """The eight tools bound to the session, by name."""
    store, bible = session.store, session.bible

    def guarded(function: Callable) -> Callable:
        signature = inspect.signature(function)

        @functools.wraps(function)
        def wrapper(*args, **kwargs):
            try:
                bound = signature.bind(*args, **kwargs)
            except TypeError as error:
                # a malformed call still counts toward the budget and the hard stop, and is traced
                raw = {"args": list(args), **kwargs}
                problem = _error(f"bad arguments: {error}", f"see the parameters of {function.__name__}")
                return session.call(function.__name__, raw, lambda: (problem, []))
            bound.apply_defaults()
            arguments = dict(bound.arguments)
            return session.call(function.__name__, arguments, lambda: function(**arguments))

        wrapper.__annotations__ = {**function.__annotations__, "return": dict}
        wrapper.__signature__ = signature.replace(return_annotation=dict)  # type: ignore[attr-defined]
        return wrapper

    def node_error(iri) -> dict | None:
        return None if isinstance(iri, str) and iri.strip() else _error(*NEEDS_IRI)

    @guarded
    def lookup_name(text: str, kinds: list[str] | None = None, limit: int = 10) -> tuple[dict, list[str]]:
        """Find graph nodes by name or topic words (English labels, accents and case ignored).

        Spanish stopwords and words shorter than 3 characters are dropped first. Returns up to 10 nodes
        `{iri, label, kind, name_matches}`; `kinds` keeps person, place, group, topic or searchtopic.
        """
        words = _words(text) if isinstance(text, str) else []
        if not words:
            return _error("the text has no usable word", "use a name or topic word of 3 or more letters"), []
        cap, problem = _clamp(limit, 1, 10, "limit")
        if problem:
            return problem, []
        found: dict[str, object] = {}
        for needle in [" ".join(words)] + words if len(words) > 1 else words:
            for match in store.find_labels(needle, kinds, cap + 1):
                found.setdefault(match.iri, match)
            if len(found) > cap:
                break
        rows = []
        for match in list(found.values())[:cap]:
            others = []
            for item in store.name_matches(match.iri)[:5]:
                other = item.target if item.subject == match.iri else item.subject
                others.append(
                    {
                        "other": other,
                        "other_label": store.label(other),
                        "ambiguous": item.ambiguous,
                        "method": _tail(item.method),
                        "candidate_count": item.candidate_count,
                    }
                )
            rows.append({"iri": match.iri, "label": match.label, "kind": match.kind, "name_matches": others})
        result: dict = {"nodes": rows}
        if len(found) > cap:
            result["truncated"] = True
        return result, []

    @guarded
    def describe_node(iri: str) -> tuple[dict, list[str]]:
        """Describe one node: label, kind, parent topic, sub-topics and its links (up to 30 children and 30 edges)."""
        if problem := node_error(iri):
            return problem, []
        label = store.label(iri)
        skip = {PARENT, CHILD}
        edges = store.neighbours(iri, store.chainable() - skip)
        parents = store.neighbours(iri, [PARENT])
        children = store.neighbours(iri, [CHILD])
        if label is None and not (edges or parents or children):
            return _error("unknown node", "find the iri with lookup_name"), []
        result: dict = {
            "label": label,
            "kind": _kind(iri),
            "parent_topic": {"iri": parents[0].object, "label": store.label(parents[0].object)} if parents else None,
            "children": [{"iri": c.object, "label": store.label(c.object)} for c in children[:30]],
            "edges": [
                {"predicate": _tail(e.predicate), "object": e.object, "label": store.label(e.object)}
                for e in edges[:30]
            ],
        }
        if len(children) > 30 or len(edges) > 30:
            result["truncated"] = True
        return result, []

    @guarded
    def node_passages(iri: str, limit: int = 15) -> tuple[dict, list[str]]:
        """List the passages behind a topic or person: reference, predicate, score, votes, source and licence."""
        if problem := node_error(iri):
            return problem, []
        cap, problem = _clamp(limit, 1, 15, "limit")
        if problem:
            return problem, []
        claims = store.claims_from(iri, ROUTE_PREDICATES, 500)
        if not claims and store.label(iri) is None:
            return _error("unknown node", "find the iri with lookup_name"), []
        rows, seen = [], set()
        ranked = sorted(claims, key=lambda c: (c.score is None, -(c.score or 0), -(c.votes or 0), c.iri))
        for claim in ranked:
            reference = session.passage_ref(claim.object)
            if (reference, claim.predicate) in seen:
                continue
            seen.add((reference, claim.predicate))
            source = store.source(claim.source) if claim.source else None
            rows.append(
                {
                    "reference": reference,
                    "predicate": _tail(claim.predicate),
                    "score": claim.score,
                    "votes": claim.votes,
                    "source": source.name if source else None,
                    "licence": source.licence if source else None,
                }
            )
        result: dict = {"passages": rows[:cap]}
        if len(rows) > cap:
            result["truncated"] = True
        return result, [r["reference"] for r in result["passages"]]

    @guarded
    def topics_for_passage(reference: str) -> tuple[dict, list[str]]:
        """List the topics, people and places whose claims point at a passage that overlaps the reference (up to 20)."""
        span = session.span(reference)
        if isinstance(span, dict):
            return span, []
        claims = store.claims_to_range(*span, ROUTE_PREDICATES, FETCH)
        rows, seen = [], set()
        for claim in claims:
            if (claim.subject, claim.predicate) in seen:
                continue
            seen.add((claim.subject, claim.predicate))
            parents = store.neighbours(claim.subject, [PARENT])
            rows.append(
                {
                    "iri": claim.subject,
                    "label": store.label(claim.subject) or _tail(claim.subject),
                    "parent_label": store.label(parents[0].object) if parents else None,
                    "predicate": _tail(claim.predicate),
                }
            )
        result: dict = {"topics": rows[:20]}
        if len(rows) > 20 or len(claims) >= FETCH:  # a saturated fetch may hide more rows
            result["truncated"] = True
        return result, []

    @guarded
    def cross_references(reference: str, limit: int = 10) -> tuple[dict, list[str]]:
        """List cross-references into and out of the reference, most votes first (up to 10): `{from, to, votes, direction}`, direction outgoing, incoming or both."""
        span = session.span(reference)
        if isinstance(span, dict):
            return span, []
        cap, problem = _clamp(limit, 1, 10, "limit")
        if problem:
            return problem, []
        rows: dict[tuple[str, str], dict] = {}
        cut = False

        def add(start: str, end: str, votes: int | None, direction: str) -> None:
            row = rows.setdefault((start, end), {"from": start, "to": end, "votes": votes or 0, "direction": direction})
            row["votes"] = max(row["votes"], votes or 0)
            if row["direction"] != direction:  # the same arc seen from both ends inside the reference
                row["direction"] = "both"

        scanned = store.passages_in(*span, PASSAGE_SCAN)
        cut = len(scanned) >= PASSAGE_SCAN
        for passage in scanned:  # outgoing: claims from a passage inside the reference
            bounds = store.passage_range(passage)
            if bounds is None or bounds[0] < span[0] or bounds[1] > span[1]:
                continue
            claims = store.claims_from(passage, [CROSS], 500)
            cut = cut or len(claims) >= 500
            for claim in claims:
                add(span_ref(*bounds), session.passage_ref(claim.object), claim.votes, "outgoing")
        incoming = store.claims_to_object(*span, [CROSS], FETCH, inside=True)
        cut = cut or len(incoming) >= FETCH
        for claim in incoming:
            add(session.passage_ref(claim.subject), session.passage_ref(claim.object), claim.votes, "incoming")
        ordered = sorted(rows.values(), key=lambda r: (-r["votes"], r["from"], r["to"], r["direction"]))
        result: dict = {"references": ordered[:cap]}
        if len(ordered) > cap or cut:
            result["truncated"] = True
        return result, sorted({r["from"] if r["direction"] == "incoming" else r["to"] for r in result["references"]})

    @guarded
    def read_verses(reference: str) -> tuple[dict, list[str]]:
        """Read the verse text of a reference (30 verses per call, 120 per question); the only way text is read."""
        span = session.span(reference)
        if isinstance(span, dict):
            return span, []
        found = bible.range(*span, limit=31)
        if not found:
            return _error("no verse in the Bible for that reference", "check the book, chapter and verse"), []
        shown = found[:30]
        result: dict = {"verses": [{"reference": cite(o), "text": text} for o, text in shown]}
        while _size(result) > MAX_RESULT_CHARS and len(result["verses"]) > 1:
            result["verses"].pop()
        if _size(result) > MAX_RESULT_CHARS:  # one verse alone does not fit: it was not shown, so it is not read
            return _error(
                f"{cite(shown[0][0])} is too long to show in one result", "read a neighbouring verse or search_text"
            ), []
        shown = shown[: len(result["verses"])]
        if len(shown) < len(found):
            result["truncated"] = True
            result["next"] = cite(found[len(shown)][0])
        references = [cite(o) for o, _ in shown]
        new = [r for r in references if r not in session._read]
        if session.verses_read + len(new) > session.max_verses:
            left = session.max_verses - session.verses_read
            return _error(
                f"verse cap reached: {session.verses_read} of {session.max_verses} verses read, {left} left",
                "write the answer from the verses already read",
            ), []
        session.add_verses(references)
        return result, references

    @guarded
    def search_text(
        query: str, book_from: str | None = None, book_to: str | None = None, limit: int = 20
    ) -> tuple[dict, list[str]]:
        """Find a word, phrase or number in the Spanish verse text (accents, brackets and number words handled).

        `book_from` and `book_to` are USFM codes (GEN, JHN). Returns up to 20 hits `{reference, snippet}`.
        Hits are not read verses: call read_verses before citing one.
        """
        result = text_search_module.search_text(bible, query, book_from=book_from, book_to=book_to, limit=limit)
        if "error" in result:
            return _error(result["error"], "give a word, a phrase or a number and USFM book codes"), []
        return result, [h["reference"] for h in result["hits"]]

    @guarded
    def semantic_search(query: str, top: int = 5) -> tuple[dict, list[str]]:
        """Find descriptions, topics and search topics close in meaning to the query: `{class: [{iri, text, score}]}`."""
        if not isinstance(query, str) or not query.strip():
            return _error("the query is empty", "give a few words"), []
        if session._retriever is None:
            return _error("semantic search is not available", "use lookup_name and search_text"), []
        count, problem = _clamp(top, 1, 5, "top")
        if problem:
            return problem, []
        try:
            hits = session._retriever.search(query, count)
        except Exception as error:  # noqa: BLE001 - the retriever may fail in many ways; the model gets a message
            return _error(f"semantic search failed: {type(error).__name__}", "use lookup_name and search_text"), []
        return {
            name: [{"iri": h.iri, "text": h.text[:300], "score": round(h.score, 4)} for h in rows[:count]]
            for name, rows in hits.items()
        }, []

    return {
        function.__name__: function
        for function in (
            lookup_name,
            describe_node,
            node_passages,
            topics_for_passage,
            cross_references,
            read_verses,
            search_text,
            semantic_search,
        )
    }
