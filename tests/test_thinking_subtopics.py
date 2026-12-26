"""TASK-174: the sub-topic route and the `TBox` route hints of the plan phase (design section 5.1) over an invented index."""

import hashlib
import json
from pathlib import Path

import pytest
import rdflib
from test_navigator_tools import ID, ONTOLOGY, FakeRetriever
from test_thinking_gather import claim, csv_text
from test_thinking_routes import Spy, literal, owned, pivots, route_ttl, theme

from bible_ontology import graph_store, thinking_gather
from bible_ontology.bible_text import load_bible
from bible_ontology.grag_agent import BO_NS
from bible_ontology.graph_store import GraphStore
from bible_ontology.retrieval_search import Hit
from bible_ontology.thinking_gather import GatherResult, gather, gather_session
from bible_ontology.thinking_plan import Plan, fallback_plan

TOPICS = [
    'topic:Faith a bo:Topic ; rdfs:label "Faith in God" .',
    'topic:Hope a bo:Topic ; rdfs:label "Hope of glory" .',
    'topic:Pride a bo:Topic ; rdfs:label "Pride" .',
    'topic:Lone a bo:Topic ; rdfs:label "Lone topic" .',
    'topic:FaithHeal a bo:Topic ; rdfs:label "Healing by faith"  .',
    'topic:FaithWork a bo:Topic ; rdfs:label "Works of the law"  .',
    'topic:HopeTrust a bo:Topic ; rdfs:label "Trust in hope"  .',
    'topic:PrideKing a bo:Topic ; rdfs:label "Arrogance of the kings"  .',
    'topic:PrideLow a bo:Topic ; rdfs:label "Pride of the low"  .',
    claim("pt1", "topic:FaithHeal", "parentTopic", "topic:Faith"),
    claim("pt2", "topic:FaithWork", "parentTopic", "topic:Faith"),
    claim("pt3", "topic:HopeTrust", "parentTopic", "topic:Hope"),
    claim("pt4", "topic:PrideKing", "parentTopic", "topic:Pride"),
    claim("pt5", "topic:PrideLow", "parentTopic", "topic:Pride"),
]


def topic(name: str) -> str:
    return f"{ID}topic/{name}"


def hits(*names: str, tbox: tuple[str, ...] = ()) -> dict:
    found = {"topic": [Hit(0.5, f"t{n}", topic(n), n) for n in names]}
    if tbox:
        found["TBox"] = [Hit(0.9, f"x{n}", BO_NS + n, n) for n in tbox]
    return found


@pytest.fixture
def store(tmp_path: Path):
    build = tmp_path / "build"
    (build / "alpha").mkdir(parents=True)
    shard = build / "alpha" / "all-0001.ttl"
    shard.write_text(route_ttl() + "\n".join(TOPICS) + "\n", encoding="utf-8", newline="\n")
    entry = {"rdflib": rdflib.__version__, "sha256": hashlib.sha256(shard.read_bytes()).hexdigest(), "triples": 1}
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


def go(store, bible, *parts, found=None, status="ok") -> GatherResult:
    fake = FakeRetriever(found if found is not None else hits("Faith"))
    session = gather_session(store, bible, fake)
    return gather(pivots(), session, fake, understanding=Plan(tuple(parts), status))


def sub_queries(spy: Spy) -> list[str]:
    return [s for n, s, p in spy.rows if n == "claims_to_node" and p == ("parentTopic",)]


def model_labels(result: GatherResult, part: str) -> list[str]:
    return [f.label for f in result.facts if f.model and any(f"for {part}:" in r for r in f.routes)]


# --- the sub-topic route


def test_a_sub_topic_sharing_a_token_with_the_items_becomes_a_seed_the_other_is_kept_for_related(store, bible):
    result = go(store, bible, literal(kind="topic", topics=("faith healing",)))
    assert "Healing by faith" in model_labels(result, "L1")
    assert "Works of the law" not in model_labels(result, "L1")
    assert topic("FaithWork") in {child for _, kids in result.subtopics for child in kids}
    sub = next(f for f in result.facts if f.label == "Healing by faith")
    assert any(r.startswith("suggested by the model for L1: sub-topic of") for r in sub.routes)


def test_an_event_part_and_a_theme_read_their_sub_topics_too(store, bible):
    event = go(store, bible, literal(kind="event", topics=("faith",)))
    assert "Healing by faith" in model_labels(event, "L1")
    under = go(store, bible, literal(kind="person", names=("Zed",)), theme(topics=("hope",)), found=hits("Hope"))
    assert "Trust in hope" in model_labels(under, "T1")


def test_a_person_part_reads_no_sub_topic(store, bible, monkeypatch):
    spy = Spy(store, monkeypatch)
    go(store, bible, literal(kind="person", names=("Zed",), topics=("faith",)))
    assert not sub_queries(spy)


def test_the_sub_topic_route_makes_at_most_two_queries_per_part(store, bible, monkeypatch):
    spy = Spy(store, monkeypatch)
    found = hits("Faith", "Hope", "Pride")
    result = go(store, bible, literal(kind="topic", topics=("a",)), found=found)
    assert len(sub_queries(spy)) == 2
    assert thinking_gather.ROUTE_SUBTOPIC_QUERIES == 2
    assert result.model_phase


def test_a_theme_makes_at_most_two_route_queries_and_only_for_sub_topics(store, bible, monkeypatch):
    spy = Spy(store, monkeypatch)
    go(store, bible, literal(kind="topic"), theme(names=("Zed",), topics=("a",)), found=hits("Faith", "Hope", "Pride"))
    assert len(sub_queries(spy)) <= 2
    assert not spy.routes()


def test_a_sub_topic_never_goes_past_the_seed_cap(store, bible, monkeypatch):
    monkeypatch.setattr(thinking_gather, "GATHER_LONE_SEEDS", 1)
    result = go(store, bible, literal(kind="topic", topics=("faith healing",)))
    assert model_labels(result, "L1") == ["Faith in God"]
    assert any("model seeds of L1: budget of 1 reached" in n for n in result.notes)
    assert topic("FaithHeal") in {c for _, kids in result.subtopics for c in kids}  # kept for the related topics


def test_a_themes_sub_topic_never_takes_a_literal_slot(store, bible):
    plan = (literal(names=("Zed",)), theme(topics=("faith",), phrases=("verso numero",)))
    base = go(store, bible, *plan, found=hits())
    result = go(store, bible, *plan, found=hits("Faith"))
    assert len(owned(result, "L1")) == len(owned(base, "L1")) == 20
    assert "Healing by faith" in model_labels(result, "T1")
    assert not [
        f for f in result.facts if f.model and f.label == "Healing by faith" and "for L1:" in " ".join(f.routes)
    ]


def test_the_27th_route_store_query_is_refused_with_the_sub_topic_queries_counted(store, bible, monkeypatch):
    monkeypatch.setattr(thinking_gather, "ROUTE_STORE_QUERIES", 1)
    spy = Spy(store, monkeypatch)
    result = go(store, bible, literal(kind="topic", topics=("a",)), found=hits("Faith", "Hope"))
    assert len(sub_queries(spy)) == 1
    assert result.notes.count("routes: budget of 1 store queries reached") == 1


def test_the_fixed_budget_is_shared_and_the_literal_floor_holds_when_sub_topics_add_candidates(store, bible):
    plan = (
        literal("L1", names=("Zed", "Zam")),
        literal("L2", kind="topic", topics=("faith",)),
        theme("T1", topics=("hope",)),
        theme("T2", phrases=("verso numero",)),
    )
    result = go(store, bible, *plan, found=hits("Faith", "Hope"))
    assert len([v for v in result.verses if v.model]) <= thinking_gather.GATHER_PLAN_VERSES
    assert len([f for f in result.facts if f.model]) <= thinking_gather.GATHER_PLAN_FACTS
    assert len(owned(result, "L1")) + len(owned(result, "L2")) >= thinking_gather.GATHER_LITERAL_VERSES
    assert len([f for f in result.facts if f.model and any("for L" in r for r in f.routes)]) >= 6


def test_the_fallback_plan_runs_no_sub_topic_route(store, bible, monkeypatch):
    spy = Spy(store, monkeypatch)
    fake = FakeRetriever(hits("Faith"))
    session = gather_session(store, bible, fake)
    result = gather(pivots(), session, fake, question="faith", understanding=fallback_plan("faith", "json"))
    assert not sub_queries(spy)
    assert result.subtopics == ()


def test_the_token_rule_ignores_short_tokens_and_stop_words():
    share = thinking_gather.shares_token
    assert share("Healing by faith", ["la fe y faith"])
    assert not share("Works of the", ["the of el"])  # `the` and `of` are stop words, `el` is too short
    assert not share("Fe en Dios", ["fe"])  # `fe` is shorter than 3 characters
    assert share("Pecado original", ["PECADO!"])  # lowercase, split on non-letters


# --- the TBox route hints


def test_a_tbox_hit_on_a_route_property_turns_the_route_on_for_a_part_that_did_not_select_it(store, bible, monkeypatch):
    spy = Spy(store, monkeypatch)
    plan = literal(kind="topic", names=("Zed",), topics=("tribe",))
    off = go(store, bible, plan, found=hits("Faith"))
    assert not spy.of("memberOfTribe")
    result = go(store, bible, plan, found=hits("Faith", tbox=("memberOfTribe",)))
    assert spy.of("memberOfTribe") == [("claims_from", f"{ID}person/Zed")]
    assert "tbox L1: tribe" in result.notes
    assert not any("tbox" in n for n in off.notes)


@pytest.mark.parametrize(("term", "query"), [("parentOf", "parentOf"), ("Person", "hasForm"), ("Place", "hasForm")])
def test_other_terms_turn_on_their_routes(store, bible, monkeypatch, term, query):
    spy = Spy(store, monkeypatch)
    go(store, bible, literal(kind="topic", names=("Zed",), topics=("x",)), found=hits("Faith", tbox=(term,)))
    assert spy.of(query)


def test_a_tbox_row_is_never_a_seed_even_when_its_iri_has_a_label(store, bible):
    found = {"topic": [Hit(0.5, "t1", topic("Faith"), "Faith")], "TBox": [Hit(0.9, "x1", topic("Pride"), "Pride term")]}
    result = go(store, bible, literal(kind="topic", topics=("a",)), found=found)
    assert "Faith in God" in model_labels(result, "L1")
    assert "Pride" not in [f.label for f in result.facts]
    assert topic("Pride") not in {f.iri for f in result.facts}
    assert topic("Pride") not in {parent for parent, _ in result.subtopics}  # never read as a topic seed either


def test_a_tbox_hit_is_never_evidence_and_in_no_request_sent_to_the_transport(store, bible):
    from test_thinking_answer import KEY, TOKEN, Scripted, reply

    from bible_ontology.thinking_answer import answer_question

    result = go(
        store,
        bible,
        literal(kind="topic", names=("Zed",), topics=("tribe",)),
        found={
            **hits("Faith", tbox=("memberOfTribe",)),
            "TBox": [Hit(0.9, "x1", BO_NS + "memberOfTribe", "TBOXLABEL")],
        },
    )
    assert "tbox L1: tribe" in result.notes  # the hint did turn the route on
    assert not any("TBOXLABEL" in json.dumps([f.label, f.links, f.routes]) for f in result.facts)
    assert not any(f.iri == BO_NS + "memberOfTribe" for f in result.facts)
    transport = Scripted(reply("Respuesta [V1]."))
    answer_question("Quien?", "Spanish", result, transport, KEY, token=TOKEN)
    assert transport.calls  # something was sent, so the check below is not empty
    for request, _ in transport.calls:
        sent = json.dumps(request, ensure_ascii=False)
        assert "TBOXLABEL" not in sent and BO_NS + "memberOfTribe" not in sent and "ontology#memberOfTribe" not in sent


def test_a_term_of_a_later_task_or_an_unknown_term_turns_nothing_on(store, bible, monkeypatch):
    spy = Spy(store, monkeypatch)
    result = go(
        store,
        bible,
        literal(kind="topic", names=("Zed",), topics=("x",)),
        found=hits("Faith", tbox=("alignsTo", "Unknown")),
    )
    assert not spy.routes()
    assert not any(n.startswith("tbox") for n in result.notes)


def test_a_has_location_hit_turns_the_location_route_on_for_a_part_of_another_kind(store, bible):
    result = go(
        store, bible, literal(kind="topic", names=("Zed",), topics=("x",)), found=hits("Faith", tbox=("hasLocation",))
    )
    assert "tbox L1: location" in result.notes  # no place node in the part: the route reads nothing


def test_a_tbox_hit_adds_no_request_and_no_store_query_beyond_its_route(store, bible):
    plain = go(store, bible, literal(kind="topic", names=("Zed",), topics=("x",)), found=hits("Faith"))
    hinted = go(
        store, bible, literal(kind="topic", names=("Zed",), topics=("x",)), found=hits("Faith", tbox=("parentOf",))
    )
    asked = [(r["tool"], json.dumps(r["arguments"])) for r in hinted.trace if r["tool"] != "read_verses"]
    assert asked == [(r["tool"], json.dumps(r["arguments"])) for r in plain.trace if r["tool"] != "read_verses"]


def test_the_fallback_plan_and_a_kindless_part_take_no_hint(store, bible, monkeypatch):
    spy = Spy(store, monkeypatch)
    go(store, bible, literal(kind="", names=("Zed",), topics=("x",)), found=hits("Faith", tbox=("memberOfTribe",)))
    assert not spy.routes()


def test_a_parent_read_with_no_children_is_recorded_so_the_related_topics_do_not_read_it_again(store, bible):
    result = go(store, bible, literal(kind="topic", topics=("lone",)), found=hits("Lone"))
    assert (topic("Lone"), ()) in result.subtopics


def test_every_parent_the_route_reads_is_recorded_there_is_no_cap_beyond_the_allowance(store, bible, monkeypatch):
    spy = Spy(store, monkeypatch)
    plan = (
        literal("L1", kind="topic", topics=("a",)),
        literal("L2", kind="event", topics=("b",)),
        theme("T1", topics=("c",)),
        theme("T2", topics=("d",)),
        theme("T3", topics=("e",)),
    )
    result = go(store, bible, *plan, found=hits("Faith", "Hope", "Pride", "Lone"))
    read = set(sub_queries(spy))
    assert read and read == {parent for parent, _ in result.subtopics}
    assert len(sub_queries(spy)) <= thinking_gather.ROUTE_STORE_QUERIES  # at most 2 per part, 26 in all
