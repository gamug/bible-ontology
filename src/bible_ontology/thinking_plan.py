"""The plan call before the gather (TASK-163, design `grag-church.md` section 4): what the question asks and means.

One request that holds only the fixed prompt and the question text, sent through the injected transport of
`thinking_answer`. The reply is validated strictly and reduced to an immutable `Plan` of literal parts and underlying
themes; every failure gives a named fallback reason and `plan` never raises. The fallback plan is one literal part equal
to the question, with an empty kind and no item, so the gather is exactly the code gather. No network of its own and no
wiring into the gather here: the gather reads the plan through the same four tuples and status the understanding had
(`about`, `names`, `topics`, `phrases`), so a part's `text` and `reason` are never searched. The `reasoning_content` of
the reply is never read, so it cannot be printed, stored or traced. The key is an argument of the transport (header
only); an error is reduced to its type name.
"""

import json
import time
import urllib.request
from collections.abc import Mapping
from dataclasses import dataclass, replace

from bible_ontology.disambiguate import URL
from bible_ontology.grag_agent import _json_object, parse_references
from bible_ontology.thinking_answer import Transport
from bible_ontology.thinking_understand import BOOKS, MAX_PHRASE_WORDS

PLAN_MODEL = "deepseek-flash"
PLAN_THINKING = True  # the constant switch for the comparison run: False is option A of section 4.6
PLAN_MAX_TOKENS = 8_000  # thinking enabled (option B)
PLAN_MAX_TOKENS_OFF = 2_000  # thinking disabled (option A)
PLAN_TIMEOUT = 180  # seconds; no retry (the reasoning of a high effort call takes longer than the old 30)
MAX_REPLY_CHARS = 20_000
MAX_LITERAL = 2
MAX_THEMES = 3
MAX_ITEMS = 4
MAX_ITEM_CHARS = 60
MAX_TEXT_CHARS = 120
MAX_REASON_CHARS = 160
PART_KEYS = frozenset({"id", "layer", "text", "kind", "reason", "names", "topics", "phrases"})
LITERAL_KINDS = frozenset({"person", "place", "group", "topic", "event", "number", "passage"})
UNDERLYING_KINDS = frozenset({"theological", "moral", "narrative"})
LITERAL_IDS = tuple(f"L{n}" for n in range(1, MAX_LITERAL + 1))
THEME_IDS = tuple(f"T{n}" for n in range(1, MAX_THEMES + 1))
FENCE_MARKS = ("<<<", ">>>")
__all__ = ["BOOKS", "Plan", "PlanPart", "build_request", "fallback_plan", "plan", "validate_plan"]


@dataclass(frozen=True)
class PlanPart:
    """One validated part. `text` and `reason` are shown and traced, never searched; the three tuples are searched."""

    id: str
    layer: str
    text: str
    kind: str = ""
    reason: str = ""
    names: tuple[str, ...] = ()
    topics: tuple[str, ...] = ()
    phrases: tuple[str, ...] = ()


@dataclass(frozen=True)
class Plan:
    """The validated parts and how the call went. No reply text is kept; `status` is `ok` or `fallback:<reason>`."""

    parts: tuple[PlanPart, ...] = ()
    status: str = "ok"
    finish_reason: str | None = None
    cache_hit_tokens: int | None = None
    cache_miss_tokens: int | None = None
    completion_tokens: int | None = None
    elapsed: float = 0.0
    error_type: str | None = None  # the exception type name of a transport failure, nothing else

    @property
    def about(self) -> tuple[str, ...]:
        """The literal kinds, once each: what the old understanding called `about`."""
        return tuple(dict.fromkeys(p.kind for p in self.parts if p.layer == "literal" and p.kind))

    def _union(self, key: str) -> tuple[str, ...]:
        return tuple(dict.fromkeys(item for p in self.parts for item in getattr(p, key)))

    @property
    def names(self) -> tuple[str, ...]:
        return self._union("names")

    @property
    def topics(self) -> tuple[str, ...]:
        return self._union("topics")

    @property
    def phrases(self) -> tuple[str, ...]:
        return self._union("phrases")


def fallback_plan(question: str, reason: str, **extra) -> Plan:
    """One literal part equal to the question, an empty kind, no item and no theme (section 4.5)."""
    return Plan(
        (PlanPart("L1", "literal", question if isinstance(question, str) else ""),), f"fallback:{reason}", **extra
    )


def build_system_prompt() -> str:
    """The fixed prompt of design section 4.3: no verse text, no question, no Bible reference."""
    return """\
You read one question about the Bible, asked by a member of a church, and interpret it as a pastor would, so that a \
search can find the passages and knowledge-graph nodes it needs. You do not answer it and you name no Bible \
reference. Return first what the question literally asks (1 or 2 literal parts), then the underlying themes it \
carries without naming them: theological (sin, judgment, grace, repentance), moral (responsibility, obedience, the \
harm done to others) or narrative (what the story shows about God and people). Add an underlying theme only when the \
question clearly carries it, at most 3, and give the reason in one sentence. Reply with one JSON object only: \
{"parts": [...]}; each part has exactly the keys "id" ("L1", "L2" for literal parts, "T1" to "T3" for themes), \
"layer" ("literal" or "underlying"), "text" (at most 120 characters, in the language of the question), "kind" \
(literal: person, place, group, topic, event, number, passage; underlying: theological, moral, narrative), "reason" \
(underlying only, at most 160 characters; empty for a literal part), "names" (each in the form a Spanish Bible uses \
and in English), "topics" (English topic phrases as a topical index would head them), "phrases" (Spanish word forms \
the verses are likely to contain, at most 4 words each). At most 4 items in each list, each at most 60 characters. \
No other keys and no other text.
"""


def plan_max_tokens() -> int:
    """The output cap of the current switch: option B (thinking enabled) or option A (disabled)."""
    return PLAN_MAX_TOKENS if PLAN_THINKING else PLAN_MAX_TOKENS_OFF


def build_request(question: str) -> dict:
    """The request: the fixed prompt and the question as typed, JSON, no tools; thinking per `PLAN_THINKING`."""
    request: dict = {
        "model": PLAN_MODEL,
        "messages": [
            {"role": "system", "content": build_system_prompt()},
            {"role": "user", "content": question},
        ],
    }
    if PLAN_THINKING:
        request |= {"thinking": {"type": "enabled"}, "reasoning_effort": "high"}
    else:
        request |= {"thinking": {"type": "disabled"}, "temperature": 0}
    request["max_tokens"] = plan_max_tokens()
    request["response_format"] = {"type": "json_object"}
    return request


# urllib follows redirects here exactly as in the existing `thinking_answer.urllib_transport` (same behaviour, not new).
def urllib_plan_transport(request: dict, key: str) -> dict:
    """The real transport with the plan timeout. Called only by the console, never by the tests."""
    http = urllib.request.Request(
        URL,
        data=json.dumps(request).encode(),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}"},
    )
    with urllib.request.urlopen(http, timeout=PLAN_TIMEOUT) as reply:
        return json.load(reply)


def _count(value: object) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _clean(value: str, limit: int, books: Mapping[str, int]) -> str | None:
    """The stripped string when it passes the string rules of section 4.4, else None."""
    value = value.strip()
    if not value or len(value) > limit or not value.isprintable():
        return None  # empty, too long, a line break or a control character
    if any(mark in value for mark in FENCE_MARKS) or parse_references(value, books):
        return None
    return value


def _items(values: list[str], books: Mapping[str, int], *, phrase: bool = False) -> tuple[str, ...]:
    kept = (_clean(value, MAX_ITEM_CHARS, books) for value in values[:MAX_ITEMS])
    return tuple(item for item in kept if item is not None and not (phrase and len(item.split()) > MAX_PHRASE_WORDS))


def _part(raw: dict, books: Mapping[str, int]) -> PlanPart | None:
    """One part that fits its layer, with a good text (and reason for a theme), or None."""
    layer = raw["layer"]
    if layer == "literal":
        if raw["id"] not in LITERAL_IDS or raw["kind"] not in LITERAL_KINDS:
            return None
        reason = ""  # empty for a literal part: whatever the model wrote there is not kept
    elif layer == "underlying":
        if raw["id"] not in THEME_IDS or raw["kind"] not in UNDERLYING_KINDS:
            return None
        reason = _clean(raw["reason"], MAX_REASON_CHARS, books)
        if reason is None:
            return None
    else:
        return None
    text = _clean(raw["text"], MAX_TEXT_CHARS, books)
    if text is None:
        return None
    names, topics, phrases = (_items(raw[k], books, phrase=k == "phrases") for k in ("names", "topics", "phrases"))
    return PlanPart(raw["id"], layer, text, raw["kind"], reason, names, topics, phrases)


def validate_plan(data: object, books: Mapping[str, int] | None = None) -> Plan:
    """The rules of design section 4.4 on a decoded JSON object: the one key, the part keys and types, the part rules.

    Shared by `plan` and the offline replay. `status` is `ok` or `fallback:keys`, `fallback:types` or `fallback:empty`;
    a fallback holds no part (`plan` adds the question part). It never raises.
    """
    books = BOOKS if books is None else books
    if not isinstance(data, dict) or set(data) != {"parts"}:
        return Plan(status="fallback:keys")
    raws = data["parts"]
    if not isinstance(raws, list) or not all(isinstance(raw, dict) for raw in raws):
        return Plan(status="fallback:types")
    if any(set(raw) != PART_KEYS for raw in raws):
        return Plan(status="fallback:keys")
    strings = ("id", "layer", "text", "kind", "reason")
    lists = ("names", "topics", "phrases")
    for raw in raws:
        if any(not isinstance(raw[k], str) for k in strings) or any(
            not isinstance(raw[k], list) or not all(isinstance(i, str) for i in raw[k]) for k in lists
        ):
            return Plan(status="fallback:types")
    kept: list[PlanPart] = []
    seen: set[str] = set()
    for raw in raws:
        checked = _part(raw, books)
        if checked is None or checked.id in seen:
            continue
        literal = sum(p.layer == "literal" for p in kept)
        if (checked.layer == "literal" and literal >= MAX_LITERAL) or (
            checked.layer == "underlying" and len(kept) - literal >= MAX_THEMES
        ):
            continue  # past the cap: dropped in order
        seen.add(checked.id)
        kept.append(checked)
    if not any(p.layer == "literal" for p in kept):
        return Plan(status="fallback:empty")
    return Plan(tuple(kept), "ok")


def plan(question: str, transport: Transport, key: str, books: Mapping[str, int] | None = None) -> Plan:
    """One call and a strict validation. Never raises: any failure is `fallback:<reason>` with the question part."""
    started = time.monotonic()

    def fallback(reason: str, **extra) -> Plan:
        return fallback_plan(question, reason, elapsed=time.monotonic() - started, **extra)

    if not isinstance(question, str) or not question.strip():
        return fallback("question")  # an empty question makes no call
    try:
        raw = transport(build_request(question), key)
    except Exception as error:  # noqa: BLE001 - only the type name leaves, never the message
        return fallback("transport", error_type=type(error).__name__)
    try:
        choice = raw["choices"][0]
        finish = choice.get("finish_reason")
        content = choice["message"].get("content") or ""  # `reasoning_content` is never read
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
    checked = validate_plan(data, books)
    if checked.status != "ok":
        return fallback(checked.status.removeprefix("fallback:"), **extra)
    return replace(checked, elapsed=time.monotonic() - started, **extra)
