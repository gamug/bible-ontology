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
from bible_ontology.thinking_gather import GatherResult, Pivots, gather, gather_session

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
    unlimited = run(store, bible, found, question="alma inmortal")
    assert calls(unlimited, tool) > 1, f"the fixture does not exercise {tool}"
    monkeypatch.setattr(thinking_gather, constant, 1)
    limited = run(store, bible, found, question="alma inmortal")
    assert calls(limited, tool) == 1
    assert any(constant.removeprefix("GATHER_").split("_")[0].lower() in note for note in limited.notes)


def test_the_bridge_stops_at_its_store_query_cap(store, bible, monkeypatch):
    monkeypatch.setattr(thinking_gather, "GATHER_BRIDGE_QUERIES", 3)
    monkeypatch.setattr(thinking_gather, "GATHER_REVERSE_VERSES", 0)
    count = []
    original = store.claims_to_range
    monkeypatch.setattr(store, "claims_to_range", lambda *a, **k: count.append(1) or original(*a, **k))
    result = run(store, bible, pivots(names=("Moises",)))
    assert len(count) == 3
    assert any("bridge" in note for note in result.notes)


def test_the_reverse_topics_stop_at_their_verse_cap(store, bible, monkeypatch):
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
    assert session.max_calls == 169 and session.max_verses == 120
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


def test_the_strong_pivots_get_the_cross_reference_calls(store, bible):
    names = ("Zorro", "Luna", "Rio", "Subio", "Bajo", "Miro", "Descanso", "Fuego", "Cruz", "Moises", "Otro")
    result = run(store, bible, pivots(names=names, numbers=("144.000",)))
    asked = [row["arguments"]["reference"] for row in result.trace if row["tool"] == "cross_references"]
    assert len(asked) == 8 and "GEN 1:3" in asked  # the number outranks eleven names, not just sorts after them


def test_the_bridge_budget_is_split_per_pivot(store, bible, monkeypatch):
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
    assert thinking_gather.GATHER_READ_BUDGET == thinking_gather.GATHER_MAX_VERSES
    assert not hasattr(thinking_gather, "GATHER_READ_CALLS")
    other = (
        thinking_gather.GATHER_SEARCH_CALLS
        + thinking_gather.GATHER_LOOKUP_CALLS
        + thinking_gather.GATHER_SEMANTIC_CALLS
        + thinking_gather.GATHER_DESCRIBE_CALLS
        + thinking_gather.GATHER_PASSAGE_CALLS
        + thinking_gather.GATHER_CROSS_CALLS
    )
    assert thinking_gather.GATHER_MAX_CALLS == other + thinking_gather.GATHER_READ_BUDGET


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
