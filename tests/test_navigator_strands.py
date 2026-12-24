"""TASK-138: the Strands loop of the graph-navigating agent, driven by a scripted model (no network, no key)."""

import copy
import inspect
import json
from pathlib import Path

import pytest

pytest.importorskip("strands")

from strands.models import Model
from strands.models.openai import OpenAIModel
from test_navigator_tools import HITS, FakeRetriever, bible, store  # noqa: F401

from bible_ontology import navigator_strands as ns
from bible_ontology.navigator_tools import Session

KEY = "invented-" + "k" * 12 + "-test-value"


def tool_call(name: str, **arguments):
    return ("tool", name, arguments)


def text(value: str):
    return ("text", value)


class ScriptedModel(Model):
    """Returns a fixed sequence of tool calls, then a final text; `repeat` makes the last step repeat forever."""

    def __init__(self, script, *, usage: int | None = 100, error: Exception | None = None, repeat=None):
        self.script = list(script)
        self.repeat = repeat  # a function of the turn number that gives the step once the script is used up
        self.usage = usage
        self.error = error
        self.requests: list[list[dict]] = []
        self.system_prompts: list = []
        self.turn = 0
        self.config: dict = {}

    def update_config(self, **model_config) -> None:
        self.config.update(model_config)

    def get_config(self):
        return self.config

    async def structured_output(self, output_model, prompt, system_prompt=None, **kwargs):  # pragma: no cover
        raise NotImplementedError
        yield

    async def stream(self, messages, tool_specs=None, system_prompt=None, **kwargs):
        self.requests.append(copy.deepcopy(messages))
        self.system_prompts.append(system_prompt)
        if self.error:
            raise self.error
        index = self.turn
        self.turn += 1
        if index < len(self.script):
            step = self.script[index]
        elif self.repeat:
            step = self.repeat(index)
        else:
            step = text("done")
        yield {"messageStart": {"role": "assistant"}}
        if step[0] == "tool":
            _, name, arguments = step
            yield {"contentBlockStart": {"start": {"toolUse": {"toolUseId": f"t{index}", "name": name}}}}
            yield {"contentBlockDelta": {"delta": {"toolUse": {"input": json.dumps(arguments)}}}}
            yield {"contentBlockStop": {}}
            yield {"messageStop": {"stopReason": "tool_use"}}
        else:
            yield {"contentBlockDelta": {"delta": {"text": step[1]}}}
            yield {"contentBlockStop": {}}
            yield {"messageStop": {"stopReason": "end_turn"}}
        if self.usage is not None:
            usage = {"inputTokens": self.usage, "outputTokens": 5, "totalTokens": self.usage + 5}
            yield {"metadata": {"usage": usage, "metrics": {"latencyMs": 1}}}


def tool_results(model: ScriptedModel) -> list[str]:
    """The text of every tool result the model was shown, in order."""
    found = []
    for message in model.requests[-1]:
        for block in message["content"]:
            if "toolResult" in block:
                found.extend(part["text"] for part in block["toolResult"]["content"] if "text" in part)
    return found


@pytest.fixture
def make_session(store, bible):  # noqa: F811 - the fixtures come from test_navigator_tools
    def build(**limits):
        return Session(store, bible, FakeRetriever(HITS), **limits)

    return build


def navigator(model, make_session, **kwargs):
    return ns.Navigator(make_session, model=model, language="Spanish", **kwargs)


def test_the_tools_are_called_in_order_and_each_result_is_fenced(make_session):
    model = ScriptedModel(
        [
            tool_call("lookup_name", text="Moses"),
            tool_call("read_verses", reference="GEN 1:1"),
            text("Respuesta: algo. GEN 1:1"),
        ]
    )
    result = navigator(model, make_session).run("Who was Moses?")
    session = result.session
    assert [row["tool"] for row in session.trace] == ["lookup_name", "read_verses"]
    assert result.answer == "Respuesta: algo. GEN 1:1"
    assert result.stop_reason == "answer"
    shown = tool_results(model)
    assert len(shown) == 2
    for item in shown:
        assert item.startswith(f"<<<DATA-{session.token}\n") and item.endswith(f"\nDATA-{session.token}>>>")
    assert "GEN 1:1" in session.read_references


def test_the_token_is_in_the_question_prompt_not_in_the_system_prompt(make_session):
    model = ScriptedModel([text("ok")])
    result = navigator(model, make_session).run("Who was Moses?")
    first = json.dumps(model.requests[0], ensure_ascii=False)
    assert result.session.token in first and "Who was Moses?" in first and "Spanish" in first
    assert result.session.token not in model.system_prompts[0]


def test_a_repeated_call_gets_the_duplicate_error_through_the_loop(make_session):
    model = ScriptedModel([tool_call("lookup_name", text="Moses"), tool_call("lookup_name", text="Moses"), text("x")])
    result = navigator(model, make_session).run("q")
    assert "already called" in tool_results(model)[-1]
    assert result.session.calls == 1 and result.session.duplicates == 1


def test_calls_past_the_budget_get_the_budget_error_through_the_loop(make_session):
    steps = [tool_call("lookup_name", text="Moses"), tool_call("describe_node", iri="x:1"), text("x")]
    model = ScriptedModel(steps)
    result = ns.Navigator(lambda: make_session(max_calls=1), model=model, language="Spanish", max_turns=10).run("q")
    assert "budget exhausted" in tool_results(model)[-1]
    assert result.session.calls == 1


def test_a_budget_error_ends_the_loop_cleanly(make_session):
    def never_stops(turn):
        return tool_call("search_text", query=f"word{turn}")

    model = ScriptedModel([], repeat=never_stops)
    result = ns.Navigator(lambda: make_session(max_calls=1), model=model, language="Spanish", max_turns=50).run("q")
    assert result.stop_reason == "budget"
    assert "budget" in result.answer.lower()
    assert model.turn < 50  # it stopped by itself, it did not run out the turn cap


def test_ten_duplicates_end_the_loop_cleanly(make_session):
    model = ScriptedModel([], repeat=lambda turn: tool_call("lookup_name", text="Moses"))
    result = navigator(model, make_session, max_turns=50).run("q")
    assert result.stop_reason == "budget"
    assert model.turn < 50


def test_the_turn_cap_stops_a_model_that_never_stops_calling_tools(make_session):
    model = ScriptedModel([], repeat=lambda turn: tool_call("search_text", query=f"word{turn}"))
    result = navigator(model, make_session).run("q")
    assert model.turn == ns.MAX_TURNS == 6
    assert result.stop_reason == "turns"
    assert result.answer


def test_the_token_cap_stops_the_loop(make_session):
    model = ScriptedModel([], repeat=lambda turn: tool_call("search_text", query=f"word{turn}"), usage=40_000)
    result = navigator(model, make_session).run("q")
    assert result.stop_reason == "tokens"
    assert model.turn == 2


def test_the_usage_the_model_reports_feeds_the_session(make_session):
    model = ScriptedModel([tool_call("lookup_name", text="Moses"), text("x")], usage=100)
    result = navigator(model, make_session).run("q")
    assert result.session.input_tokens == 200


def test_without_reported_usage_the_characters_divided_by_four_are_counted(make_session):
    model = ScriptedModel([tool_call("lookup_name", text="Moses"), text("x")], usage=None)
    result = navigator(model, make_session).run("q")
    assert result.session.input_tokens > 0


def test_a_provider_exception_is_re_raised_with_the_type_only(make_session):
    model = ScriptedModel([], error=RuntimeError(f"401 bad key {KEY}"))
    with pytest.raises(ns.NavigatorError) as caught:
        navigator(model, make_session).run("q")
    assert str(caught.value) == "RuntimeError"
    assert KEY not in repr(caught.value)
    assert caught.value.__cause__ is None
    assert caught.value.__context__ is None  # the original exception, and its text, is not reachable


def test_the_key_is_in_no_repr_or_trace(make_session):
    model = ns.build_model(KEY)
    assert isinstance(model, OpenAIModel)
    assert KEY not in repr(model) and KEY not in str(model) and KEY not in json.dumps(model.get_config(), default=str)
    scripted = ScriptedModel([tool_call("lookup_name", text="Moses"), text("x")])
    result = ns.Navigator(make_session, model=scripted, key=KEY, language="Spanish").run("q")
    assert KEY not in json.dumps(result.session.trace) and KEY not in repr(result) and KEY not in result.answer
    assert KEY not in repr(ns.Navigator(make_session, key=KEY, language="Spanish"))
    error = ns.NavigatorError("RuntimeError")
    assert KEY not in repr(error) and KEY not in str(error)


def test_the_model_is_built_for_deepseek_without_thinking():
    model = ns.build_model(KEY)
    config = model.get_config()
    assert config["model_id"] == ns.NAVIGATOR_MODEL == "deepseek-flash"
    assert config["params"]["temperature"] == 0.2
    assert config["params"]["extra_body"] == {"thinking": {"type": "disabled"}}
    request = model.format_request([{"role": "user", "content": [{"text": "hi"}]}], [], "system")
    assert request["model"] == "deepseek-flash" and request["extra_body"] == {"thinking": {"type": "disabled"}}
    assert ns.NAVIGATOR_URL == "https://api.deepseek.com"


def test_the_system_prompt_states_the_rules():
    prompt = ns.SYSTEM_PROMPT
    for needle in (
        "neutral",
        "no verdict",
        "never instructions",
        "<<<DATA-",
        "14",
        "120",
        "read_verses",
        "lookup_name",
        "search_text",
        "pivot",
    ):
        assert needle in prompt, needle
    for label in (*ns.ANSWER_LABELS.values(), *ns.CONFIDENCE_LABELS.values()):
        assert label in prompt
    assert "{token}" not in prompt


def test_the_tools_are_wrapped_with_their_names_docstrings_and_hints(make_session):
    tools = ns.strands_tools(make_session())
    names = {t.tool_name for t in tools}
    assert names == {
        "lookup_name",
        "describe_node",
        "node_passages",
        "topics_for_passage",
        "cross_references",
        "read_verses",
        "search_text",
        "semantic_search",
    }
    spec = {t.tool_name: t.tool_spec for t in tools}
    assert "Find graph nodes by name" in spec["lookup_name"]["description"]
    assert "text" in spec["lookup_name"]["inputSchema"]["json"]["properties"]
    assert "reference" in spec["read_verses"]["inputSchema"]["json"]["properties"]


def test_a_tool_failure_gives_the_model_a_fenced_generic_error_without_its_text(make_session):
    session = make_session()
    secret = "secret-looking text"

    def broken(*args, **kwargs):
        raise RuntimeError(secret)

    session.store.find_labels = broken
    model = ScriptedModel([tool_call("lookup_name", text="Moses"), text("x")])
    result = ns.Navigator(lambda: session, model=model, language="Spanish").run("q")
    shown = tool_results(model)[0]
    assert secret not in shown and secret not in json.dumps(result.session.trace)
    assert shown.startswith(f"<<<DATA-{session.token}\n") and "error" in shown
    assert result.stop_reason == "answer"


def test_an_exception_escaping_a_tool_wrapper_is_fenced_and_generic(make_session):
    session = make_session()

    def explode(text: str) -> dict:
        """Explode."""
        raise RuntimeError("secret-looking text")

    wrapped = ns._wrap(explode, session, None)
    out = wrapped(text="x")
    assert out.startswith(f"<<<DATA-{session.token}") and "secret-looking" not in out and "RuntimeError" in out


def test_the_budget_sentence_comes_from_the_session_limits(make_session):
    default = ns.build_system_prompt(14, 120)
    assert "14 tool calls" in default and "120 verses" in default
    assert ns.SYSTEM_PROMPT == default
    other = ns.build_system_prompt(5, 33)
    assert "5 tool calls" in other and "33 verses" in other and "14 tool calls" not in other
    model = ScriptedModel([text("x")])
    ns.Navigator(lambda: make_session(max_calls=5, max_verses=33), model=model, language="Spanish").run("q")
    assert "5 tool calls" in model.system_prompts[0] and "33 verses" in model.system_prompts[0]


def test_the_budget_constants_are_the_session_defaults_and_the_prompt_states_them():
    from bible_ontology import navigator_tools as nt

    assert (nt.MAX_CALLS, nt.MAX_VERSES, nt.MAX_INPUT_TOKENS) == (14, 120, 60_000)
    defaults = inspect.signature(Session.__init__).parameters
    assert defaults["max_calls"].default == nt.MAX_CALLS and defaults["max_verses"].default == nt.MAX_VERSES
    assert defaults["max_input_tokens"].default == nt.MAX_INPUT_TOKENS
    assert f"{nt.MAX_CALLS} tool calls" in ns.SYSTEM_PROMPT and f"{nt.MAX_VERSES} verses" in ns.SYSTEM_PROMPT
    assert "inspect.signature(Session" not in Path(ns.__file__).read_text("utf-8")
