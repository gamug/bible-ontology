# ruff: noqa: F811 - the fixture `world` is imported from test_ask
"""TASK-146: the evaluation script of the 13 questions (thinking and navigator agents), with invented questions, data
and scripted transports or models (no network, no key).

The pure parts and the thinking runs need no Strands and run in the base CI job; the navigator runs need the group
agent and are skipped without it.
"""

import contextlib
import io
import json
import os

import pytest
from test_ask import FakeRetriever, world  # noqa: F401
from test_ask_thinking import KEY, SECRET_THOUGHT, VERSE, EmptyRetriever, Transport, reply

from bible_ontology import evaluate_navigator as ev
from bible_ontology import thinking_answer
from bible_ontology.answer_labels import CONFIDENCE_LABELS

# --- group A: the must-reach checker and the price estimate (pure)


def verdict(number, answer, evidence, unread=(), table=None, stop="answer"):
    return ev.check_must_reach(number, answer, evidence, unread, stop_reason=stop, table=table)


def statuses(result):
    return [item["status"] for item in result["items"]]


def test_the_table_has_the_13_questions_each_with_items():
    assert sorted(ev.MUST_REACH) == list(range(1, 14))
    assert all(items for items in ev.MUST_REACH.values())


def test_a_listed_reference_must_be_in_the_evidence_and_cited_and_each_is_reported():
    table = {1: (ev.read("GEN 1:1"),)}
    ok = verdict(1, "Dice GEN 1:1", ["GEN 1:1"], table=table)
    assert ok["passed"] and (ok["items"][0]["in_evidence"], ok["items"][0]["cited"]) == (True, True)
    gather_miss = verdict(1, "Dice GEN 1:1", ["GEN 1:2"], table=table)
    assert not gather_miss["passed"] and statuses(gather_miss) == ["missed"]
    assert (gather_miss["items"][0]["in_evidence"], gather_miss["items"][0]["cited"]) == (False, True)
    assert gather_miss["items"][0]["miss"] == "gather"
    thinking_miss = verdict(1, "No lo cita", ["GEN 1:1"], table=table)
    assert not thinking_miss["passed"]
    assert (thinking_miss["items"][0]["in_evidence"], thinking_miss["items"][0]["cited"]) == (True, False)
    assert thinking_miss["items"][0]["miss"] == "thinking"


def test_a_listed_span_counts_only_when_every_verse_is_in_the_evidence():
    table = {1: (ev.read("GEN 1:2-4"),)}
    assert verdict(1, "GEN 1:2-4", ["GEN 1:2", "GEN 1:3", "GEN 1:4"], table=table)["passed"]
    assert not verdict(1, "GEN 1:2-4", ["GEN 1:2", "GEN 1:4"], table=table)["passed"]


def test_an_any_of_group_needs_one_alternative_in_the_evidence_and_cited():
    table = {1: (ev.any_read("REV 14:1", "REV 14:3"),)}
    assert verdict(1, "REV 14:3", ["REV 14:3"], table=table)["passed"]
    assert not verdict(1, "REV 7:4", ["REV 7:4"], table=table)["passed"]
    assert not verdict(1, "sin cita", ["REV 14:3"], table=table)["passed"]


def test_a_text_item_looks_in_the_answer_ignoring_case():
    table = {1: (ev.text("TYPES#3"),)}
    assert verdict(1, "tema types#3 del grafo", [], table=table)["passed"]
    assert not verdict(1, "sin tema", [], table=table)["passed"]


def test_a_text_item_matches_whole_words_only_and_ignores_accents():
    table = {1: (ev.text("365", "Jonás"),)}
    assert verdict(1, "vivió 365 años", [], table=table)["passed"]
    assert verdict(1, "fue JONAS el profeta", [], table=table)["passed"]
    assert not verdict(1, "vivió 1365 o 3650 años", [], table=table)["passed"]
    assert verdict(1, "el profeta Jonás", [], table={1: (ev.text("Jonas"),)})["passed"]  # accent only in the answer
    assert not verdict(1, "Jonasson", [], table=table)["passed"]


def test_an_item_that_needs_judgement_never_decides_pass_or_fail():
    table = {1: (ev.read("GEN 1:1"), ev.judge("marks the meaning as interpretation"))}
    result = verdict(1, "GEN 1:1", ["GEN 1:1"], table=table)
    assert statuses(result) == ["met", "needs_owner_judgement"]
    assert result["passed"]
    assert result["needs_owner_judgement"] == ["marks the meaning as interpretation"]
    assert not verdict(1, "x", [], table=table)["passed"]


def test_an_unread_citation_fails_the_question_even_when_every_item_is_met():
    table = {1: (ev.read("GEN 1:1"),)}
    assert not verdict(1, "GEN 1:1", ["GEN 1:1"], unread=["JHN 3:16"], table=table)["passed"]


@pytest.mark.parametrize("stop", ["turns", "tokens", "budget", "truncated", "empty", "filtered", "uncited", "error"])
def test_a_stop_reason_other_than_answer_fails_even_when_every_item_is_met(stop):
    # the bug of the navigator run of 2026-12-24: four questions that stopped on the turn limit were counted as passes
    table = {1: (ev.read("GEN 1:1"),)}
    result = verdict(1, "GEN 1:1", ["GEN 1:1"], table=table, stop=stop)
    assert statuses(result) == ["met"] and result["stop_reason"] == stop
    assert result["passed"] is False
    assert verdict(1, "GEN 1:1", ["GEN 1:1"], table=table)["passed"] is True


def test_the_real_table_checks_a_known_row():
    full = ["REV 7:4", "REV 14:1"]
    assert verdict(6, "REV 7:4 y REV 14:1", full)["passed"]
    assert not verdict(6, "REV 7:4", ["REV 7:4"])["passed"]


def test_the_price_tables_hold_both_models_off_peak_and_at_peak():
    assert ev.PRICE["deepseek-flash"]["off_peak"] == {"input_miss": 0.15, "input_hit": 0.003, "output": 0.60}
    assert ev.PRICE["deepseek-flash"]["peak"] == {"input_miss": 0.30, "input_hit": 0.006, "output": 1.20}
    assert ev.PRICE["deepseek-v4-pro"]["off_peak"] == {"input_miss": 0.66, "input_hit": 0.022, "output": 1.98}
    assert ev.PRICE["deepseek-v4-pro"]["peak"] == {"input_miss": 1.32, "input_hit": 0.044, "output": 3.96}


def test_the_thinking_estimate_uses_the_evidence_cap_and_max_tokens_for_both_models():
    estimate = ev.estimate_cost(13, "thinking")
    cap = thinking_answer.MAX_EVIDENCE_CHARS + ev.PROMPT_ALLOWANCE_TOKENS
    out = thinking_answer.THINKING_MAX_TOKENS
    assert estimate["input_tokens"] == 13 * cap and estimate["output_tokens"] == 13 * out
    flash = ev.PRICE["deepseek-flash"]["off_peak"]
    expected = (13 * cap * flash["input_miss"] + 13 * out * flash["output"]) / 1e6
    assert estimate["models"]["deepseek-flash"]["off_peak_usd"] == pytest.approx(expected)
    models = estimate["models"]
    assert set(models) == {"deepseek-flash", "deepseek-v4-pro"}
    assert models["deepseek-v4-pro"]["off_peak_usd"] > models["deepseek-flash"]["off_peak_usd"]
    assert models["deepseek-flash"]["peak_usd"] > models["deepseek-flash"]["off_peak_usd"] > 0
    assert ev.estimate_cost(0, "thinking")["models"]["deepseek-flash"]["off_peak_usd"] == 0


def test_the_thinking_input_bound_adds_the_prompt_and_question_allowance():
    estimate = ev.estimate_cost(2, "thinking")
    assert ev.PROMPT_ALLOWANCE_TOKENS >= 3_000
    assert estimate["input_tokens"] == 2 * (thinking_answer.MAX_EVIDENCE_CHARS + ev.PROMPT_ALLOWANCE_TOKENS)


def test_the_navigator_estimate_uses_the_navigator_budget_and_one_model():
    estimate = ev.estimate_cost(13, "navigator")
    assert estimate["input_tokens"] == 13 * 60_000 and estimate["output_tokens"] == 13 * 2_000
    assert set(estimate["models"]) == {"deepseek-flash"}


def test_the_estimate_text_is_dated_and_says_to_read_the_prices_again():
    text = ev.format_estimate(ev.estimate_cost(13, "thinking"), "thinking")
    assert "upper bound" in text and "2026-12-24" in text and "again" in text
    assert "deepseek-flash" in text and "deepseek-v4-pro" in text and "$" in text


# --- group B: refusals, dry run, atomic write, resume, summary (pure, no Strands)

QUESTIONS = ["¿Qué dice Alfa 1:1 de Abraham?", "¿Y otra vez Alfa 1:1 de Abraham?", "zzzzqqq"]
TABLE = {1: (ev.read("GEN 1:1"),), 2: (ev.read("GEN 1:1"),), 3: (ev.read("GEN 1:1"),)}
SCRIPTED = "Abraham aparece junto a [V1]."  # what the model writes: the evidence id
GOOD = "Abraham aparece junto a [GEN 1:1]."  # what the run file keeps: the references the id maps to


class Boom:
    """A model or transport whose use fails the test: no real or scripted call may happen."""

    def __getattr__(self, name):
        raise AssertionError("a model call was made")

    def __call__(self, *args, **kwargs):
        raise AssertionError("a transport call was made")


@pytest.fixture
def queries(tmp_path):
    path = tmp_path / "queries.txt"
    path.write_text("\n".join(QUESTIONS), encoding="utf-8")
    return path


def evaluate(argv, **kwargs):
    out, err = io.StringIO(), io.StringIO()
    kwargs.setdefault("table", TABLE)
    with contextlib.redirect_stderr(err):
        code = ev.main(argv, out=out, **kwargs)
    return code, out.getvalue(), err.getvalue()


def test_the_default_agent_is_thinking():
    assert ev._parser().parse_args(["--out", "x"]).agent == "thinking"
    assert ev._parser().parse_args(["--out", "x", "--agent", "navigator"]).agent == "navigator"


def test_a_run_folder_inside_the_repository_is_refused(queries):
    inside = ev.ROOT / "runs-not-created"
    code, _, err = evaluate(["--queries", str(queries), "--out", str(inside), "--dry-run"])
    assert code == 2 and "outside the repository" in err
    assert not inside.exists()


def test_a_run_folder_below_a_repository_folder_is_refused_too(queries):
    code, _, err = evaluate(["--queries", str(queries), "--out", str(ev.ROOT / "docs" / ".." / "x" / "y")])
    assert code == 2 and "outside the repository" in err


def test_a_run_folder_with_dotdot_into_the_repository_is_refused(queries, tmp_path):
    try:
        relative = os.path.relpath(ev.ROOT / "sneaky-runs", tmp_path)
    except ValueError:
        pytest.skip("no relative path between the drives")
    sneaky = tmp_path / relative  # climbs out of tmp_path with `..` and comes back into the repository
    assert ".." in sneaky.parts
    code, _, err = evaluate(["--queries", str(queries), "--out", str(sneaky), "--dry-run"])
    assert code == 2 and "outside the repository" in err


def test_a_run_folder_that_is_a_symlink_into_the_repository_is_refused(queries, tmp_path):
    link = tmp_path / "link"
    try:
        link.symlink_to(ev.ROOT, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("symlinks are not permitted here")
    code, _, err = evaluate(["--queries", str(queries), "--out", str(link / "runs"), "--dry-run"])
    assert code == 2 and "outside the repository" in err
    assert not (ev.ROOT / "runs").exists()


@pytest.mark.parametrize("agent", ["thinking", "navigator"])
def test_a_real_run_without_the_flag_prints_what_is_sent_and_exits_2(queries, tmp_path, agent):
    code, _, err = evaluate(
        ["--queries", str(queries), "--out", str(tmp_path / "runs"), "--agent", agent], model=Boom(), transport=Boom()
    )
    assert code == 2
    assert "--yes-send-to-deepseek" in err
    assert err.count("DeepSeek") == 1 and "graph facts" in err and "verse text" in err
    assert ("two calls" if agent == "thinking" else "several") in err
    assert not (tmp_path / "runs").exists()


def test_dry_run_lists_the_plan_without_a_call_or_a_folder(queries, tmp_path):
    code, out, err = evaluate(
        ["--queries", str(queries), "--out", str(tmp_path / "runs"), "--dry-run"], model=Boom(), transport=Boom()
    )
    assert code == 0, err
    assert all(f"{n}. " in out for n in (1, 2, 3)) and QUESTIONS[0] in out
    assert "estimate" in out.lower() and "$" in out and "thinking" in out
    assert not (tmp_path / "runs").exists()


def test_only_selects_questions_and_rejects_a_bad_number(queries, tmp_path):
    code, out, _ = evaluate(["--queries", str(queries), "--out", str(tmp_path / "r"), "--dry-run", "--only", "2,3"])
    assert code == 0 and QUESTIONS[1] in out and QUESTIONS[2] in out and QUESTIONS[0] not in out
    code, _, err = evaluate(["--queries", str(queries), "--out", str(tmp_path / "r"), "--dry-run", "--only", "9"])
    assert code == 2 and "9" in err


def test_a_question_count_that_differs_from_the_table_is_refused(queries, tmp_path):
    code, _, err = evaluate(["--queries", str(queries), "--out", str(tmp_path / "r"), "--dry-run"], table={1: ()})
    assert code == 2 and "3" in err


def test_a_missing_queries_file_exits_2(tmp_path):
    code, _, err = evaluate(["--queries", str(tmp_path / "none.txt"), "--out", str(tmp_path / "r"), "--dry-run"])
    assert code == 2 and "queries" in err


def test_the_real_queries_file_matches_the_table_when_present():
    path = ev.DEFAULT_QUERIES
    if not path.exists():
        pytest.skip("the owner's validation/queries.txt is not in this checkout")
    lines = [line for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert len(lines) == len(ev.MUST_REACH)


def test_a_write_is_atomic_and_leaves_no_partial_file_on_an_error(tmp_path, monkeypatch):
    path = tmp_path / "q01.json"
    ev.write_atomic(path, {"a": 1})
    assert json.loads(path.read_text(encoding="utf-8")) == {"a": 1}

    def fail(*_):
        raise OSError("disk")

    monkeypatch.setattr(os, "replace", fail)
    with pytest.raises(OSError):
        ev.write_atomic(path, {"a": 2})
    assert json.loads(path.read_text(encoding="utf-8")) == {"a": 1}  # the old complete file is untouched
    assert [p.name for p in tmp_path.iterdir()] == ["q01.json"]  # no temp file left


def test_a_file_is_complete_only_when_it_parses_and_matches_its_question(tmp_path):
    path = tmp_path / "q01.json"
    assert not ev.is_complete(path, 1)
    path.write_text('{"complete": true, "question_number": 1', encoding="utf-8")  # cut in the middle
    assert not ev.is_complete(path, 1)
    path.write_text(json.dumps({"complete": True, "question_number": 2}), encoding="utf-8")
    assert not ev.is_complete(path, 1)
    path.write_text(json.dumps({"complete": True, "question_number": 1}), encoding="utf-8")
    assert ev.is_complete(path, 1)


def test_a_file_of_the_other_agent_is_not_complete_for_this_run(tmp_path):
    path = tmp_path / "q01.json"
    path.write_text(json.dumps({"complete": True, "question_number": 1, "agent": "navigator"}), encoding="utf-8")
    assert ev.is_complete(path, 1, "navigator") and not ev.is_complete(path, 1, "thinking")


def run_file(number, passed, **extra):
    return {
        "complete": True, "question_number": number, "stop_reason": "answer",
        "usage": {"input_tokens": 100 * number, "completion_tokens": 10 * number, "reasoning_tokens": 5 * number,
                  "tool_calls": number,
                  "verses": 2 * number},
        "elapsed_seconds": 1.5,
        "must_reach": {"passed": passed},
        **extra,
    }  # fmt: skip


def test_the_summary_counts_passes_totals_and_missing_questions(tmp_path):
    ev.write_atomic(tmp_path / "q01.json", run_file(1, True))
    ev.write_atomic(tmp_path / "q02.json", run_file(2, False))
    summary = ev.build_summary([1, 2, 3], tmp_path)
    assert [q["status"] for q in summary["questions"]] == ["pass", "fail", "not run"]
    assert summary["passes"] == 1 and summary["of"] == 3
    assert summary["totals"] == {
        "tool_calls": 3, "verses": 6, "input_tokens": 300, "completion_tokens": 30, "reasoning_tokens": 15,
        "elapsed_seconds": 3.0,
    }  # fmt: skip
    table = ev.format_summary(summary)
    assert "passes 1 of 3" in table and "not run" in table
    assert ev.PASS_LINE not in table


def test_the_summary_file_keeps_earlier_results_on_a_partial_run(keyed, queries):
    assert go(keyed, queries, Transport(reply(SCRIPTED), reply(SCRIPTED), reply(SCRIPTED)))[0] == 0
    code, out, _ = go(keyed, queries, Transport(reply(SCRIPTED)), "--only", "2", "--force")
    assert code == 0 and "passes 1 of 1" in out  # the printed table lists the selected questions only
    summary = json.loads((keyed / "runs" / "summary.json").read_text(encoding="utf-8"))
    assert summary["of"] == 3 and [q["number"] for q in summary["questions"]] == [1, 2, 3]
    assert summary["passes"] == 2 and summary["questions"][2]["status"] == "fail"  # q3 stopped as empty


def test_the_reasoning_tokens_are_in_the_summary_row_and_totals(keyed, queries):
    go(keyed, queries, Transport(reply(SCRIPTED)), "--only", "1")
    summary = json.loads((keyed / "runs" / "summary.json").read_text(encoding="utf-8"))
    assert summary["questions"][0]["reasoning_tokens"] == 5 and summary["totals"]["reasoning_tokens"] == 5


def test_the_ten_of_thirteen_line_appears_only_when_all_13_are_selected_and_from_ten_passes(tmp_path):
    for n in range(1, 14):
        ev.write_atomic(tmp_path / f"q{n:02d}.json", run_file(n, n <= 10))
    summary = ev.build_summary(list(range(1, 14)), tmp_path)
    assert summary["passes"] == 10 and ev.PASS_LINE in ev.format_summary(summary)
    partial = ev.build_summary(list(range(1, 11)), tmp_path)  # 10 of 10 pass but only 10 are selected
    assert partial["passes"] == 10 and ev.PASS_LINE not in ev.format_summary(partial)
    ev.write_atomic(tmp_path / "q10.json", run_file(10, False))
    summary = ev.build_summary(list(range(1, 14)), tmp_path)
    assert summary["passes"] == 9 and ev.PASS_LINE not in ev.format_summary(summary)


# --- group C: the thinking runs through a scripted transport (no Strands)


@pytest.fixture
def keyed(world, monkeypatch, queries):
    monkeypatch.setenv("LLM_API_KEY", KEY)
    return world


def go(keyed, queries, transport, *extra, retriever=None, table=None, understand=False):
    """Most tests count the thinking request alone, so the understanding call is off unless `understand` is set."""
    if not understand:
        extra = ("--no-understanding", *extra)
    argv = [
        "--build", str(keyed / "build"), "--ontology", str(keyed / "ontology"),
        "--index", str(keyed / "index.sqlite"), "--bible", str(keyed / "bible.csv"), "--no-progress",
        "--queries", str(queries), "--out", str(keyed / "runs"), "--yes-send-to-deepseek", *extra,
    ]  # fmt: skip
    return evaluate(argv, transport=transport, retriever=retriever or FakeRetriever(), table=table or TABLE)


def load(keyed, name="q01.json"):
    return json.loads((keyed / "runs" / name).read_text(encoding="utf-8"))


def test_one_run_file_per_question_with_the_documented_fields_and_no_text(keyed, queries):
    transport = Transport(reply(SCRIPTED), reply("Segundo [V1]"))
    code, out, err = go(keyed, queries, transport, "--only", "1,2")
    assert code == 0, err
    runs = keyed / "runs"
    assert sorted(p.name for p in runs.iterdir()) == ["q01.json", "q02.json", "summary.json"]
    data = load(keyed)
    assert data["question_number"] == 1 and data["question"] == QUESTIONS[0] and data["complete"] is True
    assert data["agent"] == "thinking" and data["answer"] == GOOD
    assert data["stop_reason"] == "answer" and data["finish_reason"] == "stop"
    assert data["pivots"]["counts"].keys() == {"references", "numbers", "quotes", "names", "windows", "words"}
    assert data["pivots"]["counts"]["references"] == 1
    evidence = data["evidence"]
    assert evidence["verses"] == 1 and evidence["references"] == ["GEN 1:1"]
    assert evidence["filter"]["tool"] == "filter" and set(evidence["filter"]["reasons"]) == {
        "unrouted", "cap", "chars", "duplicate",
    }  # fmt: skip
    assert {"id", "kind", "references", "routes"} <= set(evidence["chunks"][0])
    assert any(chunk["kind"] == "verse" and chunk["references"] == ["GEN 1:1"] for chunk in evidence["chunks"])
    assert data["usage"]["cache_hit_tokens"] == 7 and data["usage"]["cache_miss_tokens"] == 11
    assert data["usage"]["completion_tokens"] == 13 and data["usage"]["reasoning_tokens"] == 5
    assert data["usage"]["input_tokens"] == 18 and isinstance(data["elapsed_seconds"], float)
    assert data["citations"] == {"unread": []}
    section = data["evidence_section"]
    assert section["tool"] == "evidence_section" and section["parts"][0]["cited"] == ["V1"]
    assert section["parts"][0]["references"] == ["GEN 1:1"]
    assert data["related"]["tool"] == "related" and data["related"]["queries"] <= 6
    reach = data["must_reach"]
    assert reach["passed"] is True and reach["stop_reason"] == "answer"
    assert (reach["items"][0]["in_evidence"], reach["items"][0]["cited"]) == (True, True)
    assert len(transport.requests) == 2 and transport.keys == [KEY, KEY]
    assert "passes 2 of 2" in out and out.count("DeepSeek") == 1 and KEY not in out + err


def test_no_thinking_text_prompt_verse_text_or_key_reaches_a_file(keyed, queries):
    transport = Transport(reply(SCRIPTED))
    code, _, err = go(keyed, queries, transport, "--only", "1")
    assert code == 0, err
    prompt = transport.requests[0]["messages"][0]["content"]
    assert len(prompt) > 200
    for path in (keyed / "runs").iterdir():
        raw = path.read_text(encoding="utf-8")
        assert SECRET_THOUGHT not in raw and KEY not in raw and VERSE not in raw
        assert prompt[:120] not in raw and thinking_answer.build_system_prompt()[:120] not in raw
        assert "<<<DATA-" not in raw


def test_a_missed_must_reach_verse_is_a_gather_miss_when_it_is_not_in_the_evidence(keyed, queries):
    table = {1: (ev.read("GEN 1:2"),), 2: (ev.read("GEN 1:1"),), 3: (ev.read("GEN 1:1"),)}
    code, out, _ = go(keyed, queries, Transport(reply(SCRIPTED)), "--only", "1", table=table)
    item = load(keyed)["must_reach"]["items"][0]
    assert code == 0 and (item["in_evidence"], item["cited"], item["miss"]) == (False, False, "gather")
    assert "passes 0 of 1" in out


def test_an_unknown_evidence_id_makes_the_question_fail(keyed, queries):
    # TASK-166: an id that is not in the evidence fails, as an unread reference did
    code, out, _ = go(keyed, queries, Transport(reply("Véase [V9] y [V1]")), "--only", "1")
    data = load(keyed)
    assert code == 0 and data["citations"]["unread"] == ["V9"] and data["must_reach"]["passed"] is False
    assert "passes 0 of 1" in out
    summary = json.loads((keyed / "runs" / "summary.json").read_text(encoding="utf-8"))
    assert summary["passes"] == 0 and summary["questions"][0]["status"] == "fail"


def test_the_evaluator_applies_the_genuine_violation_rule(keyed, queries):
    direct = CONFIDENCE_LABELS["direct"]
    go(keyed, queries, Transport(reply(f"- Dato ({direct}) JHN 3:16\n- Otro [V1]")), "--only", "1")
    data = load(keyed)
    assert data["citations"]["unread"] == ["JHN 3:16"] and data["must_reach"]["passed"] is False
    # the same plain reference outside a direct point is a note and does not fail
    go(keyed, queries, Transport(reply("Véase JHN 3:16 y [V1]")), "--only", "1", "--force")
    data = load(keyed)
    assert data["citations"]["unread"] == [] and data["must_reach"]["passed"] is True


@pytest.mark.parametrize(
    ("scripted", "stop", "finish"),
    [
        (reply("parcial [V1]", finish="length"), "truncated", "length"),
        (reply("", finish="stop"), "empty", "stop"),
        (reply("filtrado [V1]", finish="content_filter"), "filtered", "content_filter"),
        (reply("sin cita de nada"), "uncited", "stop"),
    ],
)
def test_a_stop_reason_other_than_answer_fails_the_question(keyed, queries, scripted, stop, finish):
    code, out, _ = go(keyed, queries, Transport(scripted), "--only", "1")
    data = load(keyed)
    assert code == 0 and data["stop_reason"] == stop and data["finish_reason"] == finish
    assert data["must_reach"]["passed"] is False and "passes 0 of 1" in out


def test_an_empty_gather_sends_no_thinking_request_only_the_clarification_and_fails_the_question(keyed, queries):
    transport = (
        Transport()
    )  # the one request is the clarification (TASK-170); its reply is missing, so code builds the list
    code, _, _ = go(keyed, queries, transport, "--only", "3", retriever=EmptyRetriever())
    data = load(keyed, "q03.json")
    assert code == 0 and len(transport.requests) == 1
    assert (
        data["stop_reason"] == "empty" and data["must_reach"]["passed"] is False and data["usage"]["input_tokens"] == 0
    )


def test_a_complete_file_is_skipped_on_a_rerun_and_force_asks_again(keyed, queries):
    first = Transport(reply(SCRIPTED), reply(SCRIPTED))
    assert go(keyed, queries, first, "--only", "1,2")[0] == 0 and len(first.requests) == 2
    second = Transport()
    code, out, _ = go(keyed, queries, second, "--only", "1,2")
    assert code == 0 and not second.requests and "skipped" in out and "passes 2 of 2" in out
    third = Transport(reply("Nuevo [V1]"), reply("Nuevo [V1]"))
    assert go(keyed, queries, third, "--only", "1,2", "--force")[0] == 0
    assert load(keyed)["answer"] == "Nuevo [GEN 1:1]"


def test_a_partial_file_is_asked_again_on_a_rerun(keyed, queries):
    runs = keyed / "runs"
    runs.mkdir()
    (runs / "q01.json").write_text('{"complete": true, "question_nu', encoding="utf-8")
    transport = Transport(reply(SCRIPTED))
    assert go(keyed, queries, transport, "--only", "1")[0] == 0
    assert ev.is_complete(runs / "q01.json", 1, "thinking") and len(transport.requests) == 1


def test_a_failing_question_writes_no_file_is_retried_on_resume_and_the_others_continue(keyed, queries):
    secret = "provider text with " + KEY
    transport = Transport(RuntimeError(secret), reply(SCRIPTED))
    code, out, err = go(keyed, queries, transport, "--only", "1,2")
    runs = keyed / "runs"
    assert code == 1 and not (runs / "q01.json").exists() and (runs / "q02.json").exists()
    assert "the agent failed (RuntimeError)" in err
    assert secret not in err + out and KEY not in err + out
    assert "not run" in out and "passes 1 of 2" in out
    retry = Transport(reply(SCRIPTED))
    code, _, _ = go(keyed, queries, retry, "--only", "1,2")
    assert code == 0 and len(retry.requests) == 1 and (runs / "q01.json").exists()


def test_ctrl_c_exits_130_and_keeps_the_finished_files(keyed, queries):
    inner = Transport(reply(SCRIPTED))

    def transport(request, key):
        if inner.requests:
            raise KeyboardInterrupt
        return inner(request, key)

    code, _, err = go(keyed, queries, transport, "--only", "1,2")
    runs = keyed / "runs"
    assert code == 130 and "interrupted" in err
    assert ev.is_complete(runs / "q01.json", 1, "thinking") and not (runs / "q02.json").exists()
    assert not list(runs.glob("*.tmp"))


def test_a_failure_prints_only_the_exception_type_name(keyed, queries, monkeypatch):
    secret = "SECRET-" + KEY

    def boom(*args, **kwargs):
        raise ValueError(secret)

    monkeypatch.setattr(ev.thinking_gather, "gather", boom)
    code, out, err = go(keyed, queries, Boom(), "--only", "1")
    assert code == 1 and "the agent failed (ValueError)" in err and secret not in out + err


def test_a_missing_key_exits_1_before_anything_is_built(world, queries, monkeypatch):
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    code, _, err = go(world, queries, Boom(), "--only", "1")
    assert code == 1 and "LLM_API_KEY" in err and not (world / "index.sqlite").exists()


def test_the_thinking_path_imports_no_strands(keyed, queries):
    import subprocess
    import sys

    code = (
        "import sys; import bible_ontology.evaluate_navigator as e; "
        "sys.exit(1 if any(m == 'strands' or m.startswith('strands.') for m in sys.modules) else 0)"
    )
    assert subprocess.run([sys.executable, "-c", code], check=False).returncode == 0


# --- group D: the navigator runs through a scripted model (needs the group agent)


def agent_tools():
    pytest.importorskip("strands")
    import test_navigator_strands as tns

    return tns


def go_navigator(keyed, queries, model, *extra):
    argv = [
        "--build", str(keyed / "build"), "--ontology", str(keyed / "ontology"),
        "--index", str(keyed / "index.sqlite"), "--bible", str(keyed / "bible.csv"), "--no-progress",
        "--queries", str(queries), "--out", str(keyed / "runs"), "--yes-send-to-deepseek",
        "--agent", "navigator", *extra,
    ]  # fmt: skip
    return evaluate(argv, model=model, retriever=FakeRetriever())


def two_answers(tns, first="Primero GEN 1:1", second="Segundo GEN 1:1"):
    read_one = tns.tool_call("read_verses", reference="GEN 1:1")
    return [read_one, tns.text(first), read_one, tns.text(second)]


def test_a_navigator_run_file_keeps_the_ledger_and_no_verse_text(keyed, queries):
    tns = agent_tools()
    model = tns.ScriptedModel(two_answers(tns))
    code, out, err = go_navigator(keyed, queries, model, "--only", "1,2")
    assert code == 0, err
    data = load(keyed)
    assert data["agent"] == "navigator" and data["answer"] == "Primero GEN 1:1" and data["turns"] == 2
    assert data["stop_reason"] == "answer" and data["verses_read"] == ["GEN 1:1"]
    assert data["usage"]["budget"] == {"input_tokens": 60000, "tool_calls": 14, "verses": 120}
    assert data["usage"]["tool_calls"] == 1 and data["usage"]["verses"] == 1 and data["usage"]["input_tokens"] > 0
    item = data["must_reach"]["items"][0]
    assert (item["in_evidence"], item["cited"]) == (True, True) and data["must_reach"]["passed"] is True
    for name in ("q01.json", "q02.json"):
        raw = (keyed / "runs" / name).read_text(encoding="utf-8")
        assert VERSE not in raw and tns.KEY not in raw
    assert "passes 2 of 2" in out and tns.KEY not in out + err


def test_a_navigator_question_that_stops_on_the_turn_limit_fails(keyed, queries):
    tns = agent_tools()
    model = tns.ScriptedModel(
        [tns.tool_call("read_verses", reference="GEN 1:1")],
        repeat=lambda turn: tns.tool_call("search_text", query=f"word{turn}"),
    )
    code, out, _ = go_navigator(keyed, queries, model, "--only", "1")
    data = load(keyed)
    assert code == 0 and data["stop_reason"] != "answer"
    assert data["must_reach"]["passed"] is False and "passes 0 of 1" in out


def test_a_navigator_failure_writes_no_file(keyed, queries, monkeypatch):
    tns = agent_tools()
    from bible_ontology import navigator_strands as ns

    def fail(self, question):
        raise ns.NavigatorError("RuntimeError")

    monkeypatch.setattr(ns.Navigator, "run", fail)
    model = tns.ScriptedModel(two_answers(tns))
    code, _, err = go_navigator(keyed, queries, model, "--only", "1")
    assert code == 1 and not (keyed / "runs" / "q01.json").exists()
    assert "the agent failed (RuntimeError)" in err


# --- TASK-156: the understanding call in the evaluator (design sections 15.7 to 15.9)

from urllib.error import URLError

from test_ask_thinking import ITEM_NAME, ITEM_PHRASE, ITEM_TOPIC, is_understanding, plan_json, understanding_reply

from bible_ontology import gather_replay, thinking_plan


def test_the_estimate_with_understanding_adds_the_flash_call_to_both_models():
    plain = ev.estimate_cost(13, "thinking")
    both = ev.estimate_cost(13, "thinking", understanding=True)
    extra = both["understanding"]
    assert extra["questions"] == 13 and extra["model"] == thinking_plan.PLAN_MODEL
    assert extra["output_tokens"] == 13 * thinking_plan.plan_max_tokens()
    assert extra["input_tokens"] == 13 * ev.UNDERSTAND_INPUT_TOKENS
    price = ev.PRICE[thinking_plan.PLAN_MODEL]
    for name in plain["models"]:
        for peak, table in (("off_peak_usd", price["off_peak"]), ("peak_usd", price["peak"])):
            added = (extra["input_tokens"] * table["input_miss"] + extra["output_tokens"] * table["output"]) / 1e6
            assert both["models"][name][peak] == pytest.approx(plain["models"][name][peak] + added)
    assert "understanding" not in plain
    assert "understanding" in ev.format_estimate(both, "thinking")
    assert "understanding" not in ev.format_estimate(plain, "thinking")


def test_the_dry_run_estimate_covers_both_calls_unless_it_is_off(queries, tmp_path):
    argv = ["--queries", str(queries), "--out", str(tmp_path / "r"), "--dry-run"]
    _, with_it, _ = evaluate(argv, model=Boom(), transport=Boom())
    _, without, _ = evaluate([*argv, "--no-understanding"], model=Boom(), transport=Boom())
    assert ev.format_estimate(ev.estimate_cost(3, "thinking", understanding=True), "thinking") in with_it
    assert ev.format_estimate(ev.estimate_cost(3, "thinking"), "thinking") in without
    assert "plus the understanding call (deepseek-flash, up to 800 input and 8,000 output tokens" in with_it
    assert "plus the understanding call" not in without


def test_the_evaluator_parser_has_the_switch_and_the_warning_says_two_calls():
    assert ev._parser().parse_args(["--out", "x"]).no_understanding is False
    assert ev._parser().parse_args(["--out", "x", "--no-understanding"]).no_understanding is True
    text = ev.EVAL_WARNINGS["thinking"]
    assert "two calls" in text and "question alone" in text and "graph facts" in text and "verse text" in text
    assert "one call" in ev.EVAL_WARNINGS["thinking-off"]


def test_one_understanding_request_then_one_thinking_request_per_question(keyed, queries):
    transport = Transport(understanding_reply(), reply(SCRIPTED), understanding_reply(), reply(SCRIPTED))
    code, out, err = go(keyed, queries, transport, "--only", "1,2", understand=True)
    assert code == 0, err
    assert [is_understanding(r) for r in transport.requests] == [True, False, True, False]
    assert transport.requests[0]["messages"][1]["content"] == QUESTIONS[0]
    assert transport.keys == [KEY] * 4 and "two calls" in out and KEY not in out + err
    _, _, _ = go(keyed, queries, off := Transport(reply(SCRIPTED)), "--only", "1", "--force")
    assert len(off.requests) == 1 and not is_understanding(off.requests[0])


def test_the_run_file_records_status_counts_and_about_but_no_item_text(keyed, queries):
    transport = Transport(understanding_reply(), reply(SCRIPTED))
    code, _, err = go(keyed, queries, transport, "--only", "1", understand=True)
    assert code == 0, err
    data = load(keyed)
    record = data["understanding"]
    assert record["status"] == "ok" and record["finish_reason"] == "stop"
    assert record["counts"] == {"about": 1, "names": 1, "topics": 1, "phrases": 1} and record["about"] == ["person"]
    assert record["parts"] == [
        {"id": "L1", "layer": "literal", "kind": "person"},
        {"id": "T1", "layer": "underlying", "kind": "moral"},
    ]
    assert record["cache_hit_tokens"] == 2 and record["completion_tokens"] == 4
    assert data["pivots"]["counts"].keys() >= {"references", "names"}
    assert data["stop_reason"] == "answer"
    prompt = transport.requests[0]["messages"][0]["content"]
    raw = (keyed / "runs" / "q01.json").read_text(encoding="utf-8")
    for secret in (ITEM_NAME, ITEM_PHRASE, ITEM_TOPIC, prompt[:60], KEY, VERSE.upper(), "PLANTEXT", "PLANREASON"):
        assert secret.lower() not in raw.lower(), secret
    assert any(call["tool"] == "search_text" for call in data["tool_calls"])
    off = go(keyed, queries, Transport(reply(SCRIPTED)), "--only", "1", "--force")
    assert off[0] == 0 and load(keyed)["understanding"] == {"status": "off"}


def test_the_saved_understanding_file_holds_items_only_and_the_replay_reader_accepts_it(keyed, queries):
    transport = Transport(understanding_reply(), reply(SCRIPTED))
    assert go(keyed, queries, transport, "--only", "1", understand=True)[0] == 0
    path = keyed / "runs" / "understanding" / "1.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    assert set(data) == {"about", "names", "topics", "phrases", "status"} and data["status"] == "ok"
    assert data["names"] == [ITEM_NAME] and data["phrases"] == [ITEM_PHRASE]
    raw = path.read_text(encoding="utf-8")
    prompt = transport.requests[0]["messages"][0]["content"]
    for secret in (VERSE, GOOD, KEY, prompt[:60], QUESTIONS[0]):
        assert secret not in raw, secret
    read, label = gather_replay.read_understanding(keyed / "runs" / "understanding", 1, None)
    assert label == "used" and read.names == (ITEM_NAME,) and read.phrases == (ITEM_PHRASE,)
    assert read.about == ("person",) and read.status == "ok"
    assert not list((keyed / "runs" / "understanding").glob("*.tmp"))


def test_a_failed_understanding_still_answers_saves_a_fallback_file_and_shows_only_the_type(keyed, queries):
    transport = Transport(URLError(KEY), reply(SCRIPTED))
    code, out, err = go(keyed, queries, transport, "--only", "1", understand=True)
    data = load(keyed)
    assert code == 0 and data["answer"] == GOOD and data["stop_reason"] == "answer"
    assert data["understanding"]["status"] == "fallback:transport"
    assert data["understanding"]["error_type"] == "URLError" and data["understanding"]["counts"]["names"] == 0
    saved = (keyed / "runs" / "understanding" / "1.json").read_text(encoding="utf-8")
    assert json.loads(saved)["status"] == "fallback:transport"
    for text in (out, err, saved, (keyed / "runs" / "q01.json").read_text(encoding="utf-8")):
        assert KEY not in text
    assert gather_replay.read_understanding(keyed / "runs" / "understanding", 1, None)[1] == "fallback"
    for scripted in (understanding_reply("no es json"), understanding_reply(finish="length")):
        go(keyed, queries, Transport(scripted, reply(SCRIPTED)), "--only", "1", "--force", understand=True)
        assert load(keyed)["understanding"]["status"].startswith("fallback:") and load(keyed)["answer"] == GOOD


def test_a_finished_question_is_skipped_with_no_understanding_call(keyed, queries):
    first = Transport(understanding_reply(), reply(SCRIPTED))
    assert go(keyed, queries, first, "--only", "1", understand=True)[0] == 0
    second = Transport()
    code, out, _ = go(keyed, queries, second, "--only", "1", understand=True)
    assert code == 0 and second.requests == [] and "skipped" in out


def test_an_empty_gather_still_records_the_understanding_and_sends_one_request(keyed, queries):
    transport = Transport(understanding_reply())
    code, _, _ = go(keyed, queries, transport, "--only", "3", retriever=EmptyRetriever(), understand=True)
    assert code == 0 and len(transport.requests) == 2 and is_understanding(transport.requests[0])
    assert not is_understanding(transport.requests[1])  # the clarification: an empty gather makes no thinking call
    assert load(keyed, "q03.json")["stop_reason"] == "empty"


def test_the_default_book_table_is_the_one_of_the_bible_file(keyed, queries):
    content = plan_json(names=["Alfa 2:5", ITEM_NAME], topics=(), phrases=())
    go(keyed, queries, Transport(understanding_reply(content), reply(SCRIPTED)), "--only", "1", understand=True)
    assert load(keyed)["understanding"]["counts"]["names"] == 1
