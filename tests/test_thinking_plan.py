"""The plan call (TASK-163, design section 4): the exact request, the part rules, the fallback, the no-text rules."""

import json
import urllib.error

import pytest

from bible_ontology import thinking_plan as tp
from bible_ontology.thinking_plan import Plan, build_request, plan

QUESTION = "Que paso con el hombre del libro invento?"  # invented


def key_value() -> str:
    return "sk-" + "ab12" * 8  # built at run time: a generic-api-key scanner blocks such literals in source


def part(pid="L1", layer="literal", text="el hombre del libro", kind="person", reason="", **items):
    base = {"id": pid, "layer": layer, "text": text, "kind": kind, "reason": reason}
    base |= {"names": ["Zqx"], "topics": ["faith"], "phrases": ["fue llevado"]} | items
    return base


def theme(pid="T1", text="el castigo", kind="moral", reason="la pregunta lo lleva", **items):
    return part(pid, "underlying", text, kind, reason, **items)


def payload(*parts):
    return {"parts": list(parts) if parts else [part(), theme()]}


def reply(obj, finish="stop", usage=None, reasoning="PENSAMIENTO-SECRETO"):
    content = obj if isinstance(obj, str) else json.dumps(obj)
    message = {"content": content, "reasoning_content": reasoning}
    return {
        "choices": [{"message": message, "finish_reason": finish}],
        "usage": usage or {"prompt_cache_hit_tokens": 5, "prompt_cache_miss_tokens": 7, "completion_tokens": 9},
    }


class Fake:
    def __init__(self, result=None, error=None):
        self.result, self.error, self.calls = result, error, []

    def __call__(self, request, key):
        self.calls.append((request, key))
        if self.error is not None:
            raise self.error
        return self.result


def run(obj, **kw):
    return plan(QUESTION, Fake(reply(obj, **kw)), key_value())


def assert_fallback(result, reason):
    assert result.status == f"fallback:{reason}"
    assert len(result.parts) == 1
    only = result.parts[0]
    assert (only.id, only.layer, only.text, only.kind, only.reason) == ("L1", "literal", QUESTION, "", "")
    assert only.names == only.topics == only.phrases == ()
    assert result.names == result.topics == result.phrases == result.about == ()


# ---- the request ---------------------------------------------------------------------------------------------------


def test_request_is_exact_with_thinking_enabled():
    request = build_request(QUESTION)
    assert set(request) == {"model", "messages", "thinking", "reasoning_effort", "max_tokens", "response_format"}
    assert request["model"] == tp.PLAN_MODEL == "deepseek-flash"
    assert request["thinking"] == {"type": "enabled"} and request["reasoning_effort"] == "high"
    assert "temperature" not in request
    assert request["max_tokens"] == 8_000
    assert request["response_format"] == {"type": "json_object"}
    assert request["messages"] == [
        {"role": "system", "content": tp.build_system_prompt()},
        {"role": "user", "content": QUESTION},
    ]
    assert "tools" not in request and "tool_choice" not in request


def test_thinking_disabled_is_a_constant_switch(monkeypatch):
    monkeypatch.setattr(tp, "PLAN_THINKING", False)
    request = build_request(QUESTION)
    assert request["thinking"] == {"type": "disabled"} and request["temperature"] == 0
    assert "reasoning_effort" not in request and request["max_tokens"] == 2_000


def test_request_holds_only_the_prompt_and_the_question():
    transport = Fake(reply(payload()))
    plan(QUESTION, transport, key_value())
    request, key = transport.calls[0]
    assert key == key_value() and key_value() not in json.dumps(request)
    text = json.dumps(request)
    assert "<<<" not in text and ">>>" not in text and "DATA-" not in text and "[V" not in text and "[F" not in text


def test_prompt_is_fixed_names_the_keys_and_no_reference():
    prompt = tp.build_system_prompt()
    assert QUESTION not in prompt and prompt == tp.build_system_prompt()
    for key in ("parts", "id", "layer", "text", "kind", "reason", "names", "topics", "phrases"):
        assert f'"{key}"' in prompt
    assert not tp.parse_references(prompt, tp.BOOKS)


def test_one_call_per_question_and_none_for_blank_or_non_string():
    blank = Fake(reply(payload()))
    assert plan("  \n", blank, key_value()).status == "fallback:question" and blank.calls == []
    assert plan(None, blank, key_value()).status == "fallback:question" and blank.calls == []


# ---- the good reply ------------------------------------------------------------------------------------------------


def test_valid_reply_keeps_parts_in_order():
    result = run(
        payload(part("L1"), part("L2", text="otra parte", kind="place"), theme("T1"), theme("T2", kind="narrative"))
    )
    assert isinstance(result, Plan) and result.status == "ok"
    assert [p.id for p in result.parts] == ["L1", "L2", "T1", "T2"]
    assert result.parts[2].layer == "underlying" and result.parts[2].reason == "la pregunta lo lleva"
    assert result.about == ("person", "place")  # the literal kinds, once each
    assert result.names == ("Zqx",) and result.topics == ("faith",) and result.phrases == ("fue llevado",)
    assert result.finish_reason == "stop"
    assert (result.cache_hit_tokens, result.cache_miss_tokens, result.completion_tokens) == (5, 7, 9)


def test_the_reasoning_content_is_dropped_and_never_stored():
    result = run(payload())
    assert "PENSAMIENTO-SECRETO" not in repr(result)


def test_fenced_reply_is_read():
    assert run("```json\n" + json.dumps(payload()) + "\n```").status == "ok"


def test_a_part_is_frozen():
    result = run(payload())
    with pytest.raises(AttributeError):
        result.parts[0].text = "x"


# ---- the fallback reasons: one literal part equal to the question ----------------------------------------------------


@pytest.mark.parametrize("error", [urllib.error.URLError("x"), TimeoutError("x"), OSError("x"), ValueError("x")])
def test_transport(error):
    result = plan(QUESTION, Fake(error=error), key_value())
    assert_fallback(result, "transport")
    assert result.error_type == type(error).__name__


def test_transport_error_shows_only_the_type_and_never_the_key():
    result = plan(QUESTION, Fake(error=OSError(f"bad {key_value()}")), key_value())
    assert key_value() not in repr(result) and "bad" not in repr(result)


def test_length_and_filtered():
    assert_fallback(run(payload(), finish="length"), "length")
    assert_fallback(run(payload(), finish="tool_calls"), "length")
    assert_fallback(run(payload(), finish="content_filter"), "filtered")


def test_json():
    assert_fallback(run("no es json"), "json")
    assert_fallback(run("[1, 2]"), "json")
    assert_fallback(plan(QUESTION, Fake({"choices": []}), key_value()), "json")
    assert_fallback(run("x" * (tp.MAX_REPLY_CHARS + 1)), "json")
    assert_fallback(run("[" * 5000), "json")


@pytest.mark.parametrize(
    "data",
    [
        {},
        {"parts": [], "extra": 1},
        {"parte": []},
        {"parts": [{**part(), "extra": 1}]},
        {"parts": [{k: v for k, v in part().items() if k != "reason"}]},
    ],
)
def test_keys(data):
    assert_fallback(run(data), "keys")


@pytest.mark.parametrize(
    "data",
    [
        {"parts": "x"},
        {"parts": ["x"]},
        {"parts": [part(names="Pedro")]},
        {"parts": [part(names=[1])]},
        {"parts": [part(text=3)]},
        {"parts": [part(kind=None)]},
    ],
)
def test_types(data):
    assert_fallback(run(data), "types")


def test_empty_and_no_literal_part_left():
    assert_fallback(run({"parts": []}), "empty")
    assert_fallback(run(payload(theme())), "empty")  # themes alone are not a plan
    assert_fallback(run(payload(part(kind="moral"))), "empty")  # a literal part with an underlying kind is dropped


def test_a_fallback_plan_is_a_function_of_the_question_alone():
    assert_fallback(tp.fallback_plan(QUESTION, "off"), "off")


# ---- the part rules --------------------------------------------------------------------------------------------------


def ids(result):
    return [p.id for p in result.parts]


def test_literal_parts_past_two_and_themes_past_three_are_dropped_in_order():
    literals = [part(f"L{i}", text=f"parte {i}") for i in (1, 2, 3)]
    themes = [theme(f"T{i}", text=f"tema {i}") for i in (1, 2, 3, 4)]
    result = run(payload(*literals, *themes))
    assert ids(result) == ["L1", "L2", "T1", "T2", "T3"]


@pytest.mark.parametrize(
    "bad",
    [
        part("T1"),  # id of the other layer
        part("L3"),  # id out of range
        part("L1", layer="otro"),
        part("L1", kind="theological"),  # kind of the other layer
        part("L1", kind="persona"),
    ],
)
def test_a_part_that_does_not_fit_is_dropped_the_others_stay(bad):
    result = run(payload(part("L1", text="buena"), bad))
    assert ids(result) == ["L1"] and result.parts[0].text == "buena"


def test_a_duplicate_id_is_dropped():
    result = run(payload(part("L1", text="una"), part("L1", text="dos"), theme("T1"), theme("T1", text="otro")))
    assert [p.text for p in result.parts] == ["una", "el castigo"]


@pytest.mark.parametrize("bad_kind", ["person", "theme", ""])
def test_a_theme_kind_must_be_underlying(bad_kind):
    result = run(payload(part(), theme(kind=bad_kind)))
    assert ids(result) == ["L1"]


@pytest.mark.parametrize("good", ["theological", "moral", "narrative"])
def test_underlying_kinds(good):
    assert ids(run(payload(part(), theme(kind=good)))) == ["L1", "T1"]


@pytest.mark.parametrize("kind", sorted(tp.LITERAL_KINDS))
def test_literal_kinds(kind):
    assert ids(run(payload(part(kind=kind)))) == ["L1"]


def test_an_underlying_part_needs_a_reason():
    assert ids(run(payload(part(), theme(reason="")))) == ["L1"]
    assert ids(run(payload(part(), theme(reason="   ")))) == ["L1"]


def test_a_literal_part_reason_is_blank():
    result = run(payload(part(reason="no se guarda")))
    assert result.parts[0].reason == ""


# ---- the string rules for text and reason --------------------------------------------------------------------------


BAD_STRINGS = [
    "linea\nsalto",
    "tab\taqui",
    "ctrl\x00char",
    "marca <<< aqui",
    "marca >>> aqui",
    "x" * 121,
    "",
    "Gn 4:9 dice",
    "Jn 3:16",
]


@pytest.mark.parametrize("bad", BAD_STRINGS)
def test_a_bad_text_drops_its_part(bad):
    result = run(payload(part("L1", text="buena"), part("L2", text=bad), theme("T1", text=bad), theme("T2")))
    assert ids(result) == ["L1", "T2"]


@pytest.mark.parametrize("bad", [b for b in BAD_STRINGS if b and len(b) < 120] + ["y" * 161])
def test_a_bad_reason_drops_its_underlying_part(bad):
    result = run(payload(part(), theme("T1", reason=bad), theme("T2")))
    assert ids(result) == ["L1", "T2"]


def test_limits_are_exact():
    assert ids(run(payload(part(text="x" * 120), theme(reason="y" * 160)))) == ["L1", "T1"]


def test_no_literal_part_left_after_a_bad_text_is_the_fallback():
    assert_fallback(run(payload(part(text="Gn 4:9"), theme())), "empty")


def test_text_and_reason_are_stripped():
    result = run(payload(part(text="  hola  "), theme(reason="  porque  ")))
    assert result.parts[0].text == "hola" and result.parts[1].reason == "porque"


# ---- the item rules ---------------------------------------------------------------------------------------------------


def test_item_rules_drop_only_their_item():
    items = {
        "names": ["Bueno", "x" * 61, "Jn 3:16", "Otro"],
        "topics": ["ok topic", ">>>", "z" * 60, ""],
        "phrases": ["uno dos tres cuatro", "uno dos tres cuatro cinco", "tab\tx", "a\nb"],
    }
    result = run(payload(part(**items)))
    only = result.parts[0]
    assert only.names == ("Bueno", "Otro")
    assert only.topics == ("ok topic", "z" * 60)
    assert only.phrases == ("uno dos tres cuatro",)


def test_at_most_four_items_per_list():
    result = run(payload(part(names=["a", "b", "c", "d", "e", "f"])))
    assert result.parts[0].names == ("a", "b", "c", "d")


def test_a_part_with_no_items_is_kept():
    result = run(payload(part(names=[], topics=[], phrases=[])))
    assert ids(result) == ["L1"] and result.status == "ok"


def test_the_summary_lists_deduplicate_across_parts():
    result = run(payload(part(names=["A", "B"]), part("L2", text="otra", names=["B", "C"]), theme(names=["A"])))
    assert result.names == ("A", "B", "C")


def test_an_item_that_reads_as_a_reference_follows_the_book_table_of_the_caller():
    with_table = plan(QUESTION, Fake(reply(payload(part(names=["Zqx 3:1"])))), key_value(), {"zqx": 1})
    assert with_table.parts[0].names == ()
    without = plan(QUESTION, Fake(reply(payload(part(names=["Zqx 3:1"])))), key_value(), {})
    assert without.parts[0].names == ("Zqx 3:1",)


def test_validate_plan_names_the_same_reasons_as_a_reply():
    assert tp.validate_plan(payload()).status == "ok"
    assert tp.validate_plan([]).status == "fallback:keys"
    assert tp.validate_plan({"parts": 1}).status == "fallback:types"
    assert tp.validate_plan({"parts": []}).status == "fallback:empty"


def test_keyboard_interrupt_propagates():
    with pytest.raises(KeyboardInterrupt):
        plan(QUESTION, Fake(error=KeyboardInterrupt()), key_value())


# ---- the part texts and reasons are never searched --------------------------------------------------------------------


def test_the_only_search_inputs_of_a_plan_are_its_items():
    result = run(payload(part(text="TEXTOLITERAL"), theme(text="TEXTOTEMA", reason="RAZONTEMA")))
    searched = " ".join((*result.names, *result.topics, *result.phrases))
    assert "TEXTO" not in searched and "RAZON" not in searched


def test_reasoning_content_is_never_used_as_the_reply():
    raw = {
        "choices": [{"message": {"content": "", "reasoning_content": json.dumps(payload())}, "finish_reason": "stop"}],
        "usage": {},
    }
    assert_fallback(plan(QUESTION, Fake(raw), key_value()), "json")
