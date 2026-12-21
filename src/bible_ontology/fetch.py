"""Fetch a source's pinned files into a cache outside Git (adr-004).

A cached copy with the right hash is used as it is: some sources replace their files, so it may be
the only copy left. It is never overwritten.
"""

import hashlib
import http.client
import urllib.request
from pathlib import Path

from bible_ontology.pins import InputFile, Source

CACHE = Path(__file__).parents[2] / ".cache" / "sources"


class FetchError(RuntimeError):
    """A pinned file is unavailable or differs; the run stops before any output (UC-003-EX2)."""


def _download(file: InputFile, where: str) -> bytes:
    request = urllib.request.Request(file.url, headers={"User-Agent": "bible-ontology"})
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            return response.read()
    except (OSError, http.client.HTTPException) as error:
        raise FetchError(f"{where}: cannot fetch {file.url}: {error}") from error


def fetch(source: Source, cache: Path = CACHE) -> dict[str, Path]:
    """Return the verified local path of every file of the source, or raise FetchError."""
    paths = {}
    for file in source.files:
        where = f"{source.id}/{file.name}"
        path = cache / source.id / file.name
        kept = path.exists()
        content = path.read_bytes() if kept else _download(file, where)
        if hashlib.sha256(content).hexdigest() != file.sha256:
            what = f"the copy at {path}" if kept else f"the file at {file.url}"
            raise FetchError(f"{where}: {what} differs from the pinned SHA-256")
        if not kept:
            path.parent.mkdir(parents=True, exist_ok=True)
            partial = path.with_name(f"{file.name}.partial")
            partial.write_bytes(content)
            partial.replace(path)
        paths[file.name] = path
    return paths
