"""The understanding call (TASK-154): the exact request, the strict validation, the item rules, the named fallbacks."""

import json
import urllib.error

import pytest

from bible_ontology import thinking_understand as tu
from bible_ontology.thinking_understand import Understanding, build_request, understand

QUESTION = "Quien fue llevado sin morir segun el libro invento?"  # invented


def key_value() -> str:
    return "sk-" + "ab12" * 8  # built at run time: a generic-api-key scanner blocks such literals in source


def reply(obj, finish="stop", usage=None):
    content = obj if isinstance(obj, str) else json.dumps(obj)
    return {
        "choices": [{"message": {"content": content}, "finish_reason": finish}],
        "usage": usage or {"prompt_cache_hit_tokens": 5, "prompt_cache_miss_tokens": 7, "completion_tokens": 9},
    }


def payload(**over):
    base = {"about": ["person"], "names": ["Pedro", "Peter"], "topics": ["faith"], "phrases": ["fue llevado"]}
    base.update(over)
    return base


class Fake:
    def __init__(self, result=None, error=None):
        self.result, self.error, self.calls = result, error, []

    def __call__(self, request, key):
        self.calls.append((request, key))
        if self.error is not None:
            raise self.error
        return self.result


def run(obj, **kw):
    return understand(QUESTION, Fake(reply(obj, **kw)), key_value())


# ---- the request ---------------------------------------------------------------------------------------------------


def test_request_is_exact():
    request = build_request(QUESTION)
    assert set(request) == {"model", "messages", "thinking", "temperature", "max_tokens", "response_format"}
    assert request["model"] == tu.UNDERSTAND_MODEL == "deepseek-flash"
    assert request["thinking"] == {"type": "disabled"}
    assert request["temperature"] == 0
    assert request["max_tokens"] == 800
    assert request["response_format"] == {"type": "json_object"}
    assert request["messages"] == [
        {"role": "system", "content": tu.build_system_prompt()},
        {"role": "user", "content": QUESTION},
    ]
    assert "tools" not in request and "tool_choice" not in request


def test_request_sends_no_fence_verse_or_fact_and_key_only_as_argument():
    transport = Fake(reply(payload()))
    understand(QUESTION, transport, key_value())
    request, key = transport.calls[0]
    assert key == key_value()
    text = json.dumps(request)
    assert key_value() not in text
    assert "DATA-" not in text and "<<<" not in text and ">>>" not in text
    assert "graph fact" not in text and "[F" not in text and "[V" not in text


def test_prompt_holds_no_verse_text_and_no_fixture_question():
    prompt = tu.build_system_prompt()
    assert QUESTION not in prompt and QUESTION.rstrip("?") not in prompt
    assert prompt == tu.build_system_prompt()  # a constant
    for key in ("about", "names", "topics", "phrases"):
        assert f'"{key}"' in prompt
    assert not tu.parse_references(prompt, tu.BOOKS)  # no Bible reference, so no verse quoted with one


def test_one_call_per_question_and_none_for_blank():
    transport = Fake(reply(payload()))
    understand(QUESTION, transport, key_value())
    assert len(transport.calls) == 1
    blank = Fake(reply(payload()))
    result = understand("   \n", blank, key_value())
    assert blank.calls == [] and result.status == "fallback:question"


# ---- the good reply ------------------------------------------------------------------------------------------------


def test_valid_reply():
    result = run(payload(), usage=None)
    assert isinstance(result, Understanding)
    assert result.status == "ok"
    assert result.about == ("person",)
    assert result.names == ("Pedro", "Peter")
    assert result.topics == ("faith",)
    assert result.phrases == ("fue llevado",)
    assert result.finish_reason == "stop"
    assert (result.cache_hit_tokens, result.cache_miss_tokens, result.completion_tokens) == (5, 7, 9)
    assert result.elapsed >= 0


def test_fenced_reply_is_read():
    assert run("```json\n" + json.dumps(payload()) + "\n```").status == "ok"


def test_understanding_is_frozen_and_deterministic():
    one, two = run(payload()), run(payload())
    assert (one.about, one.names, one.topics, one.phrases) == (two.about, two.names, two.topics, two.phrases)
    with pytest.raises(AttributeError):
        one.names = ()


# ---- the fallback reasons ------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "error", [urllib.error.URLError("x"), TimeoutError("x"), OSError("x"), KeyError("x"), ValueError("x")]
)
def test_transport_errors(error):
    result = understand(QUESTION, Fake(error=error), key_value())
    assert result.status == "fallback:transport"
    assert result.names == result.topics == result.phrases == result.about == ()


def test_transport_error_with_key_shows_only_the_type():
    result = understand(QUESTION, Fake(error=OSError(f"bad {key_value()}")), key_value())
    assert result.status == "fallback:transport"
    assert result.error_type == "OSError"
    assert key_value() not in repr(result) and "bad" not in repr(result)


def test_length_filtered_and_other_finish():
    assert run(payload(), finish="length").status == "fallback:length"
    assert run(payload(), finish="content_filter").status == "fallback:filtered"
    assert run(payload(), finish="tool_calls").status == "fallback:length"


def test_not_json_and_bad_structure():
    assert run("no object here").status == "fallback:json"
    assert understand(QUESTION, Fake({"choices": []}), key_value()).status == "fallback:json"
    assert understand(QUESTION, Fake("not a dict"), key_value()).status == "fallback:json"


def test_keys():
    missing = payload()
    del missing["topics"]
    assert run(missing).status == "fallback:keys"
    assert run(payload(extra=[])).status == "fallback:keys"


@pytest.mark.parametrize("bad", ["Pedro", [1], [["a"]], None, {"a": "b"}])
def test_types(bad):
    assert run(payload(names=bad)).status == "fallback:types"


def test_empty_after_rules():
    result = run({"about": [], "names": ["", "  "], "topics": [], "phrases": []})
    assert result.status == "fallback:empty"


# ---- the item rules: each drops only its item ----------------------------------------------------------------------


@pytest.mark.parametrize(
    "bad", ["x" * 61, "line\nbreak", "tab\there", "fence <<< mark", "fence >>> mark", "Heb 11:5", "HEB 11:5", "  ", ""]
)
def test_item_rules_drop_only_their_item(bad):
    result = run(payload(names=["Pedro", bad, "Juan"], about=["person", "galaxy", "topic"]))
    assert result.status == "ok"
    assert result.names == ("Pedro", "Juan")
    assert result.about == ("person", "topic")


def test_item_of_exactly_60_characters_is_kept():
    assert run(payload(names=["x" * 60])).names == ("x" * 60,)


def test_seventh_item_dropped():
    topics = [f"topic {i}" for i in range(8)]
    assert run(payload(topics=topics)).topics == tuple(topics[:6])


def test_five_word_phrase_dropped_four_kept():
    result = run(payload(phrases=["uno dos tres cuatro", "uno dos tres cuatro cinco", "bien"]))
    assert result.phrases == ("uno dos tres cuatro", "bien")


def test_reference_in_names_topics_and_phrases_dropped():
    result = run(payload(names=["Pedro", "Gen 5:24"], topics=["Éx 3:1-6"], phrases=["2R 2:11", "llevado"]))
    assert result.names == ("Pedro",)
    assert result.topics == ()
    assert result.phrases == ("llevado",)


def test_items_are_stripped():
    assert run(payload(names=["  Pedro  "])).names == ("Pedro",)


# ---- review 1 -------------------------------------------------------------------------------------------------------


def test_deeply_nested_reply_never_raises():
    nested = '{"about":' + "[" * 100000 + "]" * 100000 + "}"
    assert run(nested).status == "fallback:json"


def test_overlong_reply_is_json_fallback():
    long = json.dumps(payload(names=["Pedro"])) + " " * tu.MAX_REPLY_CHARS
    assert run(long).status == "fallback:json"


def test_recursion_error_in_parser_is_json_fallback(monkeypatch):
    def boom(text):
        raise RecursionError

    monkeypatch.setattr(tu, "_json_object", boom)
    assert run(payload()).status == "fallback:json"


def test_keyboard_interrupt_propagates():
    with pytest.raises(KeyboardInterrupt):
        understand(QUESTION, Fake(error=KeyboardInterrupt()), key_value())


@pytest.mark.parametrize("question", [None, 5, b"x", ["q"]])
def test_non_string_question_makes_no_call(question):
    transport = Fake(reply(payload()))
    assert understand(question, transport, key_value()).status == "fallback:question"
    assert transport.calls == []


def test_duplicate_keys_last_wins():
    # json.loads keeps the last of a repeated key; the behaviour is pinned, nothing else is done about it
    text = '{"about":["place"],"about":["person"],"names":["Pedro"],"topics":[],"phrases":[]}'
    assert run(text).about == ("person",)


# ---- review 2 -------------------------------------------------------------------------------------------------------


def test_empty_table_disables_reference_rule():
    result = understand(QUESTION, Fake(reply(payload(names=["Pedro", "Gen 5:24"]))), key_value(), {})
    assert result.names == ("Pedro", "Gen 5:24")


def test_full_names_need_the_caller_table():
    # the default table has codes and Spanish abbreviations only: TASK-156 must pass the Bible file's book names
    data = payload(names=["Pedro", "Hebreos 11:5"])
    assert run(data).names == ("Pedro", "Hebreos 11:5")
    table = {**tu.BOOKS, "hebreos": 58}
    result = understand(QUESTION, Fake(reply(data)), key_value(), table)
    assert result.names == ("Pedro",)


# --- TASK-155: the item validation is a function of its own, shared with the offline replay


def test_validate_items_applies_the_reply_rules_to_a_decoded_object():
    checked = tu.validate_items(payload(names=["Pedro", "GEN 5:24", "x" * 61], phrases=["uno dos tres cuatro cinco"]))
    assert checked.status == "ok" and checked.names == ("Pedro",) and checked.phrases == ()
    assert checked.about == ("person",) and checked.topics == ("faith",)


@pytest.mark.parametrize(
    ("data", "reason"),
    [
        ({"about": [], "names": [], "topics": []}, "keys"),
        (payload(extra=[]), "keys"),
        (payload(names="Pedro"), "types"),
        (payload(about=[], names=["GEN 5:24"], topics=[], phrases=[]), "empty"),
        (["not", "an", "object"], "keys"),
    ],
)
def test_validate_items_names_the_same_fallback_reasons_as_a_reply(data, reason):
    checked = tu.validate_items(data)
    assert checked.status == f"fallback:{reason}"
    assert not (checked.names or checked.topics or checked.phrases or checked.about)


def test_validate_items_and_understand_agree():
    data = payload(names=["Pedro", "Hechos 2:1"], topics=["a"] * 8)
    fake = Fake(reply(data))
    got, direct = understand(QUESTION, fake, "k"), tu.validate_items(data)
    assert (got.about, got.names, got.topics, got.phrases) == (
        direct.about,
        direct.names,
        direct.topics,
        direct.phrases,
    )
