# ruff: noqa: F811 - the fixture `world` is imported from test_ask
"""TASK-169: the third call of `ask --agent thinking` (clarification) and the cost guard, over scripted transports."""

import json

import pytest
from test_ask import FakeRetriever, world  # noqa: F401
from test_ask_thinking import (
    KEY,
    PLAN_REASON,
    PLAN_TEXT,
    QUESTION,
    SCRIPTED,
    SECRET_THOUGHT,
    EmptyRetriever,
    Transport,
    console,
    reply,
    understanding_reply,
)

from bible_ontology import clarify, cost_guard, thinking_plan
from bible_ontology.answer_labels import label

NOT_FOUND = "Respuesta\nNo se encontro nada.\n\nCOVERAGE L1=not-found T1=unknown"
SUPPORTED_NO_ID = "Respuesta\nTodo esta claro.\n\nCOVERAGE L1=supported T1=supported"
COVERED = "Respuesta\nAbraham aparece [V1].\n\nCOVERAGE L1=supported T1=unknown"


@pytest.fixture
def keyed(world, monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", KEY)
    return world


def clarification(items=(("A quien se refiere?", ""),), finish="stop"):
    content = json.dumps({"clarifications": [{"question": q, "focus": f} for q, f in items]})
    return reply(content, finish=finish, thought=SECRET_THOUGHT)


def kind_of(request):
    prompt = request["messages"][0]["content"]
    if prompt == thinking_plan.build_system_prompt():
        return "plan"
    return "clarify" if prompt == clarify.build_system_prompt() else "think"


def kinds(transport):
    return [kind_of(r) for r in transport.requests]


def ask_with(world, replies, *extra, lines=(QUESTION,), retriever=None, understand=True):
    return console(
        world, list(lines), *extra, transport=Transport(*replies), retriever=retriever, understand=understand
    )


# ---- the trigger, through the console -------------------------------------------------------------------------------


def test_a_literal_part_not_found_sends_the_clarification_as_the_third_request(keyed):
    code, out, err, transport = ask_with(keyed, [understanding_reply(), reply(NOT_FOUND), clarification()])
    assert code == 0, err
    assert kinds(transport) == ["plan", "think", "clarify"]
    assert label("clarify", "es") in out and "A quien se refiere?" in out
    assert out.index("A quien se refiere?") > out.index(label("coverage", "es"))


def test_a_literal_part_marked_supported_with_no_cited_id_also_triggers(keyed):
    _, out, _, transport = ask_with(keyed, [understanding_reply(), reply(SUPPORTED_NO_ID), clarification()])
    assert kinds(transport) == ["plan", "think", "clarify"] and "A quien se refiere?" in out


def test_every_part_covered_sends_no_clarification(keyed):
    code, out, _, transport = ask_with(keyed, [understanding_reply(), reply(COVERED)])
    assert code == 0 and kinds(transport) == ["plan", "think"]
    assert label("clarify", "es") not in out


def test_an_uncovered_theme_or_an_unknown_part_sends_no_clarification(keyed):
    text = "Respuesta\nAbraham aparece [V1].\n\nCOVERAGE L1=unknown T1=not-found"
    _, out, _, transport = ask_with(keyed, [understanding_reply(), reply(text)])
    assert kinds(transport) == ["plan", "think"] and label("clarify", "es") not in out


def test_an_empty_gather_makes_no_thinking_request_and_sends_the_clarification(keyed):
    code, out, err, transport = ask_with(
        keyed, [understanding_reply(), clarification()], lines=["zzzzqqq"], retriever=EmptyRetriever()
    )
    assert code == 0, err
    assert kinds(transport) == ["plan", "clarify"]
    assert "Nothing was found" in out and "A quien se refiere?" in out


def test_an_empty_gather_without_a_plan_uses_the_question_as_the_part(keyed):
    _, _, _, transport = ask_with(
        keyed, [clarification()], "--no-understanding", lines=["zzzzqqq"], retriever=EmptyRetriever(), understand=False
    )
    assert kinds(transport) == ["clarify"]
    assert "L1 (literal, ): zzzzqqq" in transport.requests[0]["messages"][1]["content"] or "zzzzqqq" in json.dumps(
        transport.requests[0]
    )


def test_a_thinking_error_sends_no_clarification(keyed):
    code, out, err, transport = ask_with(keyed, [understanding_reply(), RuntimeError("boom")])
    assert code == 0 and kinds(transport) == ["plan", "think"]
    assert "ask: the agent failed (RuntimeError)" in err and label("clarify", "es") not in out


def test_no_clarify_uses_the_code_built_list_and_sends_nothing(keyed):
    _, out, _, transport = ask_with(keyed, [understanding_reply(), reply(NOT_FOUND)], "--no-clarify")
    assert kinds(transport) == ["plan", "think"]
    assert label("clarify", "es") in out and PLAN_TEXT in out.split(label("clarify", "es"))[1]


def test_the_english_answer_prints_the_english_heading_and_fallback(keyed):
    _, out, _, _transport = ask_with(
        keyed, [understanding_reply(), reply(NOT_FOUND)], "--no-clarify", "--language", "en"
    )
    assert label("clarify", "en") in out and label("clarify", "es") not in out
    assert label("ask_for", "en") in out or label("near", "en") in out


# ---- at most three requests, in order, on every path ---------------------------------------------------------------


@pytest.mark.parametrize(
    ("replies", "extra", "expected"),
    [
        ([RuntimeError("down"), reply(NOT_FOUND)], (), ["plan", "think"]),  # a plan failure: no parts, no coverage
        ([understanding_reply(), reply(NOT_FOUND), clarification()], (), ["plan", "think", "clarify"]),
        ([understanding_reply(), reply(COVERED)], (), ["plan", "think"]),
        ([understanding_reply(), reply(NOT_FOUND)], ("--no-clarify",), ["plan", "think"]),
        ([reply(NOT_FOUND), clarification()], ("--no-understanding",), ["think"]),  # no plan part: nothing to flag
    ],
)
def test_at_most_three_requests_in_order_on_every_path(keyed, replies, extra, expected):
    understand = "--no-understanding" not in extra
    _, _, _, transport = ask_with(keyed, replies, *extra, understand=understand)
    assert kinds(transport) == expected and len(transport.requests) <= 3


def test_a_second_question_gets_its_own_three_requests(keyed):
    replies = [understanding_reply(), reply(NOT_FOUND), clarification()] * 2
    _, _, _, transport = ask_with(keyed, replies, lines=["uno Abraham", "dos Abraham"])
    assert kinds(transport) == ["plan", "think", "clarify"] * 2


# ---- what is sent, shown and kept ----------------------------------------------------------------------------------


def test_the_clarification_request_holds_only_the_listed_data(keyed):
    _, out, err, transport = ask_with(keyed, [understanding_reply(), reply(NOT_FOUND), clarification()])
    request = transport.requests[2]
    user = request["messages"][1]["content"]
    assert request["model"] == "deepseek-flash" and request["max_tokens"] == 600 and request["temperature"] == 0
    assert request["thinking"] == {"type": "disabled"} and "tools" not in request
    assert QUESTION in user and PLAN_TEXT in user and "L1 (literal, person, not-found)" in user
    assert "verse one" not in json.dumps(request) and "http://" not in json.dumps(request)
    assert PLAN_REASON not in user and "<<<" not in user
    assert transport.keys[2] == KEY and KEY not in json.dumps(request) + out + err


def test_a_focus_not_given_is_emptied_in_the_console(keyed):
    items = (("Sobre Inventado?", "Inventado"),)
    _, out, _, _ = ask_with(keyed, [understanding_reply(), reply(NOT_FOUND), clarification(items)])
    assert "Sobre Inventado?" in out and "(Inventado)" not in out


@pytest.mark.parametrize(
    ("third", "status"),
    [
        (RuntimeError("down"), "fallback:transport"),
        (reply("not json"), "fallback:json"),
        (clarification(finish="length"), "fallback:length"),
        (clarification(finish="content_filter"), "fallback:filtered"),
        (reply('{"clarifications": []}'), "fallback:empty"),
    ],
)
def test_each_failure_gives_the_code_built_list_and_the_answer_stays(keyed, third, status):
    code, out, err, _ = ask_with(keyed, [understanding_reply(), reply(NOT_FOUND), third], "--trace")
    assert code == 0 and "Traceback" not in err
    assert label("clarify", "es") in out and f"status={status}" in out
    assert label("coverage", "es") in out  # the answer was printed first
    assert SECRET_THOUGHT not in out + err and KEY not in out + err


def test_the_trace_row_has_the_status_counts_and_cut_items_and_no_prompt_or_reply(keyed, tmp_path):
    long_item = ("p" * 100 + "?", "")
    trace_file = tmp_path / "trace.jsonl"
    _, out, _, _ = ask_with(
        keyed,
        [understanding_reply(), reply(NOT_FOUND), clarification((long_item,))],
        "--trace",
        "--trace-file",
        str(trace_file),
    )
    assert "clarify: model=deepseek-flash status=ok" in out and "finish_reason=stop" in out
    shown = out.split("Trace:")[1]
    assert "p" * 100 not in shown and "p" * 80 in shown  # cut to 80 characters in the trace
    rows = [json.loads(line) for line in trace_file.read_text(encoding="utf-8").splitlines()]
    row = next(r for r in rows if r["tool"] == "clarify")
    assert row["status"] == "ok" and row["count"] == 1 and row["completion_tokens"] == 13
    assert "items" not in row and "p" * 20 not in json.dumps(row)
    assert clarify.build_system_prompt() not in trace_file.read_text(encoding="utf-8")
    assert SECRET_THOUGHT not in trace_file.read_text(encoding="utf-8")


def test_show_evidence_prints_the_clarification_request_before_it_is_sent(keyed):
    _, out, _, transport = ask_with(
        keyed, [understanding_reply(), reply(NOT_FOUND), clarification()], "--show-evidence"
    )
    assert "Clarification request sent to DeepSeek" in out
    assert transport.requests[2]["messages"][0]["content"] in out


def test_the_warning_names_the_three_calls_and_when_the_third_runs(keyed):
    _, out, _, _ = ask_with(keyed, [understanding_reply(), reply(COVERED)])
    assert out.count("DeepSeek") == 1 and "three calls" in out and "--no-clarify" in out
    assert "not found" in out or "nothing is found" in out
    _, off, _, _ = ask_with(keyed, [reply(COVERED)], "--no-understanding", understand=False)
    assert "--no-clarify" in off and "one call" in off


# ---- the cost guard, through the console ---------------------------------------------------------------------------


def test_a_blocked_plan_call_falls_back_to_the_code_gather(keyed, monkeypatch):
    real = cost_guard.worst_case
    calls = {"n": 0}

    def tight(request):  # the first request (the plan) is over the cap, the thinking call fits
        calls["n"] += 1
        return 1.0 if calls["n"] == 1 else real(request)

    monkeypatch.setattr(cost_guard, "worst_case", tight)
    _, out, _, transport = ask_with(keyed, [reply(SCRIPTED)], "--trace")
    assert kinds(transport) == ["think"] and "fallback:transport" in out and "CostBlocked" in out
    assert SCRIPTED.split()[0] in out or "Abraham" in out


def test_a_blocked_thinking_call_stops_with_a_note_and_the_stop_reason_error(keyed, monkeypatch):
    monkeypatch.setattr(cost_guard, "MAX_QUESTION_COST", 0.02)  # the plan fits, the 32,000 thinking tokens do not
    code, _, err, transport = ask_with(keyed, [understanding_reply()], "--trace-file", str(keyed / "t.jsonl"))
    assert code == 0 and kinds(transport) == ["plan"]
    assert "cost" in err.lower() and "no request was sent" in err and KEY not in err
    assert "Traceback" not in err


def test_a_blocked_clarification_gives_the_code_built_list(keyed, monkeypatch):
    real = cost_guard.worst_case
    calls = {"n": 0}

    def tight(request):  # the plan and the thinking call fit; the third one is over the cap
        calls["n"] += 1
        return real(request) if calls["n"] < 3 else 1.0

    monkeypatch.setattr(cost_guard, "worst_case", tight)
    _, out, _, transport = ask_with(keyed, [understanding_reply(), reply(NOT_FOUND), clarification()], "--trace")
    assert kinds(transport) == ["plan", "think"]
    assert "status=fallback:cost" in out and label("clarify", "es") in out
