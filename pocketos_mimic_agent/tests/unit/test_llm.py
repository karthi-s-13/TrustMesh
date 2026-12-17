"""The budget ledger, without any provider."""

import litellm
import pytest
from openhands.sdk import LLM
from openhands.sdk.llm import Message, TextContent

from pocketos.config import settings_from
from pocketos.llm import BudgetExhausted, highest_price
from pocketos.responder import build_llm

HELLO = [Message(role="user", content=[TextContent(text="x" * 1000)])]
MODEL = "xai/grok-4.7"


@pytest.fixture
def llm():
    env = {"XAI_API_KEY": "k", "POCKETOS_PROVIDER": "xai", "POCKETOS_MAX_BUDGET_USD": "1"}
    return build_llm(settings_from(env))._targets[0].llm  # the connection below the router


def respond(monkeypatch, action):
    """Replace the SDK's request with `action(llm)`."""
    monkeypatch.setattr(LLM, "completion", lambda self, *args, **kwargs: action(self))


def fail(error):
    def action(_):
        raise error

    return action


def test_highest_price_includes_the_tier_for_long_prompts():
    prices = litellm.model_cost[MODEL]
    assert highest_price(MODEL, "input") == prices["input_cost_per_token_above_200k_tokens"]
    assert highest_price(MODEL, "output") == prices["output_cost_per_token_above_200k_tokens"]
    assert highest_price("xai/unheard-of", "input") == 0


def test_worst_case_covers_the_longest_answer_and_the_prompt(llm):
    longest_answer = llm.max_output_tokens * highest_price(MODEL, "output")
    prompt = 1000 / 4 * highest_price(MODEL, "input")
    assert llm.worst_case_cost(HELLO, None) > longest_answer + prompt


def test_worst_case_allows_one_token_per_byte_for_emoji(llm):
    cost = [
        llm.worst_case_cost([Message(role="user", content=[TextContent(text=t * 1000)])], None)
        for t in ("x", "\U0001f600")
    ]
    assert cost[1] - cost[0] == pytest.approx(3500 * highest_price(MODEL, "input"))


def test_reported_cost_is_taken_as_it_is(llm, monkeypatch):
    respond(monkeypatch, lambda m: m.metrics.add_cost(0.01))
    llm.completion(HELLO)
    assert llm.metrics.accumulated_cost == 0.01
    assert llm.assumed_cost == 0


def test_response_without_a_cost_is_counted_at_its_highest_cost(llm, monkeypatch):
    respond(monkeypatch, lambda m: None)
    llm.completion(HELLO)
    assert llm.metrics.accumulated_cost == llm.assumed_cost == llm.worst_case_cost(HELLO, None)


def test_only_requests_that_may_have_been_billed_are_counted(llm, monkeypatch):
    details = {"model": MODEL, "llm_provider": "xai"}
    respond(monkeypatch, fail(litellm.RateLimitError("slow down", **details)))
    with pytest.raises(litellm.RateLimitError):
        llm.completion(HELLO)
    assert llm.metrics.accumulated_cost == 0
    respond(monkeypatch, fail(litellm.Timeout("no answer", **details)))
    with pytest.raises(litellm.Timeout):
        llm.completion(HELLO)
    assert llm.assumed_cost > 0


def test_request_is_refused_when_it_might_not_fit(llm, monkeypatch):
    sent = []
    respond(monkeypatch, lambda m: sent.append(1) or m.metrics.add_cost(0.35))
    llm.completion(HELLO)
    llm.completion(HELLO)
    with pytest.raises(BudgetExhausted, match=r"\$0.7000 of \$1.00 is spent"):
        llm.completion(HELLO)
    assert len(sent) == 2
    assert llm.budget_exhausted
