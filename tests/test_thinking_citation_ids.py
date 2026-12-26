"""TASK-166 (AC-FR027-15): citation by evidence id and the genuine-violation rule, scripted answers, offline."""

from test_thinking_answer import KEY, TOKEN, Scripted, fact, gathered, reply, verse

from bible_ontology.answer_labels import CONFIDENCE_LABELS
from bible_ontology.thinking_answer import answer_question, build_system_prompt

DIRECT = CONFIDENCE_LABELS["direct"]


def evidence_result():
    # V1 = GEN 4:8-9 (one run), V2 = GEN 4:25; F1 and F2 are the two graph facts.
    return gathered(
        verses=[verse("GEN 4:8"), verse("GEN 4:9"), verse("GEN 4:25")],
        facts=[fact("Cain", iri="x:1"), fact("Abel", iri="x:2")],
    )


def run(text):
    return answer_question("Quien?", "Spanish", evidence_result(), Scripted(reply(text)), KEY, token=TOKEN)


def test_the_evidence_ids_are_the_ones_the_tests_assume():
    out = run("[V1]")
    ids = {row["id"]: row["references"] for row in out.evidence.trace}
    assert ids["V1"] == ["GEN 4:8", "GEN 4:9"] and ids["V2"] == ["GEN 4:25"]
    assert set(ids) == {"V1", "V2", "F1", "F2"}


def test_a_valid_verse_id_is_a_citation_and_renders_as_its_references():
    out = run("Caín mató a Abel [V1].")
    assert out.stop_reason == "answer" and out.unread_citations == () and out.notes == ()
    assert "V1" not in out.content and "GEN 4:8-9" in out.content


def test_a_valid_fact_id_is_a_graph_citation_and_renders_as_the_node():
    out = run(f"Caín es persona del grafo [F1] ({CONFIDENCE_LABELS['graph']}) y [V2].")
    assert out.stop_reason == "answer" and out.unread_citations == ()
    assert "F1" not in out.content and "graph" in out.content and "GEN 4:25" in out.content


def test_only_fact_ids_are_a_valid_id_so_not_uncited():
    out = run("Solo el grafo lo dice [F2].")
    assert out.stop_reason == "answer" and out.unread_citations == ()


def test_an_unknown_id_fails_and_stays_visible():
    out = run("Véase [V1] y [V9] y [F7].")
    assert out.unread_citations == ("V9", "F7")
    assert "[V9]" in out.content and "[F7]" in out.content and "GEN 4:8-9" in out.content
    assert any("V9" in n for n in out.notes)


def test_several_ids_in_one_point_and_a_range_of_ids():
    out = run("Punto [V1, V2] y también [F1; F2].")
    assert out.unread_citations == () and "GEN 4:8-9" in out.content and "GEN 4:25" in out.content
    ranged = run("Punto [V1-V2] y [F1\u2013F2].")
    assert ranged.unread_citations == () and "GEN 4:25" in ranged.content
    assert "V2" not in ranged.content and "F2" not in ranged.content
    assert run("Punto [V1-V3].").unread_citations == ("V3",)


def test_no_valid_id_while_the_evidence_has_verses_is_uncited():
    assert run("Fue su hermano, sin citar.").stop_reason == "uncited"
    assert run("Fue su hermano [V9].").stop_reason == "uncited"
    # a plain reference to a read verse is no longer a citation
    assert run("Fue su hermano (GEN 4:8).").stop_reason == "uncited"


def test_a_direct_point_supported_only_by_an_unread_plain_reference_fails():
    out = run(f"Evidencia\n- Moisés fue hallado ({DIRECT}) EXO 2:10.\n- Caín [V1]")
    assert out.stop_reason == "answer"
    assert out.unread_citations == ("EXO 2:10",)


def test_a_direct_point_with_an_id_or_a_read_plain_reference_does_not_fail():
    out = run(f"- Dato ({DIRECT}) [V1] y EXO 2:10.\n- Otro ({DIRECT}) GEN 4:8 y EXO 2:10, [F1]")
    assert out.unread_citations == ()
    assert out.named_outside == ("EXO 2:10",)


def test_other_plain_references_are_notes_that_do_not_fail():
    text = "Evidencia\n- Caín [V1] (inferido)\nLo que no se encontró\nEXO 2:10 no está en la evidencia."
    out = run(text)
    assert out.stop_reason == "answer" and out.unread_citations == ()
    assert out.named_outside == ("EXO 2:10",)
    assert any(n.startswith("named outside the evidence") and "EXO 2:10" in n for n in out.notes)


def test_a_direct_point_may_continue_on_the_next_line():
    out = run(f"- Moisés ({DIRECT})\n  véase EXO 2:10.\n- Caín [V1]")
    assert out.unread_citations == ("EXO 2:10",)


def test_the_prompt_asks_for_ids_not_references():
    prompt = build_system_prompt()
    assert "[V3]" in prompt and "[F7]" in prompt and "evidence id" in prompt
    assert "Cite only references of verses" not in prompt
