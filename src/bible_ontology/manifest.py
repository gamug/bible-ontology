"""The release manifest (adr-034): the records of sources.toml, the shards and the accepted risks."""

import json
import os
import re
import tomllib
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


DATASET_REVISION = None  # adr-034: null until WI-025 records the upload revision
METADATA = Path(__file__).resolve().parents[2] / "releases" / "metadata.toml"


def _metadata(path) -> dict:
    path = Path(METADATA if path is None else path)
    try:
        with path.open("rb") as handle:
            return tomllib.load(handle)
    except (OSError, tomllib.TOMLDecodeError) as error:
        raise ManifestError(f"{path}: cannot be read ({error})") from None


def _text(table: dict, field: str) -> str:
    value = table.get(field)
    return value.strip() if isinstance(value, str) else ""


def risk_records(path=None, keys=None) -> list[dict]:
    """The accepted risks of releases/metadata.toml, each naming a key of sources.toml or `all` (adr-034)."""
    allowed = set(load_pins() if keys is None else keys) | {"all"}
    records = []
    seen = set()
    for index, risk in enumerate(_metadata(path).get("risks", []), start=1):
        name = _text(risk, "id") or f"risk #{index}"
        if name in seen:
            raise ManifestError(f"{name}: the risk id is used twice")
        seen.add(name)
        source = _text(risk, "source")
        if not source:
            raise ManifestError(f"{name}: the risk has no source")
        if not _text(risk, "text"):
            raise ManifestError(f"{name}: the risk has no text")
        if source not in allowed:
            raise ManifestError(f"{name}: the source {source} is neither a key of sources.toml nor all")
        records.append({"id": name, "source": source, "origin": _text(risk, "origin"), "text": _text(risk, "text")})
    return records


def dataset_metadata(path=None, keys=None) -> dict:
    """The dataset id, the consumer advice and the per-source numbering notes, for the manifest (TASK-114)."""
    data = _metadata(path)
    dataset_id = _text(data.get("dataset", {}), "id")
    if not dataset_id:
        raise ManifestError("dataset: the metadata has no dataset id")
    advice = data.get("advice", {})
    if not _text(advice, "text"):
        raise ManifestError("advice: the consumer advice has no text")
    numbering = data.get("numbering", {})
    known = sorted(set(load_pins() if keys is None else keys))
    for key in sorted(set(numbering) - set(known)):
        raise ManifestError(f"{key}: the numbering note names a source that is not a key of sources.toml")
    for key in known:
        if not _text(numbering, key):
            raise ManifestError(f"{key}: the metadata has no numbering note (write `not stated` if none is stated)")
    return {
        "datasetId": dataset_id,
        "consumerAdvice": {"source": _text(advice, "source"), "text": _text(advice, "text")},
        "numbering": {key: _text(numbering, key) for key in sorted(numbering)},
    }


def revision_is_unset(manifest: dict) -> bool:
    """True while the manifest's `datasetRevision` is null; TASK-114's check reports it."""
    return manifest.get("datasetRevision") is None
