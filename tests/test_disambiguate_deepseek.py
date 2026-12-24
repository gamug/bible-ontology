"""TASK-132: the request body of `disambiguate.deepseek`, with no network (urlopen is replaced)."""

import io
import json

import pytest

from bible_ontology import disambiguate


@pytest.fixture
def sent(monkeypatch):
    seen = {}

    def fake_urlopen(request, timeout):
        seen["body"] = json.loads(request.data)
        seen["auth"] = request.get_header("Authorization")
        return io.BytesIO(json.dumps({"choices": [{"message": {"content": "reply"}}]}).encode())

    monkeypatch.setattr(disambiguate.urllib.request, "urlopen", fake_urlopen)
    return seen


MESSAGES = [{"role": "user", "content": "hi"}]


def test_the_defaults_keep_the_json_answer_at_temperature_zero(sent):
    assert disambiguate.deepseek(MESSAGES, "m", "k") == "reply"
    assert sent["body"] == {
        "model": "m",
        "messages": MESSAGES,
        "temperature": 0,
        "response_format": {"type": "json_object"},
    }
    assert sent["auth"] == "Bearer k"


def test_text_mode_and_a_temperature_drop_the_json_format(sent):
    disambiguate.deepseek(MESSAGES, "m", "k", json_mode=False, temperature=0.3)
    assert sent["body"] == {"model": "m", "messages": MESSAGES, "temperature": 0.3}
