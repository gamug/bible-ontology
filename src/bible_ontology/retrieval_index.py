"""SQLite name and passage index for the retrieval dataset: FTS5 over names, integer ranges over passages (WI-032, FR-025).

A query for a Strong's number that holds a hyphen (for example `H0085-1`) must be quoted in the FTS5 MATCH string.
"""

import argparse
import hashlib
import json
import os
import sqlite3
import sys
import unicodedata
from contextlib import closing
from pathlib import Path

import rdflib
from rdflib import RDF, RDFS

from bible_ontology import progress
from bible_ontology.dataset_size import DEFAULT_ONTOLOGY
from bible_ontology.manifest import ManifestError, shard_records
from bible_ontology.passage import BO
from bible_ontology.pins import load_pins

CACHE_NAME = "retrieval-index.json"
DEFAULT_OUT = (
    Path(".cache") / "retrieval" / "index.sqlite"
)  # outside build/: manifest.shard_records refuses unknown folders there
VERSION = 2  # bump when the layout or the extraction changes, so an old file is rebuilt
NAMED_TYPES = {"Person": BO.Person, "Group": BO.Group, "Place": BO.Place, "OtherName": BO.OtherName}
MARKERS = [b"bo:NameForm", b"bo:Passage"] + [f"bo:{name}".encode() for name in NAMED_TYPES]
SCHEMA = """
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE VIRTUAL TABLE names USING fts5(
    labelEn, translatedName, originalText, dStrong,
    iri UNINDEXED, entity_iri UNINDEXED, kind UNINDEXED, originalPointed UNINDEXED
);
CREATE TABLE books (iri TEXT PRIMARY KEY, usfm_code TEXT NOT NULL, book_order INTEGER, label TEXT);
CREATE TABLE passages (
    iri TEXT PRIMARY KEY, book_iri TEXT, usfm_code TEXT, from_ordinal INTEGER NOT NULL, to_ordinal INTEGER NOT NULL
);
CREATE INDEX passages_ordinals ON passages (from_ordinal, to_ordinal);
"""


def _bare(text: str | None) -> str:
    """The text without combining marks (Hebrew vowel points and cantillation), so the consonants find it in FTS5."""
    return "".join(c for c in unicodedata.normalize("NFD", text or "") if unicodedata.category(c) != "Mn")


def _one(graph, subject, predicate) -> str | None:
    texts = sorted(str(o) for o in graph.objects(subject, predicate))
    return texts[0] if texts and texts[0] else None


def _int(graph, subject, predicate) -> int | None:
    for value in graph.objects(subject, predicate):
        try:
            return int(str(value))
        except ValueError:
            return None
    return None


def parse_shard(path: Path) -> dict:
    """{names, forms, passages} of one shard: only the name fields and the ordinals, never a Claim or a text."""
    graph = rdflib.Graph()
    graph.parse(path, format="turtle")
    names, forms, passages, owners = {}, {}, {}, {}
    for kind, rdf_class in NAMED_TYPES.items():
        for subject in graph.subjects(RDF.type, rdf_class):
            names[str(subject)] = [kind, _one(graph, subject, BO.labelEn)]
    for subject, form in graph.subject_objects(BO.hasForm):
        owners[str(form)] = str(subject)
    for form, subject in graph.subject_objects(BO.formOf):
        owners.setdefault(str(form), str(subject))
    for form in graph.subjects(RDF.type, BO.NameForm):
        forms[str(form)] = [
            _one(graph, form, BO.translatedName),
            _one(graph, form, BO.originalText),
            _one(graph, form, BO.dStrong),
        ]
    for subject in graph.subjects(RDF.type, BO.Passage):
        start, end = _int(graph, subject, BO.fromOrdinal), _int(graph, subject, BO.toOrdinal)
        if start is not None and end is not None:
            book = next((str(o) for o in graph.objects(subject, BO.book)), None)
            passages[str(subject)] = [book, start, end]
    return {"names": names, "forms": forms, "passages": passages, "owners": owners}


def parse_books(ontology: Path) -> dict[str, list]:
    """{book IRI: [USFM code, order, label]} from ontology/*.ttl."""
    files = sorted(Path(ontology).glob("*.ttl"))
    if not files:
        raise ManifestError(f"{ontology}: no Turtle file of the ontology is there")
    graph = rdflib.Graph()
    for path in files:
        graph.parse(path, format="turtle")
    books = {}
    for subject in graph.subjects(RDF.type, BO.Book):
        code = _one(graph, subject, BO.usfmCode)
        if code:
            books[str(subject)] = [code, _int(graph, subject, BO.bookOrder), _one(graph, subject, RDFS.label)]
    return books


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


def fingerprint(records: list[dict], ontology: Path) -> str:
    """One hash of the finished shards (path and SHA-256) and the ontology files, so a changed input is seen."""
    digest = hashlib.sha256(f"index-v{VERSION}\n".encode())
    for record in sorted(records, key=lambda r: r["path"]):
        digest.update(f"{record['path']}\t{record['sha256']}\n".encode())
    for path in sorted(Path(ontology).glob("*.ttl")):
        digest.update(f"{path.name}\t{hashlib.sha256(path.read_bytes()).hexdigest()}\n".encode())
    return digest.hexdigest()


def stored_fingerprint(path: Path) -> str | None:
    """The fingerprint kept in an existing index, or None when the file is missing or unreadable."""
    if not path.is_file():
        return None
    try:
        with closing(sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)) as db:
            row = db.execute("SELECT value FROM meta WHERE key = 'fingerprint'").fetchone()
        return row[0] if row else None
    except sqlite3.Error:
        return None


def collect(build: Path, records: list[dict]) -> dict:
    """Merge the parsed shards; the shard parses are cached by SHA-256 in the build folder and resumable."""
    cache = _load_cache(build / CACHE_NAME)
    fresh = {}
    merged = {"names": {}, "forms": {}, "passages": {}, "owners": {}}
    try:
        for record in progress.track(sorted(records, key=lambda r: r["path"]), "[index] shards", "shard"):
            path, digest = record["path"], record["sha256"]
            old = cache.get(path)
            if isinstance(old, dict) and old.get("sha256") == digest and isinstance(old.get("rows"), dict):
                rows = old["rows"]
            else:
                shard = build / path
                rows = parse_shard(shard) if any(m in shard.read_bytes() for m in MARKERS) else {}
            fresh[path] = {"sha256": digest, "rows": rows}
            for table, items in rows.items():
                for iri, value in items.items():
                    merged[table].setdefault(iri, value)
    finally:
        # A stopped run keeps what it reached; the next run resumes from it.
        kept = {p: e for p, e in cache.items() if p not in fresh and (build / p).is_file()}
        saved = {**kept, **fresh}
        if saved and saved != cache:
            _atomic_write(build / CACHE_NAME, json.dumps({"shards": saved}, sort_keys=True) + "\n")
    return merged


def write_index(target: Path, merged: dict, books: dict, print_fingerprint: str) -> dict:
    """Write the SQLite file through a temporary file renamed at the end; return the row counts."""
    target.parent.mkdir(parents=True, exist_ok=True)
    temp = target.with_name(f".{target.name}.tmp")
    temp.unlink(missing_ok=True)
    db = sqlite3.connect(temp)
    try:
        db.executescript(SCHEMA)
        name_rows = [
            (label or "", "", "", "", iri, iri, kind, "") for iri, (kind, label) in sorted(merged["names"].items())
        ]
        form_rows = [
            (
                "",
                translated or "",
                _bare(original),
                strong or "",
                iri,
                merged["owners"].get(iri, ""),
                "NameForm",
                original or "",
            )
            for iri, (translated, original, strong) in sorted(merged["forms"].items())
        ]
        rows = name_rows + form_rows
        db.executemany("INSERT INTO names VALUES (?,?,?,?,?,?,?,?)", progress.track(rows, "[index] names", "row"))
        db.executemany("INSERT INTO books VALUES (?,?,?,?)", [(iri, *books[iri]) for iri in sorted(books)])
        passages = [
            (iri, book, books[book][0] if book in books else None, start, end)
            for iri, (book, start, end) in sorted(merged["passages"].items())
        ]
        db.executemany("INSERT INTO passages VALUES (?,?,?,?,?)", progress.track(passages, "[index] passages", "row"))
        db.execute("INSERT INTO meta VALUES ('fingerprint', ?)", (print_fingerprint,))
        db.commit()
    except BaseException:
        db.close()
        temp.unlink(missing_ok=True)
        raise
    db.close()
    os.replace(temp, target)
    return {"names": len(name_rows), "forms": len(form_rows), "books": len(books), "passages": len(passages)}


def build(build_dir, ontology, out, keys=None) -> dict:
    """Build the index unless its inputs are unchanged; the report says `skipped` when it did nothing."""
    build_dir, out = Path(build_dir), Path(out)
    keys = list(load_pins() if keys is None else keys)
    records = shard_records(build_dir, keys, finished_only=True)
    print_fingerprint = fingerprint(records, ontology)
    if stored_fingerprint(out) == print_fingerprint:
        with closing(sqlite3.connect(f"file:{out.as_posix()}?mode=ro", uri=True)) as db:
            counts = {
                "names": db.execute("SELECT count(*) FROM names WHERE kind != 'NameForm'").fetchone()[0],
                "forms": db.execute("SELECT count(*) FROM names WHERE kind = 'NameForm'").fetchone()[0],
                "books": db.execute("SELECT count(*) FROM books").fetchone()[0],
                "passages": db.execute("SELECT count(*) FROM passages").fetchone()[0],
            }
        return {**counts, "skipped": True}
    books = parse_books(ontology)
    merged = collect(build_dir, records)
    return {**write_index(out, merged, books, print_fingerprint), "skipped": False}


def main(argv=None, keys=None) -> int:
    parser = argparse.ArgumentParser(
        prog="bible_ontology.retrieval_index", description="Build the SQLite name and passage index (WI-032)."
    )
    parser.add_argument("--build", default="build", help="the build folder of finished shards")
    parser.add_argument("--ontology", default=str(DEFAULT_ONTOLOGY), help="the folder of the ontology Turtle files")
    parser.add_argument("--out", default=str(DEFAULT_OUT), help="the SQLite file to write")
    args = parser.parse_args(argv)
    if not Path(args.build).is_dir():
        print(f"retrieval_index: {args.build} is not a folder", file=sys.stderr)
        return 1
    progress.enable(sys.stderr.isatty())
    try:
        report = build(args.build, args.ontology, args.out, keys)
    except ManifestError as error:
        print(f"retrieval_index: {error}", file=sys.stderr)
        return 1
    state = "unchanged inputs, kept" if report["skipped"] else "written"
    print(f"retrieval_index: {args.out}: {state}")
    for name in ("names", "forms", "books", "passages"):
        print(f"retrieval_index: {name}: {report[name]:,} rows")
    return 0


if __name__ == "__main__":
    sys.exit(main())
