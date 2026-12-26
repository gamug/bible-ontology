# ruff: noqa: F811 - the fixture `world` is imported from test_ask
"""TASK-145: `ask --agent thinking` over the invented world of test_ask, with a scripted transport (no network)."""

import contextlib
import io
import json
import re
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from test_ask import FakeRetriever, Typed, args, world  # noqa: F401

from bible_ontology import ask, thinking_answer
from bible_ontology.retrieval_search import SearchError

KEY = "invented-" + "k" * 12 + "-value"
SECRET_THOUGHT = "PRIVATE-THINKING-SENTINEL"
VERSE = "verse one"  # the invented verse text of tests/test_ask.py (GEN 1:1)
QUESTION = "¿Qué dice Alfa 1:1 de Abraham?"
SCRIPTED = "Abraham aparece junto a [V1]."  # what the model writes: the evidence id
GOOD = "Abraham aparece junto a [GEN 1:1]."  # what is shown: the references the id maps to


class EmptyRetriever:
    def search(self, question, top=3):
        return {}

    def names(self, question, limit=5):
        return []


def reply(content=SCRIPTED, finish="stop", thought=SECRET_THOUGHT):
    return {
        "choices": [
            {"message": {"content": content, "reasoning_content": thought}, "finish_reason": finish},
        ],
        "usage": {
            "prompt_cache_hit_tokens": 7,
            "prompt_cache_miss_tokens": 11,
            "completion_tokens": 13,
            "completion_tokens_details": {"reasoning_tokens": 5},
        },
    }


class Transport:
    """A scripted transport: one reply (or exception) per call; it records the requests and the keys it was given."""

    def __init__(self, *replies):
        self.replies = list(replies)
        self.requests = []
        self.keys = []

    def __call__(self, request, key):
        self.requests.append(request)
        self.keys.append(key)
        item = self.replies.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def console(world, lines, *extra, transport=None, retriever=None, setenv=None, understand=False):
    """Most tests count the thinking request alone, so the understanding call is off unless `understand` is set."""
    out, err = io.StringIO(), io.StringIO()
    transport = transport if transport is not None else Transport(reply())
    flag = () if understand else ("--no-understanding",)
    with contextlib.redirect_stderr(err):
        code = ask.main(
            args(world, "--agent", "thinking", *flag, *extra),
            retriever=retriever or FakeRetriever(),
            input_fn=Typed(*lines),
            out=out,
            transport=transport,
        )
    return code, out.getvalue(), err.getvalue(), transport


@pytest.fixture
def keyed(world, monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", KEY)
    return world


def test_a_scripted_run_prints_the_answer_the_warning_and_the_notes(keyed):
    code, out, err, transport = console(keyed, [QUESTION])
    assert code == 0, err
    assert GOOD in out
    assert out.count("DeepSeek") == 1 and "one call" in out and "adr-039" in out  # --no-understanding: one call
    assert out.index("DeepSeek") < out.index(GOOD)
    assert len(transport.requests) == 1  # one call per question, no second call
    assert transport.keys == [KEY]
    assert "tools" not in transport.requests[0] and "temperature" not in transport.requests[0]
    assert "Note: evidence:" in out and "tokens" in out
    assert "stop reason" not in out and "Trace:" not in out
    assert SECRET_THOUGHT not in out and KEY not in out + err


def test_every_question_costs_one_call(keyed):
    code, _, _, transport = console(keyed, ["uno Abraham", "dos Abraham"], transport=Transport(reply(), reply()))
    assert code == 0 and len(transport.requests) == 2


def test_a_citation_outside_the_evidence_is_flagged(keyed):
    text = "Dice [V1] y también [V7]."
    _, out, _, _ = console(keyed, [QUESTION], transport=Transport(reply(text)))
    assert "Dice [GEN 1:1] y también [V7]." in out
    assert "Note: cited outside the evidence: V7" in out
    assert "GEN 1:1" not in out.split("cited outside the evidence:")[1].splitlines()[0]


def test_a_stop_reason_other_than_answer_is_shown(keyed):
    _, out, _, _ = console(keyed, [QUESTION], transport=Transport(reply("parcial GEN 1:1", finish="length")))
    assert "parcial GEN 1:1" in out
    assert "Note: stop reason: truncated" in out


def test_the_language_code_reaches_the_user_message(keyed):
    _, _, _, spanish = console(keyed, [QUESTION])
    _, _, _, english = console(keyed, [QUESTION], "--language", "en")
    assert "Answer language: Spanish." in spanish.requests[0]["messages"][1]["content"]
    assert "Answer language: English." in english.requests[0]["messages"][1]["content"]


def test_show_evidence_prints_the_exact_messages_before_the_answer(keyed):
    _, out, _, transport = console(keyed, [QUESTION], "--show-evidence")
    for message in transport.requests[0]["messages"]:
        assert message["content"] in out
    assert out.index(VERSE) < out.index(GOOD)
    assert "end of the evidence" in out


def test_without_show_evidence_the_verse_text_is_only_in_the_evidence_section(keyed):
    _, out, _, _ = console(keyed, [QUESTION], "--trace")
    assert out.count(VERSE) == 1
    assert out.index(GOOD) < out.index("Evidencia") < out.index(VERSE) < out.index("Trace:")


def test_the_console_prints_the_code_built_evidence_section_with_the_local_verse_text(keyed):
    _, out, _, _ = console(keyed, [QUESTION])
    section = out.split("Evidencia\n")[1]
    assert section.startswith("Respuesta\n  - GEN 1:1") and f"GEN 1:1 {VERSE}" in section
    assert "Note: evidence:" in out and out.index(VERSE) < out.index("Note: evidence:")
    _, english, _, _ = console(keyed, [QUESTION], "--language", "en")
    assert "Evidence\nAnswer\n  - GEN 1:1" in english


def test_the_trace_file_holds_the_section_and_the_related_rows_without_verse_text(keyed):
    path = keyed / "trace.jsonl"
    console(keyed, [QUESTION], "--trace-file", str(path))
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    tools = [row["tool"] for row in rows]
    assert tools[-6:] == ["evidence_section", "related", "filter", "pivots", "evidence", "think"]
    section, related = rows[-6], rows[-5]
    assert section["parts"][0]["part"] == "answer" and section["parts"][0]["cited"] == ["V1"]
    assert section["parts"][0]["references"] == ["GEN 1:1"]
    assert related["cap"] == 6 and 0 <= related["queries"] <= 6 and len(related["topics"]) <= 8
    assert VERSE not in path.read_text(encoding="utf-8")


def test_the_console_trace_lists_the_section_and_related_rows(keyed):
    _, out, _, _ = console(keyed, [QUESTION], "--trace")
    trace = out.split("Trace:")[1]
    assert "evidence_section:" in trace and "related:" in trace and "queries=" in trace
    assert VERSE not in trace


# --- the trace


def test_the_console_trace_has_the_gather_rows_and_the_stage_rows(keyed):
    _, out, _, _ = console(keyed, [QUESTION], "--trace")
    trace = out.split("Trace:")[1]
    assert out.index(GOOD) < out.index("Trace:")
    assert "read_verses" in trace and "lookup_name" in trace and "result_chars=" in trace
    assert "pivots:" in trace and "references=1" in trace and "names=1" in trace
    assert "Abraham" in trace  # the question words appear only in the console trace
    assert "evidence:" in trace and "V1 verse" in trace and "GEN 1:1" in trace and "F1 fact" in trace
    assert "think:" in trace and thinking_answer.THINKING_MODEL in trace
    assert "finish_reason=stop" in trace and "reasoning_tokens=5" in trace and "reasoning_chars=" in trace
    assert "completion_tokens=13" in trace and "cache_hit_tokens=7" in trace and "cache_miss_tokens=11" in trace


def test_the_trace_has_one_round_two_row_with_counts_and_no_text(keyed):
    _, out, _, _ = console(keyed, [QUESTION], "--trace")
    rows = [line for line in out.split("Trace:")[1].splitlines() if "round 2:" in line]
    assert len(rows) == 1 and "new_seeds=" in rows[0] and "precise_hits=" in rows[0] and "verses_added=" in rows[0]
    assert VERSE not in rows[0]


def test_the_console_trace_cuts_question_words_to_80_characters(keyed):
    long_name = "Zorobabel " + "Abrahamico" * 10
    _, out, _, _ = console(keyed, [f"¿Qué dice Alfa 1:1 de {long_name}?"], "--trace")
    assert "…" in out.split("Trace:")[1]
    assert ("Abrahamico" * 10) not in out


def test_the_trace_file_has_json_rows_without_text_prompt_thinking_or_key(keyed):
    path = keyed / "trace.jsonl"
    _, out, err, transport = console(keyed, [QUESTION], "--trace", "--trace-file", str(path))
    raw = path.read_text(encoding="utf-8")
    rows = [json.loads(line) for line in raw.splitlines()]
    assert rows and all("tool" in row for row in rows)
    tools = [row["tool"] for row in rows]
    assert "read_verses" in tools and tools[-3:] == ["pivots", "evidence", "think"]
    assert tools[-4] == "filter"  # the filtering stage row, before the pivots (TASK-165)
    assert set(rows[-4]["reasons"]) == {"unrouted", "cap", "chars", "duplicate"} and "text" not in rows[-4]
    pivots = rows[-3]
    assert pivots["counts"]["references"] == 1 and pivots["counts"]["names"] == 1
    assert "words" not in pivots  # the question words are for the console only
    evidence = rows[-2]
    assert any(c["kind"] == "verse" and c["references"] == ["GEN 1:1"] for c in evidence["chunks"])
    think = rows[-1]
    assert think["model"] == thinking_answer.THINKING_MODEL and think["finish_reason"] == "stop"
    assert think["reasoning_tokens"] == 5 and think["completion_tokens"] == 13
    assert think["reasoning_chars"] == len(SECRET_THOUGHT)
    system = transport.requests[0]["messages"][0]["content"]
    for secret in (VERSE, SECRET_THOUGHT, KEY, system[:60], QUESTION):
        assert secret not in raw, secret
    for secret in (SECRET_THOUGHT, KEY, system[:60]):
        assert secret not in out + err, secret


def test_the_trace_file_is_started_empty_and_rewritten_for_each_session(keyed):
    path = keyed / "trace.jsonl"
    path.write_text('{"tool": "old"}\n', encoding="utf-8")
    console(keyed, [QUESTION], "--trace-file", str(path))
    assert "old" not in path.read_text(encoding="utf-8")


def test_a_bad_trace_path_is_rejected_before_the_key_and_the_index(world):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stderr(err):
        code = ask.main(args(world, "--agent", "thinking", "--trace-file", str(world)), out=out)
    assert code == 2 and "trace-file" in err.getvalue() and "LLM_API_KEY" not in err.getvalue()
    assert not (world / "index.sqlite").exists()


# --- failures and exit codes


def test_a_missing_key_exits_1_before_the_index(world, monkeypatch):
    monkeypatch.delenv("LLM_API_KEY", raising=False)  # also done by `world`; explicit so no `.env` can leak in
    monkeypatch.chdir(world)
    code, out, err, transport = console(world, [QUESTION])
    assert code == 1 and "LLM_API_KEY" in err and "Traceback" not in err and out == ""
    assert not (world / "index.sqlite").exists() and transport.requests == []


def test_a_missing_group_exits_2_with_its_hint_and_no_traceback(keyed, monkeypatch):
    def refuse(*a, **k):
        raise SearchError("numpy is missing; " + "install the optional group: uv sync --locked --group retrieval")

    monkeypatch.setattr(ask, "Retriever", refuse)
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stderr(err):
        code = ask.main(args(keyed, "--agent", "thinking"), input_fn=Typed(), out=out, transport=Transport())
    assert code == 2 and "uv sync --locked --group retrieval" in err.getvalue()
    assert "Traceback" not in err.getvalue() and out.getvalue() == ""


def test_a_missing_bible_file_exits_2(keyed):
    (keyed / "bible.csv").unlink()
    code, _, err, _ = console(keyed, [QUESTION])
    assert code == 2 and "bible.csv" in err and "Traceback" not in err


def test_a_failed_question_prints_the_type_and_the_loop_continues(keyed):
    secret = f"boom {KEY} {VERSE}"
    transport = Transport(RuntimeError(secret), reply())
    code, out, err, _ = console(keyed, ["uno Abraham", "dos Abraham"], transport=transport)
    assert code == 0
    assert "ask: the agent failed (RuntimeError); ask it again" in err
    assert KEY not in err and VERSE not in err
    assert SCRIPTED in out and len(transport.requests) == 2  # the second question has no verse: its id stays as written


def test_an_empty_gather_says_so_lists_the_pivots_and_sends_nothing(keyed):
    code, out, err, transport = console(keyed, ["zzzzqqq"], "--no-clarify", retriever=EmptyRetriever())
    assert code == 0, err
    assert transport.requests == []  # with --no-clarify (TASK-169): the empty gather otherwise sends the third call
    assert "Nothing was found" in out and "Pivots tried:" in out


def test_ctrl_c_during_a_question_leaves_quietly(keyed):
    code, _out, err, _ = console(keyed, [QUESTION], transport=Transport(KeyboardInterrupt()))
    assert code == 0 and "Traceback" not in err


def test_the_thinking_path_imports_no_strands(tmp_path):
    """A whole scripted question through the thinking path, in a fresh interpreter: Strands is never loaded."""
    root = Path(__file__).resolve().parent.parent
    code = (
        "import sys, io, os, pathlib, pytest\n"
        "sys.path.insert(0, 'tests')\n"
        "import test_ask_thinking as t\nimport test_ask\nfrom bible_ontology import ask\n"
        "with pytest.MonkeyPatch.context() as mp:\n"
        "    world = test_ask.build_world(pathlib.Path(sys.argv[1]))\n"
        "    mp.setenv('LLM_API_KEY', t.KEY)\n"
        "    out = io.StringIO()\n"
        "    code = ask.main(test_ask.args(world, '--agent', 'thinking', '--no-understanding'), retriever=test_ask.FakeRetriever(),\n"
        "                    input_fn=test_ask.Typed(t.QUESTION), out=out, transport=t.Transport(t.reply()))\n"
        "assert code == 0 and t.GOOD in out.getvalue(), out.getvalue()\n"
        "assert 'strands' not in sys.modules and 'bible_ontology.navigator_strands' not in sys.modules\n"
    )
    done = subprocess.run(
        [sys.executable, "-c", code, str(tmp_path)],
        cwd=root, capture_output=True, text=True, timeout=120, check=False,
    )  # fmt: skip
    assert done.returncode == 0, done.stderr


def test_an_injected_transport_wins_over_the_default(keyed, monkeypatch):
    def forbidden(*a, **k):
        raise AssertionError("the default transport must not run")

    monkeypatch.setattr(thinking_answer, "urllib_transport", forbidden)
    code, out, _, transport = console(keyed, [QUESTION])
    assert code == 0 and GOOD in out and len(transport.requests) == 1


@pytest.mark.parametrize("target", ["build_index", "load_bible"])
def test_ctrl_c_while_the_index_or_the_bible_loads_exits_130(keyed, monkeypatch, target):
    def interrupted(*a, **k):
        raise KeyboardInterrupt

    monkeypatch.setattr(ask, target, interrupted)
    code, _out, err, transport = console(keyed, [QUESTION])
    assert code == 130 and err.count("\n") == 1 and "Traceback" not in err and transport.requests == []


def test_the_default_transport_is_the_module_function_looked_up_at_call_time(keyed, monkeypatch):
    fake = Transport(reply())
    monkeypatch.setattr(thinking_answer, "urllib_transport", fake)
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stderr(err):
        code = ask.main(
            args(keyed, "--agent", "thinking", "--no-understanding"),
            retriever=FakeRetriever(),
            input_fn=Typed(QUESTION),
            out=out,
        )
    assert code == 0 and GOOD in out.getvalue() and len(fake.requests) == 1


def test_the_citation_check_uses_the_book_names_of_the_bible_file(keyed):
    # "Alfa 2:5" is a reference only through the book names of the CSV; the default table would not see it. It is
    # outside the evidence and not the support of a direct point, so it is a note and does not fail (TASK-166).
    _, out, _, _ = console(keyed, [QUESTION], transport=Transport(reply("Dice [V1] y Alfa 2:5.")))
    assert "Note: named outside the evidence: GEN 2:5" in out


@pytest.mark.parametrize("code", ["", "e", "espanol", "e5", "es-419", "x y"])
def test_a_language_code_that_is_not_2_or_3_letters_is_refused_for_the_thinking_path(keyed, code):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stderr(err):
        status = ask.main(args(keyed, "--agent", "thinking", "--language", code), out=out, transport=Transport())
    assert status == 2 and "--language" in err.getvalue() and err.getvalue().count("\n") == 1
    assert "Traceback" not in err.getvalue() and out.getvalue() == ""
    assert not (keyed / "index.sqlite").exists()


def test_an_unexpected_failure_in_the_gather_is_reported_by_type_and_the_loop_continues(keyed, monkeypatch):
    real = ask.thinking_gather.gather
    calls = []

    def flaky(*a, **k):
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError(f"secret {KEY} {VERSE}")
        return real(*a, **k)

    monkeypatch.setattr(ask.thinking_gather, "gather", flaky)
    code, out, err, transport = console(keyed, ["uno Abraham", "dos Abraham"], transport=Transport(reply()))
    assert code == 0 and "ask: the agent failed (RuntimeError); ask it again" in err
    assert KEY not in err and VERSE not in err and SCRIPTED in out and len(transport.requests) == 1


# --- TASK-156: the understanding call before the gather (design section 15)

from urllib.error import URLError

from bible_ontology import thinking_gather, thinking_plan, thinking_understand

ITEM_NAME = "Zqx9"  # short on purpose: 12 characters or fewer used to survive the file forms
ITEM_TOPIC = "ktr5m2"
ITEM_PHRASE = "wqv7z"


PLAN_TEXT = "PLANTEXT-SENTINEL"  # a part text and reason: shown and traced in the console only, never searched
PLAN_REASON = "PLANREASON-SENTINEL"


def plan_json(names=(ITEM_NAME,), topics=(ITEM_TOPIC,), phrases=(ITEM_PHRASE,)):
    literal = {
        "id": "L1", "layer": "literal", "text": PLAN_TEXT, "kind": "person", "reason": "",
        "names": list(names), "topics": list(topics), "phrases": list(phrases),
    }  # fmt: skip
    theme = {
        "id": "T1", "layer": "underlying", "text": PLAN_TEXT + "-2", "kind": "moral", "reason": PLAN_REASON,
        "names": [], "topics": [], "phrases": [],
    }  # fmt: skip
    return json.dumps({"parts": [literal, theme]})


def understanding_reply(content=None, finish="stop"):
    """A scripted plan reply (the name is kept from the understanding call it replaced); it carries reasoning text."""
    message = {"content": plan_json() if content is None else content, "reasoning_content": SECRET_THOUGHT}
    return {
        "choices": [{"message": message, "finish_reason": finish}],
        "usage": {"prompt_cache_hit_tokens": 2, "prompt_cache_miss_tokens": 3, "completion_tokens": 4},
    }


def is_understanding(request):
    return request["messages"][0]["content"] == thinking_plan.build_system_prompt()  # the answer call is flash too


def test_the_understanding_call_is_on_by_default_one_request_then_one_thinking_request(keyed):
    transport = Transport(understanding_reply(), reply())
    code, out, err, transport = console(keyed, [QUESTION], transport=transport, understand=True)
    assert code == 0, err
    assert len(transport.requests) == 2 and transport.keys == [KEY, KEY]
    first, second = transport.requests
    assert is_understanding(first) and first["messages"][1] == {"role": "user", "content": QUESTION}
    assert "tools" not in first and VERSE not in json.dumps(first)
    assert not is_understanding(second) and "tools" not in second
    assert GOOD in out and VERSE not in out.split("Evidencia")[0] and KEY not in out + err


def test_every_question_costs_two_requests_and_none_without_understanding(keyed):
    transport = Transport(understanding_reply(), reply(), understanding_reply(), reply())
    _, _, _, transport = console(
        keyed, ["uno Abraham", "dos Abraham"], "--no-clarify", transport=transport, understand=True
    )  # the second answer cites no id, so without the flag a third request would follow (TASK-169)
    assert [is_understanding(r) for r in transport.requests] == [True, False, True, False]
    _, _, _, off = console(keyed, ["uno Abraham", "dos Abraham"], transport=Transport(reply(), reply()))
    assert len(off.requests) == 2 and not any(is_understanding(r) for r in off.requests)


def test_an_empty_question_sends_nothing(keyed):
    code, _, _, transport = console(keyed, [""], transport=Transport(), understand=True)
    assert code == 0 and transport.requests == []


def test_the_warning_says_up_to_three_calls_and_what_each_sends(keyed):
    _, out, _, _ = console(keyed, [QUESTION], transport=Transport(understanding_reply(), reply()), understand=True)
    assert out.count("DeepSeek") == 1 and "up to three calls" in out and "adr-039" in out
    assert "question alone" in out and "graph facts" in out and "verse text" in out
    assert "--no-understanding" in out


def test_the_gather_receives_the_validated_understanding(keyed, monkeypatch):
    seen = []
    real = thinking_gather.gather

    def spy(*a, **k):
        seen.append(k.get("understanding"))
        return real(*a, **k)

    monkeypatch.setattr(thinking_gather, "gather", spy)
    console(keyed, [QUESTION], transport=Transport(understanding_reply(), reply()), understand=True)
    assert seen[0].status == "ok" and seen[0].names == (ITEM_NAME,) and seen[0].about == ("person",)
    seen.clear()
    console(keyed, [QUESTION])
    assert seen == [None]


def test_the_book_table_of_the_bible_file_reaches_the_understanding(keyed):
    # "Alfa 2:5" is a reference only through the book names of the CSV: the item is dropped, the rest is kept
    content = plan_json(names=["Alfa 2:5", ITEM_NAME], topics=(), phrases=())
    code, out, _, _ = console(
        keyed, [QUESTION], "--trace", transport=Transport(understanding_reply(content), reply()), understand=True
    )
    trace = out.split("Trace:")[1]
    assert code == 0 and ITEM_NAME in trace and "Alfa 2:5" not in trace


@pytest.mark.parametrize(
    ("scripted", "status"),
    [
        (URLError(KEY), "fallback:transport"),
        (understanding_reply("no es json"), "fallback:json"),
        (understanding_reply(finish="length"), "fallback:length"),
        (understanding_reply(json.dumps({"parts": []})), "fallback:empty"),
    ],
)
def test_a_failed_understanding_still_answers_and_shows_only_type_names(keyed, scripted, status):
    path = keyed / "trace.jsonl"
    code, out, err, transport = console(
        keyed, [QUESTION], "--trace", "--trace-file", str(path),
        transport=Transport(scripted, reply()), understand=True,
    )  # fmt: skip
    raw = path.read_text(encoding="utf-8")
    assert code == 0 and GOOD in out and len(transport.requests) == 2
    assert status in out and status in raw
    if isinstance(scripted, Exception):
        assert "URLError" in out and "URLError" in raw
    for text in (out, err, raw):
        assert KEY not in text and "no es json" not in text
    understand_row = json.loads(raw.splitlines()[0])
    assert understand_row["tool"] == "understand" and understand_row["status"] == status
    assert understand_row["counts"] == {"about": 0, "names": 0, "topics": 0, "phrases": 0}


def test_a_failed_understanding_gives_the_evidence_of_no_call(keyed):
    _, _, _, failed = console(keyed, [QUESTION], transport=Transport(URLError("x"), reply()), understand=True)
    _, _, _, plain = console(keyed, [QUESTION])
    fence = re.compile(r"[0-9a-f]{16}")  # the fence token is random per request

    def normal(request):
        return json.loads(fence.sub("TOKEN", json.dumps(request)))

    assert normal(failed.requests[1]) == normal(plain.requests[0])


def test_show_evidence_prints_the_exact_plan_request_first(keyed):
    transport = Transport(understanding_reply(), reply())
    _, out, _, transport = console(keyed, [QUESTION], "--show-evidence", transport=transport, understand=True)
    sent = transport.requests[0]
    assert "Plan request sent to DeepSeek" in out
    for message in sent["messages"]:
        assert message["content"] in out
    assert out.index("Plan request sent") < out.index("Evidence sent to DeepSeek") < out.index(GOOD)


def test_the_console_trace_has_the_understand_row_with_items_cut_to_80_characters(keyed):
    _, out, _, _ = console(
        keyed, [QUESTION], "--trace", transport=Transport(understanding_reply(), reply()), understand=True
    )
    trace = out.split("Trace:")[1]
    row = next(line for line in trace.splitlines() if "understand:" in line)
    assert "status=ok" in row and thinking_plan.PLAN_MODEL in row and "finish_reason=stop" in row
    assert "names=1" in row and "topics=1" in row and "phrases=1" in row and "about=person" in row
    assert "cache_hit_tokens=2" in row and "cache_miss_tokens=3" in row and "completion_tokens=4" in row
    assert ITEM_NAME in trace and ITEM_PHRASE in trace and ITEM_TOPIC in trace


def test_the_console_row_cuts_an_item_to_80_characters_and_the_file_row_has_no_items():
    long = thinking_understand.Understanding(("topic",), ("N" * 120,), (), (), "ok")
    console_row = ask.understand_row(long, for_file=False)
    assert len(console_row["items"]["names"][0]) <= 81 and "…" in console_row["items"]["names"][0]
    assert "items" not in ask.understand_row(long, for_file=True)


def test_the_trace_file_holds_counts_and_about_but_no_item_text_prompt_or_reply(keyed):
    path = keyed / "trace.jsonl"
    reply_text = understanding_reply()["choices"][0]["message"]["content"]
    _, out, err, transport = console(
        keyed, [QUESTION], "--trace-file", str(path),
        transport=Transport(understanding_reply(), reply()), understand=True,
    )  # fmt: skip
    raw = path.read_text(encoding="utf-8")
    first = json.loads(raw.splitlines()[0])
    assert first["tool"] == "understand" and first["status"] == "ok" and first["finish_reason"] == "stop"
    assert first["counts"] == {"about": 1, "names": 1, "topics": 1, "phrases": 1} and first["about"] == ["person"]
    assert first["cache_hit_tokens"] == 2 and first["completion_tokens"] == 4 and "elapsed_seconds" in first
    prompt = transport.requests[0]["messages"][0]["content"]
    for secret in (ITEM_NAME, ITEM_PHRASE, ITEM_TOPIC, reply_text, prompt[:60], KEY, QUESTION):
        assert secret not in raw, secret
    assert KEY not in out + err and prompt[:60] not in out + err


def test_short_model_items_reach_neither_the_trace_file_nor_a_redacted_row(keyed):
    path = keyed / "trace.jsonl"
    console(
        keyed, [QUESTION], "--trace-file", str(path),
        transport=Transport(understanding_reply(), reply()), understand=True,
    )  # fmt: skip
    raw = path.read_text(encoding="utf-8").lower()
    for item in (ITEM_NAME, ITEM_PHRASE, ITEM_TOPIC):
        assert item.lower() not in raw, item
    assert any(json.loads(line)["tool"] == "search_text" for line in raw.splitlines())  # the calls are still there


def test_the_redactor_hides_items_in_arguments_and_in_bridge_routes():
    understanding = thinking_understand.Understanding(("person",), (ITEM_NAME,), (ITEM_TOPIC,), (ITEM_PHRASE,), "ok")
    hide = ask.item_redactor(understanding)
    assert hide(f"bridge of the name {ITEM_NAME}: likely this person (2 of 3 hits)").count("<item>") == 1
    assert ITEM_TOPIC not in hide(f"bridge of mtopic:{ITEM_TOPIC.upper()}: topic cited by 2 of 3 hit verses")
    assert hide("text search of name Abraham") == "text search of name Abraham"
    chunk = {"id": "V1", "routes": [f"bridge of mname:{ITEM_NAME}: x", "reference written in the question"]}
    assert ITEM_NAME not in json.dumps(ask.file_chunk(chunk, hide))
    row = {"tool": "lookup_name", "arguments": {"text": ITEM_NAME}, "references": [], "hits": 0, "result_chars": 0}
    shown = ask._trace_lines(SimpleNamespace(trace=[row]), for_file=True, redact=hide)
    assert shown[0]["arguments"] == {"text": "<item>"} and shown[0]["tool"] == "lookup_name"
    assert ask.item_redactor(None)("anything") == "anything"


def test_the_redactor_treats_hyphens_and_whitespace_runs_alike():
    hide = ask.item_redactor(thinking_understand.Understanding((), ("Beer-sheba", "Jesus Christ"), (), (), "ok"))
    for text in ("Beer Sheba", "Beer-Sheba", "beer  sheba", "Beer - sheba"):
        assert hide(f"bridge of the name {text}: x") == "bridge of the name <item>: x", text
    assert hide("Jesus  Christ y Jesus-Christ") == "<item> y <item>"


def test_short_items_are_redacted_on_word_boundaries_only():
    hide = ask.item_redactor(thinking_understand.Understanding((), ("de", "la"), (), (), "ok"))
    assert hide("decir de la vida") == "decir <item> <item> vida"
    assert hide("De") == "<item>"


def test_the_file_forms_hide_an_item_inside_the_model_bridge_route():
    understanding = thinking_understand.Understanding(("topic",), (), (), (ITEM_PHRASE,), "ok")
    hide = ask.item_redactor(understanding)
    route = f"suggested by the model: bridge of mphrase:{ITEM_PHRASE}: topic cited by 2 of 3 hit verses"
    shown = ask.file_chunk({"id": "F1", "routes": [route, route.upper()]}, hide)
    assert ITEM_PHRASE.lower() not in json.dumps(shown).lower()
    assert shown["routes"][0].startswith("suggested by the model: bridge of")


def test_a_long_model_topic_leaves_no_part_of_it_in_the_file_routes():
    topic = "invented long topic about quiet harbours and copper lanterns at dusk"
    assert len(topic) > 40
    understanding = thinking_understand.Understanding(("topic",), (), (topic,), (), "ok")
    hide = ask.item_redactor(understanding)
    route = thinking_gather._MODEL_ROUTE + f": semantic search of topic {topic}"
    shown = json.dumps(ask.file_chunk({"id": "F1", "routes": [route]}, hide))
    assert "harbours" not in shown and "copper" not in shown and topic[:40] not in shown


# --- TASK-163: the plan call replaces the understanding call (design section 4)


def test_the_plan_request_holds_only_the_prompt_and_the_question_and_thinking_is_enabled(keyed):
    _, _, _, transport = console(
        keyed, [QUESTION], transport=Transport(understanding_reply(), reply()), understand=True
    )
    first = transport.requests[0]
    assert first == thinking_plan.build_request(QUESTION)
    assert first["thinking"] == {"type": "enabled"} and first["reasoning_effort"] == "high"
    assert "temperature" not in first and first["max_tokens"] == 8_000 and "tools" not in first
    assert [m["role"] for m in first["messages"]] == ["system", "user"] and first["messages"][1]["content"] == QUESTION


def test_the_plan_reasoning_text_is_never_printed_traced_or_saved(keyed):
    path = keyed / "trace.jsonl"
    _, out, err, _ = console(
        keyed, [QUESTION], "--trace", "--trace-file", str(path),
        transport=Transport(understanding_reply(), reply()), understand=True,
    )  # fmt: skip
    for text in (out, err, path.read_text(encoding="utf-8")):
        assert SECRET_THOUGHT not in text


def test_a_part_text_and_reason_never_reach_a_search_tool(keyed, monkeypatch):
    sent = []
    for name in ("call", "model_call"):
        real = getattr(thinking_gather._Gather, name)

        def spy(self, tool, *a, _real=real, **k):
            sent.append((tool, a, k))
            return _real(self, tool, *a, **k)

        monkeypatch.setattr(thinking_gather._Gather, name, spy)
    console(keyed, [QUESTION], transport=Transport(understanding_reply(), reply()), understand=True)
    blob = json.dumps(sent, default=str)
    assert ITEM_NAME in blob and "search_text" in blob  # the items are searched
    assert PLAN_TEXT not in blob and PLAN_REASON not in blob


def test_the_trace_file_holds_layers_and_kinds_but_no_part_text_or_reason(keyed):
    path = keyed / "trace.jsonl"
    _, _, _, transport = console(
        keyed, [QUESTION], "--trace-file", str(path),
        transport=Transport(understanding_reply(), reply()), understand=True,
    )  # fmt: skip
    raw = path.read_text(encoding="utf-8")
    first = json.loads(raw.splitlines()[0])
    assert first["parts"] == [
        {"id": "L1", "layer": "literal", "kind": "person"},
        {"id": "T1", "layer": "underlying", "kind": "moral"},
    ]
    for secret in (PLAN_TEXT, PLAN_REASON, KEY, transport.requests[0]["messages"][0]["content"][:60]):
        assert secret not in raw


def test_a_plan_with_only_part_texts_gives_the_evidence_of_no_plan(keyed):
    empty_items = plan_json(names=(), topics=(), phrases=())
    _, _, _, with_plan = console(
        keyed, [QUESTION], transport=Transport(understanding_reply(empty_items), reply()), understand=True
    )
    _, _, _, without = console(keyed, [QUESTION])
    token = re.compile(r"[0-9a-f]{16}")
    listing = re.compile(r"Parts of the question:\n.*?\n\n", re.DOTALL)  # TASK-167: the part list is the one addition
    sent = listing.sub("", json.dumps(with_plan.requests[1]).replace("\\n", "\n"))
    assert token.sub("T", sent) == token.sub("T", json.dumps(without.requests[0]).replace("\\n", "\n"))


def test_the_console_trace_prints_each_part_with_layer_kind_text_and_a_cut_reason(keyed):
    long_reason = "R" * 150
    content = json.loads(plan_json())
    content["parts"][1]["reason"] = long_reason
    _, out, _, _ = console(
        keyed, [QUESTION], "--trace", transport=Transport(understanding_reply(json.dumps(content)), reply()),
        understand=True,
    )  # fmt: skip
    trace = out.split("Trace:")[1]
    assert f"L1 literal person: {PLAN_TEXT}" in trace
    line = next(x for x in trace.splitlines() if x.strip().startswith("T1 underlying moral"))
    assert f"{PLAN_TEXT}-2" in line and "(reason: " in line and long_reason not in line and "R" * 40 in line
    assert KEY not in out and SECRET_THOUGHT not in out
