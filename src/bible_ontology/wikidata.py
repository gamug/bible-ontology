"""The Wikidata lookup for the geocoded place matches (adr-030).

Only the stdlib is used and no key is needed. A call sends the Wikidata identifier or the place name in the query
string and a generic client name, nothing else. Every reply is saved as raw JSON, so a rerun makes no call.

The client name is deliberately generic (the owner's privacy rule: no contact detail, no repository owner). Wikidata
asks clients to identify themselves with contact information, so a generic name can be throttled or blocked (HTTP 429
or 403). A 429 or 5xx reply is retried and a numeric `Retry-After` header is honoured (capped at 30 s); any other 4xx
fails at once. The run is resumable, so a blocked run is simply started again later. A merged item is resolved to its
target: the returned `Entity.id` is the target identifier.

Calls per request: `entity` makes one (`wbgetentities`); `search` makes two (`wbsearchentities`, then one batched
`wbgetentities` for up to 5 ids) and only one when nothing is found.
"""

import hashlib
import http.client
import json
import math
import os
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlencode

ENDPOINT = "https://www.wikidata.org/w/api.php"
USER_AGENT = "bible-ontology-script/1.0"
CACHE = Path("build/wikidata")
RETRIES = 3
SEARCH_LIMIT = 5
MAX_WAIT = 30.0
# API error codes that say the request itself is wrong: asking again gives the same answer. Every other code (a busy
# search backend, maxlag, a rate limit, a code never seen) is treated as transient and retried.
PERMANENT = frozenset(
    {"invalid-id", "no-such-entity", "badvalue", "param-missing", "unknown_action", "badid", "missingparam"}
)

Transport = Callable[[str], str]


class WikidataError(RuntimeError):
    """A lookup failed; the message names the identifier or the place name."""


class WikidataRefused(WikidataError):
    """Wikidata refused the call (a 4xx reply other than 429) or has no such entity: retrying will not help."""


@dataclass(frozen=True)
class Entity:
    id: str
    label: str
    description: str
    aliases: tuple[str, ...]


def fetch(url: str) -> str:
    """One GET of the full URL; the reply text."""
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=60) as reply:
        return reply.read().decode("utf-8")


def saved_path(folder: Path, url: str) -> Path:
    return folder / (hashlib.sha1(url.encode("utf-8")).hexdigest()[:16] + ".json")


def _saved(path: Path) -> dict | None:
    """The saved reply, or None when it is absent or unreadable (then it is fetched again)."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) and "error" not in data else None


def _wait(error: Exception, attempt: int) -> float:
    """The pause before the next try: a numeric Retry-After (capped) of an HTTP error, else 1 s then 2 s."""
    headers = getattr(error, "headers", None)
    if isinstance(error, urllib.error.HTTPError) and headers is not None:
        try:
            seconds = float(headers.get("Retry-After", ""))
        except (TypeError, ValueError):
            seconds = math.nan
        if math.isfinite(seconds):
            return min(max(seconds, 0.0), MAX_WAIT)
    return 2.0**attempt


def _get(url: str, what: str, folder: Path, transport: Transport, sleep: Callable[[float], None]) -> dict:
    path = saved_path(folder, url)
    data = _saved(path)
    if data is not None:
        return data
    last = ""
    for attempt in range(RETRIES):
        try:
            text = transport(url)
            data = json.loads(text)
            if not isinstance(data, dict):
                raise TypeError("the reply is not a JSON object")
            if "error" in data:
                error = data["error"]
                code = str(error.get("code", "")) if isinstance(error, dict) else ""
                if code in PERMANENT:  # an invalid id, a missing entity: asking again gives the same answer
                    raise WikidataRefused(f"{what}: the API refused the call ({code}); it is not retried")
                raise ValueError(f"the API answered with an error ({code})")
        except (
            urllib.error.URLError,
            http.client.HTTPException,
            TimeoutError,
            ValueError,
            TypeError,
            OSError,
            AttributeError,
        ) as error:
            last = str(error)
            if isinstance(error, urllib.error.HTTPError) and 400 <= error.code < 500 and error.code != 429:
                raise WikidataRefused(f"{what}: the call was refused ({last}); it is not retried") from error
            if attempt + 1 < RETRIES:
                sleep(_wait(error, attempt))
            continue
        temporary = path.with_suffix(".tmp")
        try:
            folder.mkdir(parents=True, exist_ok=True)
            temporary.write_text(text, encoding="utf-8", newline="\n")
            os.replace(temporary, path)
        except OSError as error:
            temporary.unlink(missing_ok=True)
            raise WikidataError(f"{what}: the reply could not be saved ({error})") from error
        return data
    raise WikidataError(f"{what}: the call failed {RETRIES} times ({last}); run it again to resume")


def _url(**query: str) -> str:
    return f"{ENDPOINT}?{urlencode(query)}"


def _entities_url(ids: str) -> str:
    return _url(action="wbgetentities", ids=ids, props="labels|aliases|descriptions", languages="en", format="json")


def _parse(qid: str, body: dict) -> Entity:
    aliases = tuple(a.get("value", "") for a in body.get("aliases", {}).get("en", []) if a.get("value"))
    return Entity(
        qid,
        body.get("labels", {}).get("en", {}).get("value", ""),
        body.get("descriptions", {}).get("en", {}).get("value", ""),
        aliases,
    )


def _entities(
    ids: list[str], what: str, folder: Path, transport: Transport, sleep: Callable[[float], None]
) -> dict[str, Entity]:
    """The entities by requested id; a merged item is found under its target id."""
    data = _get(_entities_url("|".join(ids)), what, folder, transport, sleep)
    found = data.get("entities", {})
    redirects = data.get("redirects", {})
    pairs = redirects if isinstance(redirects, list) else [redirects]
    target = {r["from"]: r["to"] for r in pairs if isinstance(r, dict) and "from" in r and "to" in r}
    got = {}
    for qid in ids:
        real = target.get(qid, qid)
        if isinstance(found.get(real), dict) and "missing" not in found[real]:
            got[qid] = _parse(real, found[real])
    return got


def entity(
    qid: str, folder: Path = CACHE, *, transport: Transport = fetch, sleep: Callable[[float], None] = time.sleep
) -> Entity:
    """The English label, description and aliases of one Wikidata identifier."""
    got = _entities([qid], qid, folder, transport, sleep)
    if qid not in got:
        raise WikidataRefused(f"{qid}: Wikidata has no such entity")
    return got[qid]


def search(
    name: str, folder: Path = CACHE, *, transport: Transport = fetch, sleep: Callable[[float], None] = time.sleep
) -> tuple[Entity, ...]:
    """Up to 5 items found by name, in the order of the search; empty when nothing is found."""
    url = _url(
        action="wbsearchentities", search=name, language="en", type="item", limit=str(SEARCH_LIMIT), format="json"
    )
    if not name.strip():
        return ()
    ids = [hit["id"] for hit in _get(url, name, folder, transport, sleep).get("search", []) if hit.get("id")]
    if not ids:
        return ()
    got = _entities(ids[:SEARCH_LIMIT], name, folder, transport, sleep)
    unique = {}
    for i in ids[:SEARCH_LIMIT]:
        if i in got:
            unique.setdefault(got[i].id, got[i])
    return tuple(unique.values())
