# ruff: noqa: F811 - the fixture `world` is imported from test_ask
"""TASK-145: `ask --agent thinking` over the invented world of test_ask, with a scripted transport (no network)."""

import contextlib
import io
import json
import subprocess
import sys
from pathlib import Path

import pytest
from test_ask import FakeRetriever, Typed, args, world  # noqa: F401

from bible_ontology import ask, thinking_answer
from bible_ontology.retrieval_search import SearchError

KEY = "invented-" + "k" * 12 + "-value"
SECRET_THOUGHT = "PRIVATE-THINKING-SENTINEL"
VERSE = "verse one"  # the invented verse text of tests/test_ask.py (GEN 1:1)
QUESTION = "¿Qué dice Alfa 1:1 de Abraham?"
GOOD = "Abraham aparece junto a GEN 1:1."


class EmptyRetriever:
    def search(self, question, top=3):
        return {}

    def names(self, question, limit=5):
        return []


def reply(content=GOOD, finish="stop", thought=SECRET_THOUGHT):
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


def console(world, lines, *extra, transport=None, retriever=None, setenv=None):
    out, err = io.StringIO(), io.StringIO()
    transport = transport if transport is not None else Transport(reply())
    with contextlib.redirect_stderr(err):
        code = ask.main(
            args(world, "--agent", "thinking", *extra),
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
    assert out.count("DeepSeek") == 1 and "one call" in out and "adr-039" in out
    assert out.index("DeepSeek") < out.index(GOOD)
    assert len(transport.requests) == 1  # one call per question, no second call
    assert transport.keys == [KEY]
    assert "tools" not in transport.requests[0] and "temperature" not in transport.requests[0]
    assert "Note: evidence:" in out and "tokens" in out
    assert "stop reason" not in out and "Trace:" not in out
    assert VERSE not in out and SECRET_THOUGHT not in out and KEY not in out + err


def test_every_question_costs_one_call(keyed):
    code, _, _, transport = console(keyed, ["uno Abraham", "dos Abraham"], transport=Transport(reply(), reply()))
    assert code == 0 and len(transport.requests) == 2


def test_a_citation_outside_the_evidence_is_flagged(keyed):
    text = "Dice GEN 1:1 y también JHN 3:16."
    _, out, _, _ = console(keyed, [QUESTION], transport=Transport(reply(text)))
    assert text in out
    assert "Note: cited outside the evidence: JHN 3:16" in out
    assert "GEN 1:1," not in out.split("cited outside the evidence:")[1].splitlines()[0]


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


def test_without_show_evidence_no_verse_text_is_printed(keyed):
    _, out, _, _ = console(keyed, [QUESTION], "--trace")
    assert VERSE not in out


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
    assert GOOD in out and len(transport.requests) == 2


def test_an_empty_gather_says_so_lists_the_pivots_and_sends_nothing(keyed):
    code, out, err, transport = console(keyed, ["zzzzqqq"], retriever=EmptyRetriever())
    assert code == 0, err
    assert transport.requests == []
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
        "    code = ask.main(test_ask.args(world, '--agent', 'thinking'), retriever=test_ask.FakeRetriever(),\n"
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
            args(keyed, "--agent", "thinking"), retriever=FakeRetriever(), input_fn=Typed(QUESTION), out=out
        )
    assert code == 0 and GOOD in out.getvalue() and len(fake.requests) == 1


def test_the_citation_check_uses_the_book_names_of_the_bible_file(keyed):
    # "Alfa 2:5" is a reference only through the book names of the CSV; the default table would not see it
    _, out, _, _ = console(keyed, [QUESTION], transport=Transport(reply("Dice GEN 1:1 y Alfa 2:5.")))
    assert "Note: cited outside the evidence: GEN 2:5" in out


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
    assert KEY not in err and VERSE not in err and GOOD in out and len(transport.requests) == 1
