"""Validate the Turtle files a pull request changes against the SHACL shapes (FR-015, adr-027).

Run ``python -m bible_ontology.validate_ttl`` in CI. It takes the changed ``.ttl`` files from ``git diff`` against
``--base`` (``--all`` takes every file, and files named on the command line are used as given). Each file must parse.
An ontology file is checked with the whole ontology against all shapes files, a shapes file must be well-formed SHACL,
and a fixture must report exactly what ``fixture_cases.CASES`` lists for it. The exit code is 0 only when every file passes.
"""

import argparse
import subprocess
import sys
from pathlib import Path

from pyshacl import validate
from pyshacl.errors import ReportableRuntimeError
from rdflib import RDF, Graph, Namespace
from rdflib.plugins.parsers.notation3 import BadSyntax

from bible_ontology.fixture_cases import CASES

SH = Namespace("http://www.w3.org/ns/shacl#")
SHAPES_NS = "https://gamug.github.io/bible-ontology/shapes#"
FIXTURE_ROOT = ("tests", "fixtures", "shapes")


def _load(paths) -> Graph:
    graph = Graph()
    for path in sorted(paths):
        graph.parse(path, format="turtle")
    return graph


def _results(data: Graph, rules: Graph) -> set[tuple[str, str]]:
    """Return (rule name, severity) for every result of a shape check."""
    _, report, _ = validate(data, shacl_graph=rules, inference="none")
    found = set()
    for result in report.subjects(RDF.type, SH.ValidationResult):
        shape = str(report.value(result, SH.sourceShape)).removeprefix(SHAPES_NS)
        severity = str(report.value(result, SH.resultSeverity)).removeprefix(str(SH))
        found.add((shape, severity))
    return found


def _shapes(root: Path) -> Graph:
    return _load((root / "ontology" / "shapes").glob("*.ttl"))


def _fixture(root: Path, folder: str, case: str) -> list[str]:
    data = _load((root / "ontology").glob("*.ttl"))
    if folder == "all":
        data += _load([root.joinpath(*FIXTURE_ROOT, "all", f"{case}.ttl")])
        found = _results(data, _shapes(root))
        return [f"reports {sorted(found)}, expected none"] if found else []
    expected = CASES.get(folder, {}).get(case)
    if expected is None:
        return [f"no entry for {folder}/{case} in fixture_cases.CASES"]
    for name in ("base", case):
        data += _load([root.joinpath(*FIXTURE_ROOT, folder, f"{name}.ttl")])
    found = _results(data, _load([root / "ontology" / "shapes" / f"{folder}.ttl"]))
    if found != expected:
        return [f"reports {sorted(found)}, expected {sorted(expected)}"]
    return []


def check(path: Path, root: Path) -> list[str]:
    """Return the problems with one file; an empty list means it passes."""
    try:
        Graph().parse(path, format="turtle")
    except (BadSyntax, ValueError) as error:
        return [f"does not parse: {error}"]
    parts = path.resolve().relative_to(root.resolve()).parts
    if parts[:2] == ("ontology", "shapes"):
        try:
            validate(Graph(), shacl_graph=Graph().parse(path, format="turtle"), meta_shacl=True)
        except ReportableRuntimeError as error:
            return [f"is not well-formed SHACL: {error.message}"]
        return []
    if len(parts) == 2 and parts[0] == "ontology":
        found = _results(_load((root / "ontology").glob("*.ttl")), _shapes(root))
        return [f"{rule} ({severity})" for rule, severity in sorted(found) if severity == "Violation"]
    if parts[:3] == FIXTURE_ROOT and len(parts) == 5 and parts[4] != "base.ttl":
        return _fixture(root, parts[3], Path(parts[4]).stem)
    return []


def changed(root: Path, base: str) -> list[Path]:
    """The .ttl files changed since ``base`` that still exist."""
    out = subprocess.run(
        ["git", "diff", "--name-only", "--diff-filter=d", f"{base}...HEAD", "--", "*.ttl"],
        cwd=root,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    return [root / line for line in out.splitlines() if line]


def check_whole_graph(folder: Path, root: Path, jobs: int = 1) -> int:
    """Check every Turtle file under `folder`, merged with the ontology, against all the shapes (release step, adr-036).

    The shape check is `checking.check_graph`, the one the conversion uses. Returns the number of violations."""
    from bible_ontology.checking import check_graph

    files = sorted(folder.rglob("*.ttl"))
    if not files:
        print(f"FAIL {folder}: no Turtle file to check")
        return 1
    data = _load((root / "ontology").glob("*.ttl"))
    data += _load(files)
    found = check_graph(data, _shapes(root), jobs=jobs)
    violations = [f for f in found if f.severity != "Warning"]
    for finding in violations[:10]:
        print(f"FAIL {finding.node}: {finding.message or 'shape violation'}")
    print(f"{len(files)} files, {len(found) - len(violations)} warnings, {len(violations)} violations")
    return len(violations)


def main(argv=None, root: Path | None = None) -> int:
    parser = argparse.ArgumentParser(prog="bible_ontology.validate_ttl", description="Validate changed Turtle files.")
    parser.add_argument("files", nargs="*", type=Path, help="files to check instead of the diff")
    parser.add_argument("--base", default="origin/master", help="the pull request base to diff against")
    parser.add_argument("--all", action="store_true", help="check every Turtle file")
    parser.add_argument("--graph", type=Path, help="check the whole graph of the Turtle files in this folder")
    args = parser.parse_args(argv)
    root = root or Path(__file__).resolve().parents[2]

    if args.graph:
        return 1 if check_whole_graph(args.graph, root) else 0
    if args.files:
        files = [path if path.is_absolute() else root / path for path in args.files]
    elif args.all:
        files = sorted(root.joinpath("ontology").rglob("*.ttl")) + sorted(root.joinpath(*FIXTURE_ROOT).rglob("*.ttl"))
    else:
        files = changed(root, args.base)
    if not files:
        print("No Turtle file changed: nothing to validate.")
        return 0

    failed = 0
    for path in files:
        problems = check(path, root)
        label = path.resolve().relative_to(root.resolve()).as_posix()
        print(f"{'FAIL' if problems else 'ok  '} {label}")
        for problem in problems:
            print(f"     {problem}")
        failed += bool(problems)
    print(f"{len(files) - failed} of {len(files)} files pass")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
