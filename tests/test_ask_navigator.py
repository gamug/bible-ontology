# ruff: noqa: F811 - the fixture `world` is imported from test_ask
"""TASK-139: the console options of the navigator, the citation post-check and the trace (fakes only)."""

import builtins
import contextlib
import io
import json
import subprocess
import sys
from pathlib import Path

import pytest
from test_ask import ANSWER, FEATURES, FakeChat, FakeRetriever, Typed, args, world  # noqa: F401

from bible_ontology import ask


def test_the_post_check_accepts_a_read_reference():
    assert ask.check_citations("Dios creó [GEN 1:1].", ["GEN 1:1"]) == []


def test_the_post_check_flags_an_unread_reference_once():
    assert ask.check_citations("Véase JHN 3:16 y otra vez JHN 3:16.", ["GEN 1:1"]) == ["JHN 3:16"]


def test_the_post_check_does_not_confuse_verse_1_with_verse_10():
    assert ask.check_citations("Mira GEN 1:10.", ["GEN 1:1"]) == ["GEN 1:10"]


def test_a_range_is_accepted_only_if_every_verse_was_read():
    read = ["GEN 1:2", "GEN 1:3", "GEN 1:4"]
    assert ask.check_citations("Ver GEN 1:2-4.", read) == []
    assert ask.check_citations("Ver GEN 1:2-5.", read) == ["GEN 1:2-5"]


def test_a_chapter_citation_needs_one_verse_read_in_it():
    assert ask.check_citations("Todo GEN 1.", ["GEN 1:3"]) == []
    assert ask.check_citations("Todo GEN 2.", ["GEN 1:3"]) == ["GEN 2"]


def test_an_answer_without_references_has_nothing_to_flag():
    assert ask.check_citations("No encontré nada.", []) == []


@pytest.mark.parametrize(("code", "name"), [("es", "Spanish"), ("en", "English"), ("EN", "English"), ("xx", "xx")])
def test_the_language_code_becomes_a_language_name(code, name):
    assert ask.language_name(code) == name


# --- the console: pipeline default, the missing group


def console(world, lines, *extra, chat=None, model=None):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stderr(err):
        code = ask.main(
            args(world, *extra),
            retriever=FakeRetriever(),
            chat=chat if chat is not None else FakeChat(FEATURES, ANSWER),
            input_fn=Typed(*lines),
            out=out,
            model=model,
        )
    return code, out.getvalue(), err.getvalue()


def test_the_pipeline_agent_never_imports_strands(world):
    root = Path(__file__).resolve().parent.parent
    code = (
        "import sys, io\nfrom bible_ontology import ask\n"
        "assert 'strands' not in sys.modules\n"
        "try:\n    ask.main(['--agent', 'pipeline', '--retrieval', 'nowhere'], out=io.StringIO())\n"
        "except SystemExit:\n    pass\n"
        "assert 'strands' not in sys.modules and 'bible_ontology.navigator_strands' not in sys.modules\n"
    )
    done = subprocess.run(
        [sys.executable, "-c", code], cwd=root, capture_output=True, text=True, timeout=120, check=False
    )
    assert done.returncode == 0, done.stderr


def test_a_missing_agent_group_exits_2_naming_the_group_without_a_traceback(world, monkeypatch):
    monkeypatch.delitem(sys.modules, "bible_ontology.navigator_strands", raising=False)
    monkeypatch.delattr("bible_ontology.navigator_strands", raising=False)
    real = builtins.__import__

    def refuse(name, globals=None, locals=None, fromlist=(), level=0):
        if name == "strands" or name.startswith("strands.") or "navigator_strands" in (name, *(fromlist or ())):
            raise ModuleNotFoundError("No module named 'strands'", name="strands")
        return real(name, globals, locals, fromlist, level)

    monkeypatch.setattr(builtins, "__import__", refuse)
    code, out, err = console(world, ["Who?"], "--agent", "navigator")
    assert code == 2
    assert "uv sync --group agent" in err
    assert "Traceback" not in err and "Traceback" not in out
    assert out == ""


def test_an_unknown_agent_is_refused_by_the_parser(world):
    with pytest.raises(SystemExit):
        console(world, [], "--agent", "other")


LONG = "En el principio creó Dios los cielos y la tierra y la tierra estaba desordenada y vacía y las tinieblas"


class FakeSession:
    def __init__(self, arguments):
        self.trace = [
            {"tool": "search_text", "arguments": arguments, "references": ["GEN 1:1"], "hits": 2, "result_chars": 9}
        ]


def test_a_long_string_argument_is_cut_to_80_characters_with_an_ellipsis():
    (row,) = ask._trace_lines(FakeSession({"query": LONG, "limit": 5}))
    assert row["arguments"]["query"] == LONG[:80] + "…"
    assert row["arguments"]["limit"] == 5
    assert LONG[:81] not in json.dumps(row, ensure_ascii=False)


def test_only_scalars_and_short_lists_of_scalars_are_kept_in_the_trace():
    arguments = {"a": ["x", 1, True, None], "b": {"nested": LONG}, "c": [[LONG]], "d": [LONG] * 3, "e": list(range(30))}
    (row,) = ask._trace_lines(FakeSession(arguments))
    kept = row["arguments"]
    assert kept["a"] == ["x", 1, True, None]
    assert "b" not in kept and "c" not in kept
    assert kept["d"] == [LONG[:80] + "…"] * 3
    assert "e" not in kept
    assert LONG[:81] not in json.dumps(row, ensure_ascii=False)


def test_a_different_import_error_is_not_reported_as_a_missing_group(world, monkeypatch):
    monkeypatch.delitem(sys.modules, "bible_ontology.navigator_strands", raising=False)
    monkeypatch.delattr("bible_ontology.navigator_strands", raising=False)
    real = builtins.__import__

    def refuse(name, globals=None, locals=None, fromlist=(), level=0):
        if "navigator_strands" in (name, *(fromlist or ())):
            raise ImportError("broken inner import", name="some_other_module")
        return real(name, globals, locals, fromlist, level)

    monkeypatch.setattr(builtins, "__import__", refuse)
    code, out, err = console(world, ["Who?"], "--agent", "navigator")
    assert code == 2
    assert "ImportError" in err and "uv sync --group agent" not in err
    assert "Traceback" not in err and out == ""


# --- round 2: the trace file keeps references and numbers only; the path is checked first


def file_row(arguments):
    (row,) = ask._trace_lines(FakeSession(arguments), for_file=True)
    return row["arguments"]


def test_the_file_trace_replaces_free_text_with_its_length():
    kept = file_row({"query": LONG, "limit": 5, "flag": True, "reference": "LUK 23:43", "kind": "Person"})
    assert kept["query"] == f"<{len(LONG)} chars>"
    assert kept["limit"] == 5 and kept["flag"] is True
    assert kept["reference"] == "LUK 23:43" and kept["kind"] == "Person"
    assert LONG[:20] not in json.dumps(kept, ensure_ascii=False)


def test_the_file_trace_treats_list_items_the_same_way():
    assert file_row({"refs": ["GEN 1:1", LONG], "n": [1, 2]}) == {
        "refs": ["GEN 1:1", f"<{len(LONG)} chars>"],
        "n": [1, 2],
    }


def test_a_short_verse_like_phrase_over_12_characters_is_replaced():
    assert file_row({"query": "la tierra estaba"}) == {"query": "<16 chars>"}


def test_the_console_trace_keeps_the_80_character_cap():
    (row,) = ask._trace_lines(FakeSession({"query": LONG}))
    assert row["arguments"]["query"] == LONG[:80] + "…"


def run_with_trace_file(world, path):
    return console(world, ["Who?"], "--agent", "navigator", "--trace-file", str(path))


def test_a_directory_is_rejected_before_anything_else(world):
    code, out, err = run_with_trace_file(world, world)
    assert code == 2 and "trace-file" in err and "Traceback" not in err and out == ""


def test_a_missing_parent_folder_is_rejected(world):
    code, _, err = run_with_trace_file(world, world / "nope" / "t.jsonl")
    assert code == 2 and "trace-file" in err and "Traceback" not in err


def test_an_existing_source_like_file_is_rejected_and_left_untouched(world):
    path = world / "module.py"
    data = b"import os\nprint('hello')\n"
    path.write_bytes(data)
    code, _, err = run_with_trace_file(world, path)
    assert code == 2 and "trace-file" in err and "Traceback" not in err
    assert path.read_bytes() == data


@pytest.mark.parametrize("first", ["[1, 2]\n", '{"name": "x"}\n', "\xff\xfe\n"])
def test_a_first_line_that_is_not_a_trace_row_is_rejected(world, first):
    path = world / "other.txt"
    path.write_bytes(first.encode("latin-1"))
    code, _, _ = run_with_trace_file(world, path)
    assert code == 2
    assert path.read_bytes() == first.encode("latin-1")


def test_an_unwritable_path_is_rejected(world, monkeypatch):
    real = Path.open

    def deny(self, mode="r", *a, **k):
        if "a" in mode or "w" in mode:
            raise PermissionError("no")
        return real(self, mode, *a, **k)

    monkeypatch.setattr(Path, "open", deny)
    code, _, err = run_with_trace_file(world, world / "t.jsonl")
    assert code == 2 and "trace-file" in err and "Traceback" not in err


def test_the_path_is_checked_before_the_key_and_the_index(world):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stderr(err):
        code = ask.main(args(world, "--agent", "navigator", "--trace-file", str(world)), out=out)
    assert code == 2 and "LLM_API_KEY" not in err.getvalue()
    assert not (world / "index.sqlite").exists()


def test_check_citations_works_without_the_books_table():
    assert ask.check_citations("ver gen 1:1 y Jhn 3:16", ["GEN 1:1"]) == ["JHN 3:16"]
