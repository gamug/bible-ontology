# ruff: noqa: F811 - the fixture `world` is imported from test_ask
"""TASK-139: the console with the navigator, driven by a scripted model (needs the group agent)."""

import json

import pytest
from test_ask import world  # noqa: F401
from test_ask_navigator import console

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
        world, [tool_call("read_verses", reference="GEN 1:1"), text("Fin")], "--trace-file", str(path)
    )
    raw = path.read_bytes().decode("utf-8")
    rows = [json.loads(line) for line in raw.splitlines()]
    assert rows[0]["tool"] == "read_verses" and rows[0]["references"] == ["GEN 1:1"]
    assert set(rows[0]) == {"tool", "arguments", "references", "hits", "result_chars"}
    assert VERSE not in raw and KEY not in raw
    assert "Trace:" not in out


def test_a_second_question_appends_to_the_trace_file(world):
    path = world / "trace.jsonl"
    script = [
        tool_call("read_verses", reference="GEN 1:1"),
        text("a"),
        tool_call("lookup_name", text="Abraham"),
        text("b"),
    ]
    navigate(world, script, "--trace-file", str(path), lines=("one", "two"))
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    assert [row["tool"] for row in rows] == ["read_verses", "lookup_name"]


def test_the_language_name_reaches_the_question_prompt(world):
    _, _, _, model = navigate(world, [text("ok")], "--language", "en")
    assert "Answer language: English." in json.dumps(model.requests[0])


def test_a_navigator_failure_prints_the_type_only(world):
    _, out, err, _ = navigate(world, [], error=ValueError(f"secret {KEY} verse one"))
    assert "ValueError" in err
    assert KEY not in out + err and VERSE not in out + err
    assert "Traceback" not in err


def test_a_verse_like_query_stays_out_of_the_trace_file_and_the_console_trace(world):
    from test_ask_navigator import LONG

    path = world / "trace.jsonl"
    _, out, _, _ = navigate(
        world, [tool_call("search_text", query=LONG), text("Fin")], "--trace", "--trace-file", str(path)
    )
    raw = path.read_text(encoding="utf-8")
    assert "search_text" in raw and f"<{len(LONG)} chars>" in raw
    assert LONG[:20] not in raw
    assert LONG[:80] in out and LONG[:81] not in out


def test_the_trace_file_has_no_free_text_but_keeps_references_and_numbers(world):
    from test_ask_navigator import LONG

    path = world / "trace.jsonl"
    script = [tool_call("search_text", query=LONG, limit=5), tool_call("read_verses", reference="GEN 1:1"), text("Fin")]
    navigate(world, script, "--trace-file", str(path))
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    assert rows[0]["arguments"]["query"] == f"<{len(LONG)} chars>" and rows[0]["arguments"]["limit"] == 5
    assert rows[1]["arguments"]["reference"] == "GEN 1:1"
    assert LONG[:20] not in path.read_text(encoding="utf-8")


def test_a_previous_trace_file_is_emptied_at_the_start(world):
    path = world / "trace.jsonl"
    old = json.dumps({"tool": "old_tool", "arguments": {}, "references": [], "hits": 0, "result_chars": 0})
    path.write_text(old + "\n" + old + "\n", encoding="utf-8")
    navigate(world, [text("Fin")], "--trace-file", str(path), lines=())
    assert path.read_text(encoding="utf-8") == ""
