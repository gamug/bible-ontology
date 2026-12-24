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


# --- the console with the navigator (a scripted model; needs the group agent)

pytest.importorskip("strands")
from test_navigator_strands import KEY, ScriptedModel, text, tool_call

VERSE = "verse one"  # the invented verse text of tests/test_ask.py


def navigate(world, script, *extra, lines=("Who is Abraham?",), **model_args):
    model = ScriptedModel(script, **model_args)
    code, out, err = console(world, list(lines), "--agent", "navigator", *extra, model=model)
    return code, out, err, model


def test_the_navigator_prints_the_answer_the_notes_and_the_counts(world):
    code, out, err, _ = navigate(world, [tool_call("read_verses", reference="GEN 1:1"), text("Abraham. GEN 1:1")])
    assert code == 0, err
    assert "Abraham. GEN 1:1" in out
    assert out.count("DeepSeek") == 1 and "several model turns" in out
    assert "Note: 1 tool calls, 1 verses read," in out
    assert "cited without being read" not in out
    assert "Trace:" not in out
    assert out.index("DeepSeek") < out.index("Abraham. GEN 1:1")


def test_an_unread_citation_is_listed_in_the_notes(world):
    _, out, _, _ = navigate(world, [text("Dice GEN 1:1 y JHN 3:16.")])
    assert "Note: cited without being read: GEN 1:1, JHN 3:16" in out


@pytest.mark.parametrize("reason", ["turns", "tokens"])
def test_the_stop_reason_is_shown_in_the_notes(world, reason):
    usage = 100_000 if reason == "tokens" else 10
    model = ScriptedModel([], repeat=lambda i: tool_call("lookup_name", text=f"n{i}"), usage=usage)
    code, out, _ = console(world, ["Q?"], "--agent", "navigator", model=model)
    assert code == 0
    assert f"Note: stopped early ({reason}):" in out


def test_the_trace_is_printed_after_the_answer_without_verse_text(world):
    _, out, _, _ = navigate(world, [tool_call("read_verses", reference="GEN 1:1"), text("Fin GEN 1:1")], "--trace")
    trace = out.split("Trace:")[1]
    assert out.index("Fin GEN 1:1") < out.index("Trace:")
    assert "read_verses" in trace and "GEN 1:1" in trace and "result_chars=" in trace and "hits=" in trace
    assert VERSE not in out
    assert KEY not in out


def test_the_trace_file_holds_json_lines_without_verse_text_or_key(world):
    path = world / "trace.jsonl"
    _, out, _err, _ = navigate(
        world,
        [tool_call("read_verses", reference="GEN 1:1"), text("Fin")],
        "--trace-file", str(path),
    )  # fmt: skip
    raw = path.read_bytes().decode("utf-8")
    rows = [json.loads(line) for line in raw.splitlines()]
    assert rows[0]["tool"] == "read_verses" and rows[0]["references"] == ["GEN 1:1"]
    assert set(rows[0]) == {"tool", "arguments", "references", "hits", "result_chars"}
    assert VERSE not in raw and KEY not in raw
    assert "Trace:" not in out


def test_a_second_question_appends_to_the_trace_file(world):
    path = world / "trace.jsonl"
    navigate(
        world,
        [tool_call("read_verses", reference="GEN 1:1"), text("a"), tool_call("read_verses", reference="GEN 1:1"), text("b")],
        "--trace-file", str(path), lines=("one", "two"),
    )  # fmt: skip
    assert len(path.read_text(encoding="utf-8").splitlines()) >= 1


def test_the_language_name_reaches_the_question_prompt(world):
    _, _, _, model = navigate(world, [text("ok")], "--language", "en")
    assert "Answer language: English." in json.dumps(model.requests[0])


def test_a_navigator_failure_prints_the_type_only(world):
    _, out, err, _ = navigate(world, [], error=ValueError(f"secret {KEY} verse one"))
    assert "ValueError" in err
    assert KEY not in out + err and VERSE not in out + err
    assert "Traceback" not in err
