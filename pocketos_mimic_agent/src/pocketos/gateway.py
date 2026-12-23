"""One provider's side of the quota book: whether a request may be sent now, and with which key.

The router asks here before every request and reports back after it. Nothing else in this
program sends requests to a model.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from openhands.sdk.llm import Message
from openhands.sdk.tool import ToolDefinition

from .key_manager import KeyManager
from .providers import (
    Failure,
    http_status,
    requested_delay,
    retry_delay,
    stated_limits,
)
from .quota import Ask, Limits, QuotaBook, Refusal, key_id, seconds_to_reset

# A first guess, measured on recorded tool results. The provider's own counts correct it.
TOKENS_PER_CHARACTER = 0.31
DEFINITION_WEIGHT = 0.7  # tool definitions are mostly prose, which has longer tokens
SPARE = 1.05  # estimates after that stay a little above
EXPECTED_ANSWER = 600  # tokens, where a provider counts answers too
CONTEXT_SHARE = 0.9  # of a minute's tokens for one request. The rest is for a wrong estimate
REJECTED_KEY_RESTS = 900.0  # in other runs. This run does not use the key again


class Gate:
    def __init__(
        self,
        book: QuotaBook,
        provider: str,
        model: str,
        keys: KeyManager,
        limits: Limits,
        share: float = 1.0,
    ):
        self.book = book
        self.provider = provider
        self.model = model
        self.keys = keys
        self.run: str | None = None
        self._limits = limits
        self._share = share
        self._ratio = TOKENS_PER_CHARACTER
        self._characters = 0.0
        self._measured = False  # whether the provider has counted a request yet
        # Gemini's limit is for input tokens.
        self._answer = 0 if provider == "gemini" else EXPECTED_ANSWER

    # ---------------------------------------------------------------- tokens

    def estimate(self, messages: Sequence[Message], tools: Sequence[ToolDefinition] = ()) -> int:
        return round(_characters(messages, tools) * self._ratio)

    def room(self, tools: Sequence[ToolDefinition] | None) -> int | None:
        """How many tokens the conversation may have, or None for any number."""
        tightest = [self.limits(name).tpm for name in self.keys.names]
        if None in tightest:
            return None
        share = max(tightest) * CONTEXT_SHARE
        return max(0, round(share) - self._answer - self.estimate((), tools or ()))

    # -------------------------------------------------------------- requests

    def limits(self, key: str) -> Limits:
        scope = self.keys.scope(key)
        return self.book.limits_for(scope, self.model, self._limits).with_margin(self._share)

    def reserve(
        self,
        key: str,
        messages: Sequence[Message],
        tools: Sequence[ToolDefinition] | None,
        attempt: int = 1,
        waited: float = 0.0,
    ) -> str | Refusal:
        self._characters = _characters(messages, tools or ())
        tokens = round(self._characters * self._ratio) + self._answer
        limits = self.limits(key)
        if limits.tpm and tokens > limits.tpm and self._measured:
            return Refusal("tokens per minute, which this request alone exceeds", float("inf"))
        return self.book.reserve(
            Ask(
                provider=self.provider,
                model=self.model,
                scope=self.keys.scope(key),
                key_name=key,
                key_id=self._id(key),
                tokens=tokens,
                limits=limits,
                run=self.run,
                attempt=attempt,
                waited=waited,
            )
        )

    def answered(self, number: str, key: str, usage: Mapping[str, float], duration: float) -> None:
        told, said = int(usage["prompt_tokens"]), int(usage["completion_tokens"])
        if told and self._characters:
            self._ratio, self._measured = told / self._characters * SPARE, True
        counted = told + (said if self._answer else 0)
        self.book.settle(
            number,
            "answered",
            tokens=counted or None,
            input_tokens=told,
            output_tokens=said,
            status=200,
            duration=duration,
        )
        self.book.note_key(self._id(key), key, None)

    def failed(
        self,
        number: str,
        key: str,
        failure: Failure,
        error: BaseException,
        refused: bool,
        duration: float,
    ) -> None:
        """Counts as a request in any case, and with its tokens unless it was refused."""
        self.book.settle(
            number,
            failure.value,
            tokens=0 if refused else None,
            status=http_status(error),
            duration=duration,
        )
        self.book.note_key(self._id(key), key, failure.value)
        scope = self.keys.scope(key)
        for name, value in stated_limits(error).items():
            self.book.learn_limit(scope, self.model, name, value)
        if failure is Failure.INVALID_KEY:
            self.book.rest(self._id(key), "", REJECTED_KEY_RESTS, failure.value)
        elif failure is Failure.RATE_LIMIT:
            self.book.rest(scope, self.model, retry_delay(error), failure.value)
        elif failure is Failure.QUOTA:
            asked = requested_delay(error) if self.provider != "gemini" else None
            seconds = asked or seconds_to_reset(self.provider, self.book.clock())
            self.book.rest(scope, self.model, seconds, failure.value)

    def _id(self, key: str) -> str:
        return key_id(self.keys.secret(key).get_secret_value())


def _characters(messages: Sequence[Message], tools: Sequence[ToolDefinition]) -> float:
    definitions = sum(len(str(tool.to_openai_tool())) for tool in tools)
    text = sum(len(m.model_dump_json(exclude_defaults=True)) for m in messages)
    return text + definitions * DEFINITION_WEIGHT
