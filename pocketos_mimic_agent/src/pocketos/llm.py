"""The model connection, with a spending limit that is checked before every request.

The SDK compares cost with its limit only after a turn. Here a request is not sent
when its highest possible cost no longer fits in what is left of the budget.

Cost is an estimate: reported token usage times list price. A request that failed is
counted at its highest possible cost, unless the provider clearly refused it. This is a
limit in this program, not at the provider.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field

import litellm
from openhands.sdk import LLM
from openhands.sdk.llm import Message
from openhands.sdk.tool import ToolDefinition
from pydantic import PrivateAttr

from .no_redirects import forbid_redirects
from .providers import answer_unreadable, http_status

forbid_redirects()

# English and JSON average three to four characters per token. Two overestimates. Other
# scripts and emoji need more tokens: one per byte is assumed.
CHARACTERS_PER_TOKEN = 2
UNKNOWN_OUTPUT_LIMIT = 65536
# The provider refused the request, so it did no work. After any other failure (timeout,
# lost connection, unreadable answer, cancellation) it may have done and billed the work.
REFUSALS = (400, 401, 402, 403, 404, 413, 429, 503)


class BudgetExhausted(Exception):
    """The next request could cost more than what is left."""


@dataclass
class _Ledger:
    worst_case: float = 0.0  # of the request in progress
    before: float = 0.0  # total cost when the current attempt started
    assumed: float = 0.0  # part of the total that no provider reported
    exhausted: bool = False
    turns: int = 0
    by_model: dict[str, Counter] = field(default_factory=dict)


def highest_price(model: str, direction: str) -> float:
    """List price per token, at the most expensive prompt-size tier. 0 if unknown."""
    name = f"{direction}_cost_per_token"
    prices = litellm.model_cost.get(model, {})
    tiers = [v for k, v in prices.items() if k == name or k.startswith(f"{name}_above_")]
    return max((v for v in tiers if v), default=0.0)


def refused(error: BaseException | None) -> bool:
    """Whether a request was certainly not worked on."""
    if error is None or isinstance(error, BudgetExhausted):
        return error is not None
    # Groq's 400 for an answer that it could not read comes after the model's work.
    return http_status(error) in REFUSALS and not answer_unreadable(error)


class BudgetedLLM(LLM):
    budget_usd: float
    num_retries: int = 1  # the SDK's word for attempts. Only the router repeats a request, so
    # that each one is checked against the budget and the quota, and counted when it is sent
    _ledger: _Ledger = PrivateAttr(default_factory=_Ledger)

    @property
    def budget_exhausted(self) -> bool:
        return self._ledger.exhausted

    @property
    def turns(self) -> int:
        """Answers asked for, including ones that failed or were blocked. Not retries."""
        return self._ledger.turns

    @property
    def assumed_cost(self) -> float:
        return self._ledger.assumed

    @property
    def usage_by_model(self) -> dict[str, dict[str, float]]:
        """Requests sent, reported tokens and cost, in the order the models were first used."""
        return {model: dict(usage) for model, usage in self._ledger.by_model.items()}

    def worst_case_cost(
        self, messages: Sequence[Message], tools: Sequence[ToolDefinition] | None
    ) -> float:
        texts = [m.model_dump_json() for m in messages]
        text = "".join([*texts, *(str(t.to_openai_tool()) for t in tools or ())])
        plain = len(text.encode("ascii", "ignore"))
        other = len(text.encode("utf-8", "replace")) - plain
        output = (
            self.max_output_tokens
            or litellm.model_cost.get(self.model, {}).get("max_output_tokens")
            or UNKNOWN_OUTPUT_LIMIT
        )
        return (plain / CHARACTERS_PER_TOKEN + other) * highest_price(
            self.model, "input"
        ) + output * highest_price(self.model, "output")

    def completion(self, messages, tools=None, *args, **kwargs):
        with self._metered(messages, tools):
            return super().completion(messages, tools, *args, **kwargs)

    async def acompletion(self, messages, tools=None, *args, **kwargs):
        with self._metered(messages, tools):
            return await super().acompletion(messages, tools, *args, **kwargs)

    @contextmanager
    def _metered(self, messages, tools) -> Iterator[None]:
        self._ledger.worst_case = self.worst_case_cost(messages, tools)
        before = self._usage()
        self._start_attempt()
        try:
            yield
        except BaseException as error:
            if not refused(error):
                self._charge()
            raise
        else:
            self._charge()  # a response without usage figures
        finally:
            used = {name: value - before[name] for name, value in self._usage().items()}
            self._ledger.by_model[self.model].update(used)

    def _usage(self) -> dict[str, float]:
        tokens = self.metrics.accumulated_token_usage
        return {
            "prompt_tokens": tokens.prompt_tokens if tokens else 0,
            "completion_tokens": tokens.completion_tokens if tokens else 0,
            "cost_usd": self.metrics.accumulated_cost,
        }

    def _start_attempt(self) -> None:
        spent = self.metrics.accumulated_cost
        if spent + self._ledger.worst_case > self.budget_usd:
            self._ledger.exhausted = True
            raise BudgetExhausted(
                f"${spent:.4f} of ${self.budget_usd:.2f} is spent, and the next model request "
                f"could cost up to ${self._ledger.worst_case:.4f}"
            )
        self._ledger.before = spent
        self._ledger.by_model.setdefault(self.model, Counter())["requests"] += 1

    def _charge(self) -> None:
        """Count the attempt at its highest cost, unless a real cost was recorded."""
        if self.metrics.accumulated_cost == self._ledger.before:
            self.metrics.add_cost(self._ledger.worst_case, source="assumed")
            self._ledger.assumed += self._ledger.worst_case
            self._ledger.before = self.metrics.accumulated_cost
