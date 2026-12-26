"""TASK-165: the evidence filtering stage (design section 6), a pure function over invented chunks (offline)."""

import json

from bible_ontology.bible_text import USFM
from bible_ontology.evidence_filter import REASONS, filter_evidence
from bible_ontology.thinking_gather import Fact, GatherResult, Verse

CODES = {code: order for order, code in USFM.items()}
LAYERS = {"L1": "literal", "T1": "underlying", "T2": "underlying"}


def ordinal(ref: str) -> int:
    book, rest = ref.split(" ")
    chapter, verse = rest.split(":")
    return CODES[book] * 1_000_000 + int(chapter) * 1000 + int(verse)


def part_route(part: str, text: str = "x") -> str:
    return f"suggested by the model for {part}: {text}"


def verse(ref: str, routes=("text search",), *, model: bool = False, context: bool = False, round_two: bool = False):
    return Verse(ref, ordinal(ref), "SECRET-VERSE-TEXT", tuple(routes), context, round_two, model)


def fact(name: str, routes=("bridge",), *, model: bool = False, links=("siblingOf Abel",), iri: str | None = None):
    return Fact(iri or f"x:{name}", f"SECRET-{name}", "person", None, "TIPNR", tuple(links), (), tuple(routes), model)


def gathered(verses=(), facts=()) -> GatherResult:
    return GatherResult(tuple(verses), tuple(facts), (), (), (), model_phase=True)


def size(facts, verses) -> int:
    return 10 * len(facts) + 100 * len(verses)


def run(result, layers=LAYERS, *, cap=1000, chars=10**9, **kw):
    return filter_evidence(result, layers, fact_cap=cap, max_chars=chars, size=size, **kw)


def ids(out, reason=None):
    return [d.id for d in out.drops if reason is None or d.reason == reason]


# ---- rule 2: unrouted facts first ----------------------------------------------------------------------------------


def test_unrouted_reverse_topic_facts_are_dropped_first_and_kept_ones_stay_in_order():
    unrouted = fact("U", routes=(), links=("topicPassage GEN 1:1 (votes 3)",))
    bare = fact("B", routes=(), links=())  # no links: not a reverse-topic fact, kept
    out = run(gathered(facts=[fact("A"), unrouted, bare, fact("C")]))
    assert [f.iri for f in out.facts] == ["x:A", "x:B", "x:C"]
    assert [(d.reason, d.part, d.kind, d.id) for d in out.drops] == [("unrouted", "Q", "fact", "x:U")]


def test_unrouted_facts_free_the_slots_of_the_cap_so_no_routed_fact_goes():
    facts = [fact("A"), fact("U", routes=()), fact("B")]
    out = run(gathered(facts=facts), cap=2)
    assert [f.iri for f in out.facts] == ["x:A", "x:B"]
    assert ids(out, "cap") == []


def test_the_switch_off_keeps_unrouted_facts_as_before():
    out = run(gathered(facts=[fact("A"), fact("U", routes=())]), unrouted_first=False)
    assert [f.iri for f in out.facts] == ["x:A", "x:U"]
    assert out.drops == ()


# ---- rule 3: the drop order over the caps --------------------------------------------------------------------------


def plan_facts():
    return [
        fact("C1"),
        fact("C2"),
        fact("PL", (part_route("L1"),), model=True),
        fact("T1a", (part_route("T1"),), model=True),
        fact("T1b", (part_route("T1"),), model=True),
        fact("T2a", (part_route("T2"),), model=True),
    ]


def test_over_the_fact_cap_a_theme_goes_first_down_to_its_quota_then_the_literal_plan_fact_then_the_end():
    result = gathered(facts=plan_facts())
    assert ids(run(result, cap=5), "cap") == ["x:T1b"]
    assert ids(run(result, cap=4), "cap") == ["x:T1b", "x:PL"]
    assert ids(run(result, cap=3), "cap") == ["x:T1b", "x:PL", "x:T2a"]  # then today's order: from the end
    assert [f.iri for f in run(result, cap=3).facts] == ["x:C1", "x:C2", "x:T1a"]


def test_over_the_character_cap_the_themes_go_before_the_literal_plan_verses_before_the_code_verses():
    verses = [verse(f"GEN 1:{n}") for n in (1, 2)]  # code
    verses.append(verse("GEN 2:1", (part_route("L1"),), model=True))  # a literal plan verse
    verses += [verse(f"EXO 1:{n}", (part_route("T1"),), model=True) for n in range(1, 7)]  # 6 for one theme
    result = gathered(verses=verses)
    out = run(result, chars=size([], verses) - 100)
    assert ids(out) == ["EXO 1:6"]  # the theme's excess over its quota of 4 verses, the last in Bible order first
    out = run(result, chars=size([], verses) - 300)
    assert ids(out) == ["EXO 1:6", "EXO 1:5", "GEN 2:1"]  # the quota stays, then the literal plan verse
    out = run(result, chars=size([], verses) - 700)
    assert set(ids(out)[:3]) == {"EXO 1:6", "EXO 1:5", "GEN 2:1"}
    assert [d.id for d in out.drops[3:7]] == ["EXO 1:4", "EXO 1:3", "EXO 1:2", "EXO 1:1"]  # leftovers: today's order
    assert {v.reference for v in out.verses} == {"GEN 1:1", "GEN 1:2"}


def test_a_theme_keeps_its_quota_after_the_literal_plan_chunks_and_goes_before_every_code_chunk():
    verses = [verse("GEN 1:1"), verse("GEN 2:1", (part_route("L1"),), model=True)]
    verses.append(verse("EXO 1:1", (part_route("T1"),), model=True))
    result = gathered(verses=verses)
    out = run(result, chars=200)
    assert ids(out) == ["GEN 2:1"]  # the literal plan verse goes first, the theme is within its quota
    out = run(result, chars=100)
    assert ids(out) == ["GEN 2:1", "EXO 1:1"]  # the code verse is the last to go
    assert [v.reference for v in out.verses] == ["GEN 1:1"]


def test_a_theme_chunk_is_chosen_by_fewest_routes_then_last_in_bible_order():
    verses = [verse(f"EXO 1:{n}", (part_route("T1"),) * r, model=True) for n, r in ((1, 1), (2, 1), (3, 2))]
    verses += [verse(f"LEV 1:{n}", (part_route("T1"),), model=True) for n in (1, 2, 3)]
    out = run(gathered(verses=verses), chars=size([], verses) - 200)
    assert ids(out) == ["LEV 1:3", "LEV 1:2"]  # 1 route each, the last in Bible order; EXO 1:3 has 2 routes


def test_without_a_part_layer_a_plan_chunk_counts_as_literal_and_goes_after_nothing_but_today_order():
    verses = [verse("GEN 1:1"), verse("EXO 1:1", (part_route("T9"),), model=True)]
    out = run(gathered(verses=verses), layers=None, chars=100)
    assert ids(out) == ["EXO 1:1"]


def test_code_chunks_follow_todays_order_when_every_plan_chunk_is_gone():
    verses = [
        verse("GEN 1:1", ("a", "b")),
        verse("GEN 2:1", ("a",), context=True),
        verse("GEN 3:1", ("a",), round_two=True),
        verse("GEN 4:1", ("a",)),
    ]
    out = run(gathered(verses=verses), chars=300)
    assert ids(out) == ["GEN 3:1"]  # round 2 first
    out = run(gathered(verses=verses), chars=200)
    assert ids(out) == ["GEN 3:1", "GEN 2:1"]  # then the context verses
    out = run(gathered(verses=verses), chars=100)
    assert ids(out) == ["GEN 3:1", "GEN 2:1", "GEN 4:1"]  # then the fewest routes, the last in Bible order


# ---- rule 1: the tags ----------------------------------------------------------------------------------------------


def test_a_chunk_serving_two_parts_counts_under_both():
    both = verse("EXO 1:1", (part_route("L1"), part_route("T1")), model=True)
    out = run(gathered(verses=[both]), chars=0)
    assert sorted((d.part, d.id) for d in out.drops) == [("L1", "EXO 1:1"), ("T1", "EXO 1:1")]


def test_a_code_fact_is_tagged_with_the_parts_whose_plan_fact_has_its_node_else_q():
    code_same = fact("S", iri="x:same")
    plan_same = fact("S2", (part_route("T1"),), model=True, iri="x:same")
    code_other = fact("O", iri="x:other")
    out = run(gathered(facts=[code_same, code_other, plan_same]))
    dup = [d for d in out.drops if d.reason == "duplicate"]
    assert [(d.part, d.id) for d in dup] == [("T1", "x:same")]  # the later copy is the duplicate, the first stays
    out = run(gathered(facts=[code_same, code_other, plan_same]), cap=0)
    kinds = {d.id: d.part for d in out.drops if d.reason == "cap"}
    assert kinds == {"x:same": "T1", "x:other": "Q"}


def test_a_code_verse_is_tagged_with_a_part_whose_plan_fact_links_to_it():
    code_verse = verse("GEN 1:2")
    other = verse("GEN 1:20")  # must not match GEN 1:2 as a prefix
    linker = fact("L", (part_route("T1"),), model=True, links=("topicPassage GEN 1:2 (votes 4)",))
    out = run(gathered(verses=[code_verse, other], facts=[linker]), chars=0)
    parts = {d.id: d.part for d in out.drops if d.kind == "verse"}
    assert parts == {"GEN 1:2": "T1", "GEN 1:20": "Q"}


def test_a_duplicate_verse_is_dropped_once():
    out = run(gathered(verses=[verse("GEN 1:1"), verse("GEN 1:1", ("other",))]))
    assert [(d.reason, d.id) for d in out.drops] == [("duplicate", "GEN 1:1")]
    assert len(out.verses) == 1


# ---- rule 4: the trace row -----------------------------------------------------------------------------------------


def test_the_trace_row_holds_counts_and_ids_only_never_text():
    facts = [fact("A"), fact("U", routes=()), *plan_facts()[2:]]
    verses = [verse(f"EXO 1:{n}", (part_route("T1"),), model=True) for n in range(1, 7)]
    out = run(gathered(verses=verses, facts=facts), cap=3, chars=400)
    row = out.row()
    assert row["tool"] == "filter"
    assert set(row["reasons"]) == set(REASONS) == {"unrouted", "cap", "chars", "duplicate"}
    for body in row["reasons"].values():
        assert isinstance(body["count"], int)
        for part, info in body["parts"].items():
            assert isinstance(part, str) and isinstance(info["count"], int)
            assert all(isinstance(i, str) for i in info["ids"]) and len(info["ids"]) == info["count"]
    assert row["reasons"]["unrouted"]["parts"]["Q"]["ids"] == ["x:U"]
    assert row["reasons"]["chars"]["count"] == sum(i["count"] for i in row["reasons"]["chars"]["parts"].values())
    text = json.dumps(row)
    assert "SECRET" not in text
    assert isinstance(row["facts"], int) and isinstance(row["verses"], int)


def test_the_row_is_the_same_on_every_run():
    result = gathered(verses=[verse("GEN 1:1"), verse("EXO 1:1", (part_route("T1"),), model=True)], facts=plan_facts())
    first, second = run(result, cap=3, chars=100), run(result, cap=3, chars=100)
    assert first == second and first.row() == second.row()


# ---- no plan: today's evidence except for rule 2 -------------------------------------------------------------------


def test_with_no_plan_the_kept_chunks_equal_todays_except_the_unrouted_facts():
    facts = [fact(f"N{i}", routes=() if i % 5 == 4 else ("bridge",)) for i in range(100)]
    verses = [verse(f"PSA 1:{n}") for n in range(1, 6)]
    result = GatherResult(tuple(verses), tuple(facts), (), (), ())
    out = filter_evidence(result, None, fact_cap=70, max_chars=10**9, size=size)
    routed = [f for f in facts if f.routes]
    assert list(out.facts) == routed[:70]
    assert list(out.verses) == verses
    assert set(ids(out, "unrouted")) == {f.iri for f in facts if not f.routes}
    assert ids(out, "cap") == [f.iri for f in routed[70:]][::-1]
