"""In-memory phrase and number search over the local Bible text (FR-027, adr-037, adr-038).

The verse texts are folded once per `Bible` object and kept only in memory; nothing is written to disk and no
verse text is logged. The Bible file has no digits, so a number in a query is expanded to Spanish words.
"""

import re
import unicodedata
from functools import cache
from itertools import product
from weakref import WeakKeyDictionary

from bible_ontology.bible_text import USFM, Bible, cite

MAX_LIMIT = 20
SNIPPET_CHARS = 160
MAX_NUMBER = 999_999
MAX_QUERIES = 16

_UNITS = ["", "uno", "dos", "tres", "cuatro", "cinco", "seis", "siete", "ocho", "nueve"]
_TEENS = {
    10: "diez",
    11: "once",
    12: "doce",
    13: "trece",
    14: "catorce",
    15: "quince",
    16: "dieciséis",
    17: "diecisiete",
    18: "dieciocho",
    19: "diecinueve",
    20: "veinte",
    22: "veintidós",
    23: "veintitrés",
    24: "veinticuatro",
    25: "veinticinco",
    26: "veintiséis",
    27: "veintisiete",
    28: "veintiocho",
    29: "veintinueve",
}
_TENS = {30: "treinta", 40: "cuarenta", 50: "cincuenta", 60: "sesenta", 70: "setenta", 80: "ochenta", 90: "noventa"}
_HUNDREDS = {
    2: "doscientos",
    3: "trescientos",
    4: "cuatrocientos",
    5: "quinientos",
    6: "seiscientos",
    7: "setecientos",
    8: "ochocientos",
    9: "novecientos",
}
_NUMBER = re.compile(r"\d+(?:[.,]\d{3})*")

_folded: "WeakKeyDictionary[Bible, tuple[list[int], list[str]]]" = WeakKeyDictionary()


def _show(value: object, width: int = 40) -> str:
    """A user value for an error message, cut to `width` characters with an ellipsis."""
    text = repr(value)
    return text if len(text) <= width else text[: width - 1] + "…"


def _one(feminine: bool, apocope: bool) -> str:
    return "una" if feminine else "un" if apocope else "uno"


def _below_hundred(n: int, feminine: bool, apocope: bool) -> str:
    if n == 0:
        return ""
    if n < 10:
        return _one(feminine, apocope) if n == 1 else _UNITS[n]
    if n == 21:
        return "veintiún" if apocope and not feminine else "veinti" + _one(feminine, False)
    if n in _TEENS:
        return _TEENS[n]
    tens, unit = n - n % 10, n % 10
    return _TENS[tens] + (f" y {_below_hundred(unit, feminine, apocope)}" if unit else "")


def _group(n: int, feminine: bool, apocope: bool) -> str:
    """Words for 1 to 999 in one gender; `apocope` gives "un" before "mil"."""
    hundreds, rest = divmod(n, 100)
    parts = []
    if hundreds:
        if hundreds == 1:
            parts.append("cien" if rest == 0 else "ciento")
        else:
            word = _HUNDREDS[hundreds]
            parts.append(word[:-2] + "as" if feminine else word)
    if rest:
        parts.append(_below_hundred(rest, feminine, apocope))
    return " ".join(parts)


def number_words(n: int) -> list[str]:
    """The Spanish word forms of 0 to 999,999, masculine and feminine, accented as in the text (no folding)."""
    if not 0 <= n <= MAX_NUMBER:
        raise ValueError(f"number must be 0 to {MAX_NUMBER}, got {_show(n)}")
    if n == 0:
        return ["cero"]
    thousands, rest = divmod(n, 1000)
    forms: list[str] = []
    tails = (
        tuple(dict.fromkeys((_group(rest, False, False), _group(rest, False, True), _group(rest, True, False))))
        if rest
        else ("",)
    )
    for tail in tails:
        if thousands == 0:
            heads: tuple[str, ...] = ("",)
        elif thousands == 1:
            heads = ("mil",)
        else:
            heads = tuple(f"{_group(thousands, f, True)} mil" for f in (False, True))
        for head in heads:
            forms.append(f"{head} {tail}".strip())
    if n == 100:
        forms.append("ciento")
    return list(dict.fromkeys(forms))


@cache
def _fold_char(char: str) -> str:
    """One folded character: lower case, no combining mark, any non letter or digit as a space."""
    base = "".join(c for c in unicodedata.normalize("NFD", char) if not unicodedata.combining(c)).lower()
    first = base[:1]
    return first if first.isalnum() else " "


def _fold(text: str) -> str:
    """Character-aligned fold: same length as `text`, so a match position maps back to the original."""
    return "".join(map(_fold_char, text))


def normalise(text: str) -> str:
    """Lower case, no accents, editorial brackets dropped (content kept), punctuation and spaces collapsed."""
    return " ".join(_fold(text).split())


def _parse_number(token: str) -> int | None:
    if not _NUMBER.fullmatch(token):
        return None
    return int(re.sub(r"[.,]", "", token))


def _tokens(query: str) -> list[str]:
    """Words of the query; a query that is only a space-grouped number ("144 000") is one token."""
    text = query.strip()
    if re.fullmatch(r"\d{1,3}(?: \d{3})+", text):
        return [text.replace(" ", "")]
    return text.split()


def _ordered(alternatives: list[list[str]]) -> list[tuple[str, ...]]:
    """Combinations with the first form of every token first, then one-token changes, then the rest."""
    base = tuple(options[0] for options in alternatives)
    ordered = [base]
    for i, options in enumerate(alternatives):
        ordered.extend(base[:i] + (option,) + base[i + 1 :] for option in options[1:])
    ordered.extend(product(*alternatives))
    return list(dict.fromkeys(ordered))


def _expand(query: str) -> tuple[list[str], bool]:
    alternatives: list[list[str]] = []
    for token in _tokens(query):
        number = _parse_number(token)
        if number is None:
            alternatives.append([normalise(token)])
        else:
            alternatives.append(list(dict.fromkeys(normalise(w) for w in number_words(number))))
    alternatives = [options for options in alternatives if options != [""]]
    if not alternatives:
        return [], False
    queries = list(dict.fromkeys(" ".join(combo) for combo in _ordered(alternatives)))
    return queries[:MAX_QUERIES], len(queries) > MAX_QUERIES


def expand_query(query: str) -> list[str]:
    """The normalised queries to search: number tokens become their word forms, words are kept.

    At most 16 are returned, every number token keeping at least one form. Raises ValueError when a number is
    above 999,999.
    """
    return _expand(query)[0]


def _index(bible: Bible) -> tuple[list[int], list[str]]:
    cached = _folded.get(bible)
    if cached is None:
        pairs = bible.range(0, 100 * 1_000_000, limit=max(len(bible), 1))
        cached = ([o for o, _ in pairs], [_fold(t) for _, t in pairs])
        _folded[bible] = cached
    return cached


def _book(value: int | str, name: str) -> int:
    if isinstance(value, bool):
        raise TypeError(f"{name} must be a USFM code such as GEN or a book order 1 to 66, got {_show(value)}")
    if isinstance(value, int) and value in USFM:
        return value
    if isinstance(value, str):
        text = value.strip().upper()
        for order, code in USFM.items():
            if code == text:
                return order
        if text.isdigit() and int(text) in USFM:
            return int(text)
    raise ValueError(f"{name} must be a USFM code such as GEN or a book order 1 to 66, got {_show(value)}")


def _limit(limit: int | None) -> int:
    """None means the default of 20; below 1 is raised to 1, above 20 lowered to 20; other types are an error."""
    if limit is None:
        return MAX_LIMIT
    if isinstance(limit, bool) or not isinstance(limit, int):
        raise TypeError(f"limit must be a whole number 1 to {MAX_LIMIT}, got {_show(limit)}")
    return max(1, min(limit, MAX_LIMIT))


def _pattern(queries: list[str]) -> re.Pattern[str]:
    alternatives = ("(?<![a-z0-9])" + " +".join(map(re.escape, q.split())) + "(?![a-z0-9])" for q in queries)
    return re.compile("|".join(alternatives))


def _snippet(text: str, start: int, end: int) -> str:
    """The whole verse if it fits, else a window of `SNIPPET_CHARS` characters around the match (may cut words)."""
    if len(text) <= SNIPPET_CHARS:
        return text
    spare = max(SNIPPET_CHARS - (end - start), 0)
    begin = max(start - spare // 2, 0)
    stop = min(begin + SNIPPET_CHARS, len(text))
    begin = max(stop - SNIPPET_CHARS, 0)
    return text[begin:stop].strip()


def search_text(
    bible: Bible,
    query: str,
    *,
    book_from: int | str | None = None,
    book_to: int | str | None = None,
    limit: int | None = MAX_LIMIT,
) -> dict:
    """Find a word, phrase or number in the verse text.

    `book_from` and `book_to` are a USFM code ("GEN") or a book order (1 to 66), both ends included; with only
    `book_from` the search runs to the end of the Bible, with only `book_to` from the start. Hits come in Bible
    order, at most `limit` (None is 20, clamped to 1 to 20, a non-integer is an error), with
    `"truncated": true` when more exist and `"queries_truncated": true` when the query expansion was cut at 16.
    Errors are returned as `{"error": ...}`, never raised.
    """
    if not isinstance(query, str) or not query.strip():
        return {"error": "the query is empty; give a word, a phrase or a number"}
    try:
        queries, queries_truncated = _expand(query)
        cap = _limit(limit)
        first = _book(book_from, "book_from") if book_from is not None else 1
        last = _book(book_to, "book_to") if book_to is not None else 66
    except (ValueError, TypeError) as error:
        return {"error": str(error)}
    if not queries:
        return {"error": "the query has no letters or digits"}
    if first > last:
        return {"error": f"book_from ({first}) comes after book_to ({last})"}
    low, high = first * 1_000_000, (last + 1) * 1_000_000 - 1
    ordinals, folded = _index(bible)
    pattern = _pattern(queries)
    hits: list[dict[str, str]] = []
    truncated = False
    for ordinal, text in zip(ordinals, folded, strict=True):
        if ordinal < low:
            continue
        if ordinal > high:
            break
        found = pattern.search(text)
        if found is None:
            continue
        if len(hits) == cap:
            truncated = True
            break
        original = bible.verse(ordinal) or ""
        hits.append({"reference": cite(ordinal), "snippet": _snippet(original, found.start(), found.end())})
    result: dict = {"normalised_queries": queries, "hits": hits}
    if queries_truncated:
        result["queries_truncated"] = True
    if truncated:
        result["truncated"] = True
    return result
