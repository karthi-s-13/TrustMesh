"""The key manager, the key slots, the meaning of errors, and the check before a switch."""

import httpx
import litellm
import pytest
from openhands.sdk.llm import Message, MessageToolCall, TextContent

from pocketos import providers
from pocketos.config import ConfigError, settings_from
from pocketos.key_manager import FOR_GOOD, KeyManager
from pocketos.llm import BudgetExhausted, highest_price
from pocketos.providers import (
    Failure,
    UnsafeSwitch,
    check_handover,
    classify,
    correct_prices,
    diagnose,
    retry_delay,
)

ALL = {f"GEMINI_API_KEY{n}": f"g{n}" for n in ("", "_2", "_3", "_4", "_5")}
ALL |= {"GROQ_API_KEY": "q", "GROQ_API_KEY_2": "q2"}


def test_exactly_the_documented_key_slots_are_read():
    settings = settings_from({**ALL, "GEMINI_API_KEY_6": "x", "GROQ_API_KEY_3": "x"})
    assert list(settings.keys) == [n for n in ALL if n.startswith("GEMINI")]
    assert list(settings.fallback.keys) == ["GROQ_API_KEY", "GROQ_API_KEY_2"]
    assert settings.secrets() == set(ALL.values())
    assert not [v for v in ALL.values() if f"'{v}'" in repr(settings)]


def test_a_key_in_the_wrong_place_is_neither_used_nor_shown():
    for variable, key in (("GEMINI_API_KEY_2", "gsk_fake"), ("GROQ_API_KEY", "AIzafake")):
        with pytest.raises(ConfigError, match=f"{variable} holds a key of") as caught:
            settings_from({**ALL, variable: key})
        assert key not in str(caught.value)
    for variable in ("POCKETOS_PROVIDER", "POCKETOS_MODEL", "POCKETOS_FALLBACK_PROVIDER"):
        with pytest.raises(ConfigError) as caught:
            settings_from({variable: "gsk_fake_and_long_like_a_real_one"})
        assert "gsk_fake" not in str(caught.value)


def test_the_same_key_in_two_slots_counts_once():
    assert len(settings_from({"GEMINI_API_KEY": "g", "GEMINI_API_KEY_2": "g"}).keys) == 1


@pytest.mark.parametrize(
    ("env", "fallback"),
    [
        ({}, "groq/openai/gpt-oss-120b"),
        ({"GROQ_MODEL": "a/b"}, "groq/a/b"),
        ({"POCKETOS_FALLBACK_PROVIDER": "none"}, None),
        ({"POCKETOS_PROVIDER": "groq", "POCKETOS_FALLBACK_PROVIDER": "groq"}, None),
    ],
)
def test_fallback_selection(env, fallback):
    chosen = settings_from({**ALL, **env}).fallback
    assert (chosen.model if chosen else None) == fallback


def test_light_models_can_be_replaced_and_conflicts_are_refused():
    settings = settings_from({**ALL, "GEMINI_MODEL_LIGHT": "l", "GROQ_MODEL_FAST": "f"}, light=True)
    assert (settings.model, settings.fallback.model) == ("gemini/l", "groq/f")
    with pytest.raises(ConfigError, match="both choose a model"):
        settings_from({"POCKETOS_MODEL": "gemini/x"}, light=True)
    with pytest.raises(ConfigError, match="no light model"):
        settings_from({"POCKETOS_PROVIDER": "xai"}, light=True)
    with pytest.raises(ConfigError, match="must be groq or none"):
        settings_from({"POCKETOS_FALLBACK_PROVIDER": "gemini"})


def test_keys_rest_and_return():
    now = [0.0]
    keys = KeyManager({"a": "1", "b": "2"}, clock=lambda: now[0])
    assert keys.current() == "a"
    keys.rest("a", 10)
    assert keys.current() == "b"
    keys.rest("b", FOR_GOOD)
    assert keys.current() is None
    assert keys.wait() == 10
    now[0] = 10
    assert keys.current() == "a"
    keys.rest("a", FOR_GOOD)
    assert keys.wait() == FOR_GOOD


def test_gemini_price_rises_in_2027(monkeypatch):
    model = "gemini/gemini-3.8-flash"
    monkeypatch.setitem(litellm.model_cost, model, dict(litellm.model_cost[model]))
    correct_prices()
    assert highest_price(model, "output") == 3.75e-6
    monkeypatch.setattr(providers, "today", lambda: "2027-01-01")
    correct_prices()
    assert highest_price(model, "output") == 7.5e-6


DETAILS = {"model": "m", "llm_provider": "p"}


@pytest.mark.parametrize(
    ("error", "failure"),
    [
        (litellm.RateLimitError("Quota: requests per day", **DETAILS), Failure.QUOTA),
        (litellm.RateLimitError("on tokens per minute (TPM)", **DETAILS), Failure.RATE_LIMIT),
        (litellm.Timeout("slow", **DETAILS), Failure.OUTAGE),
        (litellm.AuthenticationError("no", **DETAILS), Failure.INVALID_KEY),
        (litellm.BadRequestError("no", **DETAILS), Failure.FATAL),
        (BudgetExhausted("spent"), Failure.FATAL),
        (KeyError("bug"), Failure.FATAL),
    ],
)
def test_classification(error, failure):
    assert classify(error) is failure


@pytest.mark.parametrize(
    ("stated", "seconds"),
    [("0.001s", 1), ("7.5s", 7.5), ("99999999999s", 3600), ("1.2.3s", 60), ("", 60)],
)
def test_retry_delays_are_bounded(stated, seconds):
    error = litellm.RateLimitError(f'"retryDelay": "{stated}"', **DETAILS)
    assert retry_delay(error) == seconds


def answered(status, text, **headers):
    """An error as it looks below LiteLLM: the provider's own response is in the chain."""
    request = httpx.Request("POST", "http://provider.example")
    response = httpx.Response(status, text=text, headers=headers, request=request)
    error = litellm.RateLimitError("limited", **DETAILS)
    error.__cause__ = httpx.HTTPStatusError("x", request=request, response=response)
    return error


def test_several_limits_are_all_named():
    ids = (
        "GenerateRequestsPerDayPerProjectPerModel",
        "GenerateContentInputTokensPerModelPerMinute",
    )
    said = diagnose(answered(429, "".join(f'{{"quotaId": "{i}"}}' for i in ids)))
    assert said["limit"] == "requests per day, tokens per minute"
    assert said["quota_id"] == ", ".join(ids)


@pytest.mark.parametrize(
    "quota", ["AIza1FakePerDay", "AIzaFakePerDay0123", "x PerDay key=secret", "Secret"]
)
def test_only_names_of_limits_are_taken_over(quota):
    said = diagnose(answered(429, f'{{"quotaId": "{quota}", "message": "key {quota}"}}'))
    assert said == {
        "http_status": 429,
        "limit": None,
        "quota_id": None,
        "requested_delay_seconds": None,
    }


def test_limits_are_read_only_from_errors_about_limits():
    assert diagnose(answered(400, "tokens per minute"))["limit"] is None


def test_a_status_that_litellm_made_up_is_not_recorded():
    assert diagnose(litellm.RateLimitError("no response behind it", **DETAILS)) == {
        "http_status": None,
        "limit": None,
        "quota_id": None,
        "requested_delay_seconds": None,
    }


def test_the_requested_delay_is_recorded_as_stated():
    """Only the router's own delay is bounded."""
    error = answered(429, "", **{"retry-after": "90000"})
    assert diagnose(error)["requested_delay_seconds"] == 90000
    assert retry_delay(error) == 3600


def test_an_odd_charset_does_not_hide_the_limit():
    error = answered(429, "tokens per minute", **{"content-type": "text/plain; charset=hex"})
    assert diagnose(error)["limit"] == "tokens per minute"


def test_an_answer_that_cannot_be_unpacked_is_unreadable():
    error = litellm.APIConnectionError("corrupt gzip", **DETAILS)
    error.__cause__ = httpx.DecodingError("corrupt gzip")
    assert classify(error) is Failure.UNREADABLE


def test_an_absurd_delay_is_not_taken_over():
    """It would become Infinity, which is not valid JSON."""
    error = answered(429, "")
    error.args = (f'"retryDelay": "{"9" * 400}s"',)
    error.message = error.args[0]
    assert diagnose(error)["requested_delay_seconds"] is None
    assert retry_delay(error) == 60


def asks(*ids, arguments="{}"):
    calls = [
        MessageToolCall(id=i, name="look", arguments=arguments, origin="completion") for i in ids
    ]
    return Message(role="assistant", content=[], tool_calls=calls)


def answers(call_id):
    return Message(role="tool", content=[TextContent(text="r")], tool_call_id=call_id, name="look")


def test_complete_history_can_be_handed_over():
    check_handover([asks("a", "b"), answers("b"), answers("a"), asks("c"), answers("c")])


@pytest.mark.parametrize(
    ("history", "problem"),
    [
        ([asks("a")], "no result"),
        ([asks("a", "b"), answers("a"), asks("c"), answers("c")], "no result"),
        ([answers("a")], "no open tool call"),
        ([asks("a"), answers("a"), answers("a")], "no open tool call"),
        ([asks("a"), answers("a"), asks("a"), answers("a")], "same id"),
        ([asks("a__thought__x", "a__thought__y")], "same id"),
        ([asks("a", arguments="{not json"), answers("a")], "malformed"),
        ([asks("a", arguments="[]"), answers("a")], "malformed"),
    ],
)
def test_doubtful_history_is_not_handed_over(history, problem):
    with pytest.raises(UnsafeSwitch, match=problem):
        check_handover(history)
