"""TASK-173: the person, family and passage routes of the plan phase (design section 5.1) over an invented index."""

import hashlib
import json
import re
from pathlib import Path

import pytest
import rdflib
from test_navigator_tools import HITS, ID, ONTOLOGY, PRE, FakeRetriever
from test_thinking_gather import claim, csv_text, passage_line

from bible_ontology import graph_store, thinking_gather
from bible_ontology.bible_text import load_bible
from bible_ontology.grag_agent import BO_NS
from bible_ontology.graph_store import GraphStore
from bible_ontology.thinking_gather import REFUSED, GatherResult, Pivots, RouteAllowance, gather, gather_session
from bible_ontology.thinking_plan import Plan, PlanPart, fallback_plan

HEAD = f"@prefix form: <{ID}form/> .\n@prefix group: <{ID}group/> .\n"
ROUTE_RE = re.compile(r"^suggested by the model for (L1|L2|T1|T2|T3): (tribe|parents|passages|name lookup of .*|.*)$")


def form_claims(person: str, forms: dict[str, list[str]]) -> list[str]:
    lines = []
    for form, verses in forms.items():
        lines.append(f"form:{form} a bo:NameForm .")
        lines.append(claim(f"h{form}", person, "hasForm", f"form:{form}"))
        lines += [claim(f"o{form}{v}", f"form:{form}", "occursIn", f"passage:{v}") for v in verses]
    return lines


def route_ttl() -> str:
    """Invented: tribe, members, parents, forms with occurrences, a place and a group with forms."""
    chapter4 = [f"GEN.4.{n}" for n in range(1, 31)]
    lines = [
        'person:Zed a bo:Person ; bo:labelEn "Zed" .',
        'person:Zam a bo:Person ; bo:labelEn "Zam" .',
        'person:Zob a bo:Person ; bo:labelEn "Zob" .',
        'person:Dad a bo:Person ; bo:labelEn "Dad" .',
        'person:Mom a bo:Person ; bo:labelEn "Mom" .',
        'group:Rho a bo:Group ; bo:labelEn "Rho" .',
        'group:Sig a bo:Group ; bo:labelEn "Sig" .',
        'place:Salem a bo:Place ; bo:labelEn "Salem" .',
        'searchtopic:ZedTag a bo:SearchTopic ; rdfs:label "Zed search" .',
        'searchtopic:SalemTag a bo:SearchTopic ; rdfs:label "Salem search" .',
        'searchtopic:RhoTag a bo:SearchTopic ; rdfs:label "Rho search" .',
        *[f'person:M{n:02d} a bo:Person ; bo:labelEn "Member {n:02d}" .' for n in range(1, 13)],
        claim("t1", "person:Zed", "memberOfTribe", "group:Rho"),
        claim("t2", "person:Zam", "memberOfTribe", "group:Rho"),
        claim("t3", "person:Zob", "memberOfTribe", "group:Sig"),
        *[claim(f"tm{n}", f"person:M{n:02d}", "memberOfTribe", "group:Rho") for n in range(1, 13)],
        claim("p1", "person:Dad", "parentOf", "person:Zed"),
        claim("p2", "person:Mom", "parentOf", "person:Zed"),
        claim("p3", "person:Dad", "parentOf", "person:Zam"),
        claim("p4", "person:Dad", "parentOf", "person:Zob"),
        *[passage_line(v, 1004000 + n) for n, v in enumerate(chapter4, 1)],
        *[passage_line(f"GEN.5.{n}", 1005000 + n) for n in range(1, 31)],
        *[passage_line(f"GEN.6.{n}", 1006000 + n) for n in range(1, 31)],
        # Zed: four forms; the first three (by id) reach chapter 4: verses 1-5 by 3 forms, 6-10 by 2, 11-30 by 1
        *form_claims(
            "person:Zed",
            {
                "Z1": chapter4,
                "Z2": chapter4[:10],
                "Z3": chapter4[:5],
                "Z4": ["GEN.5.1"],
            },
        ),
        *form_claims("person:Zam", {"Y1": [f"GEN.5.{n}" for n in range(1, 26)]}),
        *form_claims("place:Salem", {"S1": ["GEN.6.1", "GEN.6.2"], "S2": ["GEN.6.2"]}),
        *form_claims("group:Rho", {"R1": ["GEN.6.10"]}),
        *[passage_line(f"GEN.7.{n}", 1007000 + n) for n in range(1, 5)],
        *[passage_line(f"GEN.8.{n}", 1008000 + n) for n in range(1, 9)],
        'person:Qux a bo:Person ; bo:labelEn "Qux" .',
        'person:Pax a bo:Person ; bo:labelEn "Pax" .',
        # Qux: the form with the largest id reaches the most verses
        *form_claims("person:Qux", {"Q1": ["GEN.7.1"], "Q2": ["GEN.7.1"], "Q3": ["GEN.7.1"]}),
        *form_claims("person:Qux", {"Q4": [f"GEN.8.{n}" for n in range(1, 9)]}),
        # Pax: GEN 7:2 is reached by 3 forms, 7:3 by 2, 7:1 and 7:4 by 1 each (a tie that Bible order breaks)
        *form_claims("person:Pax", {"P1": ["GEN.7.1", "GEN.7.2"], "P2": ["GEN.7.2", "GEN.7.3"]}),
        *form_claims("person:Pax", {"P3": ["GEN.7.2", "GEN.7.3", "GEN.7.4"]}),
        *form_claims("person:Zob", {"X1": [f"GEN.6.{n}" for n in range(11, 31)]}),
    ]
    return PRE + HEAD + "\n".join(lines) + "\n"


@pytest.fixture
def store(tmp_path: Path):
    build = tmp_path / "build"
    (build / "alpha").mkdir(parents=True)
    shard = build / "alpha" / "all-0001.ttl"
    shard.write_text(route_ttl(), encoding="utf-8", newline="\n")
    digest = hashlib.sha256(shard.read_bytes()).hexdigest()
    entry = {"rdflib": rdflib.__version__, "sha256": digest, "triples": 1}
    (build / "alpha.triples.json").write_text(json.dumps({shard.name: entry}), encoding="utf-8")
    (build / "alpha.done").write_text("done", encoding="utf-8")
    ontology = tmp_path / "ontology"
    ontology.mkdir()
    (ontology / "edges.ttl").write_text(ONTOLOGY, encoding="utf-8")
    db = tmp_path / "index.sqlite"
    graph_store.build_index(build, db, ontology, progress=False)
    opened = GraphStore(db)
    yield opened
    opened.close()


@pytest.fixture
def bible(tmp_path: Path):
    path = tmp_path / "bible.csv"
    path.write_text(csv_text(), encoding="utf-8")
    return load_bible(path)


def pivots() -> Pivots:
    return Pivots(references=(), numbers=(), quotes=(), names=(), windows=(), words=())


def literal(pid="L1", kind="person", *, names=(), phrases=(), topics=()) -> PlanPart:
    return PlanPart(pid, "literal", "the literal text", kind, "", names, topics, phrases)


def theme(pid="T1", *, names=(), phrases=(), topics=()) -> PlanPart:
    return PlanPart(pid, "underlying", "the theme text", "moral", "the reason", names, topics, phrases)


def go(store, bible, *parts: PlanPart, status="ok", retriever="default") -> GatherResult:
    fake = FakeRetriever(HITS) if retriever == "default" else retriever
    session = gather_session(store, bible, fake)
    return gather(pivots(), session, fake, understanding=Plan(tuple(parts), status))


class Spy:
    """Counts the store queries a gather makes, by method and predicate."""

    def __init__(self, store, monkeypatch) -> None:
        self.rows: list[tuple[str, str, tuple[str, ...]]] = []
        for name in ("claims_from", "claims_to_node"):
            original = getattr(store, name)

            def wrapped(subject, predicates, *a, _o=original, _n=name, **k):
                self.rows.append((_n, subject, tuple(p.rsplit("/", 1)[-1].rsplit("#", 1)[-1] for p in predicates)))
                return _o(subject, predicates, *a, **k)

            monkeypatch.setattr(store, name, wrapped)

    def routes(self) -> list[tuple[str, str, tuple[str, ...]]]:
        """The queries of one route predicate alone (the `node_passages` tool asks three predicates at once)."""
        return [
            row for row in self.rows if row[2] in {(p,) for p in ("memberOfTribe", "parentOf", "hasForm", "occursIn")}
        ]

    def of(self, predicate: str) -> list[tuple[str, str]]:
        return [(n, s) for n, s, p in self.routes() if p == (predicate,)]


def owned(result: GatherResult, part: str) -> list[str]:
    return [
        v.reference for v in result.verses if v.model and v.routes[0].startswith(f"suggested by the model for {part}:")
    ]


def route_facts(result: GatherResult, part: str, route: str) -> list:
    return [f for f in result.facts if f.model and f"suggested by the model for {part}: {route}" in f.routes]


def route_verses(result: GatherResult, part: str, route: str) -> list[str]:
    return [v.reference for v in result.verses if v.model and f"suggested by the model for {part}: {route}" in v.routes]


# --- each route runs only for its kinds


def test_a_person_part_runs_the_tribe_the_parents_and_the_passages(store, bible, monkeypatch):
    spy = Spy(store, monkeypatch)
    result = go(store, bible, literal(names=("Zed",)))
    assert spy.of("memberOfTribe") == [("claims_from", f"{ID}person/Zed")]
    assert spy.of("parentOf") == [("claims_to_node", f"{ID}person/Zed")]
    assert spy.of("hasForm")[0] == ("claims_from", f"{ID}person/Zed")
    tribe = route_facts(result, "L1", "tribe")
    assert [f.label for f in tribe] == ["Zed"] and any("Rho" in link for link in tribe[0].links)
    parents = route_facts(result, "L1", "parents")
    assert [f.label for f in parents] == ["Zed"] and {"Dad", "Mom"} <= {
        label for link in parents[0].links for label in link.split()
    }
    assert route_verses(result, "L1", "passages")


def test_a_place_part_runs_the_passages_route_only(store, bible, monkeypatch):
    spy = Spy(store, monkeypatch)
    result = go(store, bible, literal(kind="place", names=("Salem",)))
    assert not spy.of("memberOfTribe") and not spy.of("parentOf")
    assert spy.of("hasForm") == [("claims_from", f"{ID}place/Salem")]
    assert route_verses(result, "L1", "passages") == ["GEN 6:1", "GEN 6:2"]
    assert not route_facts(result, "L1", "tribe") and not route_facts(result, "L1", "parents")


def test_a_group_part_runs_the_members_and_the_passages_but_not_the_parents(store, bible, monkeypatch):
    spy = Spy(store, monkeypatch)
    result = go(store, bible, literal(kind="group", names=("Rho",)))
    assert spy.of("memberOfTribe") == [("claims_to_node", f"{ID}group/Rho")]
    assert not spy.of("parentOf")
    assert spy.of("hasForm") == [("claims_from", f"{ID}group/Rho")]
    assert route_verses(result, "L1", "passages") == ["GEN 6:10"]


@pytest.mark.parametrize("kind", ["topic", "event", "number", "passage", ""])
def test_the_other_literal_kinds_run_no_route(store, bible, monkeypatch, kind):
    spy = Spy(store, monkeypatch)
    result = go(store, bible, literal(kind=kind, names=("Zed",)))
    assert not spy.of("memberOfTribe") and not spy.of("parentOf") and not spy.of("hasForm") and not spy.of("occursIn")
    assert not any("/L1: tribe" in r or r.endswith("L1: passages") for f in result.facts for r in f.routes)


def test_an_underlying_theme_runs_no_route(store, bible, monkeypatch):
    spy = Spy(store, monkeypatch)
    go(store, bible, literal(kind="topic"), theme(names=("Zed",)))
    assert not spy.routes()


def test_the_fallback_plan_runs_no_route_and_gives_todays_evidence(store, bible, monkeypatch):
    spy = Spy(store, monkeypatch)
    session = gather_session(store, bible, FakeRetriever(HITS))
    base = gather(pivots(), session, FakeRetriever(HITS), question="Zed")
    session = gather_session(store, bible, FakeRetriever(HITS))
    fallback = fallback_plan("Zed", "json")
    result = gather(pivots(), session, FakeRetriever(HITS), question="Zed", understanding=fallback)
    assert result == base
    assert not spy.routes()
    kindless = go(store, bible, literal(kind="", names=("Zed",)))
    assert not spy.of("memberOfTribe") and not spy.of("parentOf") and not spy.of("hasForm")
    assert kindless.model_phase


# --- caps


def test_the_tribe_route_makes_at_most_two_queries_and_the_parents_route_one(store, bible, monkeypatch):
    spy = Spy(store, monkeypatch)
    go(store, bible, literal(names=("Zed", "Zam", "Zob")))
    assert len(spy.of("memberOfTribe")) == 2
    assert len(spy.of("parentOf")) == 1


def test_a_tribe_gives_at_most_ten_members(store, bible):
    result = go(store, bible, literal(kind="group", names=("Rho",)))
    (fact,) = route_facts(result, "L1", "tribe")
    assert fact.label == "Rho" and 0 < len(fact.links) <= 10


def test_a_route_gives_at_most_two_facts_per_part(store, bible):
    result = go(store, bible, literal(names=("Zed", "Zam", "Zob")))
    assert len(route_facts(result, "L1", "tribe")) == 2
    assert len(route_facts(result, "L1", "parents")) == 1
    assert thinking_gather.ROUTE_FACTS == 2


def test_the_passages_route_reads_at_most_three_forms_and_makes_four_queries(store, bible, monkeypatch):
    spy = Spy(store, monkeypatch)
    result = go(store, bible, literal(names=("Zed",)))
    occurs = spy.of("occursIn")
    assert len(spy.of("hasForm")) + len(occurs) == 4
    assert {s for _, s in occurs} == {f"{ID}form/Z1", f"{ID}form/Z2", f"{ID}form/Z3"}  # Z4 is the fourth form
    assert "GEN 5:1" not in route_verses(result, "L1", "passages")


def test_passages_are_ranked_by_the_forms_that_reach_them_then_bible_order(store, bible, monkeypatch):
    monkeypatch.setattr(thinking_gather, "GATHER_PLAN_VERSES", 12)
    result = go(store, bible, literal(names=("Zed",)))
    assert route_verses(result, "L1", "passages") == [f"GEN 4:{n}" for n in range(1, 13)]
    monkeypatch.setattr(thinking_gather, "GATHER_PLAN_VERSES", 8)
    again = go(store, bible, literal(names=("Zed",)))
    assert route_verses(again, "L1", "passages") == [f"GEN 4:{n}" for n in range(1, 9)]


def test_a_part_makes_at_most_ten_route_queries(store, bible, monkeypatch):
    assert thinking_gather.GATHER_ROUTE_PART_QUERIES == 10
    monkeypatch.setattr(thinking_gather, "GATHER_ROUTE_PART_QUERIES", 3)
    spy = Spy(store, monkeypatch)
    result = go(store, bible, literal(names=("Zed", "Zam")))
    assert len(spy.routes()) == 3
    assert any("route queries of L1" in n for n in result.notes)


# --- the allowance of the question


def test_the_twenty_seventh_route_store_query_is_refused_with_a_note():
    notes: list[str] = []
    allowance = RouteAllowance()
    answers = [allowance.call(notes.append, lambda: "ok") for _ in range(26)]
    assert answers == ["ok"] * 26 and not notes
    assert allowance.call(notes.append, lambda: "never") is REFUSED
    assert allowance.call(notes.append, lambda: "never") is REFUSED
    assert notes == ["routes: budget of 26 store queries reached"]


def test_the_allowance_is_shared_by_the_parts_and_stops_a_route_with_a_note(store, bible, monkeypatch):
    monkeypatch.setattr(thinking_gather, "ROUTE_STORE_QUERIES", 5)
    spy = Spy(store, monkeypatch)
    result = go(store, bible, literal("L1", names=("Zed",)), literal("L2", names=("Zam",)))
    assert len(spy.routes()) == 5
    assert "routes: budget of 5 store queries reached" in result.notes


def test_the_route_queries_stay_outside_the_session_calls(store, bible):
    plain = go(store, bible, literal(kind="topic", names=("Zed",)))
    routed = go(store, bible, literal(kind="person", names=("Zed",)))
    asked = [r for r in routed.trace if r["tool"] != "read_verses"]
    assert asked == [r for r in plain.trace if r["tool"] != "read_verses"]  # no route adds a request but the reads
    assert dict(routed.counts).get("lookup_name") == dict(plain.counts).get("lookup_name")


# --- shares


def many_theme_verses() -> PlanPart:
    return theme(phrases=("verso numero",))


def test_a_route_fills_only_the_share_of_its_part(store, bible):
    result = go(store, bible, literal(names=("Zed",)), many_theme_verses())
    assert len(owned(result, "L1")) == 20  # 30 route candidates, the literal share is 20
    assert len(owned(result, "T1")) == 20  # the theme keeps its own share
    assert len([v for v in result.verses if v.model]) == 40


def test_a_literal_share_holds_when_a_theme_has_more_candidates(store, bible):
    result = go(store, bible, literal(names=("Zam",)), many_theme_verses())
    assert len(owned(result, "L1")) == 20 and len(owned(result, "T1")) == 20
    assert all(r.startswith("suggested by the model for") for v in result.verses if v.model for r in v.routes)


def test_a_themes_candidates_never_take_a_literal_slot_when_the_literal_part_has_few(store, bible):
    result = go(store, bible, literal(kind="place", names=("Salem",)), many_theme_verses())
    assert owned(result, "L1") == ["GEN 6:1", "GEN 6:2"]
    assert len(owned(result, "T1")) == 20  # the literal part's free slots go to the theme, which has 20 candidates


def test_the_fixed_budget_is_shared_by_the_parts_and_the_routes(store, bible, monkeypatch):
    plan = (
        literal("L1", names=("Zed", "Zam", "Rho")),
        literal("L2", names=("Zob", "Dad", "Mom")),
        theme("T1", phrases=("verso numero",)),
        theme("T2", phrases=("valle",)),
        theme("T3", phrases=("verso",)),
    )
    result = go(store, bible, *plan)
    model_verses = [v for v in result.verses if v.model]
    assert len(model_verses) <= thinking_gather.GATHER_PLAN_VERSES == 40
    assert len([f for f in result.facts if f.model]) <= thinking_gather.GATHER_PLAN_FACTS == 12
    assert len(owned(result, "L1")) + len(owned(result, "L2")) >= thinking_gather.GATHER_LITERAL_VERSES == 20
    assert len(owned(result, "L1")) >= 10 and len(owned(result, "L2")) >= 10  # two literal parts: 10 each
    for part in (
        "L1",
        "L2",
    ):  # each literal part keeps the facts it could fill (name seeds and search topics, with their route facts)
        assert (
            len([f for f in result.facts if f.model and any(f"for {part}:" in r for r in f.routes)])
            == {"L1": 3, "L2": 2}[part]
        )


def test_the_literal_parts_keep_20_verses_and_6_facts_when_routes_add_candidates():
    # the lists a part ranks are its own: a route only lengthens its own part's list
    routes = {"L1": [f"a{n}" for n in range(30)], "L2": [f"b{n}" for n in range(30)]}
    themes = [[f"t{k}{n}" for n in range(30)] for k in range(3)]
    for total, guaranteed in ((40, 20), (12, 6)):
        picked = thinking_gather.share_slots([routes["L1"], routes["L2"]], themes, total, guaranteed)
        assert [len(p) for p in picked[:2]] == [guaranteed // 2] * 2
        assert sum(len(p) for p in picked) == total
        assert all(item.startswith("a") for item in picked[0]) and all(item.startswith("b") for item in picked[1])


@pytest.mark.parametrize(
    ("kind", "name", "route"), [("person", "Zed", "tribe"), ("group", "Rho", "tribe"), ("place", "Salem", "passages")]
)
def test_a_route_fact_ranks_before_the_topic_facts_of_a_person_place_or_group_part(
    store, bible, monkeypatch, kind, name, route
):
    # the search topic of the name is found first and seeded first: without the ranking it would take the one slot
    monkeypatch.setattr(thinking_gather, "GATHER_PLAN_FACTS", 1)
    monkeypatch.setattr(thinking_gather, "GATHER_LITERAL_FACTS", 1)
    result = go(store, bible, literal(kind=kind, names=(name,)))
    kept = [f for f in result.facts if f.model]
    if kind == "place":  # the passages route makes no fact: the topic fact keeps the slot (nothing to rank first)
        assert [f.label for f in kept] == [f"{name} search"]
        return
    assert [f.label for f in kept] == [name]
    assert f"suggested by the model for L1: {route}" in kept[0].routes


def test_a_kind_that_runs_no_route_has_no_route_fact_to_rank(store, bible):
    # the design ranks route facts after the topic facts for other kinds; no other kind runs a route that makes a fact
    result = go(store, bible, literal(kind="topic", names=("Zed",)))
    assert not [f for f in result.facts if any(r.endswith(("L1: tribe", "L1: parents")) for r in f.routes)]


# --- the orders: forms, verses and members


def test_the_forms_read_are_the_first_three_by_id_not_the_most_frequent(store, bible, monkeypatch):
    # rule of the build: the route cannot know a form's frequency without a query, so it takes the first 3 forms by id
    spy = Spy(store, monkeypatch)
    result = go(store, bible, literal(names=("Qux",)))
    assert {s for _, s in spy.of("occursIn")} == {f"{ID}form/Q1", f"{ID}form/Q2", f"{ID}form/Q3"}
    assert route_verses(result, "L1", "passages") == ["GEN 7:1"]  # Q4 reaches 8 verses and is not read


def test_verses_rank_by_the_forms_that_reach_them_then_bible_order(store, bible, monkeypatch):
    monkeypatch.setattr(thinking_gather, "GATHER_PLAN_VERSES", 3)
    result = go(store, bible, literal(names=("Pax",)))
    # 7:2 (3 forms) and 7:3 (2 forms) first; 7:1 and 7:4 tie on 1 form and Bible order takes 7:1
    assert route_verses(result, "L1", "passages") == ["GEN 7:1", "GEN 7:2", "GEN 7:3"]
    monkeypatch.setattr(thinking_gather, "GATHER_PLAN_VERSES", 2)
    assert route_verses(go(store, bible, literal(names=("Pax",))), "L1", "passages") == ["GEN 7:2", "GEN 7:3"]


def test_the_members_of_a_tribe_are_the_first_ten_by_id(store, bible):
    result = go(store, bible, literal(kind="group", names=("Rho",)))
    (fact,) = route_facts(result, "L1", "tribe")
    assert list(fact.links) == [f"member Member {n:02d}" for n in range(1, 11)]
    assert len(fact.links) == 10


# --- the gates by the kind of the node


def test_a_group_part_whose_lookup_finds_a_person_runs_no_parents_route(store, bible, monkeypatch):
    spy = Spy(store, monkeypatch)
    result = go(store, bible, literal(kind="group", names=("Zed",)))  # the lookup returns the person Zed
    assert not spy.of("parentOf")  # the parents route needs a `person` part
    assert spy.of("memberOfTribe") == [("claims_from", f"{ID}person/Zed")]  # the tribe route reads a person node
    assert not route_facts(result, "L1", "parents")


def test_a_person_part_with_a_group_node_reads_no_parents_for_it_but_its_members(store, bible, monkeypatch):
    # rule: parents only for a person node of a person part; tribe for a person or group node of a person or group
    # part; passages for a person or group node of a person or group part (a place node only in a place part)
    spy = Spy(store, monkeypatch)
    go(store, bible, literal(kind="person", names=("Rho",)))  # the lookup returns the group Rho only
    assert not spy.of("parentOf")
    assert spy.of("memberOfTribe") == [("claims_to_node", f"{ID}group/Rho")]


def test_a_place_part_reads_no_person_or_group_node(store, bible, monkeypatch):
    spy = Spy(store, monkeypatch)
    go(store, bible, literal(kind="place", names=("Zed", "Rho")))
    assert not spy.routes()


def test_the_passages_route_reads_only_the_first_node_with_a_hit(store, bible, monkeypatch):
    spy = Spy(store, monkeypatch)
    go(store, bible, literal(names=("Zed", "Zam")))  # both nodes have forms that occur
    assert spy.of("hasForm") == [("claims_from", f"{ID}person/Zed")]
    assert not [row for row in spy.of("occursIn") if row[1].startswith(f"{ID}form/Y")]


# --- trace and text


def test_every_route_chunk_carries_the_route_text_of_its_part(store, bible):
    result = go(store, bible, literal(names=("Zed",)), literal("L2", kind="place", names=("Salem",)))
    texts = {r for c in [*result.verses, *result.facts] if c.model for r in c.routes}
    assert "suggested by the model for L1: tribe" in texts
    assert "suggested by the model for L1: parents" in texts
    assert "suggested by the model for L1: passages" in texts
    assert "suggested by the model for L2: passages" in texts
    assert all(ROUTE_RE.match(t) for t in texts)


def test_the_trace_holds_counts_and_ids_only(store, bible):
    result = go(store, bible, literal(names=("Zed",)))
    route_notes = [n for n in result.notes if n.startswith("routes ")]
    assert route_notes and all(re.fullmatch(r"routes L1 \w+: \d+ quer(y|ies), \d+ facts?", n) for n in route_notes)
    shown = json.dumps([result.notes, result.trace, result.counts])
    for secret in ("Dad", "Mom", "Rho", "Moises", "Zed"):
        assert all(secret not in n for n in route_notes)
    assert "Verso numero" not in shown


def test_a_failing_store_gives_a_note_and_no_crash(store, bible, monkeypatch):
    def broken(*args, **kwargs):
        raise RuntimeError("boom")

    original = store.claims_to_node
    monkeypatch.setattr(
        store, "claims_to_node", lambda s, p, *a, **k: broken() if BO_NS + "parentOf" in p else original(s, p, *a, **k)
    )
    result = go(store, bible, literal(names=("Zed",)))
    assert result.model_phase and any("failed" in n and "RuntimeError" in n for n in result.notes)
    assert route_facts(result, "L1", "tribe")


def test_two_runs_give_the_same_evidence(store, bible):
    first = go(store, bible, literal(names=("Zed", "Zam")), many_theme_verses())
    second = go(store, bible, literal(names=("Zed", "Zam")), many_theme_verses())
    assert first == second
