"""TASK-177: a description hit is a seed of the node it describes, and its text is never read (design 3.5 and 5.1)."""

import hashlib
import json
from pathlib import Path

import pytest
import rdflib
from test_navigator_tools import ID, ONTOLOGY, FakeRetriever
from test_thinking_gather import csv_text
from test_thinking_routes import Spy, literal, owned, pivots, route_ttl, theme

from bible_ontology import graph_store, thinking_gather
from bible_ontology.bible_text import load_bible
from bible_ontology.graph_store import GraphStore
from bible_ontology.retrieval_search import Hit
from bible_ontology.thinking_gather import GatherResult, gather, gather_session
from bible_ontology.thinking_plan import Plan, fallback_plan

SECRET = "ZZQ-DESCRIPTION-TEXT-ZZQ"
DESCRIBED = [
    ("D1", "person/Zed"),
    ("D2", "person/Zam"),
    ("D3", "place/Salem"),
    ("D4", "group/Rho"),
    ("D5", "person/Ghost"),  # a node that is not in the graph
]
LINES = [
    f'<{ID}description/{name}> a bo:AiDescription ; bo:describes <{ID}{target}> ; bo:descriptionText "{SECRET}" .'
    for name, target in DESCRIBED
]


def description(name: str) -> str:
    return f"{ID}description/{name}"


def hits(*names: str, text: str = SECRET) -> dict:
    return {"AiDescription": [Hit(0.8, f"x{n}", description(n), text) for n in names]}


@pytest.fixture
def store(tmp_path: Path):
    build = tmp_path / "build"
    (build / "alpha").mkdir(parents=True)
    shard = build / "alpha" / "all-0001.ttl"
    shard.write_text(route_ttl() + "\n".join(LINES) + "\n", encoding="utf-8", newline="\n")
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
    fake = FakeRetriever(found if found is not None else hits("D1"))
    session = gather_session(store, bible, fake)
    return gather(pivots(), session, fake, understanding=Plan(tuple(parts), status))


def watch(store, monkeypatch) -> list[str]:
    """The descriptions `described_node` was asked about."""
    calls: list[str] = []
    original = store.described_node

    def wrapped(iri):
        calls.append(iri)
        return original(iri)

    monkeypatch.setattr(store, "described_node", wrapped)
    return calls


def labels(result: GatherResult, part: str = "L1") -> list[str]:
    return [f.label for f in result.facts if f.model and any(f"for {part}:" in r for r in f.routes)]


# --- a description hit seeds its node


def test_a_description_hit_seeds_the_node_it_describes(store, bible, monkeypatch):
    calls = watch(store, monkeypatch)
    result = go(store, bible, literal(kind="topic", topics=("tribu",)))
    assert calls == [description("D1")]
    assert "Zed" in labels(result)  # the label comes from the node's own graph label
    fact = next(f for f in result.facts if f.label == "Zed")
    assert "suggested by the model for L1: description" in fact.routes
    assert "description L1: 1 hit, 1 seed" in result.notes


def test_the_seed_runs_the_routes_of_its_kind_inside_the_part_caps(store, bible, monkeypatch):
    spy = Spy(store, monkeypatch)
    result = go(store, bible, literal(kind="topic", topics=("tribu",)))
    assert spy.of("memberOfTribe") == [("claims_from", f"{ID}person/Zed")]
    assert spy.of("parentOf") == [("claims_to_node", f"{ID}person/Zed")]
    assert spy.of("hasForm")
    assert any("for L1: tribe" in r for f in result.facts for r in f.routes)
    assert not any(n.startswith("tbox") for n in result.notes)  # the description is not a TBox hint
    assert len(spy.routes()) <= thinking_gather.GATHER_ROUTE_PART_QUERIES == 10


def test_a_place_description_runs_the_location_route(store, bible, monkeypatch):
    spy = Spy(store, monkeypatch)
    go(store, bible, literal(kind="topic", topics=("ciudad",)), found=hits("D3"))
    assert not spy.of("memberOfTribe") and not spy.of("parentOf")
    assert any(row[1] == f"{ID}place/Salem" for row in spy.rows)


# --- the text is never read, kept or sent


def test_the_description_text_is_nowhere(store, bible):
    from test_thinking_answer import KEY, TOKEN, Scripted, reply

    from bible_ontology.thinking_answer import answer_question

    result = go(store, bible, literal(kind="topic", topics=("tribu",)), theme("T1", phrases=("verso numero",)))
    assert "Zed" in labels(result)
    assert SECRET not in json.dumps(
        [
            [(f.label, f.kind, f.links, f.routes, f.source) for f in result.facts],
            [(v.reference, v.text, v.routes) for v in result.verses],
            result.trace,
            result.notes,
            result.counts,
        ],
        default=str,
    )
    assert SECRET not in repr(result)
    transport = Scripted(reply("Respuesta [V1]."))
    answer_question("Quien?", "Spanish", result, transport, KEY, token=TOKEN)
    assert transport.calls
    for request, _ in transport.calls:
        assert SECRET not in json.dumps(request, ensure_ascii=False)


def test_the_text_is_not_used_to_pick_the_seed_label(store, bible):
    result = go(store, bible, literal(kind="topic", topics=("tribu",)), found=hits("D1", text="Rho Salem Dad"))
    assert "Zed" in labels(result)
    assert not any(label in ("Rho Salem Dad",) for label in labels(result))


# --- the caps


def test_at_most_two_hits_per_part_are_kept(store, bible, monkeypatch):
    calls = watch(store, monkeypatch)
    result = go(store, bible, literal(kind="topic", topics=("a",)), found=hits("D1", "D2", "D3", "D4"))
    assert calls == [description("D1"), description("D2")]
    assert "description L1: 2 hits, 2 seeds" in result.notes
    assert {"Zed", "Zam"} <= set(labels(result)) and "Salem" not in labels(result)


def test_the_cap_of_two_is_per_part(store, bible, monkeypatch):
    calls = watch(store, monkeypatch)
    go(store, bible, literal("L1", kind="topic", topics=("a",)), literal("L2", kind="topic", topics=("b",)))
    assert len(calls) == 2  # the same one answer, asked by each part: 1 hit each


def test_the_twenty_seventh_route_query_is_refused_with_a_note(store, bible, monkeypatch):
    monkeypatch.setattr(thinking_gather, "ROUTE_STORE_QUERIES", 1)
    calls = watch(store, monkeypatch)
    result = go(store, bible, literal(kind="topic", topics=("a",)), found=hits("D1", "D2"))
    assert calls == [description("D1")]  # the second query is refused by the question's allowance
    assert result.notes.count("routes: budget of 1 store queries reached") == 1
    assert thinking_gather.ROUTE_STORE_QUERIES == 1
    assert "Zam" not in labels(result)


def test_the_description_query_counts_in_the_allowance_and_the_part_budget(store, bible, monkeypatch):
    monkeypatch.setattr(thinking_gather, "GATHER_ROUTE_PART_QUERIES", 1)
    calls = watch(store, monkeypatch)
    result = go(store, bible, literal(kind="topic", topics=("a",)), found=hits("D1", "D2"))
    assert calls == [description("D1")]
    assert any("route queries of L1" in n for n in result.notes)


def test_the_fixed_budget_is_shared_and_literal_parts_keep_their_floor(store, bible):
    plan = (
        literal("L1", kind="topic", topics=("a",)),
        literal("L2", kind="topic", topics=("b",)),
        theme("T1", phrases=("verso numero",)),
        theme("T2", phrases=("valle",)),
        theme("T3", phrases=("verso",)),
    )
    result = go(store, bible, *plan, found=hits("D1", "D2"))
    assert len([v for v in result.verses if v.model]) <= thinking_gather.GATHER_PLAN_VERSES == 40
    assert len([f for f in result.facts if f.model]) <= thinking_gather.GATHER_PLAN_FACTS == 12
    assert len(owned(result, "L1")) + len(owned(result, "L2")) >= thinking_gather.GATHER_LITERAL_VERSES == 20
    literal_facts = [f for f in result.facts if f.model and any("for L1:" in r or "for L2:" in r for r in f.routes)]
    assert len(literal_facts) >= thinking_gather.GATHER_LITERAL_FACTS == 6 or len(literal_facts) == len(
        {f.label for f in literal_facts}
    )
    assert len(literal_facts) >= 2


# --- what runs nothing


def test_a_theme_runs_nothing(store, bible, monkeypatch):
    calls = watch(store, monkeypatch)
    result = go(store, bible, literal(kind="topic"), theme(topics=("a",)))
    assert not calls
    assert not any(n.startswith("description") for n in result.notes)


def test_the_fallback_plan_and_a_kindless_part_run_nothing(store, bible, monkeypatch):
    calls = watch(store, monkeypatch)
    fake = FakeRetriever(hits("D1"))
    gather(
        pivots(), gather_session(store, bible, fake), fake, question="Zed", understanding=fallback_plan("Zed", "json")
    )
    go(store, bible, literal(kind="", topics=("a",)))
    assert not calls


def test_an_unresolvable_description_gives_no_seed_and_no_error(store, bible, monkeypatch):
    calls = watch(store, monkeypatch)
    for found in (hits("D5"), hits("Nope")):  # described node absent from the graph; description not in the graph
        result = go(store, bible, literal(kind="topic", topics=("a",)), found=found)
        assert not [f for f in result.facts if f.model and any("description" in r for r in f.routes)]
        assert not any("failed" in n or "error" in n for n in result.notes)
    assert len(calls) == 2


def test_two_runs_give_the_same_evidence(store, bible):
    first = go(store, bible, literal(kind="topic", topics=("a",)), found=hits("D1", "D2"))
    second = go(store, bible, literal(kind="topic", topics=("a",)), found=hits("D1", "D2"))
    assert first == second


# --- round 1 review


def test_the_only_cap_of_kept_hits_is_the_one_constant(store, bible, monkeypatch):
    assert thinking_gather.GATHER_DESCRIPTION_HITS == 2
    assert not hasattr(thinking_gather, "ROUTE_DESCRIPTION_QUERIES")  # one cap, not two that say the same
    calls = watch(store, monkeypatch)
    go(store, bible, literal(kind="topic", topics=("a",)), found=hits("D1", "D2", "D3", "D4"))
    assert len(calls) == 2
    monkeypatch.setattr(thinking_gather, "GATHER_DESCRIPTION_HITS", 3)
    calls.clear()
    go(store, bible, literal(kind="topic", topics=("a",)), found=hits("D1", "D2", "D3", "D4"))
    assert len(calls) == 3  # the constant alone binds


def walk(value):
    """Every string inside a nested structure of dicts, lists, tuples, sets, dataclasses and named tuples."""
    import dataclasses

    if isinstance(value, str):
        yield value
    elif dataclasses.is_dataclass(value) and not isinstance(value, type):
        for field in dataclasses.fields(value):
            yield from walk(getattr(value, field.name))
    elif isinstance(value, dict):
        for key, item in value.items():
            yield from walk(key)
            yield from walk(item)
    elif isinstance(value, (list, tuple, set, frozenset)):
        for item in value:
            yield from walk(item)
    elif hasattr(value, "__dict__"):
        yield from walk(vars(value))


def test_the_shared_semantic_answer_holds_no_description_text(store, bible, monkeypatch):
    seen = []
    original = thinking_gather._Gather.run

    def capture(self):
        seen.append(self)
        return original(self)

    monkeypatch.setattr(thinking_gather._Gather, "run", capture)
    result = go(store, bible, literal(kind="topic", topics=("a",)), theme("T1", topics=("b",)))
    assert seen and seen[0].answers  # the semantic answers are held for the parts that repeat a call
    semantic = [a for (tool, _), a in seen[0].answers.items() if tool == "semantic_search"]
    assert semantic and any("AiDescription" in a for a in semantic)  # the class is there, as its IRIs only
    assert not any(SECRET in text for text in walk(semantic))
    held = {
        k: v for k, v in vars(seen[0]).items() if k not in ("retriever", "session")
    }  # the fake retriever owns the text
    assert not any(SECRET in text for text in walk(held))
    assert not any(SECRET in text for text in walk(result))


def test_a_place_described_in_a_part_of_another_kind_runs_the_passages_route_too(store, bible, monkeypatch):
    spy = Spy(store, monkeypatch)
    result = go(store, bible, literal(kind="topic", topics=("ciudad",)), found=hits("D3"))
    assert ("claims_from", f"{ID}place/Salem") in spy.of("hasForm")
    assert any("for L1: passages" in r for v in result.verses for r in v.routes)
