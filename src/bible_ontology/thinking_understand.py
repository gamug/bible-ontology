"""The understanding call before the gather (TASK-154, design section 15): what the question is about.

One small request that holds only the fixed prompt and the question text, sent through the injected transport of
`thinking_answer`. The reply is validated strictly and reduced to an immutable `Understanding`; every failure gives a
named fallback reason and `understand` never raises. No network of its own and no wiring into the gather here. The key
is an argument of the transport (header only); an error is reduced to its type name.
"""

import json
import time
import urllib.request
from collections.abc import Mapping
from dataclasses import dataclass, replace

from bible_ontology.bible_text import USFM
from bible_ontology.disambiguate import URL
from bible_ontology.grag_agent import SPANISH_ABBREVIATIONS, _json_object, parse_references
from bible_ontology.thinking_answer import Transport

UNDERSTAND_MODEL = "deepseek-flash"  # not THINKING_MODEL: the two may diverge
UNDERSTAND_MAX_TOKENS = 800
UNDERSTAND_TIMEOUT = 30  # seconds; no retry
MAX_ITEMS = 6
MAX_REPLY_CHARS = 20_000  # a valid reply is under about 600 tokens
MAX_ITEM_CHARS = 60
MAX_PHRASE_WORDS = 4
KEYS = ("about", "names", "topics", "phrases")
ABOUT_VALUES = frozenset({"person", "place", "group", "topic", "event", "number", "passage"})
_CODES = {code: order for order, code in USFM.items()}


def _books() -> dict[str, int]:
    """The USFM codes and the usual Spanish abbreviations; the caller may pass the Bible file's names as well."""
    books = {code.lower(): order for code, order in _CODES.items()}
    for code, names in SPANISH_ABBREVIATIONS.items():
        books.update({name.lower(): _CODES[code] for name in names})
    return books


BOOKS = _books()


@dataclass(frozen=True)
class Understanding:
    """The validated items and how the call went. No reply text is kept; `status` is `ok` or `fallback:<reason>`."""

    about: tuple[str, ...] = ()
    names: tuple[str, ...] = ()
    topics: tuple[str, ...] = ()
    phrases: tuple[str, ...] = ()
    status: str = "ok"
    finish_reason: str | None = None
    cache_hit_tokens: int | None = None
    cache_miss_tokens: int | None = None
    completion_tokens: int | None = None
    elapsed: float = 0.0
    error_type: str | None = None  # the exception type name of a transport failure, nothing else


def build_system_prompt() -> str:
    """The fixed prompt of design section 15.3: no verse text, no question, no Bible reference."""
    return """\
You read one question about the Bible, in Spanish or another language, and say what it is about so that a search \
can find the passages and the knowledge-graph nodes it needs. You do not answer it and you name no Bible reference. \
Reply with one JSON object only, with exactly these keys, each a list of strings (an empty list when there is \
nothing):
"about": what the question is mainly about, from this set only: "person", "place", "group", "topic", "event", \
"number", "passage";
"names": people, places or groups the question names or clearly refers to without naming them, each once in the form \
a Spanish Bible uses and once in English (for example "Jacobo" and "James");
"topics": short topic phrases in English, as a topical index of the Bible would head them, including the doctrine or \
theme the question is about;
"phrases": words or short phrases of at most four words that the verses about it are likely to contain in a Spanish \
Bible: other verb forms, synonyms and set phrases of the question's key words.
At most 6 items in each list, each item at most 60 characters. No other keys and no other text.
"""


def build_request(question: str) -> dict:
    """The request: the fixed prompt and the question as typed; thinking off, temperature 0, JSON, no tools."""
    return {
        "model": UNDERSTAND_MODEL,
        "messages": [
            {"role": "system", "content": build_system_prompt()},
            {"role": "user", "content": question},
        ],
        "thinking": {"type": "disabled"},
        "temperature": 0,
        "max_tokens": UNDERSTAND_MAX_TOKENS,
        "response_format": {"type": "json_object"},
    }


# urllib follows redirects here exactly as in the existing `thinking_answer.urllib_transport` (same behaviour, not new).
def urllib_understand_transport(request: dict, key: str) -> dict:
    """The real transport with the short timeout of section 15.4. Called only by the console, never by the tests."""
    http = urllib.request.Request(
        URL,
        data=json.dumps(request).encode(),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}"},
    )
    with urllib.request.urlopen(http, timeout=UNDERSTAND_TIMEOUT) as reply:
        return json.load(reply)


def _count(value: object) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _valid_item(item: str, books: Mapping[str, int], *, phrase: bool) -> bool:
    if not item or len(item) > MAX_ITEM_CHARS or not item.isprintable():
        return False  # empty, too long, a line break or a control character
    if "<<<" in item or ">>>" in item:
        return False
    if phrase and len(item.split()) > MAX_PHRASE_WORDS:
        return False
    return not parse_references(item, books)  # the reply carries no reference


def _items(values: list[str], books: Mapping[str, int], *, phrase: bool = False) -> tuple[str, ...]:
    kept = (value.strip() for value in values[:MAX_ITEMS])
    return tuple(item for item in kept if _valid_item(item, books, phrase=phrase))


def validate_items(data: object, books: Mapping[str, int] | None = None) -> Understanding:
    """The item rules of section 15.3 on a decoded JSON object: the four keys, lists of strings, the item rules.

    Shared by `understand` and the offline replay. `status` is `ok` or `fallback:keys`, `fallback:types` or
    `fallback:empty`; a fallback holds no item. It never raises.
    """
    if not isinstance(data, dict) or set(data) != set(KEYS):
        return Understanding(status="fallback:keys")
    if any(not isinstance(data[k], list) or not all(isinstance(i, str) for i in data[k]) for k in KEYS):
        return Understanding(status="fallback:types")
    about = tuple(v for v in (i.strip() for i in data["about"][:MAX_ITEMS]) if v in ABOUT_VALUES)
    names, topics, phrases = (
        _items(data[k], books if books is not None else BOOKS, phrase=k == "phrases") for k in KEYS[1:]
    )
    if not (about or names or topics or phrases):
        return Understanding(status="fallback:empty")
    return Understanding(about, names, topics, phrases, "ok")


def understand(question: str, transport: Transport, key: str, books: Mapping[str, int] | None = None) -> Understanding:
    """One call and a strict validation. Never raises: any failure is `fallback:<reason>` with empty items."""
    started = time.monotonic()

    def fallback(reason: str, **extra) -> Understanding:
        return Understanding(status=f"fallback:{reason}", elapsed=time.monotonic() - started, **extra)

    if not isinstance(question, str) or not question.strip():
        return fallback("question")  # an empty question makes no call
    try:
        raw = transport(build_request(question), key)
    except Exception as error:  # noqa: BLE001 - only the type name leaves, never the message
        return fallback("transport", error_type=type(error).__name__)
    try:
        choice = raw["choices"][0]
        finish = choice.get("finish_reason")
        content = choice["message"].get("content") or ""
        usage = raw.get("usage")
        usage = usage if isinstance(usage, dict) else {}
        counts = {
            "cache_hit_tokens": _count(usage.get("prompt_cache_hit_tokens")),
            "cache_miss_tokens": _count(usage.get("prompt_cache_miss_tokens")),
            "completion_tokens": _count(usage.get("completion_tokens")),
        }
        finish = finish if isinstance(finish, str) else None
        extra = {"finish_reason": finish, **counts}
        if not isinstance(content, str):
            return fallback("json", **extra)
    except Exception:  # noqa: BLE001 - a reply of an unexpected shape
        return fallback("json")
    if finish == "content_filter":
        return fallback("filtered", **extra)
    if finish != "stop":
        return fallback("length", **extra)  # length and any unknown finish reason: not an answer
    if len(content) > MAX_REPLY_CHARS:
        return fallback("json", **extra)
    try:
        data = _json_object(content)
    except (ValueError, RecursionError):
        return fallback("json", **extra)
    checked = validate_items(data, books)
    if checked.status != "ok":
        return fallback(checked.status.removeprefix("fallback:"), **extra)
    return replace(checked, elapsed=time.monotonic() - started, **extra)
