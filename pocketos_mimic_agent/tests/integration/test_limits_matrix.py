"""The default limits, retry waits and cancellation that the other tests do not prove.

The model is a local stub or a script, so this tests the limits and no reasoning. Long times
do not pass: the tests move the clocks that the program reads. See docs/matrices/LIMITS.md.
"""

import asyncio
import json
import signal
import threading
import time
from types import SimpleNamespace

import pytest
from openhands.sdk.llm import Message, TextContent
from pydantic import SecretStr
from test_agent_loop import FIX, call, report
from test_limits_and_failures import LOOK, provider, scripted  # noqa: F401
from test_router import (
    ALL_KEYS,
    BAD_KEY,
    OUTAGE,
    PER_DAY,
    REPORT_CALL,
    UNRESOLVED,
    gemini_calls,
    gemini_error,
    per_minute,
    route,  # noqa: F401
)

from pocketos import responder, router, session
from pocketos.config import settings_from
from pocketos.key_manager import KeyManager
from pocketos.responder import build_llm
from pocketos.simulator.engine import Platform
from pocketos.simulator.scenarios import start_incident
from provider_stub import DROP, FAKE_KEY, Stub, openai_error

ASK = [Message(role="user", content=[TextContent(text="hello")])]
ONE_KEY = {"GEMINI_API_KEY": "fake-gemini-a"}
GEMINI_REPORT = gemini_calls((REPORT_CALL, UNRESOLVED))
LONGEST_WAIT = 64 + router.CLOCK_STEP
real_sleep = asyncio.sleep


@pytest.fixture
def later(monkeypatch):
    """Call it to move the clock of every event loop forward, and so its timers."""
    moved = [0.0]
    monkeypatch.setattr(asyncio.BaseEventLoop, "time", lambda loop: time.monotonic() + moved[0])

    def move(seconds):
        moved[0] += seconds

    return move


def on_tick(monkeypatch, action):
    """Do something in the middle of a running tool, at its first simulated step."""
    original = Platform._tick
    ticks = []

    def tick(self):
        ticks.append(1)
        if len(ticks) == 1:
            action()
        original(self)

    monkeypatch.setattr(Platform, "_tick", tick)
    return ticks


def on_wait(monkeypatch, action):
    """Do something when a wait of a second or more begins. The wait itself is real."""
    waits = []

    async def sleep(seconds, *args):
        if seconds >= 1:
            waits.append(seconds)
            action()
        return await real_sleep(seconds, *args)

    monkeypatch.setattr(asyncio, "sleep", sleep)
    return waits


# ---------------------------------------------------------------- defaults


def test_the_default_limits_are_the_documented_ones():
    settings = settings_from({})
    assert settings.max_budget_usd == 5
    assert settings.max_iterations == 80
    assert settings.timeout_seconds == 1800
    assert settings.tool_timeout_seconds == 30
    assert router.MAX_ATTEMPTS == 8


@pytest.mark.parametrize(("tokens", "requests"), [(1_300_000, 1), (1_200_000, 2)])
def test_a_default_run_may_spend_five_dollars(route, tokens, requests):  # noqa: F811
    """$4.88 leaves too little for another request, which could cost $0.13. $4.50 does not."""
    expensive = gemini_calls(("check_service_health", {}), tokens=tokens)
    done = route([expensive, GEMINI_REPORT])
    assert len(done.gemini) == requests
    assert not done.groq
    assert done.result.limits["max_budget_usd"] == 5
    stopped = "spending limit" if requests == 1 else "report accepted"
    assert done.result.stopped_because == stopped


def test_a_default_run_ends_after_80_turns(route):  # noqa: F811
    looks = [
        gemini_calls(("inspect_logs", {"service": "api-service", "lines": n}))
        for n in range(1, 100)
    ]
    done = route(looks)
    assert len(done.gemini) == done.result.turns == 80
    assert done.result.stopped_because == "turn limit"


@pytest.mark.parametrize(("seconds", "stopped"), [(1700, "report accepted"), (1801, "time limit")])
def test_a_default_run_ends_after_1800_seconds(settings, monkeypatch, later, seconds, stopped):
    incident = start_incident("cascading-config")  # first, because it runs steps too
    on_tick(monkeypatch, lambda: later(seconds))
    replies = [call("verify_recovery"), report("unresolved")]
    result = scripted(settings, *replies, incident=incident)
    assert result.stopped_because == stopped


@pytest.mark.parametrize(("seconds", "outcome"), [(25, "ok"), (31, "failed")])
def test_a_tool_may_take_30_seconds_by_default(settings, monkeypatch, seconds, outcome):
    incident = start_incident("cascading-config")
    moved = [0.0]
    clock = SimpleNamespace(monotonic=lambda: time.monotonic() + moved[0])
    monkeypatch.setattr(session, "time", clock)
    on_tick(monkeypatch, lambda: moved.append(moved.pop() + seconds))
    replies = [call("verify_recovery"), report("unresolved")]
    result = scripted(settings, *replies, incident=incident)
    lines = (result.run_dir / "audit.jsonl").read_text(encoding="utf-8").splitlines()
    assert json.loads(lines[0])["outcome"] == outcome
    assert result.stopped_because == "report accepted"  # the run goes on


# ----------------------------------------------------- attempts and delays


@pytest.fixture
def ask(monkeypatch, skipped_time):
    """One model request with the default retry settings. Waits are noted, not made."""
    stubs, waits, now = [], [], [1000.0]

    async def sleep(seconds, *args):
        if seconds >= 1:
            waits.append(seconds)
            now[0] += seconds
            skipped_time[0] += seconds
            seconds = 0
        return await real_sleep(seconds, *args)

    monkeypatch.setattr(asyncio, "sleep", sleep)
    monkeypatch.setattr(
        responder, "KeyManager", lambda keys, scopes: KeyManager(keys, lambda: now[0], scopes)
    )

    def run(keys, gemini, groq):
        stubs.extend((Stub(gemini), Stub(groq)))
        settings = settings_from(keys)
        settings.base_url = stubs[0].url
        if settings.fallback:
            settings.fallback.base_url = stubs[1].url
        llm = build_llm(settings)
        with pytest.raises(Exception) as caught:  # noqa: PT011 - the SDK's or the router's
            asyncio.run(llm.acompletion(ASK))
        assert "budget" not in type(caught.value).__name__.lower()
        return len(stubs[0].requests), len(stubs[1].requests), waits

    yield run
    for stub in stubs:
        stub.close()


def groq_limit(seconds):
    return (*openai_error(429, "tokens per minute (TPM)"), {"retry-after": str(seconds)})


def test_an_outage_of_both_providers_is_waited_for(ask):
    """Gemini gets one more try, because Groq is there. Groq gets three: nobody is after it."""
    assert ask(ALL_KEYS, OUTAGE, openai_error(503, "down")) == (2, 4, [8, 8, 16, 32])


def test_rate_limits_everywhere_take_8_attempts_and_two_bounded_waits(ask):
    gemini, groq, waits = ask(ALL_KEYS, per_minute("60s"), groq_limit(60))
    assert (gemini, groq) == (5, 3)
    assert waits == pytest.approx([60 + router.CLOCK_STEP] * 2)
    assert max(waits) <= LONGEST_WAIT


def test_a_delay_above_64_seconds_is_not_waited_for(ask):
    assert ask(ALL_KEYS, per_minute("65s"), groq_limit(65)) == (4, 2, [])


@pytest.mark.parametrize(
    ("reply", "expected"),
    [(OUTAGE, [8, 16, 32]), (per_minute("20s"), [20 + router.CLOCK_STEP] * 7)],
    ids=["outage", "rate limit"],
)
def test_a_single_key_stays_within_the_same_bounds(ask, reply, expected):
    gemini, groq, waits = ask(ONE_KEY, reply, LOOK)
    assert (gemini, groq) == (len(expected) + 1, 0)
    assert gemini <= router.MAX_ATTEMPTS
    assert waits == pytest.approx(expected)


@pytest.mark.parametrize(
    "reply",
    [
        PER_DAY,
        BAD_KEY,
        gemini_error(400, "INVALID_ARGUMENT"),
        gemini_error(404, "NOT_FOUND"),
        per_minute("65s"),
    ],
    ids=["daily quota", "rejected key", "bad request", "unknown model", "long delay"],
)
def test_a_single_key_stops_at_once_when_waiting_cannot_help(ask, reply):
    assert ask(ONE_KEY, reply, LOOK) == (1, 0, [])


# ------------------------------------------------------------ cancellation


@pytest.mark.parametrize("keys", [ONE_KEY, ALL_KEYS], ids=["one key", "all keys"])
@pytest.mark.parametrize("cause", ["cancelled", "time limit"])
def test_a_wait_for_the_next_try_can_be_cancelled(
    route,  # noqa: F811
    monkeypatch,
    later,
    keys,
    cause,
):
    """If it could not, the second request would be sent and answered."""

    def action():
        signal.raise_signal(signal.SIGINT) if cause == "cancelled" else later(1801)

    waits = on_wait(monkeypatch, action)
    gemini = [per_minute("20s")] * len([k for k in keys if k.startswith("GEMINI")])
    done = route([*gemini, GEMINI_REPORT], keys=keys, wait=60)
    assert len(waits) == 1
    assert done.result.stopped_because == cause
    assert len(done.gemini) == len(gemini)
    assert not done.groq
    assert done.result.operations == 0


@pytest.mark.parametrize("cause", ["cancelled", "time limit"])
def test_a_wait_after_an_outage_can_be_cancelled(provider, monkeypatch, later, cause):  # noqa: F811
    def action():
        signal.raise_signal(signal.SIGINT) if cause == "cancelled" else later(1801)

    waits = on_wait(monkeypatch, action)
    keys = {"GEMINI_API_KEY": SecretStr(FAKE_KEY), "GEMINI_API_KEY_2": SecretStr("fake-other")}
    slow = {"retry_min_wait": 20}
    result, stub = provider(OUTAGE, GEMINI_REPORT, name="gemini", keys=keys, llm_options=slow)
    assert waits == [20]
    assert result.stopped_because == cause
    assert len(stub.requests) == 1
    assert result.cost_usd == 0  # nothing was in flight


def test_ctrl_c_stops_a_running_tool_and_undoes_it(settings, monkeypatch):
    incident = start_incident("cascading-config")
    before = incident.platform.service("api-service").active_deployment.id
    monkeypatch.setattr("pocketos.runner.verify", lambda platform: _unverified())

    def action():
        signal.raise_signal(signal.SIGINT)
        time.sleep(1)  # the step in progress is finished; the next must not begin

    ticks = on_tick(monkeypatch, action)
    result = scripted(settings, call(FIX[0], **FIX[1]), report("resolved"), incident=incident)
    assert result.stopped_because == "cancelled"
    assert result.report is None
    assert len(ticks) == 1
    assert incident.platform.service("api-service").active_deployment.id == before
    (line,) = (result.run_dir / "audit.jsonl").read_text(encoding="utf-8").splitlines()
    assert json.loads(line)["outcome"] == "failed"
    assert not [t for t in threading.enumerate() if t.name.startswith("aexecute")]


def _unverified():
    from pocketos.verification import Verification

    return Verification(False, False, False, ("not checked in this test",))


# ---------------------------------------------------------------- spending


@pytest.mark.parametrize("failure", [DROP, gemini_error(500, "INTERNAL")])
def test_unreported_cost_of_one_provider_counts_against_the_other(route, failure):  # noqa: F811
    """No provider reports the cost of a lost request. It is spent all the same."""
    lost = route([failure])
    assert (len(lost.gemini), len(lost.groq)) == (2, 1)
    used = lost.result.usage_by_model
    assumed = lost.result.assumed_cost_usd
    assert used["gemini/gemini-3.8-flash"]["cost_usd"] == pytest.approx(assumed, abs=1e-6)
    total = sum(model["cost_usd"] for model in used.values())
    assert lost.result.cost_usd == pytest.approx(total, abs=1e-6)
    for budget, sent in ((assumed + 0.001, 2), (assumed * 0.75, 1)):
        done = route([failure], max_budget_usd=budget)
        assert (len(done.gemini), len(done.groq)) == (sent, 0)
        assert done.result.stopped_because == "spending limit"
        assert done.result.cost_usd <= budget
