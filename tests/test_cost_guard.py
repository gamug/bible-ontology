"""TASK-169: the cost guard per question (design section 12): the cap, the request limit and the three fallbacks."""

import pytest
from test_clarify import COVERAGE, KEY, LABELS, QUESTION, Fake, items, parts, reply

from bible_ontology import clarify, cost_guard, thinking_answer, thinking_plan


def request_of(chars, max_tokens=600, model="deepseek-flash"):
    return {"model": model, "messages": [{"role": "user", "content": "x" * chars}], "max_tokens": max_tokens}


def test_the_cap_is_eight_cents_and_the_worst_case_follows_the_method():
    assert cost_guard.MAX_QUESTION_COST == 0.08
    worst = cost_guard.worst_case(request_of(3_000, 600))  # 1,000 tokens in, 600 out, flash at peak
    assert worst == pytest.approx((1_000 * 0.30 + 600 * 1.20) / 1_000_000)


def test_a_call_that_would_pass_the_cap_is_not_made():
    fake = Fake({"choices": []})
    send = cost_guard.guarded(fake, cost_guard.CostGuard())
    with pytest.raises(cost_guard.CostBlocked):
        send(request_of(3_000_000, 600), KEY)  # 1,000,000 tokens in: 0.30 US dollars
    assert fake.calls == []


def test_the_usage_of_the_calls_already_made_counts():
    guard = cost_guard.CostGuard()
    fake = Fake(
        reply(
            "{}", usage={"prompt_cache_hit_tokens": 0, "prompt_cache_miss_tokens": 10, "completion_tokens": 70_000_000}
        )
    )
    send = cost_guard.guarded(fake, guard)
    send(request_of(30, 100), KEY)  # allowed: tiny
    assert guard.spent > 0.08  # the reported 70 million output tokens
    with pytest.raises(cost_guard.CostBlocked):
        send(request_of(30, 100), KEY)
    assert len(fake.calls) == 1


def test_a_reply_without_usage_keeps_the_worst_case_charged():
    guard = cost_guard.CostGuard()
    send = cost_guard.guarded(Fake({"choices": []}), guard)
    send(request_of(3_000, 600), KEY)
    assert guard.spent == pytest.approx(cost_guard.worst_case(request_of(3_000, 600)))


def test_a_failed_call_stays_charged_at_its_worst_case():
    guard = cost_guard.CostGuard()
    send = cost_guard.guarded(Fake(error=RuntimeError("x")), guard)
    with pytest.raises(RuntimeError):
        send(request_of(3_000, 600), KEY)
    assert guard.spent > 0


def test_a_fourth_request_is_never_sent():
    fake = Fake({"choices": []})
    send = cost_guard.guarded(fake, cost_guard.CostGuard())
    for _ in range(3):
        send(request_of(30, 10), KEY)
    with pytest.raises(cost_guard.CostBlocked):
        send(request_of(30, 10), KEY)
    assert len(fake.calls) == 3 == cost_guard.MAX_REQUESTS


def test_the_clarification_of_a_large_request_is_not_sent_and_gives_the_code_list():
    fake = Fake(reply(items(("a?", ""))))
    guard = cost_guard.CostGuard(cap=1e-7)  # the request is bounded by the caps of the call: lower the cap instead
    result = clarify.clarify(QUESTION, "Spanish", parts(), COVERAGE, LABELS, cost_guard.guarded(fake, guard), KEY)
    assert fake.calls == [] and result.status == "fallback:cost" and result.items


def test_a_plan_call_over_the_cap_falls_back_to_the_code_gather():

    fake = Fake({"choices": []})
    result = thinking_plan.plan("x" * 4_000_000, cost_guard.guarded(fake, cost_guard.CostGuard()), KEY)
    assert fake.calls == [] and result.status == "fallback:transport" and result.error_type == "CostBlocked"
    assert len(result.parts) == 1 and result.parts[0].kind == ""


def test_the_thinking_call_over_the_cap_stops_with_the_stop_reason_error(monkeypatch):

    messages = [{"role": "user", "content": "x" * 4_000_000}]
    fake = Fake({"choices": []})
    with pytest.raises(thinking_answer.ThinkingError, match="CostBlocked"):
        thinking_answer.think(messages, cost_guard.guarded(fake, cost_guard.CostGuard()), KEY)
    assert fake.calls == []


def test_the_cap_boundary_is_inclusive_and_the_default_is_eight_cents():
    request = request_of(3_000, 600)
    worst = cost_guard.worst_case(request)
    assert cost_guard.CostGuard().cap == cost_guard.MAX_QUESTION_COST == 0.08
    assert cost_guard.CostGuard(cap=worst).charge(request) == worst  # exactly at the cap: made
    with pytest.raises(cost_guard.CostBlocked):
        cost_guard.CostGuard(cap=worst - 1e-12).charge(request)  # one hair over: not made


def test_a_blocked_charge_counts_nothing():
    guard = cost_guard.CostGuard(cap=0.0)
    with pytest.raises(cost_guard.CostBlocked):
        guard.charge(request_of(3_000, 600))
    assert guard.requests == 0 and guard.spent == 0.0
