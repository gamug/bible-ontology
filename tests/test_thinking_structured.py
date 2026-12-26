"""TASK-167 (AC-FR027-17, AC-FR027-23): the structured thinking prompt, the coverage line and the fixed labels."""

import json

from test_thinking_answer import KEY, TOKEN, Scripted, fact, gathered, reply, verse

from bible_ontology import answer_labels
from bible_ontology.answer_labels import LABELS, label, label_column
from bible_ontology.thinking_answer import answer_question, build_evidence, build_messages, build_system_prompt
from bible_ontology.thinking_plan import PlanPart

REASON = "SECRET-REASON-TEXT"
PARTS = (
    PlanPart("L1", "literal", "quien mato a Abel", "event", REASON),
    PlanPart("T1", "underlying", "la envidia", "theological", REASON),
    PlanPart("T2", "underlying", "el perdon", "theological", REASON),
)


def result():
    # V1 = GEN 4:8 serves L1, V2 = GEN 4:25 serves T1; F1 serves T2 (plan-phase routes name the part).
    return gathered(
        verses=[
            verse("GEN 4:8", "TEXTO-UNO", ("suggested by the model for L1: x",), model=True),
            verse("GEN 4:25", "TEXTO-DOS", ("suggested by the model for T1: y",), model=True),
        ],
        facts=[fact("Cain", iri="x:1", routes=("suggested by the model for T2: z",), model=True)],
        model_phase=True,
    )


def run(text, language="Spanish", parts=PARTS):
    transport = Scripted(reply(text))
    out = answer_question("Quien?", language, result(), transport, KEY, token=TOKEN, parts=parts)
    return out, transport


FULL = """\
Sobre la premisa de la pregunta
Cain no fue el primero en nacer de Eva sin mas. [V1]

Respuesta
Cain mato a Abel. [V1]

Tema de fondo T1: la envidia
La ofrenda de Abel fue aceptada [V2].

Tema de fondo T2: el perdon
Sin ids aqui.

Lecturas posibles
Una lectura [V1]. Otra lectura [V2].

Lo que no se encontro
Nada mas.

COVERAGE L1=supported T1=partial T2=supported
"""


def test_the_user_message_lists_the_parts_and_the_serves_headers_without_the_reasons():
    out, transport = run("Respuesta [V1].")
    user = transport.calls[0][0]["messages"][1]["content"]
    assert "L1 (literal, event): quien mato a Abel" in user
    assert "T1 (underlying, theological): la envidia" in user
    assert user.index("L1 (literal") < user.index("<<<DATA-")
    assert "serves: L1" in user and "serves: T1" in user and "serves: T2" in user
    assert REASON not in json.dumps(transport.calls[0][0])
    assert out.stop_reason == "answer"


def test_no_verse_text_outside_the_fence():
    _, transport = run("Respuesta [V1].")
    messages = transport.calls[0][0]["messages"]
    user = messages[1]["content"]
    outside = messages[0]["content"] + user[: user.index("<<<DATA-")]
    assert "TEXTO-UNO" not in outside and "TEXTO-DOS" not in outside
    assert "TEXTO-UNO" in user


def test_without_parts_the_message_has_no_part_list_and_no_serves():
    evidence = build_evidence(result(), TOKEN)
    user = build_messages("Quien?", "Spanish", evidence, TOKEN)[1]["content"]
    assert "serves:" not in user and "L1 (" not in user


def test_the_system_prompt_holds_the_contract_in_the_label_language():
    prompt = build_system_prompt()
    for key in ("premise", "answer", "theme", "readings", "missing"):
        assert LABELS[key][0] in prompt
    assert "COVERAGE" in prompt and "supported" in prompt and "not-found" in prompt
    assert "do not name or favour" in prompt and "[V3]" in prompt
    english = build_system_prompt("en")
    assert LABELS["answer"][1] in english and LABELS["answer"][0] not in english
    assert build_system_prompt() == prompt


def test_the_request_is_still_one_thinking_call_without_tools_or_temperature():
    _, transport = run(FULL)
    assert len(transport.calls) == 1
    request = transport.calls[0][0]
    assert request["thinking"] == {"type": "enabled"} and "tools" not in request and "temperature" not in request
    assert set(request) == {"model", "messages", "thinking", "reasoning_effort", "max_tokens"}


def test_the_sections_are_rendered_in_order_with_the_coverage_last_and_the_line_removed():
    out, _ = run(FULL)
    text = out.content
    assert "COVERAGE" not in text
    order = [
        "Sobre la premisa de la pregunta",
        "Respuesta",
        "Tema de fondo: la envidia",
        "Tema de fondo: el perdon",
        "Lo que no se encontr",
        "Cobertura",
    ]
    positions = [text.index(item) for item in order]
    assert positions == sorted(positions)
    assert "Lecturas posibles (la evidencia reunida no lo resuelve)" in text  # the readings block, table wording
    assert text.index("Tema de fondo: el perdon") < text.index("Lecturas posibles") < text.index("Lo que no se encontr")
    assert "GEN 4:8" in text and "V1" not in text


def test_the_sections_follow_the_plan_order_whatever_the_reply_order():
    swapped = (
        "Respuesta\nA [V1]\n\nTema de fondo T2: x\nB [V1]\n\nTema de fondo T1: y\nC [V2]\n\nCOVERAGE L1=supported\n"
    )
    out, _ = run(swapped)
    assert out.content.index("la envidia") < out.content.index("el perdon")


def test_a_valid_coverage_line_is_shown_with_the_table_values_and_stored():
    out, _ = run(FULL)
    assert out.coverage == (("L1", "supported"), ("T1", "partial"), ("T2", "not-found"))  # T2 cites no id
    assert "L1: respaldado" in out.content and "T1: parcial" in out.content and "T2: no encontrado" in out.content


def test_a_part_whose_section_cites_no_id_is_not_found_whatever_the_line_says():
    out, _ = run(FULL)
    assert dict(out.coverage)["T2"] == "not-found"
    assert "Sin ids aqui" not in out.content  # no text from memory: the fixed line replaces it
    assert LABELS["not_covered"][0] in out.content
    literal, _ = run(
        "Respuesta\nSin ids.\n\nTema de fondo T1: x\nA [V2].\n\nCOVERAGE L1=supported T1=supported T2=supported"
    )
    assert dict(literal.coverage)["L1"] == "not-found"


def test_a_theme_with_no_section_is_not_covered():
    out, _ = run("Respuesta\nCain [V1]\n\nCOVERAGE L1=supported T1=supported T2=supported")
    assert dict(out.coverage) == {"L1": "supported", "T1": "not-found", "T2": "not-found"}
    assert out.content.count(LABELS["not_covered"][0]) == 2


def test_a_missing_coverage_line_gives_unknown_and_a_note():
    out, _ = run(FULL.replace("COVERAGE L1=supported T1=partial T2=supported\n", ""))
    assert dict(out.coverage) == {"L1": "unknown", "T1": "unknown", "T2": "not-found"}
    assert any("coverage" in note.lower() for note in out.notes)
    assert "L1: sin determinar" in out.content


def test_an_invalid_value_or_a_missing_part_is_unknown_for_that_part():
    out, _ = run(FULL.replace("COVERAGE L1=supported T1=partial T2=supported", "COVERAGE L1=great T2=supported"))
    assert dict(out.coverage) == {"L1": "unknown", "T1": "unknown", "T2": "not-found"}
    assert any("coverage" in note.lower() for note in out.notes)


def test_the_labels_come_from_the_table_whatever_the_reply_writes():
    wild = (
        "## Answer\nCain [V1]\n\n**Underlying theme T1: la envidia**\nA [V2]\n\n"
        "Underlying theme T2\nB [V1]\n\nWhat was not found\nNada\n\nCOVERAGE L1=supported T1=supported T2=partial\n"
    )
    out, _ = run(wild)
    text = out.content
    assert "Respuesta" in text and "Tema de fondo: la envidia" in text and "Lo que no se encontr" in text
    assert "Answer" not in text and "Underlying" not in text and "What was not found" not in text
    assert "L1: respaldado" in text and "T2: parcial" in text and "supported" not in text


def test_english_uses_the_english_column_and_prints_no_spanish_label():
    out, transport = run(FULL, language="English")
    text = out.content
    assert LABELS["answer"][1] in text and LABELS["missing"][1] in text and LABELS["coverage"][1] in text
    assert "Underlying theme: la envidia" in text and "L1: supported" in text and "T1: partial" in text
    assert "Respuesta" not in text and "Cobertura" not in text and "respaldado" not in text
    assert LABELS["answer"][1] in transport.calls[0][0]["messages"][0]["content"]


def test_an_unknown_language_falls_back_to_spanish_and_notes_it():
    out, _ = run(FULL, language="Klingon")
    assert "Respuesta" in out.content and "L1: respaldado" in out.content
    assert any("Klingon" in note for note in out.notes)
    quiet, _ = run(FULL, language="Spanish")
    assert not any("Spanish" in note for note in quiet.notes)


def test_the_label_table():
    assert label_column("en") == "en" and label_column("English") == "en"
    assert label_column("es") == "es" and label_column("Spanish") == "es" and label_column("French") == "es"
    assert label("answer") == "Respuesta" and label("answer", "en") == "Answer"
    assert label("not-found", "en") == "not found" and label("unknown") == "sin determinar"
    assert answer_labels.ANSWER_LABELS["answer"] == "Respuesta"
    assert answer_labels.CONFIDENCE_LABELS["direct"] == "texto directo"
    assert all(len(pair) == 2 and all(pair) for pair in LABELS.values())
    for key in ("premise", "answer", "theme", "readings", "not_covered", "missing", "coverage", "evidence", "also",
                "numbering", "related", "clarify", "supported", "partial", "not-found", "unknown",
                "direct", "inferred", "graph"):  # fmt: skip
        assert key in LABELS


def test_an_english_direct_point_is_still_checked_as_direct():
    text = "Respuesta\nCain mato a Abel (direct text) GEN 4:99.\n\nCOVERAGE L1=supported T1=supported T2=supported"
    out, _ = run(text, language="English")
    assert "GEN 4:99" in out.unread_citations


def test_an_unstructured_reply_is_kept_as_written_with_its_ids_mapped():
    out, _ = run("Solo texto libre [V1].\nCOVERAGE L1=supported T1=supported T2=supported")
    assert "Solo texto libre" in out.content and "GEN 4:8" in out.content and "COVERAGE" not in out.content
    assert dict(out.coverage)["L1"] == "supported"  # the whole text is the answer section


def test_no_plan_no_coverage():
    out, _ = run("Respuesta\nCain [V1]\n\nLo que no se encontro\nNada", parts=())
    assert out.coverage == () and "Cobertura" not in out.content and "Respuesta" in out.content


# ---- round 1 review -------------------------------------------------------------------------------------------------


def test_a_fallback_plan_sends_the_request_of_no_plan():
    from bible_ontology.thinking_answer import plan_layers, plan_parts
    from bible_ontology.thinking_plan import fallback_plan

    plan = fallback_plan("Quien?", "transport")
    sent = Scripted(reply("Respuesta\nA [V1]"))
    answer_question(
        "Quien?", "Spanish", result(), sent, KEY, token=TOKEN, layers=plan_layers(plan), parts=plan_parts(plan)
    )
    plain = Scripted(reply("Respuesta\nA [V1]"))
    answer_question("Quien?", "Spanish", result(), plain, KEY, token=TOKEN)
    assert sent.calls[0][0] == plain.calls[0][0]
    assert "Parts of the question" not in json.dumps(sent.calls[0][0])


def test_only_the_exact_coverage_line_is_taken_for_the_machine_line():
    prose = "Coverage of this theme is wide."
    out, _ = run(FULL.replace("Una lectura [V1].", prose))
    assert prose in out.content and "COVERAGE" not in out.content
    word = "COVERAGE of the topic is wide"
    out, _ = run(FULL.replace("Una lectura [V1].", word))
    assert word in out.content  # not a machine line: no `ID=value` entries


def test_the_coverage_line_is_removed_from_the_printed_text():
    out, _ = run(FULL)
    assert "COVERAGE" not in out.content and "L1=supported" not in out.content and "T1=partial" not in out.content


def test_a_heading_without_the_accent_still_matches():
    out, _ = run("Respuesta\nCain [V1]\n\nLo que no se encontro\nNada\n\nCOVERAGE L1=supported T1=partial T2=partial")
    assert "Lo que no se encontró\nNada" in out.content
    assert "Sobre la premisa" not in out.content
    out, _ = run("SOBRE LA PREMISA DE LA PREGUNTA\nX\n\nRespuesta\nCain [V1]\n\nCOVERAGE L1=supported", parts=())
    assert out.content.startswith("Sobre la premisa de la pregunta\nX")


def test_a_theme_heading_with_an_unknown_or_repeated_id_is_kept_and_noted():
    text = (
        "Respuesta\nCain [V1]\n\nTema de fondo T1: la envidia\nA [V2]\n\n"
        "Tema de fondo T1: otra vez\nB [V2]\n\nTema de fondo T9: nada\nC [V2]\n\n"
        "COVERAGE L1=supported T1=supported T2=supported"
    )
    out, _ = run(text)
    assert "otra vez" in out.content and "T9: nada" in out.content  # kept under the previous section
    assert any("T1" in n and "heading" in n for n in out.notes) and any("T9" in n and "heading" in n for n in out.notes)
    clean, _ = run(FULL)
    assert not any("heading" in n for n in clean.notes)


# ---- round 2 review -------------------------------------------------------------------------------------------------


def test_a_reply_wrapped_in_a_code_fence_prints_no_fence_line():
    fenced = "```markdown\n" + FULL + "```\n"
    out, _ = run(fenced)
    assert "```" not in out.content and out.content.startswith("Sobre la premisa de la pregunta")
    assert dict(out.coverage)["L1"] == "supported"
    plain, _ = run(FULL)
    assert out.content == plain.content


def test_a_heading_outside_the_contract_is_printed_as_plain_text():
    text = "Respuesta\nA [V1]\n\n## Evidencia\nB [V1]\n\n**Otra cosa**\nC\n\nCOVERAGE L1=supported"
    out, _ = run(text, parts=PARTS[:1])
    assert "#" not in out.content and "**" not in out.content
    assert "Evidencia\nB" in out.content and "Otra cosa\nC" in out.content
    assert out.content.index("Respuesta") < out.content.index("Evidencia") < out.content.index("Cobertura")
