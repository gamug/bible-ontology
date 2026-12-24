"""Gather-then-think agent, stage 1: the pivots of a question (FR-027, adr-039, WI-036, TASK-142).

Pure code with Spanish rules and no model call: `question_pivots` turns the question into the things stage 2 searches
for. Everything is deterministic and in question order. See `docs/design/grag-thinking.md` section 3.1.
"""

import re
import unicodedata
from collections.abc import Mapping
from typing import NamedTuple

from bible_ontology.grag_agent import _REFERENCE, parse_references
from bible_ontology.graph_store import fold
from bible_ontology.navigator_tools import STOPWORDS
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
    words = [w for w in _WORD.findall(masked) if len(w) >= MIN_WORD and fold(w) not in STOPWORDS]
    return Pivots(
        references=_unique(parse_references(text, books)),
        numbers=_unique(numbers),
        quotes=_unique([q for q in quotes if q]),
        names=_unique(_names(text, spans)),
        windows=_unique(_windows(masked)),
        words=_unique(words),
    )
