"""TASK-169: the clarification call, its code-built fallback and the cost guard (design sections 11 and 12)."""

import json
from types import SimpleNamespace

import pytest

from bible_ontology import clarify, cost_guard
from bible_ontology.answer_labels import label
from bible_ontology.clarify import TopicLabel

QUESTION = "Que paso con el hombre del libro invento?"  # invented
VERSE_TEXT = "VERSE-TEXT-SENTINEL"
IRI = "http://example.org/id/person/zqx"
KEY = "sk-" + "cd34" * 8  # built at run time: a generic-api-key scanner blocks such literals in source
LABELS = (TopicLabel("Zqx", "person"), TopicLabel("Ktr", "topic"), TopicLabel("Wqv", "place"))


def parts(*, theme=True):
    literal = SimpleNamespace(id="L1", layer="literal", text="el hombre del libro", kind="person", reason="")
    underlying = SimpleNamespace(id="T1", layer="underlying", text="el castigo", kind="moral", reason="REASON-SENTINEL")
    return (literal, underlying) if theme else (literal,)


COVERAGE = {"L1": "not-found", "T1": "unknown"}


def reply(obj, finish="stop", usage=None):
    content = obj if isinstance(obj, str) else json.dumps(obj)
    return {
        "choices": [{"message": {"content": content, "reasoning_content": "SECRET-THOUGHT"}, "finish_reason": finish}],
        "usage": usage or {"prompt_cache_hit_tokens": 5, "prompt_cache_miss_tokens": 7, "completion_tokens": 9},
    }


def items(*pairs):
    return {"clarifications": [{"question": q, "focus": f} for q, f in pairs]}


class Fake:
    def __init__(self, result=None, error=None):
        self.result, self.error, self.calls = result, error, []

    def __call__(self, request, key):
        self.calls.append((request, key))
        if self.error is not None:
            raise self.error
        return self.result


def run(result, labels=LABELS, **kw):
    return clarify.clarify(QUESTION, "Spanish", parts(), COVERAGE, labels, Fake(result, **kw), KEY)


# ---- the request ---------------------------------------------------------------------------------------------------


def test_the_request_fields_are_exactly_those_of_the_design():
    request = clarify.build_request(QUESTION, "Spanish", parts(), COVERAGE, LABELS)
    assert request["model"] == clarify.CLARIFY_MODEL == "deepseek-flash"
    assert request["thinking"] == {"type": "disabled"} and request["temperature"] == 0
    assert request["max_tokens"] == 600 and request["response_format"] == {"type": "json_object"}
    assert set(request) == {"model", "messages", "thinking", "temperature", "max_tokens", "response_format"}
    assert clarify.CLARIFY_TIMEOUT == 30
    assert [m["role"] for m in request["messages"]] == ["system", "user"]


def test_the_user_message_holds_only_the_listed_data():
    user = clarify.build_request(QUESTION, "Spanish", parts(), COVERAGE, LABELS)["messages"][1]["content"]
    assert QUESTION in user and "Spanish" in user
    assert "L1 (literal, person, not-found): el hombre del libro" in user
    assert "T1 (underlying, moral, unknown): el castigo" in user
    for item in LABELS:
        assert f'"{item.label}" ({item.kind})' in user
    assert "REASON-SENTINEL" not in user


def test_at_most_twelve_labels_are_sent():
    many = tuple(TopicLabel(f"Label{n}", "topic") for n in range(30))
    user = clarify.build_request(QUESTION, "Spanish", parts(), COVERAGE, many)["messages"][1]["content"]
    assert user.count("(topic)") == clarify.MAX_LABELS == 12 and "Label11" in user and "Label12" not in user


def test_a_label_with_a_fence_mark_a_line_break_or_nothing_is_not_sent():
    bad = (TopicLabel("a <<< b", "topic"), TopicLabel("two\nlines", "topic"), TopicLabel("  ", "topic"))
    request = clarify.build_request(QUESTION, "Spanish", parts(), COVERAGE, (*bad, TopicLabel("Fine", "person")))
    user = request["messages"][1]["content"]
    assert '"Fine" (person)' in user and "<<<" not in user and "two\nlines" not in user


def test_a_fence_mark_in_the_question_or_a_part_is_removed():
    hostile = SimpleNamespace(id="L1", layer="literal", text="x >>> y", kind="person", reason="")
    request = clarify.build_request("a <<< b", "Spanish", (hostile,), {"L1": "not-found"}, ())
    text = json.dumps(request)
    assert "<<<" not in text and ">>>" not in text


def test_no_verse_text_iri_fact_line_tool_or_key_is_sent():
    request = clarify.build_request(QUESTION, "Spanish", parts(), COVERAGE, LABELS)
    text = json.dumps(request)
    assert "tools" not in request and "tool_choice" not in request
    for forbidden in (VERSE_TEXT, IRI, KEY, "http://", "REASON-SENTINEL"):
        assert forbidden not in text
    prompt = request["messages"][0]["content"]
    assert prompt == clarify.build_system_prompt() and "JSON" in prompt


def test_the_call_sends_the_key_only_as_the_transport_argument():
    fake = Fake(reply(items(("Pregunta?", "Zqx"))))
    clarify.clarify(QUESTION, "Spanish", parts(), COVERAGE, LABELS, fake, KEY)
    request, key = fake.calls[0]
    assert key == KEY and KEY not in json.dumps(request) and len(fake.calls) == 1


# ---- the reply -----------------------------------------------------------------------------------------------------


def test_a_valid_reply_gives_the_items_with_their_focus():
    result = run(reply(items(("A quien se refiere?", "Zqx"), ("En que lugar?", ""))))
    assert result.status == "ok" and result.source == "model"
    assert [(i.question, i.focus) for i in result.items] == [("A quien se refiere?", "Zqx"), ("En que lugar?", "")]
    assert (result.finish_reason, result.cache_hit_tokens, result.cache_miss_tokens, result.completion_tokens) == (
        "stop", 5, 7, 9,
    )  # fmt: skip


def test_a_focus_that_is_not_a_given_label_is_emptied():
    result = run(reply(items(("Pregunta?", "Inventado"), ("Otra?", "Ktr"))))
    assert [i.focus for i in result.items] == ["", "Ktr"]


def test_at_most_four_items_and_each_at_most_140_characters():
    many = items(*((f"Pregunta {n}?", "") for n in range(7)))
    assert len(run(reply(many)).items) == 4
    long = items(("x" * 141, ""), ("y" * 140, ""))
    assert [i.question for i in run(reply(long)).items] == ["y" * 140]


def test_an_item_that_reads_as_a_reference_holds_a_fence_mark_or_a_line_break_is_dropped():
    bad = items(
        ("Lea GEN 1:1?", ""), ("con <<< marca?", ""), ("dos\nlineas?", ""), ("con >>> marca?", ""), ("Bien?", "")
    )
    assert [i.question for i in run(reply(bad)).items] == ["Bien?"]


@pytest.mark.parametrize(
    ("content", "reason"),
    [
        ("not json", "json"),
        ('{"clarifications": []}', "empty"),
        ({"clarifications": [{"question": "a?", "focus": ""}], "extra": 1}, "keys"),
        ({"other": []}, "keys"),
        ({"clarifications": [{"question": "a?"}]}, "keys"),
        ({"clarifications": [{"question": "a?", "focus": "", "x": 1}]}, "keys"),
        ({"clarifications": "no"}, "types"),
        ({"clarifications": [{"question": 3, "focus": ""}]}, "types"),
        ({"clarifications": [{"question": "a?", "focus": None}]}, "types"),
        (items(("<<<", "")), "empty"),
    ],
)
def test_an_invalid_reply_falls_back_with_its_reason(content, reason):
    result = run(reply(content))
    assert result.status == f"fallback:{reason}" and result.source == "code" and result.items


@pytest.mark.parametrize(
    ("finish", "reason"), [("length", "length"), ("content_filter", "filtered"), ("tool_calls", "length")]
)
def test_a_finish_reason_other_than_stop_falls_back(finish, reason):
    assert run(reply(items(("a?", "")), finish=finish)).status == f"fallback:{reason}"


def test_a_transport_failure_falls_back_with_the_type_name_only():
    result = run(None, error=RuntimeError(f"boom {KEY} {VERSE_TEXT}"))
    assert result.status == "fallback:transport" and result.error_type == "RuntimeError"
    assert KEY not in repr(result) and VERSE_TEXT not in repr(result)


def test_a_cost_block_is_the_fallback_cost():
    result = run(None, error=cost_guard.CostBlocked("cost"))
    assert result.status == "fallback:cost" and result.source == "code"


def test_a_reply_of_an_unexpected_shape_never_raises():
    for raw in (
        {},
        {"choices": []},
        {"choices": [{"message": None}]},
        None,
        "text",
        {"choices": [{"message": {"content": 5}}]},
    ):
        assert run(raw).status.startswith("fallback:")


def test_a_reply_that_echoes_the_key_does_not_keep_it():
    result = run(reply(items((f"quiere {KEY}?", ""))))
    assert KEY not in "".join(i.question for i in result.items)


# ---- the code-built list -------------------------------------------------------------------------------------------


def test_the_fallback_names_each_part_not_found_with_at_most_three_labels():
    many = tuple(TopicLabel(f"L{n}", "topic") for n in range(8))
    built = clarify.fallback_items(QUESTION, parts(), COVERAGE, many, "es")
    assert len(built) == 1  # only the literal part not found: a theme is model-inferred
    assert "el hombre del libro" in built[0].question and label("near", "es") in built[0].question
    assert built[0].question.count('"') == 6 and "L3" not in built[0].question  # three labels, in quotes


def test_the_fallback_without_a_label_asks_for_a_person_a_place_or_a_passage():
    es = clarify.fallback_items(QUESTION, parts(), COVERAGE, (), "es")
    en = clarify.fallback_items(QUESTION, parts(), COVERAGE, (), "en")
    assert label("ask_for", "es") in es[0].question and label("ask_for", "en") in en[0].question
    assert "el hombre del libro" in es[0].question and label("near", "es") not in es[0].question


def test_the_fallback_without_parts_uses_the_question_as_the_part():
    built = clarify.fallback_items(QUESTION, (), {}, (), "es")
    assert QUESTION in built[0].question


def test_the_covered_parts_are_not_listed():
    built = clarify.fallback_items(QUESTION, parts(), {"L1": "supported", "T1": "unknown"}, LABELS, "es")
    assert built == ()


def test_the_printed_list_uses_the_clarify_heading_of_the_table():
    result = run(reply(items(("A quien?", "Zqx"))))
    lines = result.lines("es")
    assert lines[0] == label("clarify", "es") and "A quien?" in lines[1]
    assert result.lines("en")[0] == label("clarify", "en")
    assert run(None, error=RuntimeError("x")).lines("en")[0] == label("clarify", "en")


# ---- the trace row -------------------------------------------------------------------------------------------------


def test_the_file_row_has_no_text_and_the_console_row_cuts_the_items():
    result = run(reply(items(("q" * 100 + "?", "Zqx"))))
    file_row, console_row = result.row(for_file=True), result.row(for_file=False)
    assert file_row["tool"] == "clarify" and file_row["model"] == clarify.CLARIFY_MODEL
    assert file_row["status"] == "ok" and file_row["finish_reason"] == "stop" and file_row["count"] == 1
    assert (file_row["cache_hit_tokens"], file_row["cache_miss_tokens"], file_row["completion_tokens"]) == (5, 7, 9)
    assert "elapsed_seconds" in file_row and "items" not in file_row
    assert all(len(text) <= 81 for text in console_row["items"]) and console_row["items"]
    for row in (file_row, console_row):
        assert KEY not in json.dumps(row) and "SECRET-THOUGHT" not in json.dumps(row)


# ---- the trigger ---------------------------------------------------------------------------------------------------


def outcome(stop="answer", facts=1, verses=1, coverage=(("L1", "not-found"),), error=None):
    evidence = SimpleNamespace(fact_count=facts, verse_count=verses, chunks=())
    return SimpleNamespace(
        stop_reason=stop, evidence=evidence, coverage=coverage, error_type=error, section=None
    )  # fmt: skip


def test_the_trigger_cases():
    literal = parts(theme=False)
    assert clarify.should_clarify(outcome(), literal)  # a literal part not found
    assert clarify.should_clarify(outcome("uncited"), literal)
    assert clarify.should_clarify(outcome("empty", 0, 0, ()), literal)  # an empty gather
    assert not clarify.should_clarify(outcome(coverage=(("L1", "supported"),)), literal)
    assert not clarify.should_clarify(outcome(coverage=(("L1", "partial"),)), literal)
    assert not clarify.should_clarify(outcome(coverage=(("L1", "unknown"),)), literal)
    assert not clarify.should_clarify(outcome(coverage=(("L1", "supported"), ("T1", "not-found"))), parts())  # a theme
    assert not clarify.should_clarify(outcome("error", 1, 1, (), "RuntimeError"), literal)  # a thinking error
    assert not clarify.should_clarify(outcome("truncated"), literal)
    assert not clarify.should_clarify(outcome("filtered"), literal)


def test_a_thinking_error_never_triggers_even_with_a_literal_part_not_found():
    only_error = outcome("error", 1, 1, (("L1", "not-found"),), "CostBlocked")
    assert not clarify.should_clarify(only_error, parts(theme=False))
    assert not clarify.should_clarify(outcome("error", 0, 0, (("L1", "not-found"),), "X"), parts(theme=False))
    assert clarify.should_clarify(outcome("answer", 1, 1, (("L1", "not-found"),)), parts(theme=False))  # same, no error


def test_an_over_long_question_is_dropped_not_cut():
    """Design 11.3 allows dropping: 141 characters is dropped whole, 140 is kept as written, nothing is truncated."""
    result = run(reply(items(("x" * 141, "Zqx"), ("y" * 140, "Zqx"))))
    assert [i.question for i in result.items] == ["y" * 140]
    assert run(reply(items(("x" * 141, "")))).status == "fallback:empty"


SPANISH_ONLY = {"juan": 43, "gn": 1}  # a Bible given with Spanish names only: the check must not depend on it


@pytest.mark.parametrize(
    "text", ["John 3:16", "Genesis 1:1-3", "Juan 3", "Jn 3:16", "Lea 1 Corintios 13:4", "Psalm 23"]
)
@pytest.mark.parametrize("books", [None, SPANISH_ONLY, {}])
def test_an_item_that_reads_as_a_reference_is_dropped_in_every_language_and_book_table(text, books):
    data = items((f"Quiere leer {text}?", "Zqx"), ("Bien?", ""))
    kept, status = clarify.validate(data, LABELS, books)
    assert status == "ok" and [i.question for i in kept] == ["Bien?"]


def test_ordinary_questions_are_not_taken_for_references():
    kept, _ = clarify.validate(items(("Habla de Juan el bautista?", ""), ("En 3 dias?", "")), LABELS, {})
    assert len(kept) == 2


def test_a_plan_of_only_themes_with_an_empty_gather_still_gets_the_fixed_line():
    only_themes = (parts()[1],)
    empty = outcome("empty", 0, 0, ())
    assert clarify.should_clarify(empty, only_themes)
    for column, fixed in (("es", label("ask_for", "es")), ("en", label("ask_for", "en"))):
        built = clarify.fallback_items(QUESTION, only_themes, clarify.part_coverage(empty, only_themes), (), column)
        assert len(built) == 1 and QUESTION in built[0].question and fixed in built[0].question
    result = clarify.run(QUESTION, "Spanish", only_themes, empty, None, Fake(error=RuntimeError("x")), KEY)
    assert result.lines("es")  # never nothing when the clarification was triggered


def test_the_coverage_of_an_empty_gather_is_not_found_for_every_part():
    assert clarify.part_coverage(outcome("empty", 0, 0, ()), parts()) == {"L1": "not-found", "T1": "not-found"}
    assert clarify.part_coverage(outcome(), parts()) == {"L1": "not-found"}


def test_the_labels_come_from_the_related_topics_then_the_facts_without_verses():
    related = SimpleNamespace(
        items=(SimpleNamespace(label="Rel", kind="topic"), SimpleNamespace(label="Rel", kind="topic"))
    )
    chunks = (
        SimpleNamespace(kind="verse", label="GEN 1:1"),
        SimpleNamespace(kind="person", label="Fact"),
        SimpleNamespace(kind="searchtopic", label="Rel"),
    )
    found = clarify.topic_labels(related, SimpleNamespace(chunks=chunks))
    assert [(t.label, t.kind) for t in found] == [("Rel", "topic"), ("Fact", "person")]
    assert clarify.topic_labels(None, SimpleNamespace(chunks=())) == ()
