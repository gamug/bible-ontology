"""Rows to be vectorised for the retrieval dataset: AI descriptions, topics, search topics and TBox terms (WI-032, FR-025)."""

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path

from bible_ontology import progress
from bible_ontology.dataset_size import (
    DEFAULT_ONTOLOGY,
    SHARD_CLASSES,
    TBOX_CLASS,
    can_hold,
    parse_shard_texts,
    tbox_parts,
)
from bible_ontology.manifest import ManifestError, shard_records
from bible_ontology.pins import load_pins

CACHE_NAME = "retrieval-rows.json"
SHARD_NAMES = [name for name, _, _ in SHARD_CLASSES]  # "bo:Topic" ...
CLASSES = [name.removeprefix("bo:") for name in SHARD_NAMES] + [TBOX_CLASS]
DEFAULT_OUT = Path(".cache") / "retrieval"  # outside build/: manifest.shard_records refuses unknown folders there


def row_id(rows_class: str, iri: str) -> str:
    """A stable id from the class and the IRI, so a rerun and a later build agree."""
    return hashlib.sha256(f"{rows_class}\n{iri}".encode()).hexdigest()[:16]


def _atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(f".{path.name}.tmp")
    temp.write_text(text, encoding="utf-8", newline="\n")
    os.replace(temp, path)


def _load_cache(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    shards = data.get("shards") if isinstance(data, dict) else None
    return shards if isinstance(shards, dict) else {}


def extract(build, ontology=None, keys=None) -> tuple[dict[str, list[dict]], list[str]]:
    """({class: rows sorted by IRI}, the classes with no row). Shard parses are cached by SHA-256 in the build folder."""
    build = Path(build)
    keys = list(load_pins() if keys is None else keys)
    records = shard_records(build, keys, finished_only=True)
    cache = _load_cache(build / CACHE_NAME)
    fresh = {}
    merged: dict[str, dict[str, str]] = {name: {} for name, _, _ in SHARD_CLASSES}
    try:
        for record in progress.track(records, "[rows] shards", "shard"):
            path, digest = record["path"], record["sha256"]
            old = cache.get(path)
            if isinstance(old, dict) and old.get("sha256") == digest and isinstance(old.get("classes"), dict):
                classes = old["classes"]
            else:
                shard = build / path
                classes = parse_shard_texts(shard) if can_hold(shard.read_bytes()) else {}
            fresh[path] = {"sha256": digest, "classes": classes}
            for name, rows in classes.items():
                for iri, text in rows.items():
                    merged[name].setdefault(iri, text)
    finally:
        # A stopped run keeps what it reached; the next run resumes from it.
        kept = {p: e for p, e in cache.items() if p not in fresh and (build / p).is_file()}
        saved = {**kept, **fresh}
        if saved and saved != cache:
            _atomic_write(build / CACHE_NAME, json.dumps({"shards": saved}, indent=1, sort_keys=True) + "\n")
    texts = {name.removeprefix("bo:"): rows for name, rows in merged.items()}
    texts[TBOX_CLASS] = {
        iri: " ".join(parts) for iri, parts in tbox_parts(DEFAULT_ONTOLOGY if ontology is None else ontology).items()
    }
    rows = {
        name: [
            {"id": row_id(name, iri), "class": name, "iri": iri, "text": texts[name][iri]}
            for iri in sorted(texts[name])
        ]
        for name in CLASSES
    }
    return rows, [name for name in CLASSES if not rows[name]]


def build(build_dir, ontology, out, keys=None) -> dict:
    """Write `<out>/<class>.jsonl` for each non-empty class; an empty class is skipped (and a stale file removed)."""
    rows, empty = extract(build_dir, ontology, keys)
    out = Path(out)
    for name in CLASSES:
        target = out / f"{name}.jsonl"
        if rows[name]:
            text = "".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n" for r in rows[name])
            if not target.is_file() or target.read_text(encoding="utf-8") != text:
                _atomic_write(target, text)
        elif target.is_file():
            target.unlink()
    return {"counts": {name: len(rows[name]) for name in CLASSES}, "empty": empty}


def main(argv=None, keys=None) -> int:
    parser = argparse.ArgumentParser(
        prog="bible_ontology.retrieval_rows", description="Extract the rows to vectorise (WI-032)."
    )
    parser.add_argument("--build", default="build", help="the build folder of finished shards")
    parser.add_argument("--ontology", default=str(DEFAULT_ONTOLOGY), help="the folder of the ontology Turtle files")
    parser.add_argument("--out", default=str(DEFAULT_OUT), help="the folder of the JSON-lines files, one per class")
    args = parser.parse_args(argv)
    if not Path(args.build).is_dir():
        print(f"retrieval_rows: {args.build} is not a folder", file=sys.stderr)
        return 1
    progress.enable(sys.stderr.isatty())
    try:
        report = build(args.build, args.ontology, args.out, keys)
    except ManifestError as error:
        print(f"retrieval_rows: {error}", file=sys.stderr)
        return 1
    for name in CLASSES:
        print(f"retrieval_rows: {name}: {report['counts'][name]:,} rows")
    for name in report["empty"]:
        print(f"retrieval_rows: {name}: no rows, skipped (not built yet)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
