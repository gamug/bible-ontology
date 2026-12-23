"""Convert every pinned source in one command and copy the reports to `reports/` (adr-026, adr-025).

    uv run python -m bible_ontology.run_all

Each source runs as `bible_ontology.convert` does, with a progress bar in every stage. The run stops at the
first source that fails and says which; run the same command again and the sources that finished are
converted again quickly, while the shape check of the one that stopped resumes from its kept chunks.
Nothing is uploaded.
"""

from __future__ import annotations

import argparse
import hashlib
import sys
import time
from pathlib import Path

from bible_ontology import convert
from bible_ontology.fetch import CACHE
from bible_ontology.pins import load_pins

_PACKAGE = Path(__file__).parent
ORDER = ("tipnr", "nave", "cross-references", "topic-scores", "geocoding", "name-match", "place-match", "tvtms")


def _clock(seconds: float) -> str:
    return convert._clock(seconds)


def _code_key() -> str:
    """A hash of every script and ontology file: a change to one of them makes a finished source stale."""
    digest = hashlib.sha256()
    for path in sorted([*_PACKAGE.glob("*.py"), *convert.ONTOLOGY.rglob("*.ttl")]):
        digest.update(path.name.encode() + b"\0" + path.read_bytes() + b"\0")
    return digest.hexdigest()


def _stamp(source, code: str) -> str:
    """What a finished conversion was made from: the pin (its files and their hashes) and the code."""
    return hashlib.sha256(f"{source!r}\n{code}".encode()).hexdigest()


def _finished(name: str, source, args) -> bool:
    """True when `name` was converted from these inputs and this code, and its outputs are still there."""
    marker = args.out / f"{name}.done"
    return (
        marker.is_file()
        and marker.read_text(encoding="utf-8") == _stamp(source, _code_key())
        and (args.reports / f"{name}.report.tsv").is_file()
        and (args.out / name).is_dir()
    )


def main(argv=None, pins=None, converters=None, order=ORDER) -> int:
    parser = argparse.ArgumentParser(prog="bible_ontology.run_all", description="Convert every pinned source.")
    parser.add_argument("--out", type=Path, default=Path("build"), help="output folder (default: build)")
    parser.add_argument("--cache", type=Path, default=CACHE, help="kept copies of the inputs")
    parser.add_argument("--reports", type=Path, default=Path("reports"), help="where the reports go (default: reports)")
    parser.add_argument("--jobs", type=convert._positive, default=convert.default_jobs(), help="worker processes")
    parser.add_argument("--bars", action=argparse.BooleanOptionalAction, default=None, help="progress bars on or off")
    parser.add_argument("--force", action="store_true", help="convert again the sources already converted")
    parser.add_argument("--only", nargs="+", metavar="SOURCE", help="convert only these sources, in the usual order")
    args = parser.parse_args(argv)

    pins = load_pins() if pins is None else pins
    unknown = [name for name in args.only or () if name not in order]
    if unknown:
        print(
            f"error: not a source of this run: {', '.join(unknown)}; the sources are {', '.join(order)}",
            file=sys.stderr,
        )
        return 2
    chosen = [name for name in order if args.only is None or name in args.only]

    started = time.monotonic()
    for number, name in enumerate(chosen, start=1):
        print(f"\n=== [{number}/{len(chosen)}] {name}", file=sys.stderr, flush=True)
        if not args.force and name in pins and _finished(name, pins[name], args):
            print(
                f"{name}: already converted from these inputs and this code (--force converts it again)",
                file=sys.stderr,
            )
            continue
        began = time.monotonic()
        command = [name, "--out", str(args.out), "--cache", str(args.cache), "--reports", str(args.reports)]
        command += ["--jobs", str(args.jobs)]
        if args.bars is not None:
            command.append("--bars" if args.bars else "--no-bars")
        code = convert.main(command, pins=pins, converters=converters)
        if code != 0:
            print(f"\nstopped at {name}: run the same command again to resume", file=sys.stderr)
            return code
        (args.out / f"{name}.done").write_text(_stamp(pins[name], _code_key()), encoding="utf-8")
        print(f"=== {name} done in {_clock(time.monotonic() - began)}", file=sys.stderr, flush=True)
    print(
        f"\n{len(chosen)} of {len(chosen)} sources converted in {_clock(time.monotonic() - started)}; "
        f"the reports are in {args.reports}",
        file=sys.stderr,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
