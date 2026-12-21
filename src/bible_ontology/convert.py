"""Convert one pinned source: fetch, convert, validate, write (UC-003).

    uv run python -m bible_ontology.convert <source> [--out build]

Each importer adds its converter to CONVERTERS. A converter gets the verified input paths by file
name and the Source pin, and returns one graph per shard kind.
"""

import argparse
import sys
from collections.abc import Callable, Mapping
from pathlib import Path

from pyshacl import validate
from rdflib import RDF, Graph, Namespace

from bible_ontology.claims import add_source
from bible_ontology.fetch import CACHE, FetchError, fetch
from bible_ontology.pins import Source, load_pins
from bible_ontology.shards import write_shards

ONTOLOGY = Path(__file__).parents[2] / "ontology"
SH = Namespace("http://www.w3.org/ns/shacl#")

Converter = Callable[[Mapping[str, Path], Source], Mapping[str, Graph]]
CONVERTERS: dict[str, Converter] = {}


class ConversionError(RuntimeError):
    """The content does not pass; nothing is written."""


def _load(folder: Path, into: Graph) -> Graph:
    for path in sorted(folder.glob("*.ttl")):
        into.parse(path, format="turtle")
    return into


def check(kinds: Mapping[str, Graph]) -> int:
    """Validate the whole output against the shapes; return the warnings, raise on a violation."""
    data = _load(ONTOLOGY, Graph())
    for graph in kinds.values():
        data += graph
    _, report, _ = validate(data, shacl_graph=_load(ONTOLOGY / "shapes", Graph()), inference="none")
    warnings, violations = 0, []
    for result in report.subjects(RDF.type, SH.ValidationResult):
        if report.value(result, SH.resultSeverity) == SH.Warning:
            warnings += 1
        else:
            node, message = report.value(result, SH.focusNode), report.value(result, SH.resultMessage)
            violations.append(f"  {node}: {str(message).splitlines()[0] if message else 'shape violation'}")
    if violations:
        shown = "\n".join(sorted(violations)[:10])
        raise ConversionError(f"{len(violations)} shape violation(s), nothing written:\n{shown}")
    return warnings


def run(source: Source, converter: Converter, out: Path, cache: Path = CACHE) -> tuple[list[Path], int]:
    kinds = dict(converter(fetch(source, cache), source))
    if "source" in kinds:
        raise ConversionError("the shard kind 'source' is reserved for the Source node")
    kinds["source"] = Graph()
    add_source(kinds["source"], source)
    warnings = check(kinds)
    return write_shards(out, source.id, kinds), warnings


def main(argv=None, pins=None, converters=None) -> int:
    parser = argparse.ArgumentParser(prog="bible_ontology.convert", description="Convert one pinned source.")
    parser.add_argument("source", help="source id in sources.toml")
    parser.add_argument("--out", type=Path, default=Path("build"), help="output folder (default: build)")
    parser.add_argument("--cache", type=Path, default=CACHE, help="kept copies of the inputs")
    args = parser.parse_args(argv)
    pins = load_pins() if pins is None else pins
    converters = CONVERTERS if converters is None else converters
    try:
        if args.source not in pins:
            raise ConversionError(f"no source {args.source!r}; sources.toml has: {', '.join(pins)}")
        if args.source not in converters:
            raise ConversionError(f"no converter for {args.source!r} yet")
        paths, warnings = run(pins[args.source], converters[args.source], args.out, args.cache)
    except (ConversionError, FetchError, ValueError, OSError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    for path in paths:
        print(path)
    print(f"{len(paths)} file(s), {warnings} warning(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
