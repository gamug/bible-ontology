"""TASK-176: the TVTMS alignment fact of the plan phase and the note of the evidence section (design 5.1, 8, 9).

Everything is invented: a tiny index with passages and `AlignmentClaim` rows, a fake store for the evidence section and
a scripted transport. No network, no real model, no real Bible text.
"""

import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
import rdflib
from test_evidence_section import PARTS, FakeStore
from test_navigator_tools import HITS, ID, ONTOLOGY, PRE, FakeRetriever
from test_thinking_answer import KEY, TOKEN, Scripted, gathered, reply, verse
from test_thinking_gather import csv_text, passage_line

from bible_ontology import graph_store, thinking_gather
from bible_ontology.answer_labels import label
from bible_ontology.bible_text import load_bible
from bible_ontology.evidence_section import ALIGNMENT_QUERIES, RELATED_LOOKUPS, RELATED_QUERIES, related_topics
from bible_ontology.grag_agent import BO_NS
from bible_ontology.graph_store import GraphStore
from bible_ontology.retrieval_search import Hit
from bible_ontology.thinking_answer import answer_question
from bible_ontology.thinking_gather import GatherResult, Pivots, gather, gather_session
from bible_ontology.thinking_plan import Plan, PlanPart, fallback_plan

ALIGNS = BO_NS + "alignsTo"
GEN_4_1 = (1004001, 1004001)


def alignment(name: str, english: str, other: str) -> str:
    return (
        f"id:{name} a bo:AlignmentClaim ; bo:claimSubject passage:{english} ; bo:claimPredicate bo:alignsTo ; "
        f"bo:claimObject passage:{other} ; bo:source source:tvtms ; bo:backedBy passage:{english} , passage:{other} ."
    )


def alignment_ttl() -> str:
    lines = [
        'source:tvtms a bo:Source ; bo:sourceName "TVTMS" .',
        # a wide passage that sorts before the verse passage and has no alignment: the exact passage must be chosen
        'passage:GEN.3.20-4.1 a bo:Passage ; bo:fromOrdinal "1003020"^^xsd:integer ; bo:toOrdinal "1004001"^^xsd:integer .',
        *[passage_line(f"GEN.4.{n}", 1004000 + n) for n in (1, 2, 3)],
        *[passage_line(f"GEN.5.{n}", 1005000 + n) for n in range(1, 8)],
        *[passage_line(f"PSA.{c}.1", 19000000 + c * 1000 + 1) for c in (51, 52, 53)],
        *[passage_line(f"PSA.60.{n}", 19060000 + n) for n in range(1, 8)],
        alignment("a1", "GEN.4.1", "PSA.51.1"),
        alignment("a2", "GEN.4.1", "PSA.52.1"),
        alignment("a3", "GEN.4.2", "PSA.53.1"),
        passage_line("GEN.4.4", 1004004),
        passage_line("GEN.4.5", 1004005),
        *[passage_line(f"PSA.{c}.1", 19000000 + c * 1000 + 1) for c in (57, 58)],
        alignment("d1", "GEN.4.5", "PSA.57.1"),
        alignment("d2", "GEN.4.5", "PSA.57.1").replace("id:d2", "id:d2x"),
        alignment("d3", "GEN.4.5", "PSA.58.1"),
        *[passage_line(f"PSA.{c}.1", 19000000 + c * 1000 + 1) for c in (54, 55, 56)],
        *[alignment(f"c{c}", "GEN.4.4", f"PSA.{c}.1") for c in (54, 55, 56)],  # GEN 4:3 has none
        *[alignment(f"b{n}", f"GEN.5.{n}", f"PSA.60.{n}") for n in range(1, 8)],
    ]
    return PRE + "\n".join(lines) + "\n"


@pytest.fixture
def store(tmp_path: Path):
    build = tmp_path / "build"
    (build / "alpha").mkdir(parents=True)
    shard = build / "alpha" / "all-0001.ttl"
    shard.write_text(alignment_ttl(), encoding="utf-8", newline="\n")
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


def pivots(*references: tuple[int, int]) -> Pivots:
    return Pivots(references=references, numbers=(), quotes=(), names=(), windows=(), words=())


def part(pid="L1", kind="passage") -> PlanPart:
    return PlanPart(pid, "literal", "the literal text", kind, "", (), (), ())


def theme(pid="T1", *, phrases=()) -> PlanPart:
    return PlanPart(pid, "underlying", "the theme text", "moral", "the reason", (), (), phrases)


def go(store, bible, found: Pivots, *parts: PlanPart, understanding=None) -> GatherResult:
    fake = FakeRetriever(HITS)
    session = gather_session(store, bible, fake)
    plan = understanding or Plan(tuple(parts), "ok")
    return gather(found, session, fake, question="", understanding=plan)


class Spy:
    """The store reads made while the alignment route runs (the code gather reads `passages_in` too)."""

    def __init__(self, store, monkeypatch) -> None:
        self.calls: list[tuple[str, tuple]] = []
        self.active = False
        self.ran = 0
        for name in ("passages_in", "claims_from"):
            original = getattr(store, name)

            def wrapped(*a, _o=original, _n=name, **k):
                if self.active:
                    self.calls.append((_n, a))
                return _o(*a, **k)

            monkeypatch.setattr(store, name, wrapped)
        route = thinking_gather._Gather.route_alignment

        def watched(gather_self):
            self.active = True
            self.ran += 1
            try:
                route(gather_self)
            finally:
                self.active = False

        monkeypatch.setattr(thinking_gather._Gather, "route_alignment", watched)

    def reads(self) -> list[str]:
        return [n for n, _ in self.calls]

    def subjects(self) -> list[str]:
        return [a[0] for n, a in self.calls if n == "claims_from"]


def aligned(result: GatherResult, pid: str = "L1") -> list:
    return [f for f in result.facts if f.model and f"suggested by the model for {pid}: alignment" in f.routes]


# --- (a) the fact of a passage part


def test_a_passage_part_gets_one_fact_numbered_in_other_bibles_with_its_source(store, bible):
    (fact,) = aligned(go(store, bible, pivots(GEN_4_1), part()))
    assert fact.label == "GEN 4:1" and fact.kind == "passage"
    assert fact.links == ("numbered PSA 51:1, PSA 52:1 in other Bibles",)
    assert fact.source == "TVTMS"
    assert fact.routes == ("suggested by the model for L1: alignment",)


def test_the_passage_that_is_the_reference_is_read_not_the_wide_one_that_sorts_first(store, bible, monkeypatch):
    spy = Spy(store, monkeypatch)
    go(store, bible, pivots(GEN_4_1), part())
    assert spy.subjects() == [f"{ID}passage/GEN.4.1"]


def test_a_part_makes_at_most_two_queries_even_with_several_references(store, bible, monkeypatch):
    spy = Spy(store, monkeypatch)
    result = go(store, bible, pivots(GEN_4_1, (1004002, 1004002), (1005001, 1005001)), part())
    assert len(spy.reads()) == 2 == thinking_gather.ROUTE_ALIGNMENT_QUERIES
    assert len(aligned(result)) == 1  # at most one fact a part
    assert "routes L1 alignment: 2 queries, 1 fact" in result.notes


def test_three_alignment_claims_show_only_two_references_in_the_fact(store, bible):
    (fact,) = aligned(go(store, bible, pivots((1004004, 1004004)), part()))
    assert fact.links == ("numbered PSA 54:1, PSA 55:1 in other Bibles",)


def test_two_claims_to_the_same_other_reference_show_it_once(store, bible):
    (fact,) = aligned(go(store, bible, pivots((1004005, 1004005)), part()))
    assert fact.links == ("numbered PSA 57:1, PSA 58:1 in other Bibles",)


def test_the_real_allowance_of_26_refuses_the_27th_query_with_one_note(store, bible, monkeypatch):
    assert thinking_gather.ROUTE_STORE_QUERIES == 26
    original = thinking_gather.RouteAllowance.__init__

    def spent(self):
        original(self)
        self.used = 25  # the 26th query is the last one allowed

    monkeypatch.setattr(thinking_gather.RouteAllowance, "__init__", spent)
    spy = Spy(store, monkeypatch)
    result = go(store, bible, pivots(GEN_4_1, (1004002, 1004002)), part())
    assert spy.reads() == ["passages_in"] and not aligned(result)
    assert result.notes.count("routes: budget of 26 store queries reached") == 1
    assert not any("failed" in n or "cut short" in n for n in result.notes)


def test_a_part_that_is_not_a_passage_runs_no_alignment_read(store, bible, monkeypatch):
    spy = Spy(store, monkeypatch)
    result = go(store, bible, pivots(GEN_4_1), part(kind="person"))
    assert not spy.ran and not spy.reads() and not aligned(result)


def test_a_question_without_a_reference_runs_no_read(store, bible, monkeypatch):
    spy = Spy(store, monkeypatch)
    assert not aligned(go(store, bible, pivots(), part())) and not spy.reads()


def test_a_reference_with_no_alignment_gives_no_fact_and_no_error(store, bible):
    result = go(store, bible, pivots((1004003, 1004003)), part())
    assert not aligned(result) and result.model_phase
    assert not any("failed" in note or "cut short" in note for note in result.notes)


def test_an_aligns_to_ontology_hit_turns_the_route_on_for_a_part_of_another_kind(store, bible, monkeypatch):
    spy = Spy(store, monkeypatch)
    found = FakeRetriever({"TBox": [Hit(0.9, "x1", ALIGNS, "alignsTo")]})
    session = gather_session(store, bible, found)
    other = PlanPart("L1", "literal", "t", "topic", "", (), ("x",), ())
    result = gather(pivots(GEN_4_1), session, found, question="", understanding=Plan((other,), "ok"))
    assert "tbox L1: alignment" in result.notes and len(aligned(result)) == 1 and spy.ran


def test_a_theme_runs_no_alignment_read(store, bible, monkeypatch):
    spy = Spy(store, monkeypatch)
    go(store, bible, pivots(GEN_4_1), part(kind="topic"), theme())
    assert not spy.ran and not spy.reads()


def test_the_fallback_plan_runs_no_alignment_route_and_gives_todays_evidence(store, bible, monkeypatch):
    spy = Spy(store, monkeypatch)
    base = gather(pivots(GEN_4_1), gather_session(store, bible, FakeRetriever(HITS)), FakeRetriever(HITS), question="x")
    fallback = go(store, bible, pivots(GEN_4_1), understanding=fallback_plan("x", "json"))
    assert fallback.facts == base.facts and not aligned(fallback)
    assert not spy.ran and not spy.reads()


def test_the_alignment_reads_go_through_the_allowance_and_the_second_is_refused_with_a_note(store, bible, monkeypatch):
    monkeypatch.setattr(thinking_gather, "ROUTE_STORE_QUERIES", 1)
    spy = Spy(store, monkeypatch)
    result = go(store, bible, pivots(GEN_4_1), part())
    assert spy.reads() == ["passages_in"] and not aligned(result)
    assert "routes: budget of 1 store queries reached" in result.notes


def test_the_alignment_fact_fills_only_its_parts_share_and_no_slot_of_the_verses(store, bible, monkeypatch):
    plain = go(store, bible, pivots(GEN_4_1), part(kind=""), theme(phrases=("verso numero",)))
    result = go(store, bible, pivots(GEN_4_1), part(), theme(phrases=("verso numero",)))
    assert [v.reference for v in result.verses if v.model] == [v.reference for v in plain.verses if v.model]
    assert len([f for f in result.facts if f.model]) <= thinking_gather.GATHER_PLAN_FACTS == 12
    assert len(aligned(result)) == 1


def test_the_literal_floor_of_facts_keeps_the_alignment_fact_when_a_theme_has_more(store, bible, monkeypatch):
    monkeypatch.setattr(thinking_gather, "GATHER_PLAN_FACTS", 1)
    monkeypatch.setattr(thinking_gather, "GATHER_LITERAL_FACTS", 1)
    result = go(store, bible, pivots(GEN_4_1), part(), theme(phrases=("verso numero",)))
    assert [f.label for f in result.facts if f.model] == ["GEN 4:1"]


def test_the_literal_floor_of_20_verses_and_6_facts_holds_with_the_alignment_route():
    # the lists a part ranks are its own: the alignment route lengthens none of them (it makes a fact only)
    literal = [[f"a{n}" for n in range(30)], [f"b{n}" for n in range(30)]]
    themes = [[f"t{k}{n}" for n in range(30)] for k in range(3)]
    for total, floor in ((40, 20), (12, 6)):
        picked = thinking_gather.share_slots(literal, themes, total, floor)
        assert [len(p) for p in picked[:2]] == [floor // 2] * 2 and sum(len(p) for p in picked) == total


# --- (b) the note of the evidence section


class AlignStore(FakeStore):
    """Invented reads: a run `first` has the passage `urn:p/first` aligned to `urn:o/first`, which is PSA 5:3 for 1005003."""

    def __init__(self, aligned=None, **kw) -> None:
        super().__init__(**kw)
        self.aligned = aligned  # None: every run is aligned; else the set of aligned first ordinals
        self.aligns = 0

    def passages_in(self, first, last, limit):
        self.structural += 1
        self.aligns += 1
        return [f"urn:p/{first}"]

    def claims_from(self, subject, predicates, limit=500):
        self.structural += 1
        self.aligns += 1
        first = int(subject.rsplit("/", 1)[1])
        if self.aligned is not None and first not in self.aligned:
            return []
        return [SimpleNamespace(object=f"urn:o/{first}", source=None)]

    def passage_range(self, iri):
        self.lookups += 1
        n = int(iri.rsplit("/", 1)[1])
        return (19_000_000 + n % 1_000_000,) * 2


RUNS = [f"GEN 5:{n}" for n in (1, 3, 5, 7, 9, 11, 13)]  # not adjacent: one chunk (and one run) each
TEXT = "PRUEBA-TEXTO-DEL-VERSO"


def run_cited(store, runs=RUNS):
    data = gathered([verse(ref, TEXT) for ref in runs])
    transport = Scripted(reply("Cain [" + "] [".join(f"V{n}" for n in range(1, len(runs) + 1)) + "]."))
    out = answer_question("Q", "Spanish", data, transport, KEY, token=TOKEN, parts=PARTS)
    return related_topics(store, data, out.evidence, out.section, PARTS), out, transport


def test_a_cited_verse_run_with_an_alignment_carries_the_note_in_the_console_section():
    found, out, _ = run_cited(AlignStore(), RUNS[:2])
    console = "\n".join(out.section.lines("es", None, found.numbering))
    assert f"{label('numbering', 'es')}: PSA 5:1" in console and f"{label('numbering', 'es')}: PSA 5:3" in console
    assert f"{label('numbering', 'en')}: PSA 5:1" in "\n".join(out.section.lines("en", None, found.numbering))


def test_three_claims_show_only_two_references_in_the_section_note():
    class Three(AlignStore):
        def claims_from(self, subject, predicates, limit=500):
            super().claims_from(subject, predicates, limit)
            return [SimpleNamespace(object=f"urn:o/{1005000 + n}", source=None) for n in (1, 2, 3)]

    found, _, _ = run_cited(Three(), RUNS[:1])
    assert found.numbering == (((1005001, 1005001), ("PSA 5:1", "PSA 5:2")),)


def test_the_section_without_the_notes_is_what_it_was():
    found, out, _ = run_cited(AlignStore(aligned=set()), RUNS[:2])
    assert out.section.lines("es") == out.section.lines("es", None, found.numbering)
    assert found.numbering == ()


def test_the_note_is_in_no_request_sent_to_the_transport():
    found, _, transport = run_cited(AlignStore(), RUNS[:2])
    assert found.numbering and transport.calls
    sent = json.dumps(transport.calls, ensure_ascii=False)
    assert "PSA" not in sent and label("numbering", "es") not in sent and "urn:o/" not in sent


def test_at_most_ten_alignment_reads_a_question_so_five_runs_have_a_note():
    spent = AlignStore()
    found, _, _ = run_cited(spent)
    assert ALIGNMENT_QUERIES == 10 and found.alignment_queries == spent.aligns == 10
    assert len(found.numbering) == 5


def test_the_alignment_reads_are_counted_with_the_structure_reads_of_the_related_topics():
    spent = AlignStore()
    found, _, _ = run_cited(spent)
    assert found.queries <= RELATED_QUERIES == 6
    assert spent.structural == found.queries + found.alignment_queries <= RELATED_QUERIES + ALIGNMENT_QUERIES == 16
    assert spent.lookups == found.lookups <= RELATED_LOOKUPS
    row = found.row()
    assert row["alignment_queries"] == 10 and row["alignment_cap"] == 10
    assert row["reads"] == found.queries + 10 and row["reads_cap"] == 16


def test_a_verse_run_with_no_alignment_gives_no_note_and_no_error():
    found, out, _ = run_cited(AlignStore(aligned={1005003}), RUNS[:3])
    assert [span for span, _ in found.numbering] == [(1005003, 1005003)]
    assert "\n".join(out.section.lines("es", None, found.numbering)).count(label("numbering", "es")) == 1


def test_a_store_that_fails_gives_no_note_and_no_error():
    class Broken(AlignStore):
        def passages_in(self, first, last, limit):
            raise RuntimeError("no index")

    found, _, _ = run_cited(Broken(), RUNS[:2])
    assert found.numbering == () and found.alignment_queries <= ALIGNMENT_QUERIES


def test_the_trace_holds_counts_and_ids_only():
    found, out, _ = run_cited(AlignStore(), RUNS[:2])
    row = found.row()
    flat = json.dumps(row, ensure_ascii=False) + json.dumps(out.section.row(), ensure_ascii=False)
    assert "PSA" not in flat and "urn:o/" not in flat and TEXT not in flat
    assert row["numbered"] == 2
