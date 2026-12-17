"""What differs between providers: prices, the meaning of errors, and tool-call history."""

from __future__ import annotations

import json
import math
import re
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import replace
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

import httpx
import litellm
from openhands.sdk.llm import Message
from openhands.sdk.llm.exceptions import (
    LLMContentPolicyViolationError,
    LLMContextWindowExceedError,
    LLMMalformedConversationHistoryError,
    LLMNoResponseError,
)
from openhands.sdk.llm.utils.retry_after import retry_after_seconds

from .quota import Limits

# ------------------------------------------------------------------ prices

# List prices in dollars per million tokens: input, cached input, output. Only where the
# installed LiteLLM price list is wrong. From the providers' price pages, 17 December 2026.
PRICES = {
    "groq/openai/gpt-oss-120b": [("2026-01-01", 0.33, 0.17, 0.71)],
    "groq/openai/gpt-oss-20b": [("2026-01-01", 0.17, 0.09, 0.36)],
    "gemini/gemini-3.8-flash": [("2027-01-01", 1.50, 0.15, 7.50)],
}

# Our starting point for each model. A lower limit that the provider states in a refusal
# replaces it. "Observed" is from recorded runs, "our rule" a number without a source at
# the provider. Google shows the limits of a project only in AI Studio.
LIMITS = {
    "gemini/gemini-3.5-flash-lite": Limits(
        rpm=15, tpm=250_000, source="rpm: observed 17 December 2026, free tier; tpm: our rule"
    ),
    "gemini/gemini-3.8-flash": Limits(
        rpm=5,
        tpm=250_000,
        rpd=20,
        source="rpd: observed 16 December 2026, free tier; rpm, tpm: our rule",
    ),
    **dict.fromkeys(
        ("groq/openai/gpt-oss-20b", "groq/openai/gpt-oss-120b"),
        Limits(
            rpm=10,
            rpd=100,
            tpm=8_000,
            tpd=200_000,
            source="console.groq.com/docs/rate-limits, 17 December 2026",
        ),
    ),
}
OTHER_LIMITS = Limits(rpm=10, source="our rule for a model without known limits")


def limits_of(model: str, configured: Mapping[str, Mapping[str, float]]) -> Limits:
    """The built-in numbers, with those from POCKETOS_LIMITS in their place."""
    limits = LIMITS.get(model, OTHER_LIMITS)
    ours = configured.get(model) or configured.get(model.partition("/")[2])
    if not ours:
        return limits
    return replace(
        limits, **ours, source=f"{limits.source}; from POCKETOS_LIMITS instead: {', '.join(ours)}"
    )


def today() -> str:
    return datetime.now(UTC).date().isoformat()


def correct_prices() -> None:
    """Put the prices that are valid today into LiteLLM's list, where all costs come from."""
    for model, periods in PRICES.items():
        for start, *prices in periods:
            if start <= today():
                fields = ("input_cost_per_token", "cache_read_input_token_cost")
                fields += ("output_cost_per_token",)
                values = (price / 1_000_000 for price in prices)
                litellm.register_model({model: dict(zip(fields, values, strict=True))})


# ------------------------------------------------------------------ errors


class Failure(StrEnum):
    NO_CAPACITY = "our own limit for the quota"  # nothing was sent
    INVALID_KEY = "key rejected"
    QUOTA = "quota exhausted"
    RATE_LIMIT = "rate limit"
    OUTAGE = "provider not available"
    UNREADABLE = "unreadable answer"
    CANCELLED = "cancelled"
    FATAL = "request or program error"  # another key or provider would not help


# About the request or the conversation, whatever status code came with it.
REQUEST_ERRORS = (
    LLMContentPolicyViolationError,
    LLMContextWindowExceedError,
    LLMMalformedConversationHistoryError,
)
LONG_QUOTA = re.compile(
    r"per\s?day|\((?:TPD|RPD)\)|insufficient_quota|usage_limit_reached|spend limit|prepay", re.I
)
RETRY_DELAY = re.compile(r'"retryDelay":\s*"(\d+(?:\.\d+)?)s"')
GROQ_UNREADABLE = re.compile(r'"code":\s*"(?:tool_use_failed|output_parse_failed)"')
# How providers name a limit. Gemini: GenerateRequestsPerMinutePerProjectPerModel-FreeTier.
# Groq: "on tokens per minute (TPM)". Letters only, so that nothing else can get into a log.
QUOTA_ID = re.compile(r'"quotaId":\s*"([A-Za-z]{1,80}Per(?:Minute|Day)[A-Za-z-]{0,80})"')
GROQ_LIMIT = re.compile(r"on (requests|tokens) per (minute|day) \([A-Z]+\): Limit (\d{1,12})", re.I)
QUOTA_WORDS = re.compile(r"\b(requests|tokens) per (minute|day)\b", re.I)


def classify(error: BaseException) -> Failure:
    """By the provider's own HTTP status. LiteLLM's can be wrong: it looks for numbers and
    words such as "403" in the error text first, and calls a program error a lost connection."""
    causes = list(_causes(error))
    if isinstance(error, REQUEST_ERRORS):
        return Failure.FATAL
    if not any(isinstance(e, httpx.HTTPStatusError) for e in causes):
        if any(isinstance(e, httpx.TransportError | TimeoutError) for e in causes):
            return Failure.OUTAGE
        if any(
            isinstance(e, LLMNoResponseError | ValueError | httpx.DecodingError) for e in causes
        ):
            return Failure.UNREADABLE
        if not hasattr(causes[-1], "status_code"):
            return Failure.FATAL  # a program error, below LiteLLM or above it
    code, text = http_status(error) or 0, str(error)
    if code in (401, 403) or (code == 400 and "API_KEY_INVALID" in text):
        return Failure.INVALID_KEY
    if code == 402 or (code == 429 and LONG_QUOTA.search(text)):
        return Failure.QUOTA
    if code == 429:
        return Failure.RATE_LIMIT
    if answer_unreadable(error):
        return Failure.UNREADABLE
    return Failure.OUTAGE if code in (408, 498) or code >= 500 else Failure.FATAL


def answer_unreadable(error: BaseException) -> bool:
    """Groq's 400 for an answer of the model that it could not read. The request was fine."""
    return http_status(error) == 400 and bool(GROQ_UNREADABLE.search(http_body(error)))


def http_status(error: BaseException) -> int | None:
    """The status that the provider sent, or else the one that LiteLLM assumes."""
    if code := _stated_status(error):
        return code
    codes = (getattr(cause, "status_code", None) for cause in _causes(error))
    return next((code for code in codes if isinstance(code, int)), None)


def _stated_status(error: BaseException) -> int | None:
    for cause in _causes(error):
        if isinstance(cause, httpx.HTTPStatusError):
            return cause.response.status_code
    return None


def http_body(error: BaseException) -> str:
    """What the provider sent. LiteLLM leaves out parts of it, such as Groq's error code."""
    for cause in _causes(error):
        if isinstance(cause, httpx.HTTPStatusError) and cause.response.is_stream_consumed:
            return cause.response.content.decode("utf-8", "replace")  # whatever it claims to be
    return ""


def retry_delay(error: BaseException) -> float:
    """How long the provider asks to wait, within reason. A minute if it does not say."""
    longest = requested_delay(error)
    return min(max(longest, 1.0), 3600.0) if longest else 60.0


def requested_delay(error: BaseException) -> float | None:
    """The longest wait that the provider asks for, or None if it asks for none."""
    stated = [float(seconds) for seconds in RETRY_DELAY.findall(str(error))]
    stated += [retry_after_seconds(e) for e in _causes(error)]
    return max((seconds for seconds in stated if math.isfinite(seconds)), default=0.0) or None


def diagnose(error: BaseException) -> dict[str, Any]:
    """What the provider said about a failure, for the log. What it did not say is None.

    Only numbers and known words are taken over, never the provider's text: it can quote
    the request, the account or the key.
    """
    status = _stated_status(error)
    limits: list[str] = []
    ids: list[str] = []
    if status in (402, 413, 429):
        text = f"{http_body(error)}\n{error}"
        ids = list(dict.fromkeys(QUOTA_ID.findall(text)))
        named = [(("tokens" if "Tokens" in i else "requests"), _period(i)) for i in ids]
        named += [(what.lower(), period.lower()) for what, period in QUOTA_WORDS.findall(text)]
        limits = list(dict.fromkeys(f"{what} per {period}" for what, period in named))
    return {
        "http_status": status,
        "limit": ", ".join(limits) or None,
        "quota_id": ", ".join(ids) or None,
        "requested_delay_seconds": requested_delay(error),
    }


def stated_limits(error: BaseException) -> dict[str, int]:
    """The limits that a provider names in a refusal, as rpm, tpm, rpd and tpd."""
    body, found = http_body(error), {}
    for what, period, value in GROQ_LIMIT.findall(body):
        found[f"{what[0]}p{period[0]}".lower()] = int(value)
    try:
        details = json.loads(body)["error"]["details"]
        for violation in (v for detail in details for v in detail.get("violations", ())):
            name, value = violation["quotaId"], int(violation["quotaValue"])
            what = "t" if "Token" in name else "r"
            if "PerDay" in name or "PerMinute" in name:
                found[f"{what}p{_period(name)[0]}"] = value
    except (ValueError, KeyError, TypeError, AttributeError):
        pass  # no such details
    return {name: value for name, value in found.items() if value > 0}


def _period(quota_id: str) -> str:
    return "day" if "PerDay" in quota_id else "minute"


def _causes(error: BaseException | None) -> Iterator[BaseException]:
    seen: set[int] = set()
    while error is not None and id(error) not in seen:
        seen.add(id(error))
        yield error
        error = error.__cause__ or error.__context__


# ----------------------------------------------------------------- history

# LiteLLM appends Gemini's signature of a call to the call's id.
SIGNATURE = "__thought__"


class UnsafeSwitch(Exception):
    """The tool calls so far cannot be handed to another provider without a doubt."""


def check_handover(messages: Sequence[Message]) -> None:
    """Every tool call must be complete, unique and directly followed by its one result."""
    seen: set[str] = set()
    open_calls: set[str] = set()
    for message in messages:
        if message.role == "tool":
            if message.tool_call_id not in open_calls:
                raise UnsafeSwitch("a tool result belongs to no open tool call")
            open_calls.remove(message.tool_call_id)
            continue
        if open_calls:
            break
        for call in message.tool_calls or ():
            bare = _bare(call.id)
            if not bare or bare in seen:
                raise UnsafeSwitch("two tool calls have the same id")
            seen.add(bare)
            open_calls.add(call.id)
            try:
                complete = isinstance(json.loads(call.arguments), dict)
            except ValueError:
                complete = False
            if not complete:
                raise UnsafeSwitch(f"a call of {call.name} has malformed arguments")
    if open_calls:
        raise UnsafeSwitch("a tool call has no result")


def for_groq(messages: Sequence[Message]) -> list[Message]:
    """The same calls and results, in the same order, without what only Gemini understands.

    Groq's gpt-oss models make one call at a time, so calls made together are told one after
    the other. The caller has checked the messages with `check_handover`.
    """
    results = {m.tool_call_id: m for m in messages if m.role == "tool"}
    private = {"reasoning_content": None, "thinking_blocks": []}
    told: list[Message] = []
    for message in messages:
        if message.role == "tool":
            continue
        if not message.tool_calls:
            told.append(message.model_copy(update=private))
            continue
        for number, call in enumerate(message.tool_calls):
            bare = {"id": _bare(call.id)}
            only = {"tool_calls": [call.model_copy(update=bare)], **private}
            if number:
                only["content"] = []
            told.append(message.model_copy(update=only))
            told.append(results[call.id].model_copy(update={"tool_call_id": bare["id"]}))
    return told


def _bare(call_id: str) -> str:
    return call_id.partition(SIGNATURE)[0]
