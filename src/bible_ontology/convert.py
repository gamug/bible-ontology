"""Convert one pinned source: fetch, convert, validate, write (UC-003).

    uv run python -m bible_ontology.convert <source> [--out build] [--jobs N]

Each importer adds its converter to CONVERTERS. A converter gets the verified input paths by file
name and the Source pin, and returns one graph per shard kind, or a Converted with what it skipped; the skipped items are
written to <out>/<source>.report.tsv.

The shape check runs in chunks on --jobs worker processes and prints its progress on stderr (adr-019).
Finished chunks are kept in <out>/<source>.work, so a stopped run, or a repeated one on the same
content, only does what is left; the folder is removed once the shards are written.
"""

import argparse
import os
import shutil
import sys
from collections.abc import Callable, Mapping
from pathlib import Path

from rdflib import Graph, Namespace

from bible_ontology.checking import CHUNK, Progress, WorkerError, check_graph
from bible_ontology.claims import add_source
from bible_ontology.fetch import CACHE, FetchError, fetch
from bible_ontology.geocoding_import import convert as convert_geocoding
from bible_ontology.name_match import convert as convert_name_match
from bible_ontology.nave_import import convert as convert_nave
from bible_ontology.openbible_import import convert as convert_openbible
from bible_ontology.pins import Source, load_pins
from bible_ontology.report import Converted, report_text
from bible_ontology.shards import write_shards
from bible_ontology.tipnr_import import convert as convert_tipnr
from bible_ontology.topic_import import convert as convert_topics
from bible_ontology.tvtms import convert as convert_tvtms

ONTOLOGY = Path(__file__).parents[2] / "ontology"
SH = Namespace("http://www.w3.org/ns/shacl#")

Converter = Callable[[Mapping[str, Path], Source], Converted | Mapping[str, Graph]]
CONVERTERS: dict[str, Converter] = {
    "tipnr": convert_tipnr,
    "nave": convert_nave,
    "cross-references": convert_openbible,
    "topic-scores": convert_topics,
    "geocoding": convert_geocoding,
    "name-match": convert_name_match,
    "tvtms": convert_tvtms,
}


class ConversionError(RuntimeError):
    """The content does not pass; nothing is written."""


def _load(folder: Path, into: Graph) -> Graph:
    for path in sorted(folder.glob("*.ttl")):
        into.parse(path, format="turtle")
    return into


def check(kinds: Mapping[str, Graph], jobs: int = 1, work: Path | None = None, progress=None) -> int:
    """Validate the whole output against the shapes; return the warnings, raise on a violation."""
    data = _load(ONTOLOGY, Graph())
    for graph in kinds.values():
        data += graph
    try:
        found = check_graph(
            data, _load(ONTOLOGY / "shapes", Graph()), work=work, jobs=jobs, chunk=CHUNK, progress=progress
        )
    except WorkerError as error:
        raise ConversionError(
            f"{error}. Run the same command again to resume, with fewer --jobs if memory ran out"
        ) from error
    violations = [f"  {f.node}: {f.message or 'shape violation'}" for f in found if f.severity != "Warning"]
    if violations:
        shown = "\n".join(sorted(violations)[:10])
        raise ConversionError(f"{len(violations)} shape violation(s), nothing written:\n{shown}")
    return len(found)


_SHOWN = [float("-inf")]  # when the last line was printed; run() resets it


def _clock(seconds: float) -> str:
    minutes, seconds = divmod(int(seconds), 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours}h{minutes:02}m" if hours else f"{minutes}m{seconds:02}s"


def _progress_line(progress: Progress) -> None:
    """Print where the check stands on stderr, at most every 5 seconds, always at the start and the end."""
    if progress.elapsed - _SHOWN[0] < 5 and 0 < progress.done < progress.chunks:
        return
    _SHOWN[0] = progress.elapsed
    left = progress.seconds_left
    parts = [
        f"checked {progress.done}/{progress.chunks} chunks",
        f"{progress.nodes_done}/{progress.nodes} nodes",
        f"{progress.warnings} warning(s), {progress.violations} violation(s)",
        f"{_clock(progress.elapsed)} elapsed",
    ]
    if left is not None and progress.done < progress.chunks:
        parts.append(f"about {_clock(left)} left")
    if progress.reused:
        parts.append(f"{progress.reused} reused")
    print(", ".join(parts), file=sys.stderr, flush=True)


def run(
    source: Source, converter: Converter, out: Path, cache: Path = CACHE, jobs: int = 1
) -> tuple[list[Path], int, int]:
    """Convert, check, then write the shards and the report; return the files, warnings and skipped count."""
    made = converter(fetch(source, cache), source)
    if not isinstance(made, Converted):
        made = Converted(made)
    kinds = dict(made.kinds)
    if "source" in kinds:
        raise ConversionError("the shard kind 'source' is reserved for the Source node")
    kinds["source"] = Graph()
    add_source(kinds["source"], source)
    work = out / f"{source.id}.work"
    _SHOWN[0] = float("-inf")
    warnings = check(kinds, jobs, work, _progress_line)
    paths = write_shards(out, source.id, kinds)
    shutil.rmtree(work, ignore_errors=True)
    report = out / f"{source.id}.report.tsv"
    report.write_text(report_text(made.skipped), encoding="utf-8", newline="\n")
    return [*paths, report], warnings, len(made.skipped)


def default_jobs() -> int:
    """One worker fewer than the processors, at most 8: each holds the whole graph in memory."""
    return max(1, min((os.cpu_count() or 2) - 1, 8))


def _positive(text: str) -> int:
    if not text.isdigit() or int(text) < 1:
        raise argparse.ArgumentTypeError(f"{text!r} is not a number of workers, 1 or more")
    return int(text)


def main(argv=None, pins=None, converters=None) -> int:
    parser = argparse.ArgumentParser(prog="bible_ontology.convert", description="Convert one pinned source.")
    parser.add_argument("source", help="source id in sources.toml")
    parser.add_argument("--out", type=Path, default=Path("build"), help="output folder (default: build)")
    parser.add_argument("--cache", type=Path, default=CACHE, help="kept copies of the inputs")
    parser.add_argument(
        "--jobs", type=_positive, default=default_jobs(), help="worker processes (default: %(default)s)"
    )
    args = parser.parse_args(argv)
    pins = load_pins() if pins is None else pins
    converters = CONVERTERS if converters is None else converters
    try:
        if args.source not in pins:
            raise ConversionError(f"no source {args.source!r}; sources.toml has: {', '.join(pins)}")
        if args.source not in converters:
            raise ConversionError(f"no converter for {args.source!r} yet")
        paths, warnings, skipped = run(pins[args.source], converters[args.source], args.out, args.cache, args.jobs)
    except (ConversionError, FetchError, ValueError, OSError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("stopped; run the same command again to resume from the chunks already checked", file=sys.stderr)
        return 130
    for path in paths:
        print(path)
    print(f"{len(paths)} file(s), {warnings} warning(s), {skipped} skipped (see {paths[-1].name})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
