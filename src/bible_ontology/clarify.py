"""The clarification call (TASK-169, design `grag-church.md` section 11): help the user focus the next question.

Call 3 of a question. It runs only when the gather is empty (the thinking call is then not made) or when a literal part
of the plan is marked `not-found` (an underlying theme that is not covered, a part marked `unknown`, a thinking error and
`--no-clarify` never send it). One request holds only the fixed prompt, the question, the part texts with their layer,
kind and coverage, the answer-language name and at most 12 graph topic labels with their kinds: no verse text, no IRI, no
fact line, no part reason, no fence token, no tool schema, and the key only as the transport argument (header). The reply
is validated strictly. Any failure, an invalid reply, `--no-clarify` or the cost guard gives the list code builds from the
same labels; `clarify` never raises and never blocks the answer. The trace row holds the status, counts and time, never
the prompt or the raw reply; the item texts are in the console form only, cut to 80 characters.
"""

import json
import time
import urllib.request
from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from bible_ontology.answer_labels import label, label_column
from bible_ontology.bible_text import USFM
from bible_ontology.cost_guard import CostBlocked
from bible_ontology.disambiguate import URL
from bible_ontology.grag_agent import _json_object, parse_references
from bible_ontology.thinking_answer import Transport
from bible_ontology.thinking_understand import BOOKS

CLARIFY_MODEL = "deepseek-flash"
CLARIFY_MAX_TOKENS = 600
CLARIFY_TIMEOUT = 30  # seconds; no retry
MAX_REPLY_CHARS = 20_000
MAX_LABELS = 12  # graph topic labels sent
MAX_LABEL_CHARS = 60
MAX_ITEMS = 4
MAX_QUESTION_CHARS = 140
MAX_TEXT_CHARS = 300  # characters of one part text or of the question sent
MAX_LANGUAGE_CHARS = 40
NEAR_LABELS = 3  # labels of a part in the code-built list
CONSOLE_CHARS = 80
FENCE_MARKS = ("<<<", ">>>")
ANSWERED = ("answer", "uncited")  # the stop reasons whose coverage is read


# Full book names in the two answer languages, in the order of `USFM`: a question to the user must never read as a Bible
# reference whatever Bible file is loaded (design 11.3), so these join the code tables and the Bible's own names.
_NAMES = (
    "Genesis|Génesis;Exodus|Éxodo;Leviticus|Levítico;Numbers|Números;Deuteronomy|Deuteronomio;Joshua|Josué;"
    "Judges|Jueces;Ruth|Rut;1 Samuel|1 Samuel;2 Samuel|2 Samuel;1 Kings|1 Reyes;2 Kings|2 Reyes;"
    "1 Chronicles|1 Crónicas;2 Chronicles|2 Crónicas;Ezra|Esdras;Nehemiah|Nehemías;Esther|Ester;Job;"
    "Psalms|Psalm|Salmos|Salmo;Proverbs|Proverbios;Ecclesiastes|Eclesiastés;Song of Solomon|Song of Songs|Cantares|"
    "Cantar de los Cantares;Isaiah|Isaías;Jeremiah|Jeremías;Lamentations|Lamentaciones;Ezekiel|Ezequiel;Daniel;"
    "Hosea|Oseas;Joel;Amos|Amós;Obadiah|Abdías;Jonah|Jonás;Micah|Miqueas;Nahum|Nahúm;Habakkuk|Habacuc;"
    "Zephaniah|Sofonías;Haggai|Hageo;Zechariah|Zacarías;Malachi|Malaquías;Matthew|Mateo;Mark|Marcos;Luke|Lucas;"
    "John|Juan;Acts|Hechos;Romans|Romanos;1 Corinthians|1 Corintios;2 Corinthians|2 Corintios;Galatians|Gálatas;"
    "Ephesians|Efesios;Philippians|Filipenses;Colossians|Colosenses;1 Thessalonians|1 Tesalonicenses;"
    "2 Thessalonians|2 Tesalonicenses;1 Timothy|1 Timoteo;2 Timothy|2 Timoteo;Titus|Tito;Philemon|Filemón;"
    "Hebrews|Hebreos;James|Santiago;1 Peter|1 Pedro;2 Peter|2 Pedro;1 John|1 Juan;2 John|2 Juan;3 John|3 Juan;"
    "Jude|Judas;Revelation|Apocalipsis"
)


def _reference_books() -> dict[str, int]:
    books = dict(BOOKS)
    for order, group in zip(USFM, _NAMES.split(";"), strict=True):
        books.update({name: order for name in group.split("|")})
    return books


REFERENCE_BOOKS = _reference_books()


@dataclass(frozen=True)
class TopicLabel:
    """A graph label and its kind: all the graph shows the model of a topic."""

    label: str
    kind: str


@dataclass(frozen=True)
class ClarifyItem:
    question: str
    focus: str = ""  # one of the labels given, or empty


@dataclass(frozen=True)
class Clarification:
    """The items to print and how they were made. `source` is `model` or `code`; `status` is `ok`, `fallback:<reason>`
    or `skipped:<reason>`. No reply text is kept."""

    items: tuple[ClarifyItem, ...] = ()
    status: str = "ok"
    source: str = "code"
    finish_reason: str | None = None
    cache_hit_tokens: int | None = None
    cache_miss_tokens: int | None = None
    completion_tokens: int | None = None
    elapsed: float = 0.0
    error_type: str | None = None  # the exception type name of a transport failure, nothing else

    def lines(self, column: str = "es") -> list[str]:
        """The `clarify` heading of the fixed table and the items; nothing without an item."""
        if not self.items:
            return []
        shown = [f"  - {i.question}" + (f" ({i.focus})" if i.focus else "") for i in self.items]
        return [label("clarify", column), *shown]

    def row(self, *, for_file: bool) -> dict:
        row = {
            "tool": "clarify",
            "model": CLARIFY_MODEL,
            "status": self.status,
            "finish_reason": self.finish_reason,
            "cache_hit_tokens": self.cache_hit_tokens,
            "cache_miss_tokens": self.cache_miss_tokens,
            "completion_tokens": self.completion_tokens,
            "elapsed_seconds": round(self.elapsed, 1),
            "count": len(self.items),
        }
        if self.error_type:
            row["error_type"] = self.error_type
        if not for_file:  # the console only: the item texts, cut
            row["items"] = [_cut(i.question + (f" [{i.focus}]" if i.focus else "")) for i in self.items]
        return row


def _cut(text: str) -> str:
    return text if len(text) <= CONSOLE_CHARS else text[:CONSOLE_CHARS] + "…"


def _flat(value: object, limit: int) -> str:
    """One short printable line without fence marks (a loop: removing a mark can join a new one)."""
    text = "".join(c if c.isprintable() else " " for c in str(value))
    while any(mark in text for mark in FENCE_MARKS):
        for mark in FENCE_MARKS:
            text = text.replace(mark, " ")
    return " ".join(text.split())[:limit].strip()


def build_system_prompt() -> str:
    """The fixed prompt of design section 11.2: no verse text, no question, no Bible reference."""
    return """\
A member of a church asked a question about the Bible and the knowledge graph has little or nothing for it. Help \
the person focus the next question. You do not answer it and you name no Bible reference. You get the question, its \
parts (each with a layer, a kind and what was found for it) and some graph topic labels with their kinds. Write at \
most 4 short questions to the person, in the answer language, that ask for a clearer person, place, group, event or \
passage to look up; each at most 140 characters. Where a question is about one of the given labels, put that label \
exactly as given in "focus"; otherwise "focus" is an empty string. Reply with one JSON object only: \
{"clarifications": [{"question": "...", "focus": "..."}]}. No other keys and no other text.
"""


def _part_lines(question: str, parts: Iterable, coverage: Mapping[str, str]) -> list[str]:
    lines = []
    for part in parts:
        pid = _flat(getattr(part, "id", ""), 8)
        kind = _flat(getattr(part, "kind", ""), 20)
        layer = _flat(getattr(part, "layer", ""), 12)
        text = _flat(getattr(part, "text", ""), MAX_TEXT_CHARS)
        found = _flat(coverage.get(str(getattr(part, "id", "")), "unknown"), 12)
        lines.append(f"{pid} ({layer}{', ' + kind if kind else ''}, {found}): {text}")
    return lines or [f"L1 (literal, not-found): {_flat(question, MAX_TEXT_CHARS)}"]


def usable_labels(labels: Iterable[TopicLabel], limit: int = MAX_LABELS) -> tuple[TopicLabel, ...]:
    """The first labels that are one printable line without fence marks, once each, with a kind."""
    seen: set[str] = set()
    kept: list[TopicLabel] = []
    for item in labels:
        text, kind = str(item.label).strip(), str(item.kind).strip()
        if not text or not kind or len(text) > MAX_LABEL_CHARS or not text.isprintable() or not kind.isprintable():
            continue
        if any(mark in text + kind for mark in FENCE_MARKS) or text.casefold() in seen:
            continue
        seen.add(text.casefold())
        kept.append(TopicLabel(text, kind))
        if len(kept) == limit:
            break
    return tuple(kept)


def build_request(
    question: str, language: str, parts: Iterable, coverage: Mapping[str, str], labels: Iterable[TopicLabel]
) -> dict:
    """The request of design section 11.2: thinking disabled, temperature 0, 600 tokens, JSON, no tools."""
    shown = usable_labels(labels)
    listing = "\n".join(f'- "{t.label}" ({t.kind})' for t in shown) or "(none)"
    user = (
        f"Answer language: {_flat(language, MAX_LANGUAGE_CHARS)}.\n"
        f"Question: {_flat(question, MAX_TEXT_CHARS)}\n\n"
        "Parts of the question (id, layer, kind, what was found):\n"
        + "\n".join(_part_lines(question, tuple(parts), coverage))
        + f"\n\nGraph topic labels (label, kind):\n{listing}"
    )
    return {
        "model": CLARIFY_MODEL,
        "messages": [{"role": "system", "content": build_system_prompt()}, {"role": "user", "content": user}],
        "thinking": {"type": "disabled"},
        "temperature": 0,
        "max_tokens": CLARIFY_MAX_TOKENS,
        "response_format": {"type": "json_object"},
    }


# urllib follows redirects here exactly as in `thinking_answer.urllib_transport` (same behaviour, not new).
def urllib_clarify_transport(request: dict, key: str) -> dict:
    """The real transport with the clarification timeout. Called only by the console, never by the tests."""
    http = urllib.request.Request(
        URL,
        data=json.dumps(request).encode(),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}"},
    )
    with urllib.request.urlopen(http, timeout=CLARIFY_TIMEOUT) as reply:
        return json.load(reply)


def _count(value: object) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


# ---- the code-built list (section 11.4) ----------------------------------------------------------------------------


def fallback_items(
    question: str, parts: Iterable, coverage: Mapping[str, str], labels: Iterable[TopicLabel], column: str = "es"
) -> tuple[ClarifyItem, ...]:
    """For each literal part not found: its text and "near it in the graph:" with at most 3 labels, else a fixed line."""
    parts = tuple(parts)
    if not any(str(getattr(p, "layer", "")) == "literal" for p in parts):
        # no plan, or a plan of themes only: the question stands for the one literal part, nothing found for it
        parts, coverage = (*parts, _Whole(question)), {**coverage, "L1": "not-found"}
    near = [f'"{t.label}"' for t in usable_labels(labels, NEAR_LABELS)]
    tail = f"{label('near', column)} {', '.join(near)}" if near else label("ask_for", column)
    built = []
    for part in parts:
        if str(getattr(part, "layer", "")) != "literal" or coverage.get(str(getattr(part, "id", ""))) != "not-found":
            continue
        built.append(ClarifyItem(f"{_flat(getattr(part, 'text', ''), MAX_TEXT_CHARS)} - {tail}"))
    return tuple(built)


@dataclass(frozen=True)
class _Whole:
    text: str
    id: str = "L1"
    layer: str = "literal"
    kind: str = ""


# ---- the reply (section 11.3) --------------------------------------------------------------------------------------


def validate(
    data: object, given: Iterable[TopicLabel], books: Mapping[str, int] | None = None
) -> tuple[tuple[ClarifyItem, ...], str]:
    """The items of a decoded reply and `ok`, or no item and the fallback reason (`keys`, `types` or `empty`)."""
    books = REFERENCE_BOOKS | dict(books or {})  # the full tables, whatever Bible was loaded
    if not isinstance(data, dict) or set(data) != {"clarifications"}:
        return (), "keys"
    raws = data["clarifications"]
    if not isinstance(raws, list) or not all(isinstance(raw, dict) for raw in raws):
        return (), "types"
    if any(set(raw) != {"question", "focus"} for raw in raws):
        return (), "keys"
    if any(not isinstance(raw["question"], str) or not isinstance(raw["focus"], str) for raw in raws):
        return (), "types"
    names = {t.label for t in given}
    kept: list[ClarifyItem] = []
    for raw in raws:
        if len(kept) == MAX_ITEMS:
            break  # past the cap: dropped in order, after the invalid ones
        text = raw["question"].strip()
        if not text or len(text) > MAX_QUESTION_CHARS or not text.isprintable():
            continue
        if any(mark in text for mark in FENCE_MARKS) or parse_references(text, books):
            continue
        focus = raw["focus"].strip()
        kept.append(ClarifyItem(text, focus if focus in names else ""))
    return (tuple(kept), "ok") if kept else ((), "empty")


def clarify(
    question: str,
    language: str,
    parts: Iterable,
    coverage: Mapping[str, str],
    labels: Iterable[TopicLabel],
    transport: Transport,
    key: str,
    books: Mapping[str, int] | None = None,
) -> Clarification:
    """One call and a strict validation. Never raises: any failure gives the code-built list with its reason."""
    started = time.monotonic()
    parts = tuple(parts)
    column = label_column(language)
    given = usable_labels(labels)

    def fallback(reason: str, **extra) -> Clarification:
        built = fallback_items(question, parts, coverage, given, column)
        return Clarification(built, f"fallback:{reason}", "code", elapsed=time.monotonic() - started, **extra)

    try:
        raw = transport(build_request(question, language, parts, coverage, given), key)
    except CostBlocked:
        return fallback("cost")
    except Exception as error:  # noqa: BLE001 - only the type name leaves, never the message
        return fallback("transport", error_type=type(error).__name__)
    try:
        choice = raw["choices"][0]
        finish = choice.get("finish_reason")
        content = choice["message"].get("content") or ""  # `reasoning_content` is never read
        usage = raw.get("usage")
        usage = usage if isinstance(usage, dict) else {}
        extra = {
            "finish_reason": finish if isinstance(finish, str) else None,
            "cache_hit_tokens": _count(usage.get("prompt_cache_hit_tokens")),
            "cache_miss_tokens": _count(usage.get("prompt_cache_miss_tokens")),
            "completion_tokens": _count(usage.get("completion_tokens")),
        }
        if not isinstance(content, str):
            return fallback("json", **extra)
    except Exception:  # noqa: BLE001 - a reply of an unexpected shape
        return fallback("json")
    if finish == "content_filter":
        return fallback("filtered", **extra)
    if finish != "stop":
        return fallback("length", **extra)
    content = content.replace(key, "***") if key else content
    if len(content) > MAX_REPLY_CHARS:
        return fallback("json", **extra)
    try:
        data = _json_object(content)
    except (ValueError, RecursionError):
        return fallback("json", **extra)
    items, status = validate(data, given, books)
    if status != "ok":
        return fallback(status, **extra)
    return Clarification(items, "ok", "model", elapsed=time.monotonic() - started, **extra)


# ---- when it runs (section 11.1) -----------------------------------------------------------------------------------


def _empty_gather(outcome: object) -> bool:
    evidence = outcome.evidence
    return evidence.fact_count == 0 and evidence.verse_count == 0


def should_clarify(outcome: object, parts: Iterable) -> bool:
    """An empty gather, or a literal part marked `not-found` in an answer. Never after a thinking error."""
    if outcome.stop_reason == "error":  # defence in depth: `ask` never calls this after an error
        return False
    if _empty_gather(outcome):
        return True
    if outcome.stop_reason not in ANSWERED:
        return False
    literal = {str(p.id) for p in parts if str(p.layer) == "literal"}
    return any(pid in literal and value == "not-found" for pid, value in outcome.coverage)


def part_coverage(outcome: object, parts: Iterable) -> dict[str, str]:
    """Part id to coverage; with an empty gather nothing was found for any part."""
    if _empty_gather(outcome):
        return {str(p.id): "not-found" for p in parts}
    return {str(pid): value for pid, value in outcome.coverage}


def topic_labels(related: object, evidence: object) -> tuple[TopicLabel, ...]:
    """The related topics first, then the labels of the facts the gather reached (never a verse run), once each."""
    found: list[TopicLabel] = [TopicLabel(t.label, t.kind) for t in getattr(related, "items", ())]
    found += [TopicLabel(c.label, c.kind) for c in getattr(evidence, "chunks", ()) if c.kind != "verse"]
    seen: set[str] = set()
    unique = []
    for item in found:
        if item.label.casefold() not in seen:
            seen.add(item.label.casefold())
            unique.append(item)
    return tuple(unique)


def run(
    question: str,
    language: str,
    parts: Iterable,
    outcome: object,
    related: object,
    transport: Transport,
    key: str,
    *,
    enabled: bool = True,
    books: Mapping[str, int] | None = None,
) -> Clarification | None:
    """None when the trigger does not hold; else the clarification (the code-built list under `--no-clarify`)."""
    parts = tuple(parts)
    if not should_clarify(outcome, parts):
        return None
    coverage = part_coverage(outcome, parts)
    found = topic_labels(related, outcome.evidence)
    if not enabled:
        built = fallback_items(question, parts, coverage, usable_labels(found), label_column(language))
        return Clarification(built, "skipped:no-clarify", "code")
    return clarify(question, language, parts, coverage, found, transport, key, books)
