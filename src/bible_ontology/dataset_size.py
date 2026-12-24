"""Size estimate of the ontology and triples dataset: shards, bytes and triples per source (WI-031, FR-024)."""

import argparse
import datetime
import json
import os
import sys
from pathlib import Path

import rdflib
from rdflib import OWL, RDF, RDFS

from bible_ontology import progress
from bible_ontology.manifest import ManifestError, shard_records
from bible_ontology.passage import BO
from bible_ontology.pins import load_pins

DEFAULT_OUT = Path(__file__).resolve().parents[2] / "docs" / "design" / "dataset-size.md"
DEFAULT_ONTOLOGY = Path(__file__).resolve().parents[2] / "ontology"
DIMENSION = 768  # multilingual-e5-base (adr-035); int8 gives one byte per dimension
CACHE_NAME = "retrieval-size.json"
TBOX = "TBox term"
TBOX_CLASS = "TBox"
# (class shown, the type to look for in a shard, the text property); the order of the table
SHARD_CLASSES = [
    ("bo:AiDescription", BO.AiDescription, BO.descriptionText),
    ("bo:Topic", BO.Topic, BO.labelEn),
    ("bo:SearchTopic", BO.SearchTopic, BO.labelEn),
]
TERM_TYPES = {OWL.Class, OWL.ObjectProperty, OWL.DatatypeProperty, OWL.AnnotationProperty, OWL.FunctionalProperty}


def measure(build, keys=None) -> list[dict]:
    """One row per source key. `shards` is None (not built) when the source has no finished build."""
    keys = list(load_pins() if keys is None else keys)
    records = shard_records(Path(build), keys, finished_only=True)
    rows = []
    for key in keys:
        own = [r for r in records if r["path"].split("/", 1)[0] == key]
        row = {"key": key, "shards": None, "bytes": None, "triples": None, "aiBytes": None, "aiTriples": None}
        if own:
            ai = [r for r in own if r["aiWritten"]]
            row.update(
                shards=len(own),
                bytes=sum(r["bytes"] for r in own),
                triples=sum(r["triples"] for r in own),
                aiBytes=sum(r["bytes"] for r in ai),
                aiTriples=sum(r["triples"] for r in ai),
            )
        rows.append(row)
    return rows


def total(rows: list[dict]) -> dict:
    """The sums over the built sources only; `built` and `sources` say how many of how many."""
    built = [r for r in rows if r["shards"] is not None]
    return {
        "sources": len(rows),
        "built": len(built),
        "shards": sum(r["shards"] for r in built),
        "bytes": sum(r["bytes"] for r in built),
        "triples": sum(r["triples"] for r in built),
        "aiBytes": sum(r["aiBytes"] for r in built),
        "aiTriples": sum(r["aiTriples"] for r in built),
    }


def _mib(value: int) -> str:
    return f"{value / 1048576:.1f} MiB"


def _cells(row: dict) -> list[str]:
    if row["shards"] is None:
        return ["not built"] * 5
    return [
        str(row["shards"]),
        f"{row['bytes']:,} ({_mib(row['bytes'])})",
        f"{row['triples']:,}",
        f"{row['aiBytes']:,} ({_mib(row['aiBytes'])})",
        f"{row['aiTriples']:,}",
    ]


def render(rows: list[dict], date: str) -> str:
    """The Markdown document: not hard-wrapped, LF line ends."""
    sums = total(rows)
    lines = [
        "# Size of the ontology and triples dataset",
        "",
        (
            f"Measured on {date} by `uv run python -m bible_ontology.dataset_size --build build`. "
            f"{sums['built']} of {sums['sources']} sources of `sources.toml` have a finished build."
        ),
        "",
        "## Assumptions",
        "",
        "- The shards are uploaded as Turtle, as they are in `build/`, uncompressed.",
        "- Hugging Face storage overhead and any compression are not decided.",
        "- A source with no finished build (no `build/<source>.done`) or with no shard is `not built`, never zero, and is left out of the total.",
        (
            "- The AI-written part is the shards made from the answers of the model (`name-match-ai`, `place-match-ai` "
            "and the TIPNR `description` shards), as the release manifest marks them (ADR-034). "
            "A source with no such shard in the build shows 0, so 0 means none built yet, not none planned."
        ),
        "- Triples are counted by rdflib, one count per shard, kept in `build/<source>.triples.json`.",
        "",
        "## Table",
        "",
        "| Source | Shards | Bytes | Triples | AI-written bytes | AI-written triples |",
        "| :--- | ---: | ---: | ---: | ---: | ---: |",
    ]
    lines += [f"| `{row['key']}` | " + " | ".join(_cells(row)) + " |" for row in rows]
    lines.append(
        "| **Total (built sources)** | "
        + " | ".join(
            _cells(
                {
                    "shards": sums["shards"],
                    "bytes": sums["bytes"],
                    "triples": sums["triples"],
                    "aiBytes": sums["aiBytes"],
                    "aiTriples": sums["aiTriples"],
                }
            )
        )
        + " |"
    )
    return "\n".join(lines) + "\n"


def parse_shard_texts(path: Path) -> dict[str, dict[str, str]]:
    """{class: {subject IRI: text}} for the retrieval classes found in one shard (first text in sorted order)."""
    graph = rdflib.Graph()
    graph.parse(path, format="turtle")
    found = {}
    for name, rdf_class, text_property in SHARD_CLASSES:
        rows = {}
        for subject in graph.subjects(RDF.type, rdf_class):
            texts = sorted(str(o) for o in graph.objects(subject, text_property))
            if texts and texts[0]:
                rows[str(subject)] = texts[0]
        found[name] = rows
    return found


def _parse_shard(path: Path) -> dict:
    """{class: {subject IRI: characters of its text}} for the retrieval classes found in one shard."""
    return {name: {i: len(t) for i, t in rows.items()} for name, rows in parse_shard_texts(path).items()}


def can_hold(data: bytes) -> bool:
    """A shard with neither word cannot hold a Topic, SearchTopic or AiDescription, so it is not parsed."""
    return b"Topic" in data or b"AiDescription" in data


def _load_cache(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    shards = data.get("shards") if isinstance(data, dict) else None
    return shards if isinstance(shards, dict) else {}


def _save_cache(path: Path, shards: dict) -> None:
    temp = path.with_name(path.name + ".tmp")
    temp.write_text(json.dumps({"shards": shards}, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(temp, path)


def tbox_parts(ontology: Path) -> dict[str, list[str]]:
    """{term IRI: [label, comment]} (the parts that exist) for the `bo:` classes and properties of ontology/*.ttl."""
    graph = rdflib.Graph()
    files = sorted(Path(ontology).glob("*.ttl"))
    if not files:
        raise ManifestError(f"{ontology}: no Turtle file of the ontology is there")
    for path in files:
        graph.parse(path, format="turtle")
    rows = {}
    for subject in set(graph.subjects(RDF.type, None)):
        if not str(subject).startswith(str(BO)):
            continue
        if not TERM_TYPES.intersection(graph.objects(subject, RDF.type)):
            continue
        parts = []
        for predicate in (RDFS.label, RDFS.comment):
            texts = sorted(str(o) for o in graph.objects(subject, predicate))
            if texts and texts[0]:
                parts.append(texts[0])
        if parts:
            rows[str(subject)] = parts
    return rows


def _tbox(ontology: Path) -> dict[str, int]:
    """{term IRI: characters of its label and comment} for the `bo:` classes and properties of ontology/*.ttl."""
    return {iri: sum(len(p) for p in parts) for iri, parts in tbox_parts(ontology).items()}


def measure_retrieval(build, ontology=None, keys=None) -> list[dict]:
    """One row per class: rows, characters of embedded text, vector dimension and bytes (int8, one byte a dimension).

    Counted by parsing the finished shards that can hold the classes (a subject seen in several shards counts once)
    and the ontology files. Per-shard counts are kept in `<build>/retrieval-size.json` keyed by SHA-256, so a stop
    resumes and a rerun parses nothing that did not change.
    """
    build = Path(build)
    keys = list(load_pins() if keys is None else keys)
    records = shard_records(build, keys, finished_only=True)
    cache = _load_cache(build / CACHE_NAME)
    fresh = {}
    merged: dict[str, dict] = {name: {} for name, _, _ in SHARD_CLASSES}
    try:
        for record in progress.track(records, "[size] retrieval", "shard"):
            path, digest = record["path"], record["sha256"]
            old = cache.get(path)
            if isinstance(old, dict) and old.get("sha256") == digest and isinstance(old.get("classes"), dict):
                classes = old["classes"]
            else:
                shard = build / path
                classes = _parse_shard(shard) if can_hold(shard.read_bytes()) else {}
            fresh[path] = {"sha256": digest, "classes": classes}
            for name, rows in classes.items():
                for iri, chars in rows.items():
                    merged[name].setdefault(iri, chars)
    finally:
        # A stopped run keeps what it reached; the next run resumes from it.
        kept = {p: e for p, e in cache.items() if p not in fresh and (build / p).is_file()}
        saved = {**kept, **fresh}
        if saved and saved != cache:
            _save_cache(build / CACHE_NAME, saved)
    merged[TBOX] = _tbox(DEFAULT_ONTOLOGY if ontology is None else ontology)
    rows = []
    for name in [*(n for n, _, _ in SHARD_CLASSES), TBOX]:
        count = len(merged[name])
        rows.append(
            {
                "class": name,
                "rows": count,
                "chars": sum(merged[name].values()),
                "dim": DIMENSION,
                "vectorBytes": count * DIMENSION,
            }
        )
    return rows


def render_retrieval(rows: list[dict], date: str) -> str:
    """The retrieval section: the table by class, the parts not decided and the assumptions. LF line ends."""
    lines = [
        "## Retrieval dataset estimate",
        "",
        (
            f"Measured on {date} by parsing the finished shards of `build/` and the `ontology/*.ttl` files (ADR-035). "
            "No model is loaded and no vector is computed: the vector bytes are rows times the dimension."
        ),
        "",
        "### Assumptions",
        "",
        "- The model is `multilingual-e5-base`, 768 dimensions, with int8 for the parameters and for the output, so one vector is 768 bytes.",
        "- The text fields counted are `bo:descriptionText` (AI descriptions), `bo:labelEn` (topics and search topics) and the `rdfs:label` and `rdfs:comment` of each `bo:` class and property (TBox terms), as characters of the text.",
        '- The prefix the model expects ("passage: ") is NOT counted in the characters.',
        "- A subject found in several shards counts once, so a topic that appears in two sources is one row.",
        "- A term with no text, or a subject with no text property, has no row. A subject counts only when its type and its text are in the same shard (a topic typed in one shard and labelled in another is missed; not checked across shards).",
        "- A subject typed as both a topic and a search topic counts in each class, and the total sums the classes.",
        "- A class whose source has no finished build is shown as 0 and marked: 0 means none built yet, not none planned.",
        "",
        "### Table",
        "",
        "| Class | Rows | Characters of text | Dimension | int8 bytes per vector | Vector bytes in total |",
        "| :--- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for row in rows:
        mark = " (note 1)" if row["rows"] == 0 else ""
        lines.append(
            f"| `{row['class']}`{mark} | {row['rows']:,} | {row['chars']:,} | {row['dim']} | {row['dim']} "
            f"| {row['vectorBytes']:,} ({_mib(row['vectorBytes'])}) |"
            if row["class"] != TBOX
            else f"| {row['class']}s{mark} | {row['rows']:,} | {row['chars']:,} | {row['dim']} | {row['dim']} "
            f"| {row['vectorBytes']:,} ({_mib(row['vectorBytes'])}) |"
        )
    lines.append(
        f"| **Total** | {sum(r['rows'] for r in rows):,} | {sum(r['chars'] for r in rows):,} | {DIMENSION} | {DIMENSION} "
        f"| {sum(r['vectorBytes'] for r in rows):,} ({_mib(sum(r['vectorBytes'] for r in rows))}) |"
    )
    lines.append("")
    if any(r["rows"] == 0 for r in rows):
        lines += [
            "Note 1: 0 rows because the source is not built for that class, so no finished shard holds it yet. It is not hidden and it is not a measured absence.",
            "",
        ]
    lines += [
        "### Not decided",
        "",
        "- The name index size (SQLite full-text search): not decided here, not measured by this tool; the index is measured in docs/design/retrieval-dataset.md.",
        "- The passage index size (SQLite integer ranges): not decided here, not measured by this tool; the index is measured in docs/design/retrieval-dataset.md.",
        "- The Parquet overhead (column metadata, compression): not decided here, not measured by this tool; docs/design/retrieval-dataset.md holds a proxy, and the real size is not decided until the owner's GPU run.",
    ]
    return "\n".join(lines) + "\n"


def write(path: Path, text: str) -> None:
    """A temporary file renamed at the end, so a stop leaves no half file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(f".{path.name}.tmp")
    temp.write_text(text, encoding="utf-8", newline="\n")
    os.replace(temp, path)


def main(argv=None, keys=None) -> int:
    parser = argparse.ArgumentParser(
        prog="bible_ontology.dataset_size", description="Estimate the size of the ontology and triples dataset."
    )
    parser.add_argument("--build", default="build", help="the build folder of finished shards")
    parser.add_argument("--ontology", default=str(DEFAULT_ONTOLOGY), help="the folder of the ontology Turtle files")
    parser.add_argument(
        "--out", default=None, help=f"write the Markdown here (for example {DEFAULT_OUT.name}); else print"
    )
    parser.add_argument("--date", default=None, help="the date in the text, YYYY-MM-DD (default: today)")
    args = parser.parse_args(argv)
    build = Path(args.build)
    if not build.is_dir():
        print(f"dataset_size: {build} is not a folder", file=sys.stderr)
        return 1
    progress.enable(sys.stderr.isatty())
    date = args.date or datetime.date.today().isoformat()
    try:
        rows = measure(build, keys)
        retrieval = measure_retrieval(build, args.ontology, keys)
    except ManifestError as error:
        print(f"dataset_size: {error}", file=sys.stderr)
        return 1
    text = render(rows, date) + "\n" + render_retrieval(retrieval, date)
    if args.out:
        write(Path(args.out), text)
        print(f"dataset_size: wrote {args.out}")
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
