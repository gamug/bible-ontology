"""The release manifest (adr-034): the records of sources.toml, the shards, the accepted risks and the retrieval dataset."""

import argparse
import json
import os
import re
import sys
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


def shard_records(build: Path, keys=None, *, finished_only: bool = False) -> list[dict]:
    """One record per `<source>/<kind>-<NNNN>.ttl` of the build folder, sorted by path (adr-034).

    `keys` are the keys of sources.toml (read from it when not given). Counts are kept in
    `<build>/<source>.triples.json` and reused while a shard's SHA-256 and the rdflib version are unchanged.
    With `finished_only`, a folder with no `<source>.done` is skipped instead of refused (the size estimate, WI-031).
    """
    build = Path(build)
    allowed = set(load_pins() if keys is None else keys)
    folders = sorted(p for p in build.iterdir() if p.is_dir() and not p.name.endswith(".work"))
    if finished_only:
        folders = [f for f in folders if (build / f"{f.name}.done").is_file()]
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
    """True while the manifest's `datasetRevision` is null or missing; WI-025's release check refuses it."""
    return manifest.get("datasetRevision") is None


RELEASES = Path(__file__).resolve().parents[2] / "releases"
_TAG = re.compile(r"[A-Za-z0-9_-]([A-Za-z0-9._-]*[A-Za-z0-9_-])?")


def _tag(tag: str) -> str:
    """A tag becomes a file name, so it is letters, digits, `.`, `_` and `-`, and does not start or end with a dot."""
    if not isinstance(tag, str) or not _TAG.fullmatch(tag):
        raise ManifestError(f"tag {tag!r}: a tag is letters, digits, . _ - only, and does not start or end with a dot")
    return tag


RETRIEVAL_REPOSITORY = "gamug/bible-ontology-retrieval"  # adr-035
RETRIEVAL_RANGES = "ranges.json"
RETRIEVAL_INDEX = "index.sqlite"
_CLASS = re.compile(r"[A-Za-z]+")


def _parquet():
    """pyarrow.parquet, or None when the optional group is not installed (the row and dimension checks then report it)."""
    try:
        import pyarrow.parquet as pq
    except ImportError:
        return None
    return pq


def _file_record(folder: Path, name: str) -> dict:
    try:
        data = (folder / name).read_bytes()
    except OSError as error:
        raise ManifestError(f"retrieval/{name}: the file cannot be read ({error})") from None
    return {"path": name, "bytes": len(data), "sha256": sha256(data).hexdigest()}


def retrieval_record(folder) -> dict:
    """The record of the retrieval dataset in `folder` (adr-035): one Parquet per non-empty class, the SQLite index, ranges.json."""
    folder = Path(folder)
    ranges_record = _file_record(folder, RETRIEVAL_RANGES)
    try:
        ranges = json.loads((folder / RETRIEVAL_RANGES).read_text(encoding="utf-8"))
        rows = {name: int(count) for name, count in ranges["rows"].items()}
        model = {"name": str(ranges["model"]), "revision": str(ranges["model_revision"])}
        dimension = int(ranges["dimension"])
    except (ValueError, KeyError, TypeError, AttributeError) as error:
        raise ManifestError(f"retrieval/{RETRIEVAL_RANGES}: cannot be read as the ranges file ({error!r})") from None
    rows = {name: count for name, count in sorted(rows.items()) if count > 0}  # an empty class has no file, no record
    files = []
    for name, count in rows.items():
        if not _CLASS.fullmatch(name):
            raise ManifestError(f"retrieval/{RETRIEVAL_RANGES}: {name!r} is not a class name")
        files.append({**_file_record(folder, f"{name}.parquet"), "class": name, "rows": count})
    files += [_file_record(folder, RETRIEVAL_INDEX), ranges_record]
    return {
        "repository": RETRIEVAL_REPOSITORY,
        "model": model,
        "dimension": dimension,
        "ranges": RETRIEVAL_RANGES,
        "rows": rows,
        "files": sorted(files, key=lambda f: f["path"]),
    }


def check_retrieval(record: dict, folder=None) -> list[str]:
    """Raise ManifestError on the first rule broken; return the notes about checks that could not run.

    Without `folder` only the record is checked. Without pyarrow the Parquet row count and vector dimension are not
    verified, and a note says so (never a silent pass).
    The notes are only returned: a caller that ignores the return value gets no warning, so print them
    (`write_manifest` does).
    """
    if record.get("repository") != RETRIEVAL_REPOSITORY:
        raise ManifestError(
            f"retrieval: the repository must be {RETRIEVAL_REPOSITORY}, not {record.get('repository')!r}"
        )
    model = record.get("model")
    if not isinstance(model, dict) or not all(isinstance(model.get(k), str) and model[k] for k in ("name", "revision")):
        raise ManifestError("retrieval: the record has no model name and revision")
    dimension = record.get("dimension")
    if not isinstance(dimension, int) or isinstance(dimension, bool) or dimension <= 0:
        raise ManifestError("retrieval: the record has no vector dimension")
    rows, files = record.get("rows"), record.get("files")
    if not isinstance(rows, dict) or not isinstance(files, list) or not record.get("ranges"):
        raise ManifestError("retrieval: the record has no rows, files or ranges file")
    by_path = {f.get("path"): f for f in files}
    if record["ranges"] not in by_path or RETRIEVAL_INDEX not in by_path:
        raise ManifestError(f"retrieval: the record lacks {record['ranges']} or {RETRIEVAL_INDEX}")
    for name, count in rows.items():
        if not _CLASS.fullmatch(str(name)):
            raise ManifestError(f"retrieval: {name!r} is not a class name")
        if not isinstance(count, int) or isinstance(count, bool) or count <= 0:
            raise ManifestError(f"retrieval: the class {name} has {count!r} rows (an empty class has no record)")
        entry = by_path.get(f"{name}.parquet")
        if entry is None:
            raise ManifestError(f"retrieval: the class {name} has rows but no file record")
        if entry.get("rows") != count:
            raise ManifestError(f"retrieval/{name}.parquet: the file record says {entry.get('rows')} rows, not {count}")
    notes = []
    if folder is None:
        return notes
    folder = Path(folder)
    pq = _parquet()
    for path, entry in sorted(by_path.items()):
        actual = _file_record(folder, path)
        if actual["sha256"] != entry.get("sha256"):
            raise ManifestError(f"retrieval/{path}: the hash does not match the file")
        if actual["bytes"] != entry.get("bytes"):
            raise ManifestError(f"retrieval/{path}: the bytes do not match the file")
    try:
        ranges = json.loads((folder / record["ranges"]).read_text(encoding="utf-8"))
    except ValueError as error:
        raise ManifestError(f"retrieval/{record['ranges']}: cannot be read ({error})") from None
    if not isinstance(ranges, dict):
        raise ManifestError(f"retrieval/{record['ranges']}: must hold a JSON object")
    if ranges.get("dimension") != dimension:
        raise ManifestError(f"retrieval/{record['ranges']}: the dimension {ranges.get('dimension')} is not {dimension}")
    if pq is None and rows:
        notes.append(
            "retrieval: pyarrow is not installed, so the Parquet row counts and vector dimension were NOT verified"
        )
        return notes
    for name, count in sorted(rows.items()):
        path = f"{name}.parquet"
        try:
            parquet = pq.ParquetFile(folder / path)
            actual_rows = parquet.metadata.num_rows
            vector = parquet.schema_arrow.field("vector").type
            actual_dimension = vector.list_size
            value_type = str(vector.value_type)
        except (OSError, ValueError, KeyError, AttributeError) as error:
            raise ManifestError(f"retrieval/{path}: cannot be read as a vector file ({error})") from None
        if actual_dimension != dimension or value_type != "int8":
            raise ManifestError(
                f"retrieval/{path}: the vector dimension is {actual_dimension} of {value_type}, not {dimension} of int8"
            )
        if actual_rows != count:
            raise ManifestError(f"retrieval/{path}: the file holds {actual_rows} rows, the record says {count}")
    return notes


def build_manifest(tag, build, *, pins=None, metadata=None, retrieval=None) -> dict:
    """Join the source records, the shard records and the metadata into one manifest (adr-034)."""
    tag = _tag(tag)
    pins = load_pins() if pins is None else pins
    shards = shard_records(build, list(pins))
    totals = dict.fromkeys(pins, 0)
    for shard in shards:
        totals[shard["path"].split("/", 1)[0]] += shard["triples"]
    sources = [{**record, "triples": totals[record["key"]]} for record in source_records(pins)]
    data = {
        "tag": tag,
        **dataset_metadata(metadata, list(pins)),
        "datasetRevision": DATASET_REVISION,
        "risks": risk_records(metadata, list(pins)),
        "sources": sources,
        "shards": shards,
        "totalTriples": sum(totals.values()),
    }
    if retrieval is not None:
        data["retrieval"] = retrieval_record(retrieval)
    return data


def check(manifest: dict, build=None, *, pins=None, retrieval=None) -> list[str]:
    """Raise ManifestError on the first rule broken. Without `build`, the shard hashes are not compared to files.

    A `retrieval` record is checked too, against the files of `retrieval` when given. Returns the notes about checks
    that could not run (pyarrow missing), empty when every check ran.
    """
    pins = load_pins() if pins is None else pins
    if "datasetRevision" not in manifest:
        raise ManifestError("the manifest has no datasetRevision key (a null value is allowed, a missing key is not)")
    records = {s.get("key"): s for s in manifest.get("sources", [])}
    for key in sorted(pins):
        record = records.get(key)
        if record is None:
            raise ManifestError(f"{key}: the source of sources.toml is missing from the manifest")
        for field in ("licence", "attribution"):
            value = record.get(field)
            if not isinstance(value, str) or not value.strip():
                raise ManifestError(f"{key}: the source has no {field}")
    sums = dict.fromkeys(records, 0)
    for shard in manifest.get("shards", []):
        path = shard.get("path", "")
        source = path.split("/", 1)[0]
        if source not in sums:
            raise ManifestError(f"{path}: the shard belongs to no source of the manifest")
        if not isinstance(shard.get("triples"), int):
            raise ManifestError(f"{path}: the shard has no triple count")
        sums[source] += shard["triples"]
        if build is not None:
            try:
                actual = sha256((Path(build) / path).read_bytes()).hexdigest()
            except OSError as error:
                raise ManifestError(f"{path}: the shard file cannot be read ({error})") from None
            if actual != shard.get("sha256"):
                raise ManifestError(f"{path}: the hash does not match the file")
    for key, record in records.items():
        if record.get("triples") != sums[key]:
            raise ManifestError(
                f"{key}: the triple count {record.get('triples')} is not the sum of its shards, {sums[key]}"
            )
    if manifest.get("totalTriples") != sum(sums.values()):
        raise ManifestError(
            f"the total {manifest.get('totalTriples')} is not the sum of the shards, {sum(sums.values())}"
        )
    if "retrieval" in manifest:
        return check_retrieval(manifest["retrieval"], retrieval)
    return []


def write_manifest(tag, build, out, *, pins=None, metadata=None, retrieval=None) -> Path:
    """Build, check and write `<out>/<tag>.json`: a temporary file renamed at the end, so a stop leaves no half file."""
    tag = _tag(tag)
    pins = load_pins() if pins is None else pins
    data = build_manifest(tag, build, pins=pins, metadata=metadata, retrieval=retrieval)
    for note in check(data, build, pins=pins, retrieval=retrieval):
        print(f"manifest: note: {note}", file=sys.stderr)
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"{tag}.json"
    temp = out / f".{tag}.json.tmp"
    temp.write_text(
        json.dumps(data, indent=1, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n"
    )
    os.replace(temp, path)
    return path


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="bible_ontology.manifest", description="Write the release manifest.")
    parser.add_argument("--tag", required=True, help="the release tag; it becomes <out>/<tag>.json")
    parser.add_argument("--build", default="build", help="the build folder of finished shards")
    parser.add_argument("--out", default=str(RELEASES), help="the folder the manifest is written to")
    parser.add_argument(
        "--retrieval", help="the folder of the retrieval dataset (adr-035), e.g. .cache/retrieval; adds its record"
    )
    args = parser.parse_args(argv)
    progress.enable(True)
    try:
        path = write_manifest(args.tag, Path(args.build), Path(args.out), retrieval=args.retrieval)
    except ManifestError as error:
        print(f"manifest: {error}", file=sys.stderr)
        return 1
    print(f"manifest: wrote {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
