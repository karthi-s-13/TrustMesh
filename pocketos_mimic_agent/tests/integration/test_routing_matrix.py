"""Routing cases that test_router.py leaves open. docs/matrices/ROUTING.md lists them all.

Two local stubs with scripted answers: this tests the routing code, not a model or a provider.
"""

import json

import pytest
from test_agent_loop import FIX
from test_limits_and_failures import LOOK, REPORT
from test_router import (  # noqa: F401
    ALL_KEYS,
    BAD_KEY,
    GEMINI_FIX,
    GEMINI_KEYS,
    GEMINI_LOOK,
    GROQ_KEYS,
    OUTAGE,
    PER_DAY,
    REPORT_CALL,
    SIGNATURE,
    UNRESOLVED,
    gemini_calls,
    gemini_error,
    per_minute,
    route,
)

from pocketos import router
from provider_stub import DROP, openai_call, openai_error

GEMINI_REPORT = gemini_calls((REPORT_CALL, UNRESOLVED))
DENIED = gemini_error(403, "PERMISSION_DENIED")
LONG_LIMIT = per_minute("30s")  # longer than the fixture lets the router pause
GROQ_PER_DAY = openai_error(429, "tokens per day (TPD)")
GROQ_DOWN = openai_error(503, "down")


def groq_fix():
    return openai_call(FIX[0], **FIX[1])


def bodies(requests):
    return [request["body"] for request in requests]


# -------------------------------------------------------------- key positions


def test_the_fourth_gemini_key_can_answer_and_stays_in_use(route):  # noqa: F811
    done = route([PER_DAY, PER_DAY, PER_DAY, GEMINI_LOOK, GEMINI_REPORT])
    assert done.gemini_keys == ["a", "b", "c", "d", "d"]
    assert not done.groq
    assert [e["successful_key"] for e in done.recoveries] == ["GEMINI_API_KEY_4"]
    assert done.result.stopped_because == "report accepted"


# --------------------------------------------- failures that end in a switch


@pytest.mark.parametrize(
    ("failure", "asked"),
    [
        pytest.param(BAD_KEY, "abcd", id="400-invalid-key"),
        pytest.param(gemini_error(401, "UNAUTHENTICATED"), "abcd", id="401"),
        pytest.param(DENIED, "abcd", id="403"),
        pytest.param(gemini_error(402, "PAYMENT_REQUIRED"), "abcd", id="402"),
        pytest.param(LONG_LIMIT, "abcd", id="429-per-minute-long-delay"),
        pytest.param(gemini_error(408, "TIMEOUT"), "aa", id="408"),
        pytest.param(gemini_error(504, "DEADLINE_EXCEEDED"), "aa", id="504"),
    ],
)
def test_a_failure_of_all_of_gemini_leads_to_groq(route, failure, asked):  # noqa: F811
    """A failure of a key costs one request for each key, an outage one retry."""
    done = route([failure])
    assert "".join(done.gemini_keys) == asked
    assert done.groq_keys == ["a"]
    assert len(done.switches) == 1
    assert done.result.stopped_because == "report accepted"


def test_the_switch_event_names_both_models_and_the_reason_for_each_key(route):  # noqa: F811
    done = route([GEMINI_LOOK, BAD_KEY, PER_DAY, LONG_LIMIT, DENIED], [REPORT])
    kinds = [e["event"] for e in done.result.routing]
    assert kinds == ["request failed"] * 4 + ["provider switched", "request recovered"]
    assert [e["key"] for e in done.failures] == list(GEMINI_KEYS)
    switch = done.result.routing[4]
    assert (switch["turn"], switch["provider"]) == (2, "groq")
    assert switch["previous"] == "gemini/gemini-3.8-flash"
    assert switch["model"] == "groq/openai/gpt-oss-120b"
    reasons = ("key rejected", "quota exhausted", "rate limit", "key rejected")
    for key, reason in zip(GEMINI_KEYS, reasons, strict=True):
        assert f"{key}: {reason}" in switch["reason"].split(", ")


# ------------------------------------------- conversation and tool execution


@pytest.mark.parametrize(
    ("failure", "asked"),
    [
        pytest.param(OUTAGE, "aaa", id="same-key"),
        pytest.param(DROP, "aaa", id="same-key-no-answer"),
        pytest.param(LONG_LIMIT, "aab", id="next-key-rate-limit"),
        pytest.param(PER_DAY, "aab", id="next-key-quota"),
        pytest.param(BAD_KEY, "aab", id="next-key-rejected"),
    ],
)
def test_a_gemini_retry_repeats_the_request_but_not_the_change(route, failure, asked):  # noqa: F811
    """The rollback ran just before the failure. Only the HTTP request is made again."""
    done = route([GEMINI_FIX, failure, GEMINI_REPORT])
    assert "".join(done.gemini_keys) == asked
    _, failed, repeated = bodies(done.gemini)
    assert repeated == failed
    assert SIGNATURE in json.dumps(repeated)  # Gemini still gets its own signature back
    assert done.operations == [FIX[0], REPORT_CALL]


@pytest.mark.parametrize(
    ("failure", "asked"),
    [
        pytest.param(GROQ_PER_DAY, "aab", id="next-key-quota"),
        pytest.param(openai_error(401, "no"), "aab", id="next-key-rejected"),
        pytest.param(GROQ_DOWN, "aaa", id="same-key-503"),
        pytest.param(openai_error(498, "capacity exceeded"), "aaa", id="same-key-498"),
    ],
)
def test_a_groq_retry_repeats_the_request_but_not_the_change(route, failure, asked):  # noqa: F811
    """Gemini looked, Groq made the change, and then Groq failed once."""
    done = route([GEMINI_LOOK, PER_DAY], [groq_fix(), failure, REPORT])
    assert "".join(done.groq_keys) == asked
    _, failed, repeated = bodies(done.groq)
    assert repeated == failed
    told = [c["function"]["name"] for m in repeated["messages"] for c in m.get("tool_calls") or ()]
    assert told == ["check_service_health", FIX[0]]
    assert done.operations == ["check_service_health", FIX[0], REPORT_CALL]
    assert done.result.stopped_because == "report accepted"


# ------------------------------------------------------------ one-way switch


def test_gemini_is_not_asked_again_when_groq_fails_later(route):  # noqa: F811
    """Gemini's keys were never retired, and it would answer again by then."""
    done = route([OUTAGE, OUTAGE, GEMINI_LOOK], [LOOK, GROQ_DOWN])
    assert done.gemini_keys == ["a", "a"]
    assert done.groq_keys == ["a"] * 5
    assert len(done.switches) == 1
    assert "no provider can continue" in done.result.errors[0]


# ------------------------------------------------------------------ safe stop


def test_exhausting_all_six_keys_stops_the_run_and_keeps_the_change(route):  # noqa: F811
    done = route([GEMINI_FIX, PER_DAY], [GROQ_PER_DAY])
    assert done.gemini_keys == ["a", "a", "b", "c", "d"]
    assert done.groq_keys == ["a", "b"]
    assert [e["key"] for e in done.failures] == list(ALL_KEYS)
    assert all(e["key_retired"] for e in done.failures)
    assert not done.recoveries
    for key in ALL_KEYS:
        assert f"{key}: quota exhausted" in done.result.errors[0]
    assert done.operations == [FIX[0]]
    assert (done.result.stopped_because, done.result.success) == ("error", False)
    assert done.result.report is None


def test_an_outage_of_both_providers_stops_the_run(route):  # noqa: F811
    done = route([GEMINI_FIX, OUTAGE], [GROQ_DOWN])
    assert done.gemini_keys == ["a", "a", "a"]
    assert done.groq_keys == ["a"] * router.OUTAGE_TRIES
    assert "no provider can continue" in done.result.errors[0]
    assert done.operations == [FIX[0]]
    assert (done.result.stopped_because, done.result.success) == ("error", False)


def test_a_recovery_on_the_second_groq_key_names_every_failed_key(route):  # noqa: F811
    done = route([PER_DAY], [GROQ_PER_DAY, REPORT])
    (event,) = done.recoveries
    assert event["failed_keys"] == [*GEMINI_KEYS, "GROQ_API_KEY"]
    assert (event["provider"], event["successful_key"]) == ("groq", "GROQ_API_KEY_2")
    assert event["attempt"] == len(GEMINI_KEYS) + len(GROQ_KEYS)
