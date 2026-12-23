"""Sends each model request to a key and provider that can answer it.

The agent has one model connection, this one. Below it are the provider's keys and then the
fallback's. A failed request is sent again as it was; the conversation goes on, and no tool
runs because of it: tools run only after a complete answer has been accepted here.

A switch to the fallback lasts for the rest of the incident. Gemini signs its tool calls,
and a history with calls of another model has no signatures to send back.
"""

from __future__ import annotations

import asyncio
import random
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from openhands.sdk.llm import LLMResponse, Message
from openhands.sdk.llm.exceptions import LLMContentPolicyViolationError
from pydantic import PrivateAttr

from .context import fit
from .gateway import Gate
from .key_manager import FOR_GOOD, KeyManager
from .llm import BudgetedLLM, BudgetExhausted, refused
from .providers import Failure, check_handover, classify, diagnose, for_groq, retry_delay

MAX_ATTEMPTS = 8  # per model request, over all keys and both providers
OUTAGE_TRIES = 4  # with the last provider; the one before it gets two
UNREADABLE_TRIES = 3  # with the last provider. Seen live: Groq, twice in a row
CLOCK_STEP = 0.05  # timers can fire slightly early
MOST_BLOCKED = 3
SHORT_WAIT = 2.0  # seconds. Not worth another key


class NoProviderAvailable(Exception):
    """Neither the provider nor its fallback can answer."""


class UnsafeAnswer(Exception):
    """The answer contains tool calls that must not run."""


@dataclass
class Target:
    provider: str
    llm: BudgetedLLM
    keys: KeyManager
    gate: Gate


def jitter(seconds: float) -> float:
    """Up to a tenth more, so that several programs do not come back at the same moment."""
    return seconds * random.uniform(0, 0.1)


class RoutedLLM(BudgetedLLM):
    queue_timeout: float = 240.0  # for the waits of one model request at one provider
    _targets: list[Target] = PrivateAttr(default_factory=list)
    _at: int = PrivateAttr(default=0)
    _handed_over: int = PrivateAttr(default=0)  # messages written before the switch
    _failed: dict[str, Failure] = PrivateAttr(default_factory=dict)
    _blocked: int = PrivateAttr(default=0)  # in a row, by a content filter
    _cut: bool = PrivateAttr(default=False)
    _events: list[dict[str, Any]] = PrivateAttr(default_factory=list)
    _listener: Callable[[dict[str, Any]], None] | None = PrivateAttr(default=None)

    def connect(self, targets: list[Target]) -> None:
        self._targets = targets

    @property
    def routing_events(self) -> list[dict[str, Any]]:
        return self._events

    @property
    def last_answer_cut(self) -> bool:
        """Whether the newest answer ended at the length limit."""
        return self._cut

    def start_run(self, run_id: str, listener: Callable[[dict[str, Any]], None]) -> None:
        self._listener = listener
        for target in self._targets:
            target.gate.run = run_id

    def completion(self, messages, tools=None, *args, **kwargs):
        return asyncio.run(self.acompletion(messages, tools, *args, **kwargs))

    async def acompletion(self, messages, tools=None, *args, **kwargs):
        self._ledger.turns += 1
        try:
            answer = await self._route(messages, tools, *args, **kwargs)
        except LLMContentPolicyViolationError:
            # The SDK asks the model again after each of these, up to the turn limit.
            self._blocked += 1
            if self._blocked == MOST_BLOCKED:
                raise NoProviderAvailable(
                    f"the provider blocked {MOST_BLOCKED} requests in a row"
                ) from None
            raise
        self._blocked = 0
        self._cut = bool(answer.raw_response.choices[0].finish_reason == "length")
        return _accept(answer, messages)

    async def ask_once(self, messages: Sequence[Message]) -> LLMResponse:
        """One request with the first key: no other key, no second try, but the same limits."""
        target = self._targets[0]
        place = await self._place(target, set(), messages, None, 1, _Queue())
        if place is None:
            raise NoProviderAvailable(self._reasons())
        return await self._send(target, *place, messages, None)

    async def _route(self, messages, tools, *args, **kwargs) -> LLMResponse:
        """Try every key once. After that, or after an outage, each provider gets one pause
        and one more try. The last provider gets more of them: there is nowhere else to go.
        MAX_ATTEMPTS holds for all keys and providers together."""
        attempts = outages = unreadable = 0
        tried: set[str] = set()
        paused = False
        queue = _Queue()
        failed: list[tuple[str, Failure]] = []  # by this request
        while True:
            if attempts == MAX_ATTEMPTS:
                raise NoProviderAvailable(f"gave up after {attempts} attempts ({self._reasons()})")
            target = self._targets[self._at]
            if target.keys.current(tried) is None:
                pause = self._pause(target.keys, tried, paused)
                if pause is None:
                    self._switch(messages)
                    tried, paused, queue = set(), False, _Queue()
                else:
                    paused = paused or self._has_next()
                    await asyncio.sleep(pause)
                    if rested := target.keys.current():
                        tried.difference_update(target.keys.sharing(rested))
                continue
            told = self._shortened(target, self._history(messages), tools)
            place = await self._place(target, tried, told, tools, attempts + 1, queue)
            if place is None:
                self._switch(messages)
                tried, paused, queue = set(), False, _Queue()
                continue
            key, number = place
            attempts += 1
            tried.add(key)
            try:
                answer = await self._send(target, key, number, told, tools, *args, **kwargs)
            except Exception as error:
                failure = classify(error)
                if failure is Failure.FATAL:
                    self._record_failure(error, target, key, attempts)
                    raise
                self._failed[key] = failure
                failed.append((key, failure))
                if failure in (Failure.INVALID_KEY, Failure.QUOTA, Failure.RATE_LIMIT):
                    limited = failure is Failure.RATE_LIMIT
                    rest = retry_delay(error) if limited else FOR_GOOD
                    if failure is Failure.INVALID_KEY:
                        target.keys.rest(key, rest)
                    else:  # the limit belongs to all keys with this quota
                        target.keys.rest_scope(key, rest)
                        tried.update(target.keys.sharing(key))
                    pause = self._pause(target.keys, tried, paused)
                else:
                    rest, pause = 0.0, None
                    spent = paused and self._has_next()
                    if failure is Failure.UNREADABLE:
                        if not spent and unreadable < (
                            1 if self._has_next() else UNREADABLE_TRIES - 1
                        ):
                            pause = float(self.retry_min_wait)
                        unreadable += 1
                    elif not spent and outages < (1 if self._has_next() else OUTAGE_TRIES - 1):
                        pause = self.retry_min_wait * 2.0**outages
                        pause += jitter(pause)
                        outages += 1
                self._record_failure(
                    error,
                    target,
                    key,
                    attempts,
                    key_rest_seconds=None if rest == FOR_GOOD else rest,
                    key_retired=rest == FOR_GOOD,
                    retry_delay_seconds=None if attempts == MAX_ATTEMPTS else pause,
                )
                if rest:
                    continue
                if pause is not None:
                    paused = True
                    await asyncio.sleep(pause)
                    tried.discard(key)
                elif failure is Failure.UNREADABLE:
                    raise  # something was answered, and nobody knows what
                else:
                    self._switch(messages)
                    tried, paused, outages, queue = set(), False, 0, _Queue()
            else:
                self._failed.pop(key, None)
                if failed:
                    self._record_recovery(answer, messages, target, key, attempts, failed)
                return answer

    async def _place(
        self, target: Target, tried: set[str], told, tools, attempt: int, queue: _Queue
    ) -> tuple[str, str] | None:
        """Wait until the quota book has room. The key to use and the number of the entry, or
        None if the provider has no capacity in time."""
        while True:
            refusals = {}
            for key in target.keys.usable(tried):
                answer = target.gate.reserve(key, told, tools, attempt, queue.waited)
                if isinstance(answer, str):
                    return key, answer
                refusals[key] = answer
                if answer.wait <= SHORT_WAIT:
                    break
            soonest = min(refusals.values(), key=lambda refusal: refusal.wait)
            wait = soonest.wait + CLOCK_STEP
            if queue.waited + wait > self.queue_timeout:
                self._failed.update(dict.fromkeys(refusals, Failure.NO_CAPACITY))
                self._record("no capacity", target, reason=soonest.limit)
                return None
            if soonest.limit != queue.announced and wait > SHORT_WAIT:
                queue.announced = soonest.limit
                self._record("request waits", target, reason=soonest.limit, wait_seconds=wait)
            wait += jitter(wait)
            await asyncio.sleep(wait)
            queue.waited += wait

    async def _send(
        self, target: Target, key: str, number: str, told, tools, *args, **kwargs
    ) -> LLMResponse:
        """Send one request that is entered in the quota book, and settle the entry."""
        began, before = time.monotonic(), self._usage()
        try:
            answer = await self._leg(target, key).acompletion(told, tools, *args, **kwargs)
        except BudgetExhausted:
            target.gate.book.cancel(number)  # it was not sent
            raise
        except BaseException as error:
            failure = classify(error) if isinstance(error, Exception) else Failure.CANCELLED
            took = time.monotonic() - began
            target.gate.failed(number, key, failure, error, refused(error), took)
            raise
        used = {name: value - before[name] for name, value in self._usage().items()}
        target.gate.answered(number, key, used, time.monotonic() - began)
        return answer

    def _shortened(self, target: Target, told: list[Message], tools) -> list[Message]:
        """What this provider gets to read. The conversation itself keeps every result whole."""
        room = target.gate.room(tools)
        if room is None:
            return told
        told, count = fit(told, room, target.gate.estimate)
        if count:
            self._record("context shortened", target, reason=f"{count} older tool results")
        return told

    def _pause(self, keys: KeyManager, tried: set[str], paused: bool) -> float | None:
        """Seconds until the provider's next try. None if it gets none."""
        if keys.current(tried):
            return 0.0
        wait = keys.wait()
        if (paused and self._has_next()) or wait > self.retry_max_wait:
            return None
        return wait + CLOCK_STEP + jitter(wait)

    def _has_next(self) -> bool:
        return self._at + 1 < len(self._targets)

    def _leg(self, target: Target, key: str) -> BudgetedLLM:
        """The target with this key. It counts into this object's usage and budget."""
        update = {"api_key": target.keys.secret(key), "timeout": self.timeout}
        leg = target.llm.model_copy(update=update)
        leg._session = self.session
        leg._registry_session = self._registered_session()
        leg._ledger = self._ledger
        return leg

    def _history(self, messages: Sequence[Message]) -> list[Message]:
        before, since = messages[: self._handed_over], messages[self._handed_over :]
        return [*for_groq(before), *since] if before else list(messages)

    def _switch(self, messages: Sequence[Message]) -> None:
        reasons = self._reasons()
        if not self._has_next():
            raise NoProviderAvailable(f"no provider can continue ({reasons})")
        check_handover(messages)
        old = self._targets[self._at]
        self._at += 1
        self._handed_over = len(messages)
        self._record(
            "provider switched", self._targets[self._at], previous=old.llm.model, reason=reasons
        )

    def _record_failure(
        self, error: BaseException, target: Target, key: str, attempt: int, **decision: Any
    ) -> None:
        failure, said = classify(error), diagnose(error)
        if failure is Failure.FATAL and said["http_status"] is None:
            return  # an error of this program, or a spent budget
        self._record(
            "request failed",
            target,
            key=key,
            attempt=attempt,
            reason=failure.value,
            **said,
            **decision,
        )

    def _record_recovery(
        self,
        answer: LLMResponse,
        messages: Sequence[Message],
        target: Target,
        key: str,
        attempt: int,
        failed: list[tuple[str, Failure]],
    ) -> None:
        names = list(dict.fromkeys(name for name, _ in failed))
        if set(names) - set(target.keys.names):
            outcome = "recovered on the fallback provider"
        elif key in names:
            outcome = "recovered on the same key"
        else:
            outcome = "recovered on another key"
        try:
            _accept(answer, messages)
        except UnsafeAnswer:  # the caller raises it
            outcome = "answered, but the answer was refused"
        self._record(
            "request recovered",
            target,
            failed_keys=names,
            successful_key=key,
            attempt=attempt,
            outcome=outcome,
            reason=", ".join(f"{name}: {failure.value}" for name, failure in failed),
        )

    def _reasons(self) -> str:
        return ", ".join(f"{key}: {failure.value}" for key, failure in self._failed.items())

    def _record(self, event: str, target: Target, **details: Any) -> None:
        entry = {
            "at": datetime.now(UTC).isoformat(timespec="milliseconds"),
            "turn": self.turns,
            "event": event,
            "provider": target.provider,
            "model": target.llm.model,
            **details,
        }
        self._events.append(entry)
        if self._listener:
            self._listener(entry)


@dataclass
class _Queue:
    """The waits of one model request for room in the quota book."""

    waited: float = 0.0
    announced: str | None = None


def _accept(answer: LLMResponse, messages: Sequence[Message]) -> LLMResponse:
    """Refuse tool calls that were cut off, or that could be taken for an earlier call."""
    calls = answer.message.tool_calls if answer else None
    if not calls:
        return answer
    choice = answer.raw_response.choices[0]
    # With a tool call, LiteLLM hides Gemini's finish reason behind "tool_calls".
    native = (getattr(choice, "provider_specific_fields", None) or {}).get("native_finish_reason")
    if choice.finish_reason not in ("tool_calls", "stop") or native not in (None, "STOP"):
        reason = native or choice.finish_reason
        raise UnsafeAnswer(f"an answer with tool calls was cut off ({reason}). None was run")
    ids = [call.id for call in calls]
    earlier = {call.id for message in messages for call in message.tool_calls or ()}
    if len(set(ids)) < len(ids) or earlier.intersection(ids):
        raise UnsafeAnswer("a tool call repeats the id of another. None of them was run")
    return answer
