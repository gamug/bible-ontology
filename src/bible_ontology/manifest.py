"""The release manifest (adr-034): the records of sources.toml, the shards and the accepted risks."""

import json
import os
import re
from hashlib import sha256
from pathlib import Path

import rdflib

from bible_ontology import progress
from bible_ontology.pins import Source, load_pins

AI_SOURCES = frozenset({"name-match-ai", "place-match-ai"})
AI_KINDS = {("tipnr", "description")}  # tipnr_import.add_descriptions writes the AiDescription kind `description`
_SHARD = re.compile(r"([a-z]+)-\d{4}\.ttl")


class ManifestError(ValueError):
    pass


def source_records(pins: dict[str, Source]) -> list[dict]:
    """One record per source, sorted by key. pins.load_pins already refuses a missing licence or attribution."""
    return [
        {
            "key": key,
            "name": source.name,
            "version": source.version,
            "licence": source.licence,
            "attribution": source.attribution,
            "sourceUrl": source.source_url,
            "changeNote": source.change_note,
            "files": [{"name": f.name, "sha256": f.sha256} for f in source.files],
        }
        for key, source in sorted(pins.items())
    ]


def _count_triples(path: Path) -> int:
    graph = rdflib.Graph()
    graph.parse(path, format="turtle")
    return len(graph)


def _sidecar(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _save_sidecar(path: Path, data: dict) -> None:
    """Atomic: write beside it, then rename."""
    temp = path.with_name(path.name + ".tmp")
    temp.write_text(json.dumps(data, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(temp, path)


def shard_records(build: Path, keys=None) -> list[dict]:
    """One record per `<source>/<kind>-<NNNN>.ttl` of the build folder, sorted by path (adr-034).

    `keys` are the keys of sources.toml (read from it when not given). Counts are kept in
    `<build>/<source>.triples.json` and reused while a shard's SHA-256 and the rdflib version are unchanged.
    """
    build = Path(build)
    allowed = set(load_pins() if keys is None else keys)
    folders = sorted(p for p in build.iterdir() if p.is_dir() and not p.name.endswith(".work"))
    for folder in folders:
        if folder.name not in allowed:
            raise ManifestError(f"{folder.name}: the folder is not a key of sources.toml")
        if not (build / f"{folder.name}.done").is_file():
            raise ManifestError(f"{folder.name}: there is no {folder.name}.done beside it, the source did not finish")
    shards = [(f.name, p) for f in folders for p in sorted(f.glob("*.ttl")) if _SHARD.fullmatch(p.name)]
    version = rdflib.__version__
    sidecars = {f.name: _sidecar(build / f"{f.name}.triples.json") for f in folders}
    saved = {name: json.dumps(data, sort_keys=True) for name, data in sidecars.items()}
    fresh: dict[str, dict] = {name: {} for name in sidecars}
    records = []
    try:
        for source, path in progress.track(shards, "[manifest] shards", "shard"):
            data = path.read_bytes()
            digest = sha256(data).hexdigest()
            old = sidecars[source].get(path.name)
            if isinstance(old, dict) and old.get("sha256") == digest and old.get("rdflib") == version:
                count = old["triples"]
            else:
                try:
                    count = _count_triples(path)
                except (SyntaxError, ValueError, OSError) as error:
                    raise ManifestError(f"{source}/{path.name}: cannot be read as Turtle ({error})") from None
            fresh[source][path.name] = {"sha256": digest, "rdflib": version, "triples": count}
            kind = _SHARD.fullmatch(path.name).group(1)
            records.append(
                {
                    "path": f"{source}/{path.name}",
                    "bytes": len(data),
                    "sha256": digest,
                    "triples": count,
                    "aiWritten": source in AI_SOURCES or (source, kind) in AI_KINDS,
                }
            )
    finally:
        present = {(source, path.name) for source, path in shards}
        for source, data in fresh.items():
            # A stopped run keeps the older entries of shards it did not reach, so the next run resumes.
            kept = {n: e for n, e in sidecars[source].items() if (source, n) in present and n not in data}
            data = {**kept, **data}
            if data and json.dumps(data, sort_keys=True) != saved[source]:
                _save_sidecar(build / f"{source}.triples.json", data)
    return sorted(records, key=lambda r: r["path"])
