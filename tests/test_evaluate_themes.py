"""TASK-170 (AC-FR027-26): the owner's theme file, the deep-theme report and the precision check, on INVENTED data.

Nothing here is a real question, theme label or item: the labels and items are invented, and the malformed files hold a
canary string that no message may echo.
"""

import contextlib
import io
import json

import pytest
from test_ask import FakeRetriever, world  # noqa: F401
from test_ask_thinking import KEY, EmptyRetriever, Transport, plan_json, reply, understanding_reply

from bible_ontology import ask
from bible_ontology import evaluate_navigator as ev
from bible_ontology import evaluate_themes as th

BOOKS = ask._TABLE
CANARY = "CANARY-LABEL-TEXT"
ITEM_CANARY = "CANARY-ITEM-TEXT with words"


def theme(identifier, items, label="invented label"):
    return {"id": identifier, "label": label, "items": list(items)}


def good_file():
    return {
        "1": {
            "themes": [theme("A", ["GEN 1:1", "GEN 1:2"]), theme("B", ["GEN 2:1", "node-x"]), theme("C", ["GEN 3:1"])]
        },
        "2": {"themes": [theme("A", ["GEN 5:1"])]},
    }


def write_themes(tmp_path, data, name="themes.json"):
    path = tmp_path / name
    path.write_text(data if isinstance(data, str) else json.dumps(data), encoding="utf-8")
    return path


# --- the parser


def test_a_theme_file_is_parsed_into_themes_with_their_items(tmp_path):
    parsed = th.load_themes(write_themes(tmp_path, good_file()), BOOKS, 13)
    assert sorted(parsed) == [1, 2]
    assert [t.id for t in parsed[1]] == ["A", "B", "C"]
    assert parsed[1][1].items == ("GEN 2:1", "node-x")


def test_a_missing_theme_file_is_none_and_not_an_error(tmp_path):
    assert th.load_themes(tmp_path / "absent.json", BOOKS, 13) is None


def mutate(path, value):
    data = good_file()
    cursor = data
    for step in path[:-1]:
        cursor = cursor[step]
    cursor[path[-1]] = value
    return data


MALFORMED = {
    "not json": "{ not json " + CANARY,
    "not an object": ["1"],
    "empty": {},
    "key not a number": {"abc": {"themes": [theme("A", ["GEN 1:1"])]}},
    "key zero": {"0": {"themes": [theme("A", ["GEN 1:1"])]}},
    "key beyond": {"14": {"themes": [theme("A", ["GEN 1:1"])]}},
    "question not an object": mutate(["1"], [CANARY]),
    "no themes key": mutate(["1"], {"other": []}),
    "extra question key": mutate(["1", "extra"], CANARY),
    "themes not a list": mutate(["1", "themes"], CANARY),
    "themes empty": mutate(["1", "themes"], []),
    "theme not an object": mutate(["1", "themes", 0], CANARY),
    "theme missing label": mutate(["1", "themes", 0], {"id": "A", "items": ["GEN 1:1"]}),
    "theme extra key": mutate(["1", "themes", 0], {**theme("A", ["GEN 1:1"]), CANARY: 1}),
    "id not a string": mutate(["1", "themes", 0, "id"], 7),
    "id unsafe": mutate(["1", "themes", 0, "id"], CANARY + " words"),
    "id repeated": mutate(["1", "themes", 1, "id"], "A"),
    "label empty": mutate(["1", "themes", 0, "label"], "  "),
    "label not a string": mutate(["1", "themes", 0, "label"], 5),
    "items not a list": mutate(["1", "themes", 0, "items"], CANARY),
    "items empty": mutate(["1", "themes", 0, "items"], []),
    "item not a string": mutate(["1", "themes", 0, "items", 0], 3),
    "item empty": mutate(["1", "themes", 0, "items", 0], ""),
    "item with spaces that is no reference": mutate(["1", "themes", 0, "items", 0], ITEM_CANARY),
}


@pytest.mark.parametrize("name", sorted(MALFORMED))
def test_a_malformed_theme_file_is_refused_with_a_message_that_echoes_no_label_or_item(tmp_path, name):
    path = write_themes(tmp_path, MALFORMED[name])
    with pytest.raises(th.ThemeFileError) as caught:
        th.load_themes(path, BOOKS, 13)
    message = str(caught.value)
    assert message and CANARY not in message and "invented label" not in message
    assert "words" not in message


def test_the_message_names_the_question_the_field_and_the_theme_id(tmp_path):
    with pytest.raises(th.ThemeFileError) as caught:
        th.load_themes(write_themes(tmp_path, mutate(["1", "themes", 1, "items"], [])), BOOKS, 13)
    text = str(caught.value)
    assert "question 1" in text and "items" in text and "B" in text


def test_a_repeated_question_key_is_refused(tmp_path):
    raw = '{"1": {"themes": [{"id": "A", "label": "x", "items": ["GEN 1:1"]}]}, "1": {"themes": []}}'
    with pytest.raises(th.ThemeFileError, match="question 1"):
        th.load_themes(write_themes(tmp_path, raw), BOOKS, 13)


# --- the measures, hand-computed on invented data


def chunk(identifier, references, serves=()):
    return th.ChunkView(identifier, tuple(references), tuple(serves))


def view(**extra):
    chunks = (
        chunk("V1", ["GEN 1:1", "GEN 1:2"], ["T1"]),
        chunk("V2", ["GEN 2:1"], ["T2"]),
        chunk("F1", ["node-x"], ["T2"]),
        chunk("V3", ["GEN 9:9"], ["T3"]),
        chunk("V4", ["GEN 3:1"], ["L1"]),
    )
    base = {
        "number": 1,
        "plan": (("L1", "literal"), ("T1", "underlying"), ("T2", "underlying"), ("T3", "underlying")),
        "chunks": chunks,
        "evidence_references": ("GEN 1:1", "GEN 1:2", "GEN 2:1", "GEN 9:9", "GEN 3:1"),
        "plain_references": ("GEN 1:1", "GEN 1:2", "GEN 3:1", "GEN 7:7"),
        "cited": {"T1": ("V1",), "T2": ("V2",)},
        "coverage": {"L1": "supported", "T1": "supported", "T2": "partial", "T3": "not-found"},
    }
    return th.RunView(**(base | extra))


def reached(references):  # an invented must-reach table: three items (numbered 1 to 3), each a verse
    table = {1: "GEN 1:1", 2: "GEN 7:7", 3: "GEN 3:1"}
    return {name for name, ref in table.items() if ref in references}


def hand_report(**extra):
    owner = th.load_themes_from_data(good_file(), BOOKS, 13)
    return th.question_report(view(**extra), owner[1], BOOKS, reached)


def test_recall_counts_owner_themes_that_a_plan_theme_reaches():
    report = hand_report()
    assert report["recall"] == {"matched": ["A", "B"], "of": 3}  # C is only in a literal chunk


def test_a_chunk_tagged_with_a_literal_part_never_matches_a_theme():
    assert "C" not in hand_report()["recall"]["matched"]


def test_theme_evidence_coverage_reports_items_in_evidence_and_cited_apart():
    rows = {row["theme"]: row for row in hand_report()["coverage"]}
    assert (rows["A"]["items"], rows["A"]["in_evidence"], rows["A"]["cited"]) == (2, 2, 2)
    assert (rows["B"]["items"], rows["B"]["in_evidence"], rows["B"]["cited"]) == (2, 2, 1)
    assert (rows["C"]["items"], rows["C"]["in_evidence"], rows["C"]["cited"]) == (1, 1, 0)


def test_coverage_cited_is_none_when_there_is_no_answer_to_read():
    rows = hand_report(cited=None)["coverage"]
    assert all(row["cited"] is None for row in rows)


def test_literal_safety_counts_what_the_plan_less_gather_reached_and_the_plan_lost():
    safety = hand_report()["literal_safety"]
    assert safety == {"reached_without_plan": 3, "kept": 2, "lost": [2]}


def test_literal_safety_is_none_without_a_plan_less_gather():
    assert hand_report(plain_references=None)["literal_safety"] is None


def test_stated_gaps_name_the_not_found_themes_and_say_whether_an_owner_theme_matches():
    assert hand_report()["stated_gaps"] == [{"theme": "T3", "owner_theme": False}]
    gaps = hand_report(coverage={"L1": "supported", "T1": "not-found", "T2": "partial", "T3": "supported"})
    assert gaps["stated_gaps"] == [{"theme": "T1", "owner_theme": True}]
    assert hand_report(coverage=None)["stated_gaps"] is None


def test_precision_is_the_share_of_plan_themes_that_match_an_owner_theme_and_the_tagged_verses_in_items():
    precision = hand_report()["precision"]
    assert precision["themes"] == 3 and precision["matched"] == 2
    assert precision["tagged_verses"] == 4 and precision["tagged_verses_in_items"] == 3


def test_a_plan_with_no_theme_has_no_precision_and_no_recall_match():
    report = hand_report(plan=(("L1", "literal"),))
    assert report["precision"]["themes"] == 0 and report["recall"]["matched"] == []


def test_the_totals_add_the_counts_and_the_precision_is_matched_over_themes():
    rows = [hand_report(), hand_report(number=2)]
    total = th.build_deep_report(rows)["totals"]
    assert total["owner_themes"] == 6 and total["matched_owner_themes"] == 4
    assert total["plan_themes"] == 6 and total["matched_plan_themes"] == 4
    assert total["precision"] == pytest.approx(4 / 6)
    assert total["tagged_verses"] == 8 and total["tagged_verses_in_items"] == 6


def test_the_review_rule_line_flags_a_precision_under_one_half_and_is_never_a_gate():
    low = th.format_deep_report(th.build_deep_report([hand_report(plan=_themes_no_match())]))
    assert "REVIEW RULE" in low and "under 0.5" in low and "review" in low.lower()
    high = th.format_deep_report(th.build_deep_report([hand_report()]))
    assert "REVIEW RULE" in high and "under 0.5" not in high and "0.67" in high
    assert th.PRECISION_REVIEW_THRESHOLD == 0.5


def _precision_report(matched, themes):
    """A report whose precision is exactly matched/themes, built from the totals (no run needed)."""
    row = hand_report()
    row["precision"] = {"themes": themes, "matched": matched, "tagged_verses": 0, "tagged_verses_in_items": 0}
    return th.build_deep_report([row])


def test_a_precision_of_exactly_one_half_prints_no_review_flag_and_just_under_does():
    half = th.format_deep_report(_precision_report(1, 2))
    assert "under 0.5" not in half and "REVIEW RULE" in half and "0.50" in half
    assert th.build_deep_report([hand_report()])["review_rule"]["review"] is False
    assert _precision_report(1, 2)["review_rule"]["review"] is False
    under = th.format_deep_report(_precision_report(49, 100))
    assert "under 0.5" in under and _precision_report(49, 100)["review_rule"]["review"] is True


def test_the_reacher_gives_the_numbers_of_the_must_reach_items_not_their_text():
    table = {1: (ev.read("GEN 1:1"), ev.read("GEN 7:7"), ev.text("word"))}
    reach = th.must_reach_reacher(1, table, BOOKS)
    assert reach(["GEN 7:7"]) == {2}
    assert reach(["GEN 1:1", "GEN 7:7"]) == {1, 2}


def _themes_no_match():
    return (("L1", "literal"), ("T3", "underlying"))


def test_the_report_holds_ids_and_counts_only():
    text = json.dumps(th.build_deep_report([hand_report()]))
    assert "invented label" not in text and "node-x" not in text and "GEN 1:1" not in text


def test_the_formatted_report_has_one_line_per_question_and_totals():
    text = th.format_deep_report(th.build_deep_report([hand_report(), hand_report(number=2)]))
    lines = text.splitlines()
    assert lines[0].startswith("Deep-theme report")
    assert any(line.startswith("Q01") and "recall 2/3" in line for line in lines)
    assert any(line.startswith("total") and "recall 4/6" in line for line in lines)


def test_a_missing_theme_file_skips_the_report_with_one_line():
    assert th.skipped_line("validation/themes.json").count("\n") == 0
    assert "skipped" in th.skipped_line("validation/themes.json")


# --- the views from a run file and from the plan-phase evidence


def test_a_run_file_becomes_a_view_with_the_cited_ids_and_the_coverage():
    record = {
        "question_number": 1,
        "understanding": {
            "status": "ok",
            "parts": [
                {"id": "L1", "layer": "literal", "kind": "person"},
                {"id": "T1", "layer": "underlying", "kind": "moral"},
            ],
        },
        "evidence": {
            "references": ["GEN 1:1"],
            "chunks": [{"id": "V1", "kind": "verse", "references": ["GEN 1:1"], "routes": []}],
            "chunk_parts": {"V1": ["T1"]},
        },
        "evidence_section": {
            "parts": [
                {"part": "answer", "layer": "literal", "cited": ["V9"]},
                {"part": "T1", "layer": "underlying", "cited": ["V1"]},
            ]
        },
        "coverage": [["L1", "supported"], ["T1", "not-found"]],
        "plain_references": ["GEN 1:1"],
    }
    seen = th.view_from_record(record)
    assert seen.plan == (("L1", "literal"), ("T1", "underlying")) and seen.cited == {"T1": ("V1",)}
    assert seen.chunks[0].serves == ("T1",) and seen.coverage == {"L1": "supported", "T1": "not-found"}
    assert seen.plain_references == ("GEN 1:1",)


def test_a_run_file_of_an_old_format_still_gives_a_view_without_the_new_fields():
    seen = th.view_from_record({"question_number": 4, "evidence": {"references": [], "chunks": []}})
    assert seen.plan == () and seen.cited is None and seen.coverage is None and seen.plain_references is None


# --- the live evaluator: files, cost, the pass rule, the report


QUESTIONS = ["¿Qué dice Alfa 1:1 de Abraham?", "¿Y otra vez Alfa 1:1 de Abraham?", "zzzzqqq"]
TABLE = {1: (ev.read("GEN 1:1"),), 2: (ev.read("GEN 1:1"),), 3: (ev.read("GEN 1:1"),)}
SCRIPTED = "Abraham aparece junto a [V1]."


@pytest.fixture
def queries(tmp_path):
    path = tmp_path / "queries.txt"
    path.write_text("\n".join(QUESTIONS), encoding="utf-8")
    return path


@pytest.fixture
def keyed(world, monkeypatch, queries):  # noqa: F811
    monkeypatch.setenv("LLM_API_KEY", KEY)
    return world


def go(keyed, queries, transport, *extra, themes=None, retriever=None):
    argv = [
        "--build", str(keyed / "build"), "--ontology", str(keyed / "ontology"),
        "--index", str(keyed / "index.sqlite"), "--bible", str(keyed / "bible.csv"), "--no-progress",
        "--queries", str(queries), "--out", str(keyed / "runs"), "--yes-send-to-deepseek",
        "--themes", str(themes or keyed / "absent-themes.json"), *extra,
    ]  # fmt: skip
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stderr(err):
        code = ev.main(argv, out=out, transport=transport, retriever=retriever or FakeRetriever(), table=TABLE)
    return code, out.getvalue(), err.getvalue()


def load(keyed, name):
    return json.loads((keyed / "runs" / name).read_text(encoding="utf-8"))


def live_themes(keyed):
    data = {"1": {"themes": [theme("A", ["GEN 1:1"]), theme("B", ["GEN 2:2"])]}}
    return write_themes(keyed, data, "live-themes.json")


def test_the_evaluator_saves_the_plan_and_the_clarification_files_and_reads_them_back(keyed, queries):
    transport = Transport(understanding_reply(), reply(SCRIPTED))
    code, _, err = go(keyed, queries, transport, "--only", "1")
    assert code == 0, err
    plan = load(keyed, "plan/1.json")
    assert plan["status"] == "ok" and [p["id"] for p in plan["parts"]] == ["L1", "T1"]
    assert set(plan["parts"][0]) == {"id", "layer", "text", "kind", "reason", "names", "topics", "phrases"}
    from bible_ontology import gather_replay

    used, label = gather_replay.read_plan(keyed / "runs" / "plan", 1, None)
    assert label == "used" and [p.id for p in used.parts] == ["L1", "T1"]
    clarify = load(keyed, "clarify/1.json")
    assert set(clarify) == {"status", "source", "items"} and clarify["items"] == []
    assert KEY not in json.dumps(plan) + json.dumps(clarify)


def test_a_clarification_that_ran_is_saved_with_its_items(keyed, queries):
    asked = json.dumps({"clarifications": [{"question": "invented clarifying question?", "focus": ""}]})
    transport = Transport(understanding_reply(), reply(asked))
    code, _, err = go(keyed, queries, transport, "--only", "3", retriever=EmptyRetriever())
    assert code == 0, err
    saved = load(keyed, "clarify/3.json")
    assert saved["status"] == "ok" and saved["source"] == "model"
    assert saved["items"] == [{"question": "invented clarifying question?", "focus": ""}]
    assert len(transport.requests) == 2  # the plan and the clarification: an empty gather makes no thinking call


def test_the_run_file_keeps_the_new_fields_and_the_pass_rule_is_unchanged(keyed, queries):
    code, _, _ = go(keyed, queries, Transport(understanding_reply(), reply(SCRIPTED)), "--only", "1")
    with_plan = load(keyed, "q01.json")
    assert code == 0 and with_plan["must_reach"]["passed"] is True
    assert set(with_plan["must_reach"]) == {
        "stop_reason",
        "items",
        "needs_owner_judgement",
        "unread_citations",
        "passed",
    }
    assert "coverage" in with_plan and "plain_references" in with_plan and "chunk_parts" in with_plan["evidence"]
    cost = with_plan["cost"]
    assert cost["cap_usd"] == 0.08 and cost["requests"] == 2 and 0 < cost["estimate_usd"] <= 0.08


def test_the_cost_of_the_calls_is_reported_in_total_against_the_guard(keyed, queries):
    transport = Transport(understanding_reply(), reply(SCRIPTED), understanding_reply(), reply(SCRIPTED))
    _, out, _ = go(keyed, queries, transport, "--only", "1,2")
    line = next(line for line in out.splitlines() if line.startswith("Cost estimate of the calls made"))
    assert "2 questions" in line and "0.08" in line and "4 requests" in line


def test_nothing_is_written_inside_the_repository(keyed, queries):
    before = {p for p in ev.ROOT.rglob("*") if ".git" not in p.parts and ".cache" not in p.parts}
    go(keyed, queries, Transport(understanding_reply(), reply(SCRIPTED)), "--only", "1", themes=live_themes(keyed))
    after = {p for p in ev.ROOT.rglob("*") if ".git" not in p.parts and ".cache" not in p.parts}
    assert {p for p in after - before if "__pycache__" not in p.parts and ".pytest_cache" not in p.parts} == set()


def test_with_a_theme_file_the_deep_report_is_printed_and_saved_and_the_summary_is_the_same(keyed, queries):
    plain = go(keyed, queries, Transport(understanding_reply(), reply(SCRIPTED)), "--only", "1")
    summary_plain = load(keyed, "summary.json")
    code, out, err = go(
        keyed, queries, Transport(understanding_reply(), reply(SCRIPTED)), "--only", "1", "--force",
        themes=live_themes(keyed),
    )  # fmt: skip
    assert code == 0, err
    assert "Deep-theme report" in out and "REVIEW RULE" in out
    summary = load(keyed, "summary.json")
    assert (summary["passes"], summary["of"]) == (summary_plain["passes"], summary_plain["of"])
    assert [q["status"] for q in summary["questions"]] == [q["status"] for q in summary_plain["questions"]]
    assert plain[1].split("passes ")[1].split("\n")[0] == out.split("passes ")[1].split("\n")[0]
    report = load(keyed, "deep_themes.json")
    assert report["questions"][0]["question_number"] == 1 and "label" not in json.dumps(report)


def test_without_a_theme_file_the_deep_report_is_skipped_with_one_line(keyed, queries):
    code, out, _ = go(keyed, queries, Transport(understanding_reply(), reply(SCRIPTED)), "--only", "1")
    assert code == 0 and "Deep-theme report skipped" in out and "Deep-theme report (" not in out
    assert not (keyed / "runs" / "deep_themes.json").exists()


def test_a_malformed_theme_file_stops_the_run_before_any_request_and_echoes_nothing(keyed, queries):
    bad = write_themes(keyed, {"1": {"themes": [{"id": "A", "label": CANARY}]}})
    transport = Transport()
    code, out, err = go(keyed, queries, transport, "--only", "1", themes=bad)
    assert code == 2 and transport.requests == [] and CANARY not in out + err and "question 1" in err


def test_the_deep_report_never_changes_the_exit_status_when_precision_is_low(keyed, queries):
    code, out, _ = go(
        keyed, queries, Transport(understanding_reply(), reply(SCRIPTED)), "--only", "1", themes=live_themes(keyed)
    )
    assert code == 0 and "REVIEW RULE" in out


# --- the offline entry point: hand-written plan files, no model call


def offline(root, queries, *extra, themes=None):
    from bible_ontology.evaluate_themes import main

    argv = [
        "--build", str(root / "build"), "--ontology", str(root / "ontology"),
        "--index", str(root / "index.sqlite"), "--bible", str(root / "bible.csv"), "--no-progress",
        "--queries", str(queries), "--out", str(root / "offline"),
        "--themes", str(themes or root / "absent-themes.json"), *extra,
    ]  # fmt: skip
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stderr(err):
        code = main(argv, retriever=FakeRetriever(), table=TABLE, out=out)
    return code, out.getvalue(), err.getvalue()


def hand_plan(root):
    folder = root / "plans" / "plan"
    folder.mkdir(parents=True)
    (folder / "1.json").write_text(plan_json(), encoding="utf-8")
    return root / "plans"


def test_the_offline_report_reads_hand_written_plans_and_sends_nothing(keyed, queries):
    plans = hand_plan(keyed)
    code, out, err = offline(keyed, queries, "--plans", str(plans), "--only", "1,2", themes=live_themes(keyed))
    assert code == 0, err
    assert "Offline: no model call" in out and "Deep-theme report" in out and "REVIEW RULE" in out
    assert "Q01" in out and "plan used" in out and "Q02" not in out.split("REVIEW RULE")[0].split("Deep-theme")[1]
    report = json.loads((keyed / "offline" / "deep_themes.json").read_text(encoding="utf-8"))
    assert report["questions"][0]["question_number"] == 1


def test_the_offline_report_without_a_theme_file_is_skipped(keyed, queries):
    code, out, _ = offline(keyed, queries, "--plans", str(hand_plan(keyed)), "--only", "1")
    assert code == 0 and "skipped" in out


def test_the_offline_report_refuses_an_out_folder_inside_the_repository_alone(keyed, queries, monkeypatch):
    monkeypatch.chdir(ev.ROOT)
    plans = hand_plan(keyed)
    code, _, err = offline(keyed, queries, "--plans", str(plans), "--only", "1")
    assert code == 0, err  # the plans folder and the default out are outside: accepted
    argv = ["--out", "docs/../docs/themes-out", "--plans", str(plans), "--queries", str(queries)]
    out, err = io.StringIO(), io.StringIO()
    from bible_ontology.evaluate_themes import main

    with contextlib.redirect_stderr(err):
        code = main(argv, retriever=FakeRetriever(), table=TABLE, out=out)
    assert code == 2 and "--out" in err.getvalue() and "inside the repository" in err.getvalue()
    assert not (ev.ROOT / "docs" / "themes-out").exists()


def test_the_offline_report_refuses_a_plans_folder_inside_the_repository(keyed, queries):
    code, _, err = offline(keyed, queries, "--plans", str(ev.ROOT / "docs"), "--only", "1")
    assert code == 2 and "inside the repository" in err


def test_the_offline_report_can_read_the_saved_run_files_of_an_evaluator_run(keyed, queries):
    go(keyed, queries, Transport(understanding_reply(), reply(SCRIPTED)), "--only", "1")
    code, out, err = offline(keyed, queries, "--runs", str(keyed / "runs"), "--only", "1", themes=live_themes(keyed))
    assert code == 0, err
    assert "Deep-theme report" in out and "Q01" in out
