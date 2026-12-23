"""Ask a model which TIPNR names a Nave's heading means, and read its answer (FR-022, adr-028).

The question holds the heading, the first lines of its Nave's entry and, for each candidate, TIPNR's kind,
section and short descriptions. Candidates are named c1, c2, ... so that no tag, and so no verse reference,
is sent. A pick is never identity: it is a labelled suggestion that the graph keeps apart (adr-012, adr-013).
"""

import json
import re
from dataclasses import dataclass

NAVE_LINES = 12  # how many lines of a Nave's entry are sent
LINE_LIMIT = 200  # characters kept of one line or one description
REASON_LIMIT = 300  # longest reason kept; a longer one is more likely to quote the entry than to explain
_VERSE = re.compile(r"\(?\b[1-3]?[A-Za-z]{2,5}\.\d{1,3}(?:\.\d{1,3})?(?:-[A-Za-z0-9.]+)?\)?")
_SPACES = re.compile(r"\s+")

SYSTEM = (
    "You decide which Bible name a topical heading means. Reply with JSON only: "
    '{"picks": [candidate ids], "reason": "one short sentence"}. '
    "Pick every candidate the heading's entry plausibly describes; the entry often has several numbered senses, "
    "so more than one pick is normal. Pick none and give a reason if no candidate fits. Use only the given ids."
)


class AnswerError(ValueError):
    """The model's answer cannot be used; the reason says why and the heading is reported, never guessed."""


@dataclass(frozen=True)
class Option:
    """One candidate as the model sees it."""

    key: str  # c1, c2, ...
    kind: str
    section: str
    texts: tuple[str, ...]  # TIPNR's own short descriptions, in order


@dataclass(frozen=True)
class Answer:
    picks: tuple[str, ...]
    reason: str


def scrub(text: str) -> str:
    """Whitespace folded, verse references removed and the length capped."""
    plain = _SPACES.sub(" ", _VERSE.sub("", text)).strip()
    return plain if len(plain) <= LINE_LIMIT else plain[: LINE_LIMIT - 1].rstrip() + "…"


def question(heading: str, entry: list[str], options: list[Option]) -> list[dict[str, str]]:
    """The chat messages for one heading: its first entry lines (no verse reference) and the candidates."""
    lines = [scrub(line) for line in entry[:NAVE_LINES] if scrub(line)]
    parts = [f"Heading: {heading}", "Entry:", *(f"- {line}" for line in lines), "Candidates:"]
    for option in options:
        described = " | ".join(scrub(text) for text in option.texts if scrub(text))
        parts.append(f"{option.key}: {option.kind}, {option.section}. {described}".rstrip())
    return [{"role": "system", "content": SYSTEM}, {"role": "user", "content": "\n".join(parts)}]


def parse_answer(text: str, keys: set[str] | frozenset[str]) -> Answer:
    """Read `{"picks": [...], "reason": ...}`; every pick is one of `keys`, and none at all is allowed."""
    body = text.strip()
    if body.startswith("```"):
        body = re.sub(r"^```\w*\s*|\s*```$", "", body)
    try:
        data = json.loads(body)
    except json.JSONDecodeError as error:
        raise AnswerError(f"the answer is not JSON: {error.msg}") from error
    if not isinstance(data, dict) or set(data) != {"picks", "reason"}:
        raise AnswerError('the answer must be an object with exactly "picks" and "reason"')
    picks, reason = data["picks"], data["reason"]
    if not isinstance(picks, list) or not all(isinstance(pick, str) for pick in picks):
        raise AnswerError('"picks" must be a list of candidate ids')
    if not isinstance(reason, str) or not reason.strip():
        raise AnswerError('"reason" must be a non-blank sentence')
    if len(reason.strip()) > REASON_LIMIT:
        raise AnswerError(f'"reason" is longer than {REASON_LIMIT} characters')
    unknown = [pick for pick in picks if pick not in keys]
    if unknown:
        raise AnswerError(f"a pick is not one of the candidates: {unknown[0]!r}")
    if len(set(picks)) != len(picks):
        raise AnswerError("a candidate is picked twice")
    return Answer(tuple(picks), _SPACES.sub(" ", reason).strip())
