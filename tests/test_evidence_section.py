"""TASK-168 (AC-FR027-18, AC-FR027-19): the code-built evidence section and the related topics, offline.

A scripted answer cites some ids of an invented evidence by part; a fake store holds the invented graph edges.
"""

import dataclasses
import json
from types import SimpleNamespace

import pytest
from test_thinking_answer import KEY, TOKEN, Scripted, fact, gathered, reply, verse

from bible_ontology import ask, evidence_section
from bible_ontology.answer_labels import label
from bible_ontology.bible_text import Bible
from bible_ontology.evidence_section import (
    LABEL_CHARS,
    RELATED_LOOKUPS,
    RELATED_MAX,
    RELATED_QUERIES,
    SHOWN_ROUTES,
    build_section,
    related_topics,
)
from bible_ontology.graph_store import Edge
from bible_ontology.thinking_answer import answer_question, build_evidence
from bible_ontology.thinking_plan import PlanPart

PARTS = (
    PlanPart("L1", "literal", "quien mato a Abel", "event", "r"),
    PlanPart("T1", "underlying", "la envidia", "theological", "r"),
    PlanPart("T2", "underlying", "el perdon", "theological", "r"),
)
SECRET = "TEXTO-SECRETO-DEL-VERSO"
BO = "https://bible-ontology.org/ontology#"  # replaced by grag_agent.BO_NS below when the store is used


def result():
    # V1 GEN 4:8-9 serves L1; V2 GEN 5:1 serves L1 too and stays uncited; V3 GEN 4:25 serves T1; F1 serves T2.
    return gathered(
        verses=[
            verse("GEN 4:8", SECRET, ("suggested by the model for L1: a",), model=True),
            verse("GEN 4:9", SECRET, ("suggested by the model for L1: a",), model=True),
            verse("GEN 4:25", SECRET + "2", ("suggested by the model for T1: b",), model=True),
            verse("GEN 5:1", SECRET + "3", ("suggested by the model for L1: c",), model=True),
        ],
        facts=[fact("Cain", iri="x:/id/person/CAIN", routes=("suggested by the model for T2: z",), model=True)],
        model_phase=True,
    )


ANSWER = """\
Respuesta
Cain mato a Abel [V1].

Tema de fondo T1: la envidia
La ofrenda de Abel [V2].

Tema de fondo T2: el perdon
El grafo lo nombra [F1].

COVERAGE L1=supported T1=supported T2=supported
"""


def run(text=ANSWER, parts=PARTS, data=None):
    return answer_question("Quien?", "Spanish", data or result(), Scripted(reply(text)), KEY, token=TOKEN, parts=parts)


def bible():
    return Bible(
        {
            4_008: "ESTE-NO",
            1_004_008: SECRET,
            1_004_009: SECRET + "b",
            1_004_025: SECRET + "c",
        },
        {1: "Genesis"},
    )


def test_ids_of_the_evidence_are_the_ones_the_tests_assume():
    out = run()
    refs = {row["id"]: row["references"] for row in out.evidence.trace}
    assert refs["V1"] == ["GEN 4:8", "GEN 4:9"] and refs["V2"] == ["GEN 4:25"] and refs["V3"] == ["GEN 5:1"]
    assert refs["F1"] == ["CAIN"]


def test_the_section_is_by_part_with_the_cited_ids_first_as_references_kinds_and_routes():
    section = run().section
    assert [p.part_id for p in section.parts] == ["answer", "T1", "T2"]
    assert [p.layer for p in section.parts] == ["literal", "underlying", "underlying"]
    answer_part, t1, t2 = section.parts
    assert answer_part.cited_ids == ("V1",) and answer_part.references == ("GEN 4:8-9",)
    assert answer_part.kinds == ("verse",)
    assert answer_part.routes[0] == ("suggested by the model for L1: a",)
    assert t1.cited_ids == ("V2",) and t1.references == ("GEN 4:25",)
    assert t2.cited_ids == ("F1",) and t2.kinds == ("person",)
    assert t2.references == ('person "Cain" (CAIN)',) and t2.nodes == ("CAIN",)


def test_the_chunks_the_answer_did_not_cite_come_after_by_part_as_references_only():
    answer_part = run().section.parts[0]
    assert answer_part.also_ids == ("V3",) and answer_part.also_references == ("GEN 5:1",)
    assert run().section.parts[1].also_ids == ()


def test_the_section_is_built_from_the_ledger_and_the_fact_lines_only():
    out = run()
    bare = dataclasses.replace(out.evidence, text="", verse_refs=(), notes=())
    assert build_section(bare, out.cited, PARTS) == out.section


def test_the_section_is_an_immutable_deterministic_value():
    out = run()
    again = build_section(out.evidence, out.cited, PARTS)
    assert again == out.section and hash(again) == hash(out.section)
    with pytest.raises(dataclasses.FrozenInstanceError):
        out.section.parts[0].cited_ids = ()  # type: ignore[misc]
    assert run().section == out.section


def test_verse_text_is_only_in_the_console_lines_with_the_bible():
    section = run().section
    console = "\n".join(section.lines("es", bible()))
    assert SECRET in console and "GEN 4:8" in console
    assert "ESTE-NO" not in console
    assert label("evidence", "es") in console and label("also", "es") in console
    assert "Tema de fondo T1" in console and 'person "Cain" (CAIN)' in console
    plain = "\n".join(section.lines("en"))
    assert SECRET not in plain and "Also in the evidence" in plain and "Underlying theme T2" in plain


def test_the_structure_and_its_row_hold_no_verse_text():
    section = run().section
    assert SECRET not in repr(section) and SECRET not in json.dumps(section.row())
    row = section.row()
    assert row["tool"] == "evidence_section" and row["parts"][0]["part"] == "answer"
    assert row["parts"][0]["cited"] == ["V1"] and row["parts"][0]["references"] == ["GEN 4:8-9"]


def test_the_file_row_redacts_the_routes_of_the_model_items():
    section = run().section
    row = section.row(redact=lambda route: route.replace("L1", "<part>"))
    assert row["parts"][0]["routes"][0] == "suggested by the model for <part>: a"


def test_without_a_plan_there_is_one_part_with_the_ids_the_whole_answer_cites():
    out = run("Cain mato a Abel [V1] y [F1].", parts=(), data=gathered([verse("GEN 4:8")], [fact("Cain")]))
    assert [p.part_id for p in out.section.parts] == ["answer"]
    assert out.section.parts[0].cited_ids == ("V1", "F1")


def test_a_stop_without_an_answer_has_no_section():
    out = answer_question("Q", "Spanish", gathered(), Scripted(reply()), KEY, token=TOKEN)
    assert out.section is None


# ---- the related topics --------------------------------------------------------------------------------------------

PARENT = evidence_section.PARENT
SEE = evidence_section.SEE_ALSO
KIN = evidence_section.FAMILY


def node(kind, name):
    return f"urn:test/id/{kind}/{name}"


class FakeStore:
    """Invented edges and claims; `structural` counts the capped store queries, `lookups` the label and range reads."""

    def __init__(self, edges=None, incoming=None, cross=None, labels=None, ranges=None):
        self.edges, self.incoming, self.cross = edges or {}, incoming or {}, cross or []
        self.names, self.ranges = labels or {}, ranges or {}
        self.structural = 0
        self.lookups = 0

    def neighbours(self, iri, properties):
        self.structural += 1
        return [e for e in self.edges.get(iri, []) if e.predicate in set(properties)]

    def claims_to_node(self, obj, predicates, limit=50):
        self.structural += 1
        return [SimpleNamespace(subject=s, votes=None) for p, s in self.incoming.get(obj, []) if p in set(predicates)]

    def claims_to_object(self, first, last, predicates=None, limit=20, *, inside=False):
        self.structural += 1
        return [SimpleNamespace(subject=s, votes=v) for s, v in self.cross]

    def passage_range(self, iri):
        self.lookups += 1
        return self.ranges.get(iri)

    def label(self, iri):
        self.lookups += 1
        return self.names.get(iri)


def edge(subject, predicate, obj):
    return Edge(subject, predicate, obj)


FAITH, GRACE, HOPE, LAW = (node("topic", n) for n in ("Faith", "Grace", "Hope", "Law"))
ISAAC, ABRAHAM, SARAH, ISHMAEL, JUDAH = (node("person", n) for n in ("Isaac", "Abraham", "Sarah", "Ishmael", "Judah"))
VOTED = node("searchtopic", "faith-search")


def related(store, facts, answer="Cain mato [V1].", verses=None, data=None, parts=()):
    verses = verses if verses is not None else [verse("GEN 4:8", SECRET)]
    data = data or gathered(verses, facts)
    out = answer_question("Q", "Spanish", data, Scripted(reply(answer)), KEY, token=TOKEN, parts=parts)
    return related_topics(store, data, out.evidence, out.section, parts), out


def test_the_topic_seeds_give_the_parent_then_the_subtopics_then_see_also():
    store = FakeStore(
        edges={FAITH: [edge(FAITH, PARENT, GRACE), edge(FAITH, SEE, HOPE)]},
        incoming={FAITH: [(PARENT, LAW)]},
        labels={GRACE: "Grace", HOPE: "Hope", LAW: "Law"},
    )
    found, _ = related(store, [fact("Faith", iri=FAITH, kind="topic", routes=("name",))])
    assert [(t.kind, t.label) for t in found.items] == [("topic", "Grace"), ("topic", "Law"), ("topic", "Hope")]
    assert {t.group for t in found.items} == {1}
    assert found.queries == store.structural == 3  # two for the seed, one for the cited verse run


def test_the_person_seeds_give_family_then_the_parents_then_the_tribe():
    store = FakeStore(
        edges={
            ISAAC: [
                edge(ISAAC, KIN[0], ISHMAEL),  # parentOf: a child
                edge(ISAAC, KIN[1], SARAH),  # siblingOf
                edge(ISAAC, KIN[2], ABRAHAM),  # partnerOf
                edge(ISAAC, KIN[3], JUDAH),  # memberOfTribe
            ]
        },
        incoming={ISAAC: [(KIN[0], ABRAHAM)]},
        labels={ISHMAEL: "Ishmael", SARAH: "Sarah", ABRAHAM: "Abraham", JUDAH: "Judah"},
    )
    found, _ = related(store, [fact("Isaac", iri=ISAAC, kind="person", routes=("name",))])
    assert [t.label for t in found.items] == ["Ishmael", "Sarah", "Abraham", "Judah"]
    assert all(t.kind == "person" and t.group == 2 for t in found.items)


def test_the_strongest_cross_references_of_the_cited_verses_not_in_the_evidence_at_most_three():
    targets = {f"urn:test/passage/{n}": (1_010_000 + n, 1_010_000 + n) for n in range(1, 7)}
    store = FakeStore(
        cross=[(iri, 10 - n) for n, iri in enumerate(targets, 1)] + [("urn:test/passage/in", 1)],
        ranges={**targets, "urn:test/passage/in": (1_004_008, 1_004_008)},
    )
    found, _ = related(store, [])
    refs = [t.label for t in found.items]
    assert refs == ["GEN 10:1", "GEN 10:2", "GEN 10:3"]
    assert all(t.group == 3 and t.kind == "passage" for t in found.items)
    assert found.queries == 1


def test_a_cross_reference_inside_the_evidence_is_left_out():
    store = FakeStore(cross=[("urn:test/passage/in", 9)], ranges={"urn:test/passage/in": (1_004_008, 1_004_008)})
    found, _ = related(store, [])
    assert found.items == ()


def test_themes_topics_reached_by_semantic_search_whose_passages_were_not_kept_come_last():
    kept = fact("Faith", iri=FAITH, kind="topic", routes=("name",))
    lost = fact(
        "Hope",
        iri=HOPE,
        kind="searchtopic",
        routes=("suggested by the model for T1: semantic search of topic esperanza",),
        model=True,
    )
    other = fact("Law", iri=LAW, kind="topic", routes=("suggested by the model for L1: semantic search of topic x",))
    store = FakeStore()
    data = gathered([verse("GEN 4:8", SECRET)], [kept, lost, other], model_phase=True)
    out = answer_question(
        "Q",
        "Spanish",
        gathered([verse("GEN 4:8", SECRET)], [kept]),
        Scripted(reply("[V1]")),
        KEY,
        token=TOKEN,
        parts=PARTS,
    )
    found = related_topics(store, data, out.evidence, out.section, PARTS)
    assert [(t.label, t.kind, t.group, t.voted) for t in found.items] == [("Hope", "searchtopic", 4, True)]


def test_a_node_the_answer_cites_is_left_out():
    store = FakeStore(
        edges={FAITH: [edge(FAITH, PARENT, GRACE), edge(FAITH, SEE, HOPE)]}, labels={GRACE: "Grace", HOPE: "Hope"}
    )
    cited = fact("Grace", iri=GRACE, kind="topic", routes=("name",))
    found, _ = related(
        store,
        [fact("Faith", iri=FAITH, kind="topic", routes=("name",)), cited],
        answer="Gracia [V1] [F2].",
    )
    assert [t.label for t in found.items] == ["Hope"]


def test_at_most_eight_in_the_order_of_the_design_and_the_queries_are_counted_and_capped():
    many = {f"urn:test/id/topic/c{n}": f"Child{n}" for n in range(10)}
    store = FakeStore(
        edges={
            FAITH: [edge(FAITH, PARENT, GRACE)],
            ISAAC: [edge(ISAAC, KIN[3], JUDAH)],
        },
        incoming={FAITH: [(PARENT, iri) for iri in many]},
        labels={GRACE: "Grace", JUDAH: "Judah", **many},
        cross=[("urn:test/passage/1", 5)],
        ranges={"urn:test/passage/1": (1_010_001, 1_010_001)},
    )
    facts = [
        fact("Faith", iri=FAITH, kind="topic", routes=("name",)),
        fact("Isaac", iri=ISAAC, kind="person", routes=("name",)),
    ]
    found, _ = related(store, facts)
    assert len(found.items) == RELATED_MAX == 8
    groups = [t.group for t in found.items]
    assert groups == sorted(groups) and groups[0] == 1
    assert found.queries == store.structural <= RELATED_QUERIES == 6


def test_all_four_groups_come_in_the_order_of_the_design():
    store = FakeStore(
        edges={FAITH: [edge(FAITH, PARENT, GRACE)], ISAAC: [edge(ISAAC, KIN[3], JUDAH)]},
        labels={GRACE: "Grace", JUDAH: "Judah"},
        cross=[("urn:test/passage/1", 5)],
        ranges={"urn:test/passage/1": (1_010_001, 1_010_001)},
    )
    kept = [
        fact("Faith", iri=FAITH, kind="topic", routes=("name",)),
        fact("Isaac", iri=ISAAC, kind="person", routes=("name",)),
    ]
    lost = fact(
        "Hope",
        iri=HOPE,
        kind="topic",
        routes=("suggested by the model for T1: semantic search of topic h",),
        model=True,
    )
    data = gathered([verse("GEN 4:8", SECRET)], [*kept, lost], model_phase=True)
    out = answer_question(
        "Q",
        "Spanish",
        gathered([verse("GEN 4:8", SECRET)], kept),
        Scripted(reply("[V1]")),
        KEY,
        token=TOKEN,
        parts=PARTS,
    )
    found = related_topics(store, data, out.evidence, out.section, PARTS)
    assert [(t.group, t.label) for t in found.items] == [(1, "Grace"), (2, "Judah"), (3, "GEN 10:1"), (4, "Hope")]


def test_many_seeds_never_pass_the_six_queries():
    facts = [fact(f"T{n}", iri=node("topic", f"s{n}"), kind="topic", routes=("name",)) for n in range(6)]
    facts += [fact(f"P{n}", iri=node("person", f"p{n}"), kind="person", routes=("name",)) for n in range(4)]
    store = FakeStore()
    found, _ = related(store, facts)
    assert store.structural == found.queries == 6


def test_unused_queries_of_a_group_pass_to_the_next():
    facts = [fact("Faith", iri=FAITH, kind="topic", routes=("name",))]  # a topic seed uses 2 of its 3 queries
    facts += [fact(f"P{n}", iri=node("person", f"p{n}"), kind="person", routes=("name",)) for n in range(4)]
    store = FakeStore()
    found, _ = related(store, facts)
    assert found.queries == store.structural == 6


def test_the_search_topics_are_marked_and_the_labels_are_graph_labels():
    store = FakeStore(edges={FAITH: [edge(FAITH, SEE, VOTED)]}, labels={VOTED: "faith"})
    found, _ = related(store, [fact("Faith", iri=FAITH, kind="topic", routes=("name",))])
    assert found.items[0].kind == "searchtopic" and found.items[0].voted
    text = "\n".join(found.lines("en"))
    assert "Related topics" in text and "searchtopic" in text and "user-voted" in text and "graph label" in text
    assert "tema" in "\n".join(found.lines("es")).lower()


def test_the_related_row_holds_the_counts_and_no_verse_text():
    store = FakeStore(edges={FAITH: [edge(FAITH, PARENT, GRACE)]}, labels={GRACE: "Grace"})
    found, _ = related(store, [fact("Faith", iri=FAITH, kind="topic", routes=("name",))])
    row = found.row()
    assert row["tool"] == "related" and row["queries"] == 3 and row["cap"] == RELATED_QUERIES
    assert row["topics"][0]["label"] == "Grace" and row["topics"][0]["kind"] == "topic"
    assert SECRET not in json.dumps(row)


def test_related_topics_are_deterministic():
    def once():
        store = FakeStore(edges={FAITH: [edge(FAITH, PARENT, GRACE)]}, labels={GRACE: "Grace"})
        return related(store, [fact("Faith", iri=FAITH, kind="topic", routes=("name",))])[0]

    assert once() == once()


def test_no_seed_no_query():
    store = FakeStore()
    found, _ = related(store, [], answer="sin ids", verses=[])
    assert found.items == () and found.queries == 0 and store.structural == 0


def test_the_evidence_is_still_built_the_same():
    assert build_evidence(result(), TOKEN).trace[0]["id"] == "F1"


def test_unlabeled_candidates_cannot_cause_unbounded_reads():
    many = {f"urn:test/id/topic/c{n}": None for n in range(200)}  # 200 children, none has a label
    store = FakeStore(
        edges={FAITH: [edge(FAITH, SEE, iri) for iri in many]},
        incoming={FAITH: [(PARENT, iri) for iri in many]},
        cross=[(f"urn:test/passage/{n}", 1) for n in range(200)],  # none has a range
    )
    found, _ = related(store, [fact("Faith", iri=FAITH, kind="topic", routes=("name",))])
    assert found.items == ()
    assert found.queries == store.structural <= RELATED_QUERIES
    assert found.lookups == store.lookups <= RELATED_LOOKUPS
    assert store.structural + store.lookups <= RELATED_QUERIES + RELATED_LOOKUPS


def test_a_node_is_read_once_and_one_that_cannot_be_labeled_within_the_cap_is_skipped():
    names = {f"urn:test/id/topic/c{n}": f"C{n}" for n in range(RELATED_LOOKUPS + 5)}
    store = FakeStore(edges={FAITH: [edge(FAITH, SEE, iri) for iri in names]}, labels=names)
    found, _ = related(store, [fact("Faith", iri=FAITH, kind="topic", routes=("name",))])
    assert len(found.items) == RELATED_MAX and store.lookups <= RELATED_LOOKUPS
    once = FakeStore(edges={FAITH: [edge(FAITH, SEE, GRACE), edge(FAITH, PARENT, GRACE)]}, labels={GRACE: "Grace"})
    related(once, [fact("Faith", iri=FAITH, kind="topic", routes=("name",))])
    assert once.lookups == 1


def test_equal_votes_are_ordered_by_node_id_whatever_the_store_order():
    ranges = {f"urn:test/passage/{c}": (1_010_000 + n, 1_010_000 + n) for n, c in enumerate("abc", 1)}
    for order in (list(ranges), list(reversed(ranges))):
        store = FakeStore(cross=[(iri, 5) for iri in order], ranges=ranges)
        found, _ = related(store, [])
        assert [t.label for t in found.items] == ["GEN 10:1", "GEN 10:2", "GEN 10:3"]


def test_the_file_rows_hide_the_text_of_the_model_items_in_the_routes():
    item = "SECRETITEM"
    data = gathered(
        [verse("GEN 4:8", SECRET, (f"suggested by the model: name lookup of {item}",), model=True)],
        [fact("Cain", iri="x:/id/person/CAIN", routes=(f"bridge of the name {item}",))],
        model_phase=True,
    )
    out = answer_question("Q", "Spanish", data, Scripted(reply("[V1] [F1]")), KEY, token=TOKEN)
    console = json.dumps(out.section.row())
    assert item in console  # the console row keeps them
    raw = json.dumps(ask.file_section_row(out.section, lambda route: route.replace(item, "<item>")))
    assert item not in raw and SECRET not in raw and "name lookup of <item>" in raw


def test_a_store_without_the_later_routes_data_gives_no_error_and_no_related_topics():
    facts = [
        fact("Faith", iri=FAITH, kind="topic", routes=("name",)),
        fact("Isaac", iri=ISAAC, kind="person", routes=("name",)),
    ]
    found, _ = related(FakeStore(), facts)  # no parent, sub-topic, family, tribe or cross-reference edge at all
    assert found.items == () and found.queries <= RELATED_QUERIES
    assert found.row()["topics"] == [] and found.lines("es") == []


def test_a_long_graph_label_is_cut_in_the_reference_and_in_the_related_topic():
    long = "L" * 500
    data = gathered([verse("GEN 4:8", SECRET)], [fact(long, iri="x:/id/person/CAIN", routes=("name",))])
    out = answer_question("Q", "Spanish", data, Scripted(reply("[V1] [F1]")), KEY, token=TOKEN)
    reference = out.section.parts[0].references[1]
    assert long not in reference and "\u2026" in reference
    assert long not in json.dumps(out.section.row()) and long not in "\n".join(out.section.lines("es"))
    store = FakeStore(edges={FAITH: [edge(FAITH, SEE, GRACE)]}, labels={GRACE: long})
    found, _ = related(store, [fact("Faith", iri=FAITH, kind="topic", routes=("name",))])
    assert len(found.items[0].label) == LABEL_CHARS and found.items[0].label.endswith("\u2026")
    assert long not in json.dumps(found.row()) and long not in "\n".join(found.lines("en"))


def test_only_the_first_routes_are_shown_and_the_count_of_the_rest():
    routes = tuple(f"route {n}" for n in range(SHOWN_ROUTES + 2))
    data = gathered([verse("GEN 4:8", SECRET, routes)])
    out = answer_question("Q", "Spanish", data, Scripted(reply("[V1]")), KEY, token=TOKEN)
    shown = out.section.row()["parts"][0]["routes"][0]
    assert shown == "; ".join(routes[:SHOWN_ROUTES]) + " (+2)"
    assert routes[SHOWN_ROUTES] not in shown and SHOWN_ROUTES == 2


def test_a_part_with_only_uncited_chunks_is_still_listed():
    out = run("Respuesta sin ids.\n\nTema de fondo T1: la envidia\nSin ids.\n\nTema de fondo T2: el perdon\nSin ids.")
    answer_part = out.section.parts[0]
    assert answer_part.cited_ids == () and answer_part.also_ids
    lines = "\n".join(out.section.lines("es"))
    assert "Respuesta" in lines and "También en la evidencia" in lines and "GEN 4:8-9" in lines


def test_the_theme_head_shows_the_plan_text_in_the_console_but_the_file_row_does_not():
    section = run().section
    assert section.parts[1].title == "la envidia" and section.parts[0].title == ""
    assert "Tema de fondo T1: la envidia" in "\n".join(section.lines("es"))
    assert "la envidia" not in json.dumps(section.row())


def test_the_subtopics_the_gather_already_read_cost_no_query_here():
    import dataclasses

    store = FakeStore(edges={FAITH: [edge(FAITH, PARENT, GRACE)]}, labels={GRACE: "Grace", LAW: "Law", HOPE: "Hope"})
    data = dataclasses.replace(
        gathered([verse("GEN 4:8", SECRET)], [fact("Faith", iri=FAITH, kind="topic", routes=("name",))]),
        subtopics=((FAITH, (LAW, HOPE)),),
    )
    found, _ = related(store, [], data=data)
    assert [t.label for t in found.items] == ["Grace", "Law", "Hope"]
    assert found.queries == store.structural == 2  # the parent read and the cited verse run; no sub-topic read


def test_a_parent_the_gather_read_with_no_children_is_not_read_again_and_an_unknown_parent_is():
    store = FakeStore(incoming={FAITH: [(PARENT, LAW)]}, labels={LAW: "Law"})
    fact_faith = fact("Faith", iri=FAITH, kind="topic", routes=("name",))
    base = gathered([verse("GEN 4:8", SECRET)], [fact_faith])
    read_empty = dataclasses.replace(base, subtopics=((FAITH, ()),))
    found, _ = related(store, [], data=read_empty)
    assert (
        found.items == () and found.queries == store.structural == 2
    )  # neighbours and the verse run, no sub-topic read
    store = FakeStore(incoming={FAITH: [(PARENT, LAW)]}, labels={LAW: "Law"})
    found, _ = related(store, [], data=dataclasses.replace(base, subtopics=((GRACE, ()),)))
    assert [t.label for t in found.items] == ["Law"] and found.queries == store.structural == 3
