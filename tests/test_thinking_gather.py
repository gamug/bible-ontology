"""TASK-143: the gather and the selection of the thinking agent over invented data and a fake retriever (offline)."""

import ast
import hashlib
import json
from pathlib import Path

import pytest
import rdflib
from test_navigator_tools import HITS, ID, ONTOLOGY, PRE, FakeRetriever

from bible_ontology import graph_store, thinking_gather
from bible_ontology.bible_text import load_bible
from bible_ontology.grag_agent import BO_NS
from bible_ontology.graph_store import GraphStore
from bible_ontology.retrieval_search import Hit
from bible_ontology.thinking_gather import GatherResult, Pivots, gather, gather_session
from bible_ontology.thinking_understand import Understanding

FORM_PRE = f"@prefix form: <{ID}form/> .\n"


def claim(name: str, subject: str, predicate: str, target: str, extra: str = "") -> str:
    backed = f" ; bo:backedBy {target}" if target.startswith("passage:") else ""
    return (
        f"id:{name} a bo:Claim ; bo:claimSubject {subject} ; bo:claimPredicate bo:{predicate} ; "
        f"bo:claimObject {target}{backed}{extra} ."
    )


def full_ttl() -> str:
    """The invented graph: names with Spanish forms, topics of two sources, cross-references."""
    head = [
        'person:Moses a bo:Person ; bo:labelEn "Moses" ; bo:parentOf person:Aaron .',
        'person:Aaron a bo:Person ; bo:labelEn "Aaron" .',
        'person:Zipporah a bo:Person ; bo:labelEn "Zipporah" .',
        'topic:IMMORTAL a bo:Topic ; rdfs:label "Immortal soul" .',
        'topic:LIFE a bo:Topic ; rdfs:label "Life" .',
        'topic:SEALED a bo:Topic ; rdfs:label "The sealing" ; bo:parentTopic topic:LIFE .',
        'searchtopic:Tag a bo:SearchTopic ; rdfs:label "a user tag" .',
        'source:nave a bo:Source ; bo:sourceName "Nave" ; bo:licence "Public domain" ; bo:attribution "Nave" .',
        'source:ob a bo:Source ; bo:sourceName "OpenBible" ; bo:licence "CC-BY" ; bo:attribution "OpenBible" .',
    ]
    lines = [
        passage_line("GEN.1.3", 1001003),
        passage_line("GEN.2.1", 1002001),
        *[passage_line(f"GEN.9.{n}", 1009000 + n) for n in range(1, 6)],
        passage_line("MAT.1.2", 40001002),
        passage_line("MAT.1.3", 40001003),
        passage_line("MAT.1.4", 40001004),
        passage_line("JHN.3.16", 43003016),
        # three name forms: Moses in all 5 hit verses, Aaron in 1, Zipporah in 2
        "form:Moises a bo:NameForm .",
        "form:Aaron a bo:NameForm .",
        "form:Sefora a bo:NameForm .",
        claim("h1", "person:Moses", "hasForm", "form:Moises"),
        claim("h2", "person:Aaron", "hasForm", "form:Aaron"),
        claim("h3", "person:Zipporah", "hasForm", "form:Sefora"),
        *[claim(f"o{n}", "form:Moises", "occursIn", f"passage:GEN.9.{n}") for n in range(1, 6)],
        claim("oa", "form:Aaron", "occursIn", "passage:GEN.9.1"),
        claim("oz1", "form:Sefora", "occursIn", "passage:GEN.9.2"),
        claim("oz2", "form:Sefora", "occursIn", "passage:GEN.9.3"),
        # topics of two sources on the number verse; the topic also cites another verse
        claim("t1", "topic:SEALED", "topicPassage", "passage:GEN.1.3", " ; bo:source source:nave ; bo:votes 4"),
        claim("t2", "topic:SEALED", "topicPassage", "passage:GEN.2.1", " ; bo:source source:nave ; bo:votes 3"),
        claim("t3", "searchtopic:Tag", "relevantTo", "passage:GEN.1.3", " ; bo:source source:ob ; bo:score 50"),
        # the semantic topic and its passages
        claim("i1", "topic:IMMORTAL", "topicPassage", "passage:MAT.1.2", " ; bo:source source:nave ; bo:votes 9"),
        claim("i2", "topic:IMMORTAL", "topicPassage", "passage:GEN.9.5", " ; bo:source source:nave ; bo:votes 1"),
        # cross-reference from the number verse
        claim("x1", "passage:GEN.1.3", "crossReference", "passage:MAT.1.4", " ; bo:votes 20"),
        claim("x2", "passage:GEN.1.3", "crossReference", "passage:MAT.1.3", " ; bo:votes 2"),
    ]
    return PRE + FORM_PRE + "\n".join(head + lines) + "\n"


def passage_line(name: str, ordinal: int) -> str:
    return f'passage:{name} a bo:Passage ; bo:fromOrdinal "{ordinal}"^^xsd:integer ; bo:toOrdinal "{ordinal}"^^xsd:integer .'


def csv_text() -> str:
    rows = [
        (1, "Génesis", 1, 1, 1, "Zorro azul canta en el valle"),
        (2, "Génesis", 1, 1, 2, "Luna roja duerme"),
        (3, "Génesis", 1, 1, 3, "Ciento cuarenta y cuatro mil lamparas"),
        (4, "Génesis", 1, 2, 1, "Rio largo y ancho"),
    ]
    number = 5
    for chapter in range(3, 9):
        for verse in range(1, 41):
            rows.append((number, "Génesis", 1, chapter, verse, f"Verso numero {chapter} {verse} de prueba"))
            number += 1
    for verse, text in enumerate(
        [
            "Moises hablo al pueblo",
            "Moises subio al monte con Sefora",
            "Moises bajo del monte con Sefora",
            "Moises miro el valle",
            "Moises descanso en paz",
        ],
        start=1,
    ):
        rows.append((number, "Génesis", 1, 9, verse, text))
        number += 1
    for verse, text in enumerate(
        ["Jesus hablo de la prueba", "otro verso sin nada", "Fuego eterno para los malos", "Cruz de madera"], 1
    ):
        rows.append((number, "Mateo", 40, 1, verse, text))
        number += 1
    rows.append((number, "Juan", 43, 3, 16, "Dios amo al mundo lunar"))
    head = "Verse ID,Book Name,Book Number,Chapter,Verse,Text\n"
    return head + "".join(f'{a},{b},{c},{d},{e},"{f}"\n' for a, b, c, d, e, f in rows)


@pytest.fixture
def store(tmp_path: Path):
    build = tmp_path / "build"
    (build / "alpha").mkdir(parents=True)
    shard = build / "alpha" / "all-0001.ttl"
    shard.write_text(full_ttl(), encoding="utf-8", newline="\n")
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


def pivots(**kwargs) -> Pivots:
    base = {"references": (), "numbers": (), "quotes": (), "names": (), "windows": (), "words": ()}
    return Pivots(**{**base, **kwargs})


def run(store, bible, found: Pivots, retriever="default", **kwargs) -> GatherResult:
    fake = FakeRetriever(HITS) if retriever == "default" else retriever
    session = gather_session(store, bible, fake)
    return gather(found, session, fake, **kwargs)


def refs(result: GatherResult) -> list[str]:
    return [v.reference for v in result.verses]


def calls(result: GatherResult, tool: str) -> int:
    return sum(1 for row in result.trace if row["tool"] == tool)


# --- the five kinds of pivot reach their invented verses


def test_a_number_reaches_its_verse_with_one_verse_of_context(store, bible):
    result = run(store, bible, pivots(numbers=("144.000",)))
    assert "GEN 1:3" in refs(result)
    assert "GEN 1:2" in refs(result)  # one verse before; GEN 1:4 does not exist
    assert result.verses[refs(result).index("GEN 1:3")].text == "Ciento cuarenta y cuatro mil lamparas"


def test_a_quoted_phrase_reaches_its_verse(store, bible):
    assert "MAT 1:3" in refs(run(store, bible, pivots(quotes=("fuego eterno",))))


def test_a_window_reaches_its_verse(store, bible):
    assert "MAT 1:2" in refs(run(store, bible, pivots(windows=("otro verso sin nada",))))


def test_a_name_reaches_its_verses(store, bible):
    found = refs(run(store, bible, pivots(names=("Moises",))))
    assert {"GEN 9:1", "GEN 9:3", "GEN 9:5"} <= set(found)


def test_a_reference_reaches_its_verse(store, bible):
    result = run(store, bible, pivots(references=((43003016, 43003016),)))
    assert refs(result) == ["JHN 3:16"]
    assert "reference" in result.verses[0].routes[0]


def test_a_word_with_many_hits_is_searched_again_in_the_new_testament(store, bible):
    found = refs(run(store, bible, pivots(words=("prueba",))))
    assert "MAT 1:1" in found  # only the split search from MAT on reaches it (the first 20 hits are in GEN)
    assert any(r.startswith("GEN 3:") for r in found)


# --- the bridge through the text


def test_a_spanish_name_is_bridged_to_its_person_only_above_the_share(store, bible):
    result = run(store, bible, pivots(names=("Moises",)))
    labels = {f.label: f for f in result.facts}
    assert "Moses" in labels and "likely" in labels["Moses"].marks
    assert any("5 of 5" in route for route in labels["Moses"].routes)
    assert "Aaron" not in labels  # 1 of 5 hits: under 2 hits
    assert "Zipporah" not in labels  # 2 of 5 hits: under half


def test_a_bridged_person_brings_family_links(store, bible):
    moses = next(f for f in run(store, bible, pivots(names=("Moises",))).facts if f.label == "Moses")
    assert "parentOf Aaron" in moses.links


# --- one pivot cannot take every slot


def test_a_pivot_with_many_hits_cannot_take_every_verse_slot(store, bible):
    fake = FakeRetriever(HITS)
    session = gather_session(store, bible, fake, max_verses=8)
    result = gather(pivots(words=("prueba",), numbers=("144.000",)), session, fake)
    found = refs(result)
    assert len(found) <= 8
    assert "GEN 1:3" in found  # the number pivot keeps its share
    assert sum(1 for r in found if r.startswith("GEN 3:")) < 8


# --- the retriever


def test_semantic_search_brings_an_invented_topic_seed_and_its_passages(store, bible):
    fake = FakeRetriever(HITS)
    session = gather_session(store, bible, fake)
    result = gather(pivots(), session, fake, question="alma inmortal")
    assert fake.calls and fake.calls[0][0] == "alma inmortal"
    assert "MAT 1:2" in refs(result)  # a passage of topic IMMORTAL, which only the semantic route finds
    assert any(f.label == "Immortal soul" for f in result.facts)


def test_the_retriever_descriptions_are_not_put_into_the_facts(store, bible):
    result = run(store, bible, pivots(), question="alma inmortal")
    text = repr(result.facts) + repr(result.notes)
    assert "A description of the immortal soul" not in text


def test_a_missing_retriever_gives_a_note_and_no_crash(store, bible):
    session = gather_session(store, bible, None)
    result = gather(pivots(numbers=("144.000",)), session, None, question="alma inmortal")
    assert any("semantic" in note for note in result.notes)
    assert "GEN 1:3" in refs(result)


def test_a_failing_retriever_gives_a_note_and_no_crash(store, bible):
    broken = FakeRetriever(error=RuntimeError("boom"))
    result = run(store, bible, pivots(numbers=("144.000",)), retriever=broken, question="alma")
    assert any("semantic" in note for note in result.notes)


# --- the other graph steps


def test_reverse_topics_come_per_source(store, bible):
    facts = {f.label: f for f in run(store, bible, pivots(numbers=("144.000",))).facts}
    assert facts["The sealing"].source == "Nave"
    assert facts["a user tag"].source == "OpenBible"
    assert facts["The sealing"].parent == "Life"


def test_a_reverse_topic_brings_its_other_passages(store, bible):
    assert "GEN 2:1" in refs(run(store, bible, pivots(numbers=("144.000",))))


def test_cross_references_bring_the_other_end_best_votes_first(store, bible):
    result = run(store, bible, pivots(numbers=("144.000",)))
    assert "MAT 1:4" in refs(result)
    verse = result.verses[refs(result).index("MAT 1:4")]
    assert any("cross" in route for route in verse.routes)


def test_lookup_name_finds_a_graph_name(store, bible):
    facts = [f.label for f in run(store, bible, pivots(names=("Zipporah",))).facts]
    assert "Zipporah" in facts


# --- budgets stop at their caps


@pytest.mark.parametrize(
    ("constant", "tool", "found"),
    [
        (
            "GATHER_SEARCH_CALLS",
            "search_text",
            pivots(words=("prueba", "verso"), names=("Moises",), numbers=("144.000",)),
        ),
        ("GATHER_LOOKUP_CALLS", "lookup_name", pivots(names=("Moises", "Zipporah"), words=("prueba", "verso"))),
        ("GATHER_SEMANTIC_CALLS", "semantic_search", pivots(quotes=("fuego eterno", "otro verso"))),
        ("GATHER_DESCRIBE_CALLS", "describe_node", pivots(names=("Moises", "Zipporah"))),
        ("GATHER_PASSAGE_CALLS", "node_passages", pivots(names=("Moises", "Zipporah"), numbers=("144.000",))),
        ("GATHER_CROSS_CALLS", "cross_references", pivots(numbers=("144.000",), names=("Moises",))),
        ("GATHER_READ_BUDGET", "read_verses", pivots(numbers=("144.000",), names=("Moises",), words=("prueba",))),
    ],
)
def test_every_tool_budget_stops_at_its_cap(store, bible, monkeypatch, constant, tool, found):
    monkeypatch.setattr(thinking_gather, "GATHER_ROUND2_CROSS_CALLS", 0)  # these caps are the caps of round 1
    unlimited = run(store, bible, found, question="alma inmortal")
    assert calls(unlimited, tool) > 1, f"the fixture does not exercise {tool}"
    monkeypatch.setattr(thinking_gather, constant, 1)
    limited = run(store, bible, found, question="alma inmortal")
    assert calls(limited, tool) == 1
    assert any(constant.removeprefix("GATHER_").split("_")[0].lower() in note for note in limited.notes)


def test_the_bridge_stops_at_its_store_query_cap(store, bible, monkeypatch):
    monkeypatch.setattr(thinking_gather, "GATHER_ROUND2_PRECISE", 0)  # round 2 asks the store too
    monkeypatch.setattr(thinking_gather, "GATHER_BRIDGE_QUERIES", 3)
    monkeypatch.setattr(thinking_gather, "GATHER_REVERSE_VERSES", 0)
    count = []
    original = store.claims_to_range
    monkeypatch.setattr(store, "claims_to_range", lambda *a, **k: count.append(1) or original(*a, **k))
    result = run(store, bible, pivots(names=("Moises",)))
    assert len(count) == 3
    assert any("bridge" in note for note in result.notes)


def test_the_reverse_topics_stop_at_their_verse_cap(store, bible, monkeypatch):
    monkeypatch.setattr(thinking_gather, "GATHER_ROUND2_PRECISE", 0)
    monkeypatch.setattr(thinking_gather, "GATHER_REVERSE_VERSES", 1)
    monkeypatch.setattr(thinking_gather, "GATHER_BRIDGE_QUERIES", 0)
    count = []
    original = store.claims_to_range
    monkeypatch.setattr(store, "claims_to_range", lambda *a, **k: count.append(1) or original(*a, **k))
    run(store, bible, pivots(names=("Moises",)))
    assert len(count) == 2  # one verse, two sources


def test_the_seeds_are_kept_at_their_cap(store, bible, monkeypatch):
    monkeypatch.setattr(thinking_gather, "GATHER_MAX_SEEDS", 1)
    monkeypatch.setattr(thinking_gather, "GATHER_SEMANTIC_SEEDS", 0)
    result = run(store, bible, pivots(names=("Moises", "Zipporah")), question="alma")
    assert calls(result, "node_passages") <= 1


def test_the_verse_cap_holds(store, bible):
    fake = FakeRetriever(HITS)
    session = gather_session(store, bible, fake, max_verses=5)
    result = gather(pivots(words=("prueba",)), session, fake)
    assert len(result.verses) <= 5
    assert session.verses_read <= 5


def test_the_fact_cap_holds(store, bible, monkeypatch):
    monkeypatch.setattr(thinking_gather, "GATHER_MAX_FACTS", 1)
    assert len(run(store, bible, pivots(names=("Moises",), numbers=("144.000",))).facts) == 1


def test_the_session_has_the_gather_budget_and_the_navigator_does_not_change(store, bible):
    from bible_ontology import navigator_tools

    session = gather_session(store, bible, None)
    assert session.max_calls == 273 and session.max_verses == 180  # 250 before the model pivots (TASK-155, 158)
    assert navigator_tools.Session(store, bible, None).max_calls == navigator_tools.MAX_CALLS == 14


# --- determinism, privacy, shape


def test_two_runs_give_the_same_evidence(store, bible):
    found = pivots(numbers=("144.000",), names=("Moises",), words=("prueba",), references=((43003016, 43003016),))
    first = run(store, bible, found, question="alma inmortal")
    second = run(store, bible, found, question="alma inmortal")
    assert first == second
    assert first.verses and first.facts


def test_an_empty_pivot_set_gives_an_empty_result(store, bible):
    result = run(store, bible, pivots(), retriever=None)
    assert result.verses == () and result.facts == ()


def test_the_verse_text_is_not_in_the_representation(store, bible):
    result = run(store, bible, pivots(numbers=("144.000",)))
    assert "lamparas" not in repr(result)


def test_the_result_is_frozen(store, bible):
    result = run(store, bible, pivots(numbers=("144.000",)))
    with pytest.raises(AttributeError):
        result.notes = ()  # type: ignore[misc]


def test_the_module_imports_no_network_and_no_strands():
    tree = ast.parse(Path(thinking_gather.__file__).read_text(encoding="utf-8"))
    names = {
        (node.module or "") if isinstance(node, ast.ImportFrom) else alias.name
        for node in ast.walk(tree)
        if isinstance(node, (ast.Import, ast.ImportFrom))
        for alias in (getattr(node, "names", None) or [None])
    }
    names |= {a.name for node in ast.walk(tree) if isinstance(node, ast.Import) for a in node.names}
    banned = ("urllib", "socket", "http", "requests", "strands", "ssl")
    assert not [n for n in names if n and n.split(".")[0] in banned]


def test_claims_to_node_finds_the_claims_that_point_at_a_node(store):
    claims = store.claims_to_node(f"{ID}form/Moises", [BO_NS + "hasForm"])
    assert [c.subject for c in claims] == [f"{ID}person/Moses"]
    assert store.claims_to_node(f"{ID}form/Nobody", [BO_NS + "hasForm"]) == []
    assert store.claims_to_node(f"{ID}form/Moises", []) == []


# --- review 1


def test_seeds_beyond_the_cap_make_no_fact_chunk(store, bible, monkeypatch):
    monkeypatch.setattr(thinking_gather, "GATHER_MAX_SEEDS", 1)
    monkeypatch.setattr(thinking_gather, "GATHER_RESERVE_REVERSE", 0)
    monkeypatch.setattr(thinking_gather, "GATHER_RESERVE_SEMANTIC", 0)
    labels = {f.label for f in run(store, bible, pivots(names=("Moises", "Zipporah"))).facts}
    assert "Moses" in labels and "Zipporah" not in labels


def test_the_share_is_not_the_whole_cap(store, bible):
    fake = FakeRetriever(HITS)
    session = gather_session(store, bible, fake, max_verses=8)
    result = gather(pivots(names=("Verso",), numbers=("144.000",)), session, fake)
    found = refs(result)
    assert "GEN 1:3" in found  # the pivot sorted first (many hits) cannot fill all 8 slots
    assert sum(1 for r in found if r.startswith("GEN 3:")) <= 7


def test_a_verse_already_chosen_does_not_use_up_the_share_of_another_pivot(store, bible):
    session = gather_session(store, bible, None, max_verses=2)
    result = gather(pivots(quotes=("subio al monte",), words=("sefora",)), session, None)
    assert refs(result) == ["GEN 9:2", "GEN 9:3"]  # GEN 9:2 is shared; the word's own second verse still fits


def test_the_selection_fills_the_cap_exactly(store, bible):
    fake = FakeRetriever(HITS)
    session = gather_session(store, bible, fake, max_verses=8)
    result = gather(pivots(words=("prueba",)), session, fake)
    assert len(result.verses) == 8 and session.verses_read == 8


def test_context_stays_inside_the_chapter(store, bible):
    def context(found):
        return {v.reference for v in run(store, bible, found).verses if v.context}

    assert context(pivots(quotes=("lamparas",))) == {"GEN 1:2"}  # last verse of chapter 1: GEN 2:1 is no context
    assert context(pivots(quotes=("ancho",))) == set()  # first verse of chapter 2: no verse before, GEN 1:3 no context
    assert context(pivots(quotes=("zorro azul",))) == {"GEN 1:2"}  # first verse of the book


# --- review 2


def test_names_cannot_starve_the_semantic_and_reverse_seeds(store, bible, monkeypatch):
    monkeypatch.setattr(thinking_gather, "GATHER_MAX_SEEDS", 4)
    monkeypatch.setattr(thinking_gather, "GATHER_RESERVE_REVERSE", 1)
    monkeypatch.setattr(thinking_gather, "GATHER_RESERVE_SEMANTIC", 1)
    found = pivots(names=("Aaron", "Zipporah", "Life", "Tag"), numbers=("144.000",))
    result = run(store, bible, found, question="alma inmortal")
    labels = {f.label for f in result.facts}
    assert "Immortal soul" in labels  # a semantic seed
    sealed = next(v for v in result.verses if v.reference == "GEN 2:1")
    assert "passage of The sealing" in sealed.routes  # a reverse-topic seed reached node_passages
    assert len([f for f in result.facts if any("name lookup" in r for r in f.routes)]) <= 2


def test_the_strong_pivots_get_the_cross_reference_calls(store, bible, monkeypatch):
    monkeypatch.setattr(thinking_gather, "GATHER_ROUND2_CROSS_CALLS", 0)
    names = ("Zorro", "Luna", "Rio", "Subio", "Bajo", "Miro", "Descanso", "Fuego", "Cruz", "Moises", "Otro")
    result = run(store, bible, pivots(names=names, numbers=("144.000",)))
    asked = [row["arguments"]["reference"] for row in result.trace if row["tool"] == "cross_references"]
    assert len(asked) == 8 and "GEN 1:3" in asked  # the number outranks eleven names, not just sorts after them


def test_the_bridge_budget_is_split_per_pivot(store, bible, monkeypatch):
    monkeypatch.setattr(thinking_gather, "GATHER_ROUND2_PRECISE", 0)
    monkeypatch.setattr(thinking_gather, "GATHER_BRIDGE_QUERIES", 8)
    monkeypatch.setattr(thinking_gather, "GATHER_REVERSE_VERSES", 0)
    count = []
    for name in ("claims_to_range", "claims_to_node"):
        original = getattr(store, name)
        monkeypatch.setattr(store, name, lambda *a, _o=original, **k: count.append(1) or _o(*a, **k))
    result = run(store, bible, pivots(names=("Moises", "Sefora")))
    assert len(count) <= 8  # the whole bridge, not 8 for each pivot
    zipporah = next(f for f in result.facts if f.label == "Zipporah")
    assert any("Sefora" in route for route in zipporah.routes)


def test_forms_are_visited_most_frequent_first(store, bible, monkeypatch):
    monkeypatch.setattr(thinking_gather, "GATHER_BRIDGE_QUERIES", 6)  # 5 verses, then one form query
    labels = {f.label for f in run(store, bible, pivots(names=("Moises",))).facts}
    assert "Moses" in labels  # Moises occurs in 5 verses; the form with 1 occurrence (Aaron) comes after


def test_facts_beyond_the_cap_are_not_created(store, bible, monkeypatch):
    monkeypatch.setattr(thinking_gather, "GATHER_MAX_FACTS", 1)
    session = gather_session(store, bible, None)
    worker = thinking_gather._Gather(pivots(names=("Moises",), numbers=("144.000",)), session, None, "")
    worker.run()
    assert len(worker.facts) == 1


def test_a_failing_store_gives_a_note_and_no_crash(store, bible, monkeypatch):
    import sqlite3

    def broken(*args, **kwargs):
        raise sqlite3.OperationalError("boom")

    monkeypatch.setattr(store, "claims_to_range", broken)
    monkeypatch.setattr(store, "claims_to_node", broken)
    result = run(store, bible, pivots(names=("Moises",), numbers=("144.000",)))
    assert any("claims_to_range" in note for note in result.notes)
    assert "GEN 1:3" in refs(result)


# --- TASK-149: the read budget equals the verse cap and the reads follow the selection


def many_runs(count: int) -> tuple[tuple[int, int], ...]:
    """Single-verse references four verses apart in GEN 3 to 8, so no two of them join into one run."""
    found = [(1_000_000 + chapter * 1000 + verse,) * 2 for chapter in range(3, 9) for verse in range(2, 40, 4)]
    return tuple(found[:count])


def test_more_chosen_runs_than_the_old_read_budget_keep_every_chosen_verse(store, bible, monkeypatch):
    monkeypatch.setattr(thinking_gather, "GATHER_CONTEXT", 0)
    references = many_runs(50)
    result = run(store, bible, pivots(references=references))
    assert calls(result, "read_verses") == 50  # the old budget stopped at 40
    assert {v.ordinal for v in result.verses} == {first for first, _ in references}
    assert not any("read_verses" in note for note in result.notes)


def test_the_read_budget_equals_the_verse_cap_and_the_session_holds_every_read():
    assert thinking_gather.GATHER_READ_BUDGET == thinking_gather.GATHER_TOTAL_VERSES == 180
    assert not hasattr(thinking_gather, "GATHER_READ_CALLS")
    other = (
        thinking_gather.GATHER_SEARCH_CALLS
        + thinking_gather.GATHER_LOOKUP_CALLS
        + thinking_gather.GATHER_SEMANTIC_CALLS
        + thinking_gather.GATHER_DESCRIBE_CALLS
        + thinking_gather.GATHER_PASSAGE_CALLS
        + thinking_gather.GATHER_CROSS_CALLS
    )
    assert other == 49
    round_two = (
        thinking_gather.GATHER_ROUND2_SEMANTIC_CALLS
        + thinking_gather.GATHER_ROUND2_SEEDS
        + thinking_gather.GATHER_ROUND2_CROSS_CALLS
    )
    assert round_two == 21
    assert thinking_gather.GATHER_MODEL_CALLS == 23  # TASK-158: the model phase, on top of the old 250
    assert (
        thinking_gather.GATHER_MAX_CALLS
        == other + round_two + thinking_gather.GATHER_READ_BUDGET + thinking_gather.GATHER_MODEL_CALLS
        == 273
    )


def test_the_runs_are_read_in_selection_order_and_the_evidence_stays_in_bible_order(store, bible):
    # the quote pivot sorts before the reference pivot, so its verse (MAT, later in the Bible) is selected first
    result = run(store, bible, pivots(quotes=("fuego eterno",), references=((1009001, 1009001),)), retriever=None)
    read = [row["arguments"]["reference"] for row in result.trace if row["tool"] == "read_verses"]
    assert read[0].startswith("MAT") and read[-1].startswith("GEN 9:1")
    assert [v.ordinal for v in result.verses] == sorted(v.ordinal for v in result.verses)
    assert refs(result)[-3:] == ["MAT 1:2", "MAT 1:3", "MAT 1:4"]  # consecutive verses stay together


def test_a_lost_read_does_not_stop_the_later_reads(store, bible, monkeypatch):
    monkeypatch.setattr(thinking_gather, "GATHER_CONTEXT", 0)
    monkeypatch.setattr(thinking_gather, "GATHER_READ_BUDGET", 2)
    result = run(store, bible, pivots(references=many_runs(4)))
    assert calls(result, "read_verses") == 2
    assert any("read" in note for note in result.notes)


# --- TASK-150: round 2 of the gather (design section 14.3 to 14.4a); each route reaches a verse only it can reach

R2_TTL = """
topic:ETERNAL a bo:Topic ; rdfs:label "Eternal soul" .
topic:ETERNAL2 a bo:Topic ; rdfs:label "Second eternal" .
topic:FIVE a bo:Topic ; rdfs:label "Five verse topic" .
topic:WIDE a bo:Topic ; rdfs:label "Wide topic" .
topic:CONFIRM a bo:Topic ; rdfs:label "Confirming topic" .
{lines}
"""


def r2_ttl() -> str:
    lines = [
        passage_line("GEN.10.3", 1010003),
        passage_line("GEN.10.4", 1010004),
        passage_line("GEN.10.10", 1010010),
        passage_line("GEN.12.5", 1012005),
        passage_line("GEN.12.8", 1012008),
        'passage:GEN.11.1-5 a bo:Passage ; bo:fromOrdinal "1011001"^^xsd:integer ; bo:toOrdinal "1011005"^^xsd:integer .',
        'passage:GEN.11.1-12 a bo:Passage ; bo:fromOrdinal "1011001"^^xsd:integer ; bo:toOrdinal "1011012"^^xsd:integer .',
        claim("e1", "topic:ETERNAL", "topicPassage", "passage:GEN.10.3", " ; bo:source source:nave ; bo:votes 4"),
        claim("e2", "topic:ETERNAL2", "topicPassage", "passage:GEN.10.4", " ; bo:source source:nave ; bo:votes 4"),
        claim("r1", "passage:GEN.10.10", "crossReference", "passage:GEN.12.5", " ; bo:votes 25"),
        claim("r2", "passage:GEN.12.8", "crossReference", "passage:GEN.12.5", " ; bo:votes 25"),
        claim("f1", "topic:FIVE", "topicPassage", "passage:GEN.11.1-5", " ; bo:source source:nave ; bo:votes 2"),
        claim("f2", "topic:WIDE", "topicPassage", "passage:GEN.11.1-12", " ; bo:source source:nave ; bo:votes 9"),
        claim("c1", "topic:CONFIRM", "topicPassage", "passage:GEN.12.8", " ; bo:source source:nave ; bo:votes 3"),
    ]
    return R2_TTL.format(lines="\n".join(lines))


def r2_csv() -> str:
    rows = [
        (1010001, "Aurora callada"),
        (1010002, "Marea tranquila"),
        (1010003, "Zafiro del olvido"),
        (1010004, "Ceniza fria"),
        (1010010, "Un relampago cruzo"),
        (1010020, "Otro relampago brilla"),
        (1010030, "Tercer relampago cae"),
        *[(1011000 + n, f"Llanura {n} sin nombre") for n in range(1, 15)],
        (1012002, "Cae granizo"),
        (1012005, "Piedra quieta"),
        (1012008, "Otro granizo cae"),
    ]
    rows = [(o, t) if o != 1011003 else (o, "Cae lluvia de ceniza sobre el campo") for o, t in rows]
    lines = [f'{o},"Génesis",1,{o // 1000 % 1000},{o % 1000},"{t}"' for o, t in rows]
    return csv_text() + "\n".join(lines) + "\n"


@pytest.fixture
def store2(tmp_path: Path):
    build = tmp_path / "build2"
    (build / "alpha").mkdir(parents=True)
    shard = build / "alpha" / "all-0001.ttl"
    shard.write_text(full_ttl() + r2_ttl(), encoding="utf-8", newline="\n")
    digest = hashlib.sha256(shard.read_bytes()).hexdigest()
    entry = {"rdflib": rdflib.__version__, "sha256": digest, "triples": 1}
    (build / "alpha.triples.json").write_text(json.dumps({shard.name: entry}), encoding="utf-8")
    (build / "alpha.done").write_text("done", encoding="utf-8")
    ontology = tmp_path / "ontology2"
    ontology.mkdir()
    (ontology / "edges.ttl").write_text(ONTOLOGY, encoding="utf-8")
    db = tmp_path / "index2.sqlite"
    graph_store.build_index(build, db, ontology, progress=False)
    opened = GraphStore(db)
    yield opened
    opened.close()


@pytest.fixture
def bible2(tmp_path: Path):
    path = tmp_path / "bible2.csv"
    path.write_text(r2_csv(), encoding="utf-8")
    return load_bible(path)


class WindowRetriever:
    """Rows only for the zero-hit window texts, so only round 2 can use them."""

    def __init__(self, rows: dict[str, dict] | None = None) -> None:
        self.rows = rows if rows is not None else {"alma eterna": {"topic": [Hit(0.9, "e", ID + "topic/ETERNAL", "x")]}}
        self.calls: list[str] = []

    def search(self, question, top=3):
        self.calls.append(question)
        return self.rows.get(question, {})


def round_one_only(monkeypatch) -> None:
    monkeypatch.setattr(thinking_gather, "GATHER_REVERSE_VERSES", 0)
    monkeypatch.setattr(thinking_gather, "GATHER_BRIDGE_QUERIES", 0)


def two(store, bible, found, monkeypatch, *, round_two: bool = True, retriever=None, **kwargs):
    """The gather with round 2 as it is, or with its verse slots at zero (round 1 alone)."""
    if not round_two:
        with monkeypatch.context() as inner:
            inner.setattr(thinking_gather, "GATHER_ROUND2_VERSES", 0)
            return run(store, bible, found, retriever=retriever, **kwargs)
    return run(store, bible, found, retriever=retriever, **kwargs)


def the_verse(result: GatherResult, reference: str):
    return next(v for v in result.verses if v.reference == reference)


def test_a_zero_hit_window_reaches_a_topic_only_through_the_semantic_search(store2, bible2, monkeypatch):
    found = pivots(windows=("alma eterna",))
    retriever = WindowRetriever()
    assert "GEN 10:3" not in refs(two(store2, bible2, found, monkeypatch, round_two=False, retriever=retriever))
    result = two(store2, bible2, found, monkeypatch, retriever=WindowRetriever())
    added = the_verse(result, "GEN 10:3")
    assert added.round_two and added.routes[0].startswith("round 2")
    assert any(f.label == "Eternal soul" and f.routes[0].startswith("round 2") for f in result.facts)


def test_a_window_that_has_a_hit_is_not_searched_semantically(store2, bible2, monkeypatch):
    retriever = WindowRetriever({})
    two(store2, bible2, pivots(windows=("Aurora callada",)), monkeypatch, retriever=retriever)
    assert retriever.calls == []  # it has a hit (GEN 11:4); only zero-hit windows go to round 2


def test_a_cross_reference_of_a_precise_hit_reaches_its_target(store2, bible2, monkeypatch):
    monkeypatch.setattr(thinking_gather, "GATHER_CROSS_CALLS", 0)  # round 1 follows none
    found = pivots(words=("relampago",))
    assert "GEN 12:5" not in refs(two(store2, bible2, found, monkeypatch, round_two=False))
    result = two(store2, bible2, found, monkeypatch)
    target = the_verse(result, "GEN 12:5")
    assert target.round_two and target.routes[0] == "round 2 cross-reference of GEN 10:10 (25 votes)"


def test_a_cross_reference_followed_in_round_one_is_not_asked_again(store2, bible2, monkeypatch):
    result = two(store2, bible2, pivots(words=("relampago",)), monkeypatch)
    asked = [row["arguments"]["reference"] for row in result.trace if row["tool"] == "cross_references"]
    assert len(asked) == len(set(asked)) == 3  # round 1 followed the three hits; round 2 asked none of them again
    assert "GEN 12:5" in refs(result)  # round 1 reached it with half the votes


def test_a_five_verse_passage_that_encloses_a_one_verse_hit_is_read_whole(store2, bible2, monkeypatch):
    round_one_only(monkeypatch)
    found = pivots(quotes=("lluvia de ceniza",))
    base = refs(two(store2, bible2, found, monkeypatch, round_two=False))
    assert "GEN 11:1" not in base and "GEN 11:5" not in base
    result = two(store2, bible2, found, monkeypatch)
    assert refs(result) == [f"GEN 11:{n}" for n in range(1, 6)]  # Bible order, though round 2 read 1 and 5 last
    assert the_verse(result, "GEN 11:1").round_two and not the_verse(result, "GEN 11:3").round_two
    assert the_verse(result, "GEN 11:5").routes[0].startswith("round 2 passage of Five verse topic")


def test_a_passage_of_more_than_ten_verses_is_not_taken(store2, bible2, monkeypatch):
    round_one_only(monkeypatch)
    result = two(store2, bible2, pivots(quotes=("lluvia de ceniza",)), monkeypatch)
    assert "GEN 11:8" not in refs(result) and "GEN 11:12" not in refs(result)
    assert "Wide topic" not in {f.label for f in result.facts}
    monkeypatch.setattr(thinking_gather, "GATHER_ENCLOSING_MAX", 4)
    narrow = run(store2, bible2, pivots(quotes=("lluvia de ceniza",)), retriever=None)
    assert "GEN 11:1" not in refs(narrow)


def promoted(monkeypatch):
    round_one_only(monkeypatch)
    monkeypatch.setattr(thinking_gather, "GATHER_CROSS_CALLS", 0)
    monkeypatch.setattr(thinking_gather, "GATHER_MAX_VERSES", 2)
    monkeypatch.setattr(thinking_gather, "GATHER_CONTEXT", 0)
    return pivots(references=((1012005, 1012005),), words=("granizo",))


def test_a_weak_round_one_hit_that_lost_its_slot_is_promoted_by_a_topic(store2, bible2, monkeypatch):
    found = promoted(monkeypatch)
    base = two(store2, bible2, found, monkeypatch, round_two=False)
    assert refs(base) == ["GEN 12:2", "GEN 12:5"]  # the word's best verse and the reference; GEN 12:8 lost
    result = two(store2, bible2, found, monkeypatch)
    verse = the_verse(result, "GEN 12:8")
    assert verse.round_two and verse.routes[0].startswith("round 2 passage of Confirming topic")
    assert "text search of word granizo" in verse.routes  # the round 1 route counts too


def test_round_two_keeps_every_round_one_verse_and_fact(store2, bible2, monkeypatch):
    round_one_only(monkeypatch)
    found = pivots(quotes=("lluvia de ceniza",), numbers=("144.000",), names=("Moises",))
    base = two(store2, bible2, found, monkeypatch, round_two=False)
    full = two(store2, bible2, found, monkeypatch)
    assert set(base.verses) <= set(full.verses) and len(full.verses) > len(base.verses)
    assert [f.label for f in base.facts] == [f.label for f in full.facts][: len(base.facts)]
    assert all(not v.round_two for v in base.verses)


def test_the_evidence_is_in_bible_order_whatever_the_read_order(store2, bible2, monkeypatch):
    round_one_only(monkeypatch)
    result = two(store2, bible2, pivots(quotes=("lluvia de ceniza",), words=("relampago",)), monkeypatch)
    ordinals = [v.ordinal for v in result.verses]
    assert ordinals == sorted(ordinals)
    read = [row["arguments"]["reference"] for row in result.trace if row["tool"] == "read_verses"]
    assert read[-1] in {v.reference for v in result.verses if v.round_two}  # read last, yet placed by Bible order


def test_two_runs_give_the_same_evidence_with_round_two(store2, bible2, monkeypatch):
    found = pivots(windows=("alma eterna",), words=("relampago",), quotes=("lluvia de ceniza",))
    first = run(store2, bible2, found, retriever=WindowRetriever())
    second = run(store2, bible2, found, retriever=WindowRetriever())
    assert first == second and first.round_two == second.round_two


def row_two(result: GatherResult) -> dict:
    return dict(result.round_two)


def test_the_stage_row_of_round_two_counts_calls_seeds_hits_and_verses(store2, bible2, monkeypatch):
    found = pivots(windows=("alma eterna",), words=("relampago",))
    result = run(store2, bible2, found, retriever=WindowRetriever())
    counts = row_two(result)
    assert counts["semantic_search"] == 1 and counts["node_passages"] == 1
    assert counts["new_seeds"] == 1 and counts["precise_hits"] == 3 and counts["verses_added"] >= 1
    assert "text" not in repr(result.round_two)


@pytest.mark.parametrize(
    ("constant", "found", "tool", "rows"),
    [
        ("GATHER_ROUND2_SEMANTIC_CALLS", pivots(windows=("alma eterna", "otra eterna")), "semantic_search", "two"),
        ("GATHER_ROUND2_SEEDS", pivots(windows=("alma eterna",)), "node_passages", "two"),
        ("GATHER_ROUND2_CROSS_CALLS", pivots(words=("relampago",)), "cross_references", "none"),
        ("GATHER_ROUND2_PRECISE", pivots(words=("relampago",)), "cross_references", "none"),
    ],
)
def test_every_cap_of_round_two_stops_it(store2, bible2, monkeypatch, constant, found, tool, rows):
    monkeypatch.setattr(thinking_gather, "GATHER_CROSS_CALLS", 0)
    topics = {"topic": [Hit(0.9, "e", ID + "topic/ETERNAL", "x"), Hit(0.8, "f", ID + "topic/ETERNAL2", "y")]}
    table = {"alma eterna": topics, "otra eterna": {"topic": [Hit(0.5, "g", ID + "topic/FIVE", "z")]}}
    unlimited = run(store2, bible2, found, retriever=WindowRetriever(table))
    assert calls(unlimited, tool) > 1, f"the fixture does not exercise {constant}"
    monkeypatch.setattr(thinking_gather, constant, 1)
    limited = run(store2, bible2, found, retriever=WindowRetriever(table))
    assert calls(limited, tool) == 1


def test_the_verse_slots_of_round_two_stop_it(store2, bible2, monkeypatch):
    round_one_only(monkeypatch)
    monkeypatch.setattr(thinking_gather, "GATHER_ROUND2_VERSES", 1)
    result = run(store2, bible2, pivots(quotes=("lluvia de ceniza",)), retriever=None)
    assert [v.reference for v in result.verses if v.round_two] == ["GEN 11:1"]  # Bible order breaks the tie
    assert any("round 2" in note and "verse" in note for note in result.notes)


def test_round_two_never_passes_the_session_verse_cap(store2, bible2, monkeypatch):
    round_one_only(monkeypatch)
    fake = WindowRetriever()
    session = gather_session(store2, bible2, fake, max_verses=3)
    result = gather(pivots(quotes=("lluvia de ceniza",)), session, fake)
    assert len(result.verses) <= 3 and not any(v.round_two for v in result.verses)


def test_each_round_two_pivot_gets_an_equal_share_before_the_score(store2, bible2, monkeypatch):
    round_one_only(monkeypatch)
    monkeypatch.setattr(thinking_gather, "GATHER_CROSS_CALLS", 0)
    monkeypatch.setattr(thinking_gather, "GATHER_CONTEXT", 0)
    monkeypatch.setattr(thinking_gather, "GATHER_ROUND2_VERSES", 2)
    # the first pivot (the hit GEN 11:3) has two verses to add, GEN 11:1 and GEN 11:5, both of weight 20 and both
    # first in Bible order; the second pivot (the hit GEN 12:8) has only GEN 12:5 (weight 20). With 2 slots and
    # 2 pivots each gets one; a share as large as the slots would give both to the first pivot.
    found = pivots(quotes=("lluvia de ceniza",), words=("granizo",))
    result = run(store2, bible2, found, retriever=None)
    assert {v.reference for v in result.verses if v.round_two} == {"GEN 11:1", "GEN 12:5"}


def test_a_promoted_candidate_beats_a_tie_only_through_its_round_one_route(store2, bible2, monkeypatch):
    round_one_only(monkeypatch)
    monkeypatch.setattr(thinking_gather, "GATHER_CROSS_CALLS", 0)
    monkeypatch.setattr(thinking_gather, "GATHER_CONTEXT", 0)
    monkeypatch.setattr(thinking_gather, "GATHER_MAX_VERSES", 1)
    monkeypatch.setattr(thinking_gather, "GATHER_ROUND2_VERSES", 1)
    # round 1 keeps GEN 12:2. One round 2 pivot (the hit GEN 12:8) has two verses of weight 20 and one slot: GEN 12:5
    # (a cross-reference, first in Bible order) and GEN 12:8 itself (an enclosing topic passage, which round 1
    # reached by its word hit but did not choose). Without the 5 points of the extra route, GEN 12:5 would win the tie.
    result = run(store2, bible2, pivots(words=("granizo",)), retriever=None, question="")
    assert [v.reference for v in result.verses] == ["GEN 12:2", "GEN 12:8"]
    assert the_verse(result, "GEN 12:8").round_two


def test_round_two_counts_its_own_verses_against_the_session_cap_without_the_session_guard(store2, bible2, monkeypatch):
    round_one_only(monkeypatch)
    session = gather_session(store2, bible2, None, max_verses=4)
    worker = thinking_gather._Gather(pivots(quotes=("lluvia de ceniza",)), session, None, "")
    worker.text()
    chosen, _ = worker.select()  # GEN 11:3 and its two neighbours
    assert len(chosen) == 3
    chosen2, _, _ = worker.round_two(chosen)  # the read guard of the Session is not involved: nothing is read here
    assert len(chosen) + len(chosen2) == 4  # room for one: GEN 11:1 or GEN 11:5, not both


def test_the_cap_of_new_seeds_also_caps_the_seed_facts(store2, bible2, monkeypatch):
    monkeypatch.setattr(thinking_gather, "GATHER_ROUND2_SEEDS", 1)
    both = {
        "alma eterna": {"topic": [Hit(0.9, "e", ID + "topic/ETERNAL", "x"), Hit(0.8, "f", ID + "topic/ETERNAL2", "y")]}
    }
    result = run(store2, bible2, pivots(windows=("alma eterna",)), retriever=WindowRetriever(both))
    labels = {f.label for f in result.facts}
    assert "Eternal soul" in labels and "Second eternal" not in labels
    assert dict(result.round_two)["new_seeds"] == 1


def test_round_two_asks_the_store_for_enclosing_passages_once_per_precise_hit(store2, bible2, monkeypatch):
    round_one_only(monkeypatch)
    count = []
    original = store2.claims_to_range
    monkeypatch.setattr(store2, "claims_to_range", lambda *a, **k: count.append(a[:2]) or original(*a, **k))
    run(store2, bible2, pivots(words=("relampago", "granizo")), retriever=None)  # 3 + 2 precise hits
    assert len(count) == 5  # one query for both sources, so at most GATHER_ROUND2_PRECISE (12) in all
    monkeypatch.setattr(thinking_gather, "GATHER_ROUND2_PRECISE", 2)
    count.clear()
    run(store2, bible2, pivots(words=("relampago", "granizo")), retriever=None)
    assert len(count) == 2


# --- round 2 review: a failure in round 2 never loses round 1


def test_a_store_failure_inside_round_two_keeps_the_round_one_result(store2, bible2, monkeypatch):
    round_one_only(monkeypatch)
    found = pivots(quotes=("lluvia de ceniza",), numbers=("144.000",))
    base = two(store2, bible2, found, monkeypatch, round_two=False)
    original = thinking_gather._Gather.round_two
    armed = []

    def broken(*args, **kwargs):
        raise RuntimeError("boom")

    def start(self, chosen):
        armed.append(1)
        monkeypatch.setattr(store2, "passage_range", broken)  # from here on, round 2 only
        return original(self, chosen)

    monkeypatch.setattr(thinking_gather._Gather, "round_two", start)
    result = run(store2, bible2, found, retriever=None)
    assert armed
    assert result.verses == base.verses and result.facts == base.facts
    assert set(base.notes) <= set(result.notes)
    assert any("round 2 cut short" in note and "RuntimeError" in note for note in result.notes)
    assert "boom" not in repr(result.notes) and dict(result.round_two)["verses_added"] == 0


def test_a_failed_cross_reference_call_in_round_two_adds_a_note(store2, bible2, monkeypatch):
    monkeypatch.setattr(thinking_gather, "GATHER_CROSS_CALLS", 0)

    def broken(*args, **kwargs):
        raise RuntimeError("boom")

    monkeypatch.setattr(store2, "passages_in", broken)
    result = run(store2, bible2, pivots(words=("relampago",)), retriever=None)
    assert any("round 2 cross_references: call failed" in note for note in result.notes)


def test_a_failed_node_passages_call_in_round_two_adds_a_note(store2, bible2, monkeypatch):
    def broken(*args, **kwargs):
        raise RuntimeError("boom")

    monkeypatch.setattr(store2, "claims_from", broken)
    result = run(store2, bible2, pivots(windows=("alma eterna",)), retriever=WindowRetriever())
    assert any("round 2 node_passages: call failed" in note for note in result.notes)


def test_a_failed_semantic_search_in_round_two_says_it_ended_the_loop(store2, bible2):
    broken = FakeRetriever(error=RuntimeError("boom"))
    result = run(store2, bible2, pivots(windows=("alma eterna", "otra eterna")), retriever=broken)
    assert "round 2 semantic_search: call failed" in result.notes
    assert any("after the failed one were not searched" in note for note in result.notes)
    assert len(broken.calls) == 1


# --- TASK-158: the model phase after round 2 (design section 15.14.3); the items never touch the code gather

MODEL_TTL = """
person:Ada a bo:Person ; bo:labelEn "Ada" .
topic:ADA%231 a bo:Topic ; rdfs:label "Ada tale" .
searchtopic:AdaTag a bo:SearchTopic ; rdfs:label "Ada search" .
topic:ADAMISC a bo:Topic ; rdfs:label "Ada other" .
topic:BRIDGE a bo:Topic ; rdfs:label "Bridge topic" .
{lines}
"""


def model_ttl() -> str:
    lines = [
        passage_line("GEN.3.1", 1003001),
        passage_line("GEN.3.2", 1003002),
        passage_line("GEN.3.3", 1003003),
        passage_line("GEN.7.7", 1007007),
        claim("a1", "searchtopic:AdaTag", "relevantTo", "passage:GEN.3.1", " ; bo:source source:ob ; bo:score 50"),
        claim("a2", "topic:ADA%231", "topicPassage", "passage:GEN.3.2", " ; bo:source source:nave ; bo:votes 4"),
        claim("a3", "topic:ADAMISC", "topicPassage", "passage:GEN.3.3", " ; bo:source source:nave ; bo:votes 4"),
        claim("b1", "topic:BRIDGE", "topicPassage", "passage:GEN.9.2", " ; bo:source source:nave ; bo:votes 4"),
        claim("b2", "topic:BRIDGE", "topicPassage", "passage:GEN.9.3", " ; bo:source source:nave ; bo:votes 4"),
        claim("b3", "topic:BRIDGE", "topicPassage", "passage:GEN.7.7", " ; bo:source source:nave ; bo:votes 4"),
    ]
    return MODEL_TTL.format(lines="\n".join(lines))


@pytest.fixture
def store3(tmp_path: Path):
    build = tmp_path / "build3"
    (build / "alpha").mkdir(parents=True)
    shard = build / "alpha" / "all-0001.ttl"
    shard.write_text(full_ttl() + model_ttl(), encoding="utf-8", newline="\n")
    digest = hashlib.sha256(shard.read_bytes()).hexdigest()
    entry = {"rdflib": rdflib.__version__, "sha256": digest, "triples": 1}
    (build / "alpha.triples.json").write_text(json.dumps({shard.name: entry}), encoding="utf-8")
    (build / "alpha.done").write_text("done", encoding="utf-8")
    ontology = tmp_path / "ontology3"
    ontology.mkdir()
    (ontology / "edges.ttl").write_text(ONTOLOGY, encoding="utf-8")
    db = tmp_path / "index3.sqlite"
    graph_store.build_index(build, db, ontology, progress=False)
    opened = GraphStore(db)
    yield opened
    opened.close()


def model(**kwargs) -> Understanding:
    return Understanding(**kwargs)


def with_model(store, bible, found, understanding, retriever="default", **kwargs) -> GatherResult:
    fake = FakeRetriever(HITS) if retriever == "default" else retriever
    session = gather_session(store, bible, fake)
    return gather(found, session, fake, understanding=understanding, **kwargs)


def model_verses(result: GatherResult) -> list[str]:
    return [v.reference for v in result.verses if v.model]


def model_facts(result: GatherResult) -> list[str]:
    return [f.label for f in result.facts if f.model]


CODE_FOUND = {"names": ("Moises",), "numbers": ("144.000",)}
FULL_ITEMS = {
    "about": ("person",),
    "names": ("Ada", "Zipporah"),
    "phrases": ("fuego eterno", "monte con sefora"),
    "topics": ("alma inmortal",),
}


def test_the_call_budget_and_the_caps_of_the_model_phase(store, bible):
    assert thinking_gather.GATHER_MODEL_CALLS == 6 + 4 + 3 + 6 + 4 == 23
    assert thinking_gather.GATHER_MAX_CALLS == 273
    assert thinking_gather.GATHER_MODEL_VERSES == 20 and thinking_gather.GATHER_MODEL_FACTS == 6
    assert thinking_gather.GATHER_MODEL_SEEDS == 6 and thinking_gather.GATHER_MODEL_NAME_SEEDS == 2
    assert thinking_gather.GATHER_MODEL_CROSS_CALLS == 4
    assert gather_session(store, bible, None).max_calls == 273  # the session keeps its 180 verses until the phase
    assert gather_session(store, bible, None).max_verses == 180


def test_with_none_or_a_fallback_the_evidence_equals_todays(store, bible):
    found = pivots(**CODE_FOUND)
    today = run(store, bible, found, question="alma inmortal")
    assert with_model(store, bible, found, None, question="alma inmortal") == today
    failed = model(status="fallback:json", names=("Zipporah",), phrases=("fuego eterno",), topics=("alma",))
    assert with_model(store, bible, found, failed, question="alma inmortal") == today
    assert not today.model_phase


def test_the_code_evidence_is_the_same_with_an_ok_understanding(store3, bible):
    found = pivots(**CODE_FOUND)
    base = run(store3, bible, found, question="alma inmortal")
    result = with_model(store3, bible, found, model(**FULL_ITEMS), question="alma inmortal")
    assert result.model_phase and model_verses(result) and model_facts(result)
    assert [v for v in result.verses if not v.model] == list(base.verses)  # references, texts and routes
    assert [f for f in result.facts if not f.model] == list(base.facts)
    assert result.trace[: len(base.trace)] == base.trace  # the model phase only comes after the code calls
    assert result.notes[: len(base.notes)] == base.notes


def test_the_code_evidence_is_the_same_with_round_two_at_work(store2, bible2):
    found = pivots(windows=("alma eterna",))
    retriever = WindowRetriever()
    base = run(store2, bible2, found, retriever=retriever)
    items = model(phrases=("lluvia de ceniza",), names=("Moses",))
    result = with_model(store2, bible2, found, items, retriever=WindowRetriever())
    assert [v for v in result.verses if not v.model] == list(base.verses)
    assert [f for f in result.facts if not f.model] == list(base.facts)


def test_a_verse_reachable_only_from_a_model_name_through_a_search_topic_is_in_the_evidence(store3, bible):
    assert "GEN 3:1" not in refs(run(store3, bible, pivots()))
    result = with_model(store3, bible, pivots(), model(names=("Ada",)))
    verse = the_verse(result, "GEN 3:1")
    assert verse.model and verse.routes[0].startswith("suggested by the model: passage of Ada search")
    assert any("name lookup of Ada" in route for f in result.facts for route in f.routes)


def test_a_name_seeds_the_search_topic_then_the_nave_subtopic_before_the_rest_and_the_person_last(store3, bible):
    result = with_model(store3, bible, pivots(), model(names=("Ada",)))
    assert model_facts(result) == ["Ada search", "Ada tale"]  # two seeds: not "Ada other", not the person
    assert model_verses(result) == ["GEN 3:1", "GEN 3:2"]
    assert "GEN 3:3" not in refs(result)


def test_a_person_is_seeded_only_when_a_better_node_leaves_a_slot(store3, bible, monkeypatch):
    monkeypatch.setattr(thinking_gather, "GATHER_MODEL_NAME_SEEDS", 4)
    result = with_model(store3, bible, pivots(), model(names=("Ada",)))
    assert model_facts(result) == ["Ada search", "Ada tale", "Ada other", "Ada"]


def test_each_name_stops_at_two_seeds_and_the_model_seeds_at_six(store3, bible):
    result = with_model(store3, bible, pivots(), model(names=("Ada",)))
    assert len(model_facts(result)) == 2
    many = model(names=("Ada", "Moses", "Zipporah", "Aaron"), topics=("alma inmortal",))
    result = with_model(store3, bible, pivots(), many)
    assert len(model_facts(result)) == 6 == thinking_gather.GATHER_MODEL_FACTS
    assert any("model seeds" in note for note in result.notes)
    assert calls(result, "node_passages") == 6


def test_names_are_not_searched_in_the_text(store3, bible):
    result = with_model(store3, bible, pivots(), model(names=("Ada", "Moises"), phrases=("fuego eterno",)))
    assert [r["arguments"]["query"] for r in result.trace if r["tool"] == "search_text"] == ["fuego eterno"]
    assert calls(result, "lookup_name") == 2


def test_the_six_text_searches_go_to_the_phrases(store3, bible):
    phrases = ("fuego eterno", "cruz de madera", "luna roja", "rio largo", "valle", "monte", "septima")
    result = with_model(store3, bible, pivots(), model(phrases=phrases))
    assert [r["arguments"]["query"] for r in result.trace if r["tool"] == "search_text"] == list(phrases[:6])
    assert any("search_text" in note and "budget" in note for note in result.notes)


def test_a_verse_reachable_only_from_a_model_phrase_is_in_the_evidence_with_its_route(store3, bible):
    assert "MAT 1:3" not in refs(run(store3, bible, pivots()))
    result = with_model(store3, bible, pivots(), model(phrases=("fuego eterno",)))
    verse = the_verse(result, "MAT 1:3")
    assert verse.model and verse.routes[0] == "suggested by the model: phrase fuego eterno"


def test_a_verse_reachable_only_from_a_model_topic_is_in_the_evidence_with_its_route(store3, bible):
    assert "MAT 1:2" not in refs(run(store3, bible, pivots()))
    fake = FakeRetriever(HITS)
    result = with_model(store3, bible, pivots(), model(topics=("alma inmortal",)), retriever=fake)
    assert fake.calls and fake.calls[0][0] == "alma inmortal"
    verse = the_verse(result, "MAT 1:2")
    assert verse.model and verse.routes[0].startswith("suggested by the model: passage of Immortal soul")


def test_the_phrase_bridge_seeds_a_topic_after_the_names(store3, bible):
    result = with_model(store3, bible, pivots(), model(phrases=("monte con sefora",)))
    verse = the_verse(result, "GEN 7:7")  # only the bridged topic cites it
    assert verse.model and verse.routes[0] == "suggested by the model: passage of Bridge topic"
    assert any("bridge of mphrase:monte con sefora" in route for f in result.facts for route in f.routes)


def test_the_topics_only_take_the_seeds_the_names_left(store3, bible, monkeypatch):
    monkeypatch.setattr(thinking_gather, "GATHER_MODEL_SEEDS", 2)
    fake = FakeRetriever(HITS)
    result = with_model(store3, bible, pivots(), model(names=("Ada",), topics=("alma inmortal",)), retriever=fake)
    assert model_facts(result) == ["Ada search", "Ada tale"]
    assert fake.calls == []  # no seed was left, so the semantic search was not even made


def test_a_topic_without_a_retriever_gives_a_note_and_no_crash(store3, bible):
    result = with_model(store3, bible, pivots(), model(topics=("alma",)), retriever=None)
    assert any("semantic" in note for note in result.notes)


def test_no_verse_enters_from_a_reference_like_item(store3, bible):
    base = refs(run(store3, bible, pivots()))
    items = model(names=("JHN 3:16", "Juan 3:16"), phrases=("JHN 3:16",), topics=("JHN 3:16",))
    result = with_model(store3, bible, pivots(), items, retriever=None)
    assert "JHN 3:16" not in refs(result) and refs(result) == base
    assert not any(row["tool"] == "search_text" for row in result.trace)  # dropped before any search


def test_the_model_verses_stop_at_their_twenty_slots_on_top_of_the_code_cap(store3, bible):
    found = pivots(numbers=("144.000",))
    base = run(store3, bible, found)
    result = with_model(store3, bible, found, model(phrases=("numero", "moises")))
    assert len(model_verses(result)) == 20 == thinking_gather.GATHER_MODEL_VERSES
    assert len(result.verses) == len(base.verses) + 20
    assert any("model verses" in note for note in result.notes)


def test_the_model_facts_stop_at_six_and_never_repeat_a_code_fact(store3, bible):
    found = pivots(names=("Moises",))
    base = run(store3, bible, found)
    assert any(f.label == "Moses" for f in base.facts)
    result = with_model(store3, bible, found, model(names=("Moses", "Ada")))
    assert model_facts(result) == ["Ada search", "Ada tale"]  # Moses is already a code fact
    assert [f.label for f in result.facts].count("Moses") == 1


def test_the_selection_ranks_agreement_before_score(store3, bible, monkeypatch):
    monkeypatch.setattr(thinking_gather, "GATHER_MODEL_VERSES", 2)
    items = model(phrases=("moises",), topics=("alma inmortal", "vida eterna"))
    result = with_model(store3, bible, pivots(), items)
    # GEN 9:5 is reached by the phrase and both topics, MAT 1:2 by both topics (score 25) and GEN 9:1 by the phrase
    # alone (score 30): two items beat one with a higher score
    assert model_verses(result) == ["GEN 9:5", "MAT 1:2"]
    assert "GEN 9:1" not in refs(result)


def test_a_verse_the_code_evidence_holds_is_not_taken_again(store3, bible):
    found = pivots(numbers=("144.000",))
    base = run(store3, bible, found)
    assert "GEN 1:3" in refs(base)
    result = with_model(store3, bible, found, model(phrases=("ciento cuarenta",)))
    assert "GEN 1:3" not in model_verses(result)
    assert not any(r.startswith("suggested by the model") for r in the_verse(result, "GEN 1:3").routes)
    assert refs(result) == sorted(set(refs(result)), key=refs(result).index)  # no verse twice


def test_the_cross_references_of_the_model_hits_stop_at_four(store3, bible):
    result = with_model(store3, bible, pivots(), model(phrases=("numero",)))
    assert calls(result, "cross_references") == 4 == thinking_gather.GATHER_MODEL_CROSS_CALLS


def test_the_model_hits_make_no_reverse_topics_and_no_describe_calls(store3, bible):
    result = with_model(store3, bible, pivots(), model(names=("Ada",), phrases=("fuego eterno",)))
    assert calls(result, "describe_node") == 0
    assert not any(f.links and any(link.startswith("topicPassage MAT") for link in f.links) for f in result.facts)


def test_every_model_route_starts_with_suggested_by_the_model(store3, bible):
    result = with_model(store3, bible, pivots(**CODE_FOUND), model(**FULL_ITEMS), question="alma inmortal")
    for v in (v for v in result.verses if v.model):
        assert v.routes and all(r.startswith("suggested by the model") for r in v.routes)
    for f in (f for f in result.facts if f.model):
        assert f.routes and all(r.startswith("suggested by the model") for r in f.routes)


def test_each_model_budget_stops_at_its_cap(store3, bible, monkeypatch):
    for constant, tool, items in (
        ("GATHER_MODEL_SEARCH_CALLS", "search_text", model(phrases=("fuego eterno", "cruz de madera"))),
        ("GATHER_MODEL_LOOKUP_CALLS", "lookup_name", model(names=("Ada", "Moses", "Aaron"))),
        ("GATHER_MODEL_SEMANTIC_CALLS", "semantic_search", model(topics=("alma", "vida", "fe"))),
        ("GATHER_MODEL_PASSAGE_CALLS", "node_passages", model(names=("Ada", "Moses"))),
        ("GATHER_MODEL_CROSS_CALLS", "cross_references", model(phrases=("numero",))),
    ):
        assert calls(with_model(store3, bible, pivots(), items), tool) > 1, f"the fixture does not exercise {tool}"
        with monkeypatch.context() as inner:
            inner.setattr(thinking_gather, constant, 1)
            assert calls(with_model(store3, bible, pivots(), items), tool) == 1, constant


def test_the_model_seeds_are_kept_at_their_own_cap(store3, bible, monkeypatch):
    monkeypatch.setattr(thinking_gather, "GATHER_MODEL_SEEDS", 1)
    result = with_model(store3, bible, pivots(), model(names=("Ada", "Aaron")))
    assert model_facts(result) == ["Ada search"]
    assert any("model seeds" in note for note in result.notes)


def test_two_runs_with_the_same_understanding_give_the_same_evidence(store3, bible):
    found = pivots(words=("prueba",))
    first = with_model(store3, bible, found, model(**FULL_ITEMS), question="alma inmortal")
    second = with_model(store3, bible, found, model(**FULL_ITEMS), question="alma inmortal")
    assert first == second and model_verses(first)


def test_about_does_not_change_the_evidence(store3, bible):
    items = {"names": ("Ada",), "phrases": ("fuego eterno",), "topics": ("alma inmortal",)}
    plain = with_model(store3, bible, pivots(), model(**items))
    assert with_model(store3, bible, pivots(), model(about=("topic",), **items)) == plain
    assert with_model(store3, bible, pivots(), model(about=("person",), **items)) == plain


def test_a_model_item_equal_to_a_code_pivot_is_not_searched_twice(store3, bible):
    result = with_model(store3, bible, pivots(names=("Moises",)), model(phrases=("MOISES", "Moisés", "fuego eterno")))
    queries = [r["arguments"]["query"] for r in result.trace if r["tool"] == "search_text"]
    assert [q.lower() for q in queries] == ["moises", "fuego eterno"]


def test_a_precise_hit_of_a_model_phrase_does_not_feed_round_two(store2, bible2, monkeypatch):
    round_one_only(monkeypatch)
    result = with_model(store2, bible2, pivots(), model(phrases=("lluvia de ceniza",)))
    assert "GEN 11:3" in model_verses(result) and "GEN 11:5" not in refs(result)  # no enclosing passage
    assert not any(v.round_two for v in result.verses)


def test_the_model_phase_reads_inside_its_own_read_budget_and_the_session_grows_by_it(store3, bible):
    session = gather_session(store3, bible, FakeRetriever(HITS))
    gather(pivots(words=("verso",)), session, FakeRetriever(HITS), understanding=model(phrases=("numero",)))
    assert session.max_verses == 200 and session.max_calls == 273 + 20
    assert session.verses_read <= 200
    plain = gather_session(store3, bible, FakeRetriever(HITS))
    gather(pivots(words=("verso",)), plain, FakeRetriever(HITS), understanding=model(status="fallback:json"))
    assert plain.max_verses == 180 and plain.max_calls == 273


def test_a_failure_inside_the_model_phase_keeps_the_code_evidence(store3, bible, monkeypatch):
    found = pivots(**CODE_FOUND)
    base = run(store3, bible, found)

    def broken(self, taken):
        raise RuntimeError("boom")

    monkeypatch.setattr(thinking_gather._Gather, "_model_phase", broken)
    result = with_model(store3, bible, found, model(**FULL_ITEMS))
    assert list(result.verses) == list(base.verses) and list(result.facts) == list(base.facts)
    assert any("model phase" in note and "RuntimeError" in note for note in result.notes)


def test_a_failing_lookup_or_search_in_the_model_phase_gives_no_crash(store3, bible):
    result = with_model(store3, bible, pivots(), model(names=("a",), phrases=("x",)))  # no usable word, no hit
    assert not model_verses(result) and not model_facts(result)


def test_a_model_verse_never_repeats_a_round_two_verse(store2, bible2, monkeypatch):
    monkeypatch.setattr(thinking_gather, "GATHER_MODEL_VERSES", 1)
    found = pivots(windows=("alma eterna",))
    base = run(store2, bible2, found, retriever=WindowRetriever())
    assert [v.reference for v in base.verses if v.round_two] == ["GEN 10:3"]
    # GEN 10:3 (round 2) would rank first in Bible order: the one slot must go to the next verse, not be wasted on it
    items = model(phrases=("zafiro del olvido", "ceniza fria"))
    result = with_model(store2, bible2, found, items, retriever=WindowRetriever())
    assert model_verses(result) == ["GEN 10:4"]
    assert len(refs(result)) == len(set(refs(result)))


def test_a_model_name_skips_code_seeds_and_earlier_model_seeds_without_counting_them(store3, bible):
    result = with_model(store3, bible, pivots(), model(names=("Ada", "Ada search")))
    # the second name finds "Ada search" again (already seeded): it is skipped and takes the next two new nodes
    assert model_facts(result)[:2] == ["Ada search", "Ada tale"]
    assert len(model_facts(result)) == len(set(model_facts(result))) == 4
    assert all(len(set(f.routes)) == 1 for f in result.facts if f.model and f.label in ("Ada search", "Ada tale"))
    code = with_model(store3, bible, pivots(names=("Moises",)), model(names=("Moses",)))
    assert [f.label for f in code.facts].count("Moses") == 1 and "Moses" not in model_facts(code)


def test_the_model_name_lookup_spends_no_seed_on_a_node_a_code_seed_already_holds(store3, bible, monkeypatch):
    monkeypatch.setattr(thinking_gather, "GATHER_MODEL_SEEDS", 2)
    found = pivots(names=("Ada",))
    # every node "Ada tale" finds is a code seed: none counts, so the two model seeds are still free for Moses
    result = with_model(store3, bible, found, model(names=("Ada tale", "Moses")))
    assert model_facts(result) == ["Moses"]


def test_the_route_of_a_long_model_topic_holds_the_whole_item(store3, bible):
    topic = "alma inmortal " + "x" * 40
    result = with_model(store3, bible, pivots(), model(topics=(topic,)))
    routes = [r for f in result.facts for r in f.routes]
    assert routes and all(r == f"suggested by the model: semantic search of topic {topic}" for r in routes)
