"""The bytes of a whole output folder, and the table of rerun tests that the guard checks (WI-021, FR-016).

`folder_bytes` is what every rerun test compares: each file under the folder (shards, reports, anything else) by its
POSIX path relative to the folder, in sorted order, with its exact bytes. `RERUN_CASES` names, for each key of
`convert.CONVERTERS`, the test file and test that runs the converter twice and compares `folder_bytes`; `uncovered`
lists what is missing, so that a new converter cannot be registered without a rerun case.
"""

import ast
from collections.abc import Mapping
from pathlib import Path

TESTS = Path(__file__).parent

RERUN_CASES: dict[str, tuple[str, str]] = {
    "tipnr": ("test_tipnr_convert.py", "test_the_same_file_gives_the_same_bytes"),
    "nave": ("test_nave_convert.py", "test_the_same_file_gives_the_same_bytes"),
    "cross-references": ("test_openbible_convert.py", "test_the_same_file_gives_the_same_bytes"),
    "topic-scores": ("test_topic_convert.py", "test_the_same_file_gives_the_same_bytes"),
    "geocoding": ("test_geocoding_convert.py", "test_the_same_files_give_the_same_bytes"),
    "name-match": ("test_name_match_convert.py", "test_the_same_files_give_the_same_bytes"),
    "name-match-ai": ("test_suggestions.py", "test_two_runs_with_the_same_answers_give_the_same_bytes"),
    "place-match": ("test_place_match.py", "test_a_rerun_and_more_workers_give_the_same_bytes"),
    "place-match-ai": ("test_place_match_ai.py", "test_two_runs_are_byte_identical"),
    "tvtms": ("test_convert_reports.py", "test_two_runs_give_the_same_bytes"),
}


def folder_bytes(folder: Path) -> dict[str, bytes]:
    """Every file under `folder` by its POSIX relative path, sorted, with its bytes; nothing for a missing folder."""
    folder = Path(folder)
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in sorted(folder.rglob("*")) if p.is_file()}


EQUALITY = frozenset({"assertEqual", "assertDictEqual"})


def _calls_folder_bytes(nodes: list[ast.AST]) -> bool:
    return any(
        isinstance(inner, ast.Call) and isinstance(inner.func, ast.Name) and inner.func.id == "folder_bytes"
        for node in nodes
        for inner in ast.walk(node)
    )


def _equality_operands(node: ast.AST) -> bool:
    """Whether `node` is an equality assertion or comparison that has a `folder_bytes` call among its operands."""
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in EQUALITY:
        return _calls_folder_bytes(list(node.args))
    if isinstance(node, ast.Compare) and all(isinstance(op, ast.Eq) for op in node.ops):
        return _calls_folder_bytes([node.left, *node.comparators])
    return False


def compares_folder_bytes(source: str, method: str) -> bool:
    """Whether the test `method` in `source` asserts an equality with a `folder_bytes` call among its operands.

    A bare call, a comparison of anything else, or an inline comprehension in place of `folder_bytes` is not enough.
    """
    for function in ast.walk(ast.parse(source)):
        if not (isinstance(function, ast.FunctionDef) and function.name == method):
            continue
        if any(_equality_operands(node) for node in ast.walk(function)):
            return True
    return False


def _has_test(path: Path, method: str) -> bool:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    return any(isinstance(n, ast.FunctionDef) and n.name == method for n in ast.walk(tree))


def uncovered(converters: Mapping[str, object], cases: Mapping[str, tuple[str, str]] = RERUN_CASES) -> list[str]:
    """What is wrong with the rerun cases: a converter without one, a case without its test or without its converter."""
    problems = []
    for name in sorted(converters):
        if name not in cases:
            problems.append(f"{name}: no rerun case")
            continue
        file, method = cases[name]
        if not (TESTS / file).is_file():
            problems.append(f"{name}: {file} does not exist")
        elif not _has_test(TESTS / file, method):
            problems.append(f"{name}: {file} has no {method}")
    problems.extend(
        f"{name}: a rerun case for a converter that is not registered"
        for name in sorted(cases)
        if name not in converters
    )
    return problems
