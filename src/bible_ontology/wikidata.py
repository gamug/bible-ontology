"""The Wikidata lookup for the geocoded place matches (adr-030).

Only the stdlib is used and no key is needed. A call sends the Wikidata identifier or the place name in the query
string and a generic client name, nothing else. Every reply is saved as raw JSON, so a rerun makes no call.

Calls per request: `entity` makes one (`wbgetentities`); `search` makes two (`wbsearchentities`, then one batched
`wbgetentities` for up to 5 ids) and only one when nothing is found.
"""

import hashlib
import json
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

Transport = Callable[[str], str]


class WikidataError(RuntimeError):
    """A lookup failed; the message names the identifier or the place name."""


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
                raise ValueError(f"the API answered with an error ({data['error'].get('code', '')})")
        except (urllib.error.URLError, TimeoutError, ValueError, TypeError, OSError, AttributeError) as error:
            last = str(error)
            if attempt + 1 < RETRIES:
                sleep(2.0**attempt)
            continue
        folder.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")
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
    data = _get(_entities_url("|".join(ids)), what, folder, transport, sleep)
    found = data.get("entities", {})
    return {
        qid: _parse(qid, found[qid]) for qid in ids if isinstance(found.get(qid), dict) and "missing" not in found[qid]
    }


def entity(
    qid: str, folder: Path = CACHE, *, transport: Transport = fetch, sleep: Callable[[float], None] = time.sleep
) -> Entity:
    """The English label, description and aliases of one Wikidata identifier."""
    got = _entities([qid], qid, folder, transport, sleep)
    if qid not in got:
        raise WikidataError(f"{qid}: Wikidata has no such entity")
    return got[qid]


def search(
    name: str, folder: Path = CACHE, *, transport: Transport = fetch, sleep: Callable[[float], None] = time.sleep
) -> tuple[Entity, ...]:
    """Up to 5 items found by name, in the order of the search; empty when nothing is found."""
    url = _url(
        action="wbsearchentities", search=name, language="en", type="item", limit=str(SEARCH_LIMIT), format="json"
    )
    ids = [hit["id"] for hit in _get(url, name, folder, transport, sleep).get("search", []) if hit.get("id")]
    if not ids:
        return ()
    got = _entities(ids[:SEARCH_LIMIT], name, folder, transport, sleep)
    return tuple(got[i] for i in ids[:SEARCH_LIMIT] if i in got)
