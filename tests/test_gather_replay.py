# ruff: noqa: F811 - the fixture `world` is imported from test_ask
"""TASK-149: the offline replay of the gather over invented data: no model, no key, no network, no text in a report."""

import contextlib
import io
import json

import pytest
from test_ask import FakeRetriever, world  # noqa: F401
from test_ask_thinking import VERSE

from bible_ontology import evaluate_navigator as ev
from bible_ontology import gather_replay as replay

QUESTIONS = ["¿Qué dice Alfa 1:1 de Abraham?", "¿Y otra vez Alfa 1:1 de Abraham?", "zzzzqqq"]
TABLE = {
    1: (ev.read("GEN 1:1"), ev.judge("a judged item")),
    2: (ev.any_read("GEN 1:1", "JHN 3:16"), ev.read("GEN 1:2")),
    3: (ev.read("GEN 1:1"),),
}


@pytest.fixture
def queries(tmp_path):
    path = tmp_path / "queries.txt"
    path.write_text("\n".join(QUESTIONS), encoding="utf-8")
    return path


def replayed(world, queries, *extra, table=None, out_dir=None):
    argv = [
        "--build", str(world / "build"), "--ontology", str(world / "ontology"),
        "--index", str(world / "index.sqlite"), "--bible", str(world / "bible.csv"), "--no-progress",
        "--queries", str(queries), "--out", str(out_dir or world / "replay"), *extra,
    ]  # fmt: skip
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stderr(err):
        code = replay.main(argv, retriever=FakeRetriever(), table=table or TABLE, out=out)
    return code, out.getvalue(), err.getvalue()


def report(world):
    return json.loads((world / "replay" / "replay.json").read_text(encoding="utf-8"))


def test_the_replay_reports_per_question_whether_each_must_reach_verse_is_in_the_evidence(world, queries):
    code, out, err = replayed(world, queries)
    assert code == 0, err
    rows = {row["question_number"]: row for row in report(world)["questions"]}
    assert rows[1]["verses"] >= 1 and rows[1]["facts"] >= 0 and rows[1]["evidence_chars"] > 0
    assert [(i["item"], i["in_evidence"]) for i in rows[1]["items"]] == [("read GEN 1:1", True)]  # judge items skipped
    assert all("in_round_one" in item for row in rows.values() for item in row["items"])  # the coverage after round 1
    assert rows[1]["items"][0]["in_round_one"] is True and "round_two_verses" in rows[1]
    assert [i["in_evidence"] for i in rows[2]["items"]] == [True, False]  # any_read met by GEN 1:1; GEN 1:2 absent
    assert rows[3]["verses"] == 0 and rows[3]["items"][0]["in_evidence"] is False
    assert "Q01" in out and "Q03" in out and "GEN 1:2" in out  # the table names the missing verse
    assert "reach 1/1" in out and "reach 1/2" in out and "reach 0/1" in out


def test_the_report_and_the_table_hold_no_question_or_verse_text_and_the_summary_has_totals(world, queries):
    code, out, err = replayed(world, queries)
    assert code == 0, err
    raw = (world / "replay" / "replay.json").read_text(encoding="utf-8")
    for text in (*QUESTIONS, VERSE):
        assert text not in raw and text not in out and text not in err
    totals = report(world)["totals"]
    assert totals["questions"] == 3 and totals["largest_evidence_chars"] >= max(
        row["evidence_chars"] for row in report(world)["questions"]
    )
    assert "largest evidence" in out


def test_it_needs_no_key_no_transport_and_no_model(world, queries, monkeypatch):
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    from bible_ontology import disambiguate, thinking_answer

    monkeypatch.setattr(disambiguate, "load_key", lambda *a, **k: pytest.fail("the key was loaded"))
    monkeypatch.setattr(thinking_answer, "urllib_transport", lambda *a, **k: pytest.fail("a call was sent"))
    assert replayed(world, queries)[0] == 0


def test_only_picks_questions_and_a_bad_number_exits_2(world, queries):
    assert replayed(world, queries, "--only", "2")[0] == 0
    assert [r["question_number"] for r in report(world)["questions"]] == [2]
    code, _, err = replayed(world, queries, "--only", "9")
    assert code == 2 and "numbered 1 to 3" in err


def test_a_report_folder_inside_the_repository_is_refused(world, queries):
    code, _, err = replayed(world, queries, out_dir=replay.ROOT / "tests" / "replay-out")
    assert code == 2 and "outside the repository" in err
    assert not (replay.ROOT / "tests" / "replay-out").exists()


def test_a_question_count_that_differs_from_the_table_is_refused(world, queries):
    code, _, err = replayed(world, queries, table={1: (ev.read("GEN 1:1"),)})
    assert code == 2 and "must-reach table" in err


def test_a_missing_queries_file_exits_2(world, tmp_path):
    code, _, err = replayed(world, tmp_path / "none.txt")
    assert code == 2 and "cannot be read" in err


def test_a_rerun_gives_the_same_report(world, queries):
    replayed(world, queries)
    first = report(world)
    replayed(world, queries)
    assert report(world) == first
    assert not list((world / "replay").glob("*.tmp"))


def test_the_default_must_reach_table_is_the_evaluators():
    assert replay.MUST_REACH is ev.MUST_REACH


# --- TASK-152: the graph topic ids a `text` item names


FACTS = '<<<DATA-REPLAY\n[F1] graph fact | Topic "Types" [TYPES#3] | source Nave\n[V1] GEN 1:1 | reached by: x\nGEN 1:1 NOTE#9 text\nDATA-REPLAY>>>'


def test_a_text_item_naming_a_topic_id_is_reported_as_in_the_facts_or_not():
    from types import SimpleNamespace

    evidence = SimpleNamespace(text=FACTS)
    table = (ev.text("TYPES#3"), ev.text("TYPES#4"), ev.text("plain words"), ev.text("NOTE#9"))
    assert replay.topics_in_facts(evidence, table) == [
        {"item": "the answer names TYPES#3", "id": "TYPES#3", "in_facts": True},
        {"item": "the answer names TYPES#4", "id": "TYPES#4", "in_facts": False},
        {"item": "the answer names NOTE#9", "id": "NOTE#9", "in_facts": False},  # a verse line is not a fact
    ]


def test_the_report_and_the_table_carry_the_topic_check(world, queries):
    table = {**TABLE, 1: (ev.read("GEN 1:1"), ev.text("TYPES#3"))}
    code, out, err = replayed(world, queries, table=table)
    assert code == 0, err
    row = report(world)["questions"][0]
    assert row["topics"] == [{"item": "the answer names TYPES#3", "id": "TYPES#3", "in_facts": False}]
    assert report(world)["questions"][1]["topics"] == []
    assert "topic TYPES#3 not in the facts" in out


def test_a_topic_id_is_matched_as_a_whole_word_in_the_facts():
    from bible_ontology import evaluate_navigator as ev

    class Evidence:
        text = "[F1] topic TYPES#34 and X#1 here\n[V1] verse with TYPES#3 in text"

    result = replay.topics_in_facts(Evidence(), (ev.text("TYPES#3", "X#1"),))
    assert [(r["id"], r["in_facts"]) for r in result] == [("TYPES#3", False), ("X#1", True)]


# --- TASK-155: --understanding <folder>, the items of a model read from <number>.json (design section 15.8, 15.9)

ITEMS = {"about": ["passage"], "names": [], "topics": [], "phrases": ["verse one"], "status": "ok"}  # invented


@pytest.fixture
def items_dir(tmp_path):
    folder = tmp_path / "understanding"
    folder.mkdir()
    (folder / "3.json").write_text(json.dumps(ITEMS), encoding="utf-8")
    return folder


def rows_of(world):
    return {row["question_number"]: row for row in report(world)["questions"]}


def test_without_the_option_the_report_has_no_understanding_part(world, queries):
    code, out, err = replayed(world, queries)
    assert code == 0, err
    assert all("understanding" not in row for row in rows_of(world).values())
    assert "supplied items" not in out and "items_in_evidence_without" not in report(world)["totals"]


def test_the_supplied_items_reach_a_verse_the_question_does_not_and_both_coverages_are_reported(
    world, queries, items_dir
):
    code, out, err = replayed(world, queries, "--understanding", str(items_dir))
    assert code == 0, err
    rows = rows_of(world)
    assert rows[3]["understanding"] == "used"
    assert [i["in_evidence"] for i in rows[3]["items"]] == [True]  # GEN 1:1, only through the model phrase
    assert [i["in_evidence"] for i in rows[3]["items_without"]] == [False]
    assert rows[1]["understanding"] == "none" and "items_without" not in rows[1]
    totals = report(world)["totals"]
    assert totals["items_in_evidence"] == totals["items_in_evidence_without"] + 1
    assert "routes measured with the supplied items" in out
    q3 = next(line for line in out.splitlines() if line.startswith("Q03"))
    assert "reach 1/1" in q3 and "0/1 without" in q3


def test_a_question_without_a_file_replays_the_code_pivots_alone(world, queries, items_dir):
    replayed(world, queries)
    plain = {n: (r["verses"], r["facts"], r["evidence_chars"]) for n, r in rows_of(world).items()}
    replayed(world, queries, "--understanding", str(items_dir))
    again = {n: (r["verses"], r["facts"], r["evidence_chars"]) for n, r in rows_of(world).items()}
    assert again[1] == plain[1] and again[2] == plain[2] and again[3] != plain[3]
    assert rows_of(world)[1]["understanding"] == "none"


@pytest.mark.parametrize(
    ("content", "label"),
    [
        ("not json", "rejected:json"),
        (json.dumps({**ITEMS, "extra": []}), "rejected:keys"),
        (json.dumps({**ITEMS, "names": "verse one"}), "rejected:types"),
        (json.dumps({**ITEMS, "names": ["GEN 1:1", "Alfa 1:1"], "phrases": [], "about": ["bogus"]}), "rejected:empty"),
        (json.dumps({**ITEMS, "status": "fallback:json"}), "fallback"),
        (json.dumps([1, 2]), "rejected:json"),
    ],
)
def test_a_bad_file_is_rejected_as_a_bad_reply_would_be(world, queries, items_dir, content, label):
    (items_dir / "3.json").write_text(content, encoding="utf-8")
    code, out, err = replayed(world, queries, "--understanding", str(items_dir))
    assert code == 0, err
    row = rows_of(world)[3]
    assert row["understanding"] == label
    assert [i["in_evidence"] for i in row["items"]] == [False]  # the code pivots alone
    assert content not in out and content not in err


def test_the_items_are_validated_like_a_reply_the_over_long_and_reference_like_ones_drop(world, queries, items_dir):
    data = {**ITEMS, "phrases": ["x" * 61, "GEN 1:1", "verse one", "uno dos tres cuatro cinco"]}
    (items_dir / "3.json").write_text(json.dumps(data), encoding="utf-8")
    assert replayed(world, queries, "--understanding", str(items_dir))[0] == 0
    assert rows_of(world)[3]["understanding"] == "used"
    assert [i["in_evidence"] for i in rows_of(world)[3]["items"]] == [True]


def test_a_missing_folder_exits_2_and_the_report_holds_no_item_text(world, queries, items_dir, tmp_path):
    code, _, err = replayed(world, queries, "--understanding", str(tmp_path / "nope"))
    assert code == 2 and "understanding" in err
    code, out, err = replayed(world, queries, "--understanding", str(items_dir))
    raw = (world / "replay" / "replay.json").read_text(encoding="utf-8")
    assert code == 0 and "verse one" not in raw and "verse one" not in out


def test_the_replay_with_items_sends_nothing_and_loads_no_key(world, queries, items_dir, monkeypatch):
    from bible_ontology import disambiguate, thinking_answer

    monkeypatch.setattr(disambiguate, "load_key", lambda *a, **k: pytest.fail("the key was loaded"))
    monkeypatch.setattr(thinking_answer, "urllib_transport", lambda *a, **k: pytest.fail("a call was sent"))
    assert replayed(world, queries, "--understanding", str(items_dir))[0] == 0


def test_a_rerun_with_the_items_gives_the_same_report(world, queries, items_dir):
    replayed(world, queries, "--understanding", str(items_dir))
    first = json.loads((world / "replay" / "replay.json").read_text(encoding="utf-8"))
    replayed(world, queries, "--understanding", str(items_dir))
    second = json.loads((world / "replay" / "replay.json").read_text(encoding="utf-8"))
    first.pop("elapsed_seconds"), second.pop("elapsed_seconds")
    assert first == second


def test_a_file_over_64_kb_is_rejected_without_being_read_whole(world, queries, items_dir, monkeypatch):
    big = items_dir / "3.json"
    big.write_text(json.dumps({**ITEMS, "phrases": ["verse one"], "pad": "x" * 70_000}), encoding="utf-8")
    original = type(big).read_text
    monkeypatch.setattr(
        type(big),
        "read_text",
        lambda self, *a, **k: pytest.fail("read whole") if self == big else original(self, *a, **k),
    )
    code, _, err = replayed(world, queries, "--understanding", str(items_dir))
    assert code == 0, err
    row = rows_of(world)[3]
    assert row["understanding"] == "rejected:size"
    assert [i["in_evidence"] for i in row["items"]] == [False]


# --- TASK-158: the decoded id, and the model verses are not round one


def test_the_topic_check_compares_the_decoded_id():
    class Encoded:
        text = '[F1] graph fact | topic "Types" [TYPES%233] | source Nave\n[V1] GEN 1:1 | reached by: x'

    class Decoded:
        text = '[F1] graph fact | topic "Types" [TYPES#3] | source Nave'

    table = (ev.text("TYPES#3"),)
    assert [r["in_facts"] for r in replay.topics_in_facts(Encoded(), table)] == [True]
    assert [r["in_facts"] for r in replay.topics_in_facts(Decoded(), table)] == [True]


def test_a_model_verse_is_counted_apart_and_is_not_a_round_one_verse():
    from bible_ontology.thinking_gather import Verse

    verses = (
        Verse("GEN 1:1", 1001001, "t", ("r",), False),
        Verse("JHN 3:16", 43003016, "t", ("m",), False, False, True),
    )
    from bible_ontology.thinking_gather import GatherResult

    gathered = GatherResult(verses, (), (), (), (("read_verses", 2),))
    evidence = replay.thinking_answer.build_evidence(gathered, replay.TOKEN)
    table = {1: (ev.read("GEN 1:1"), ev.read("JHN 3:16"))}
    row = replay.question_row(1, gathered, evidence, None, table)
    assert [(i["in_evidence"], i["in_round_one"]) for i in row["items"]] == [(True, True), (True, False)]
    assert row["model_verses"] == 1


# --- TASK-164: --plan <folder>, validated plan files read from outside the repository (design sections 5 and 14)

PLAN_FILE = {
    "parts": [
        {
            "id": "L1", "layer": "literal", "text": "an invented part", "kind": "passage", "reason": "",
            "names": [], "topics": [], "phrases": ["verse one"],
        }
    ]
}  # fmt: skip


@pytest.fixture
def plan_dir(tmp_path):
    folder = tmp_path / "plan"
    folder.mkdir()
    (folder / "3.json").write_text(json.dumps(PLAN_FILE), encoding="utf-8")
    return folder


def test_a_plan_file_reaches_a_verse_the_question_does_not_and_both_coverages_are_reported(world, queries, plan_dir):
    code, out, err = replayed(world, queries, "--plan", str(plan_dir))
    assert code == 0, err
    rows = rows_of(world)
    assert rows[3]["understanding"] == "used"
    assert [i["in_evidence"] for i in rows[3]["items"]] == [True]
    assert [i["in_evidence"] for i in rows[3]["items_without"]] == [False]
    assert rows[3]["parts"] == {"L1": 1}  # the plan verses of each part, ids and counts only
    assert rows[1]["understanding"] == "none" and "items_without" not in rows[1]
    assert "the supplied plan" in out


def test_a_plan_file_is_validated_and_a_bad_one_gives_the_code_pivots_alone(world, queries, plan_dir):
    bad = {"parts": [{**PLAN_FILE["parts"][0], "kind": "theological"}]}  # a kind that does not fit its layer
    (plan_dir / "3.json").write_text(json.dumps(bad), encoding="utf-8")
    assert replayed(world, queries, "--plan", str(plan_dir))[0] == 0
    row = rows_of(world)[3]
    assert row["understanding"] == "rejected:empty" and [i["in_evidence"] for i in row["items"]] == [False]
    (plan_dir / "3.json").write_text(json.dumps({"parts": 5}), encoding="utf-8")
    replayed(world, queries, "--plan", str(plan_dir))
    assert rows_of(world)[3]["understanding"] == "rejected:types"
    (plan_dir / "3.json").write_text(json.dumps({**PLAN_FILE, "status": "fallback:json"}), encoding="utf-8")
    replayed(world, queries, "--plan", str(plan_dir))
    assert rows_of(world)[3]["understanding"] == "fallback"
    (plan_dir / "3.json").write_text("not json", encoding="utf-8")
    replayed(world, queries, "--plan", str(plan_dir))
    assert rows_of(world)[3]["understanding"] == "rejected:json"


def test_without_a_plan_the_evidence_is_the_same_as_with_no_option(world, queries, plan_dir, tmp_path):
    replayed(world, queries)
    plain = rows_of(world)
    empty = tmp_path / "empty"
    empty.mkdir()
    replayed(world, queries, "--plan", str(empty))
    for number, row in rows_of(world).items():
        assert (row["verses"], row["facts"], row["evidence_chars"]) == (
            plain[number]["verses"], plain[number]["facts"], plain[number]["evidence_chars"],
        )  # fmt: skip


def test_the_plan_folder_must_exist_and_lie_outside_the_repository_and_not_with_the_items(
    world, queries, plan_dir, items_dir, tmp_path
):
    assert replayed(world, queries, "--plan", str(tmp_path / "nope"))[0] == 2
    inside = replay.ROOT / "plan-folder-that-never-exists-xyz"
    code, _, err = replayed(world, queries, "--plan", str(inside))
    assert code == 2 and "outside the repository" in err
    code, _, err = replayed(world, queries, "--plan", str(plan_dir), "--understanding", str(items_dir))
    assert code == 2 and "not both" in err


def test_the_report_with_a_plan_holds_no_part_text(world, queries, plan_dir):
    code, out, err = replayed(world, queries, "--plan", str(plan_dir))
    assert code == 0
    raw = (world / "replay" / "replay.json").read_text(encoding="utf-8")
    assert "an invented part" not in raw + out + err and "verse one" not in raw + out + err


def test_the_same_label_seed_switch_is_set_by_the_replay_option_only(world, queries, monkeypatch):
    from bible_ontology import thinking_gather

    monkeypatch.setattr(thinking_gather, "SAME_LABEL_SEED", False)
    seen = []
    real = thinking_gather.question_pivots
    monkeypatch.setattr(
        thinking_gather, "question_pivots", lambda *a: seen.append(thinking_gather.SAME_LABEL_SEED) or real(*a)
    )
    assert replayed(world, queries)[0] == 0
    assert replayed(world, queries, "--same-label-seed")[0] == 0
    assert seen[0] is False and seen[-1] is True and thinking_gather.SAME_LABEL_SEED is False


def test_the_switch_is_reset_when_the_replay_ends_even_on_a_failure(world, queries, monkeypatch):
    from bible_ontology import thinking_gather

    monkeypatch.setattr(thinking_gather, "SAME_LABEL_SEED", False)
    monkeypatch.setattr(thinking_gather, "question_pivots", lambda *a: 1 / 0)
    with pytest.raises(ZeroDivisionError):
        replayed(world, queries, "--same-label-seed")
    assert thinking_gather.SAME_LABEL_SEED is False


def test_a_row_reports_the_unrouted_drops_and_the_coverage_without_that_rule(world, queries):
    code, out, err = replayed(world, queries)
    assert code == 0, err
    for row in report(world)["questions"]:
        assert isinstance(row["unrouted_dropped"], int)
        assert [i["item"] for i in row["items_without_rule2"]] == [i["item"] for i in row["items"]]
        assert isinstance(row["facts_without_rule2"], int) and row["facts_without_rule2"] >= row["facts"]
    totals = report(world)["totals"]
    assert totals["items_in_evidence_without_rule2"] >= 0 and totals["unrouted_dropped"] >= 0
    assert "unrouted" in out
