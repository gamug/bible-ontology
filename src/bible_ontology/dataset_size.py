"""Size estimate of the ontology and triples dataset: shards, bytes and triples per source (WI-031, FR-024)."""

import argparse
import datetime
import os
import sys
from pathlib import Path

from bible_ontology.manifest import ManifestError, shard_records
from bible_ontology.pins import load_pins

DEFAULT_OUT = Path(__file__).resolve().parents[2] / "docs" / "design" / "dataset-size.md"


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
    parser.add_argument(
        "--out", default=None, help=f"write the Markdown here (for example {DEFAULT_OUT.name}); else print"
    )
    parser.add_argument("--date", default=None, help="the date in the text, YYYY-MM-DD (default: today)")
    args = parser.parse_args(argv)
    build = Path(args.build)
    if not build.is_dir():
        print(f"dataset_size: {build} is not a folder", file=sys.stderr)
        return 1
    try:
        rows = measure(build, keys)
    except ManifestError as error:
        print(f"dataset_size: {error}", file=sys.stderr)
        return 1
    text = render(rows, args.date or datetime.date.today().isoformat())
    if args.out:
        write(Path(args.out), text)
        print(f"dataset_size: wrote {args.out}")
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
