"""The cost guard per question (TASK-169, design `grag-church.md` section 12, decision 5).

Before each DeepSeek request of one question, code computes the worst-case cost of that request with the method of
section 4.6 (the input characters divided by 3 as tokens at the cache-miss price, plus `max_tokens` at the output
price, with the peak prices) and adds what the calls already made cost (their reported usage, or their worst case when a
reply reports none). A request that would take the question past `MAX_QUESTION_COST` is not made: the transport raises
`CostBlocked` before anything is sent, and each caller already turns a transport failure into its own fallback (the plan
into the code gather, the thinking call into the stop reason `error`, the clarification into the code-built list). A
fourth request is never made either, so a question costs at most three requests on every path. The guard holds only
numbers: no prompt, no reply, no key.
"""

from collections.abc import Callable

MAX_QUESTION_COST = 0.08  # US dollars per question
MAX_REQUESTS = 3  # the plan, the thinking and the clarification request
CHARS_PER_TOKEN = 3  # the estimate of design section 4.6

# read from api-docs.deepseek.com on 2026-12-24, US dollars per million tokens: input cache miss, input cache hit,
# output; peak is 01:00-04:00 and 06:00-10:00 UTC on weekdays. Read the prices again before a run.
PRICE = {
    "deepseek-flash": {
        "off_peak": {"input_miss": 0.15, "input_hit": 0.003, "output": 0.60},
        "peak": {"input_miss": 0.30, "input_hit": 0.006, "output": 1.20},
    },
    "deepseek-v4-pro": {
        "off_peak": {"input_miss": 0.66, "input_hit": 0.022, "output": 1.98},
        "peak": {"input_miss": 1.32, "input_hit": 0.044, "output": 3.96},
    },
}
Transport = Callable[[dict, str], dict]


class CostBlocked(Exception):
    """A request the guard did not let through; the message is a fixed word, never request data."""


def _prices(model: object) -> dict:
    """The peak prices of a model; an unknown model is priced like the dearest one (a worst case)."""
    table = PRICE.get(model if isinstance(model, str) else "")
    return (table or max(PRICE.values(), key=lambda t: t["peak"]["output"]))["peak"]


def _input_tokens(request: dict) -> int:
    messages = request.get("messages")
    chars = (
        sum(len(str(m.get("content", ""))) for m in messages if isinstance(m, dict))
        if isinstance(messages, list)
        else 0
    )
    return -(-chars // CHARS_PER_TOKEN)


def worst_case(request: dict) -> float:
    """The worst-case cost in US dollars of one request: no cache hit, `max_tokens` all used, peak prices."""
    prices = _prices(request.get("model"))
    out = request.get("max_tokens")
    out = out if isinstance(out, int) and not isinstance(out, bool) else 0
    return (_input_tokens(request) * prices["input_miss"] + out * prices["output"]) / 1_000_000


def _count(value: object) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else None


class CostGuard:
    """One question's account: the requests made and what they cost so far."""

    def __init__(self, cap: float | None = None, max_requests: int = MAX_REQUESTS) -> None:
        self.cap = MAX_QUESTION_COST if cap is None else cap  # read when the guard is made, so a test may change it
        self.max_requests = max_requests
        self.requests = 0
        self.spent = 0.0

    def charge(self, request: dict) -> float:
        """Count the request and add its worst case, or raise `CostBlocked` (nothing is counted then)."""
        worst = worst_case(request)
        if self.requests >= self.max_requests or self.spent + worst > self.cap:
            raise CostBlocked("cost")
        self.requests += 1
        self.spent += worst
        return worst

    def settle(self, request: dict, worst: float, reply: object) -> None:
        """Replace the worst case of a finished call by its reported usage; a reply with no usage keeps the worst case."""
        usage = reply.get("usage") if isinstance(reply, dict) else None
        if not isinstance(usage, dict):
            return
        hit, miss, out = (
            _count(usage.get(k)) for k in ("prompt_cache_hit_tokens", "prompt_cache_miss_tokens", "completion_tokens")
        )
        if hit is None or miss is None or out is None:
            return
        prices = _prices(request.get("model"))
        actual = (hit * prices["input_hit"] + miss * prices["input_miss"] + out * prices["output"]) / 1_000_000
        self.spent += actual - worst


def guarded(transport: Transport, guard: CostGuard) -> Transport:
    """A transport that asks the guard first and settles the account from the reply; the key only passes through."""

    def send(request: dict, key: str) -> dict:
        worst = guard.charge(request)
        reply = transport(request, key)
        guard.settle(request, worst, reply)
        return reply

    return send
