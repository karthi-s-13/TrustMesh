"""Key rotation and the switch from Gemini to Groq, in real runs against two local stubs.

No provider is contacted. This proves the routing, not that the providers behave like this.
"""

import json
import signal
import threading
import time
from datetime import datetime

import litellm
import pytest
from test_agent_loop import FIX
from test_limits_and_failures import LOOK, REPORT, PressCtrlC

from pocketos import cli, config, router
from pocketos.config import settings_from
from pocketos.providers import UnsafeSwitch
from pocketos.responder import build_llm
from pocketos.runner import run_incident
from pocketos.simulator.scenarios import start_incident
from provider_stub import DROP, Stub, openai_call, openai_error

GEMINI_KEYS = {
    "GEMINI_API_KEY": "fake-gemini-a",
    "GEMINI_API_KEY_2": "fake-gemini-b",
    "GEMINI_API_KEY_3": "fake-gemini-c",
    "GEMINI_API_KEY_4": "fake-gemini-d",
}
GROQ_KEYS = {"GROQ_API_KEY": "fake-groq-a", "GROQ_API_KEY_2": "fake-groq-b"}
ALL_KEYS = GEMINI_KEYS | GROQ_KEYS
SIGNATURE = "c2lnbmF0dXJl"


def gemini_calls(*calls, finish="STOP", tokens=100):
    parts = [
        {"functionCall": {"name": name, "args": args}, "thoughtSignature": SIGNATURE}
        for name, args in calls
    ]
    candidate = {"content": {"role": "model", "parts": parts}, "finishReason": finish, "index": 0}
    usage = {"promptTokenCount": 1000, "candidatesTokenCount": tokens}
    usage["totalTokenCount"] = 1000 + tokens
    return 200, {"candidates": [candidate], "usageMetadata": usage}


def gemini_error(code, status, message="refused", *details):
    error = {"code": code, "status": status, "message": message, "details": list(details)}
    return code, {"error": error}


GEMINI_LOOK = gemini_calls(("check_service_health", {}))
GEMINI_FIX = gemini_calls((FIX[0], FIX[1]))
PER_DAY = gemini_error(
    429,
    "RESOURCE_EXHAUSTED",
    "You exceeded your current quota",
    {"quotaId": "GenerateRequestsPerDayPerProjectPerModel-FreeTier"},
    {"retryDelay": "48084s"},
)
REPORT_CALL = "submit_incident_report"
UNRESOLVED = {"status": "unresolved", "summary": "s", "root_causes": [], "evidence": []}
UNRESOLVED |= {"actions_taken": [], "verification": "none", "remaining_risks": []}
OUTAGE = gemini_error(503, "UNAVAILABLE")
BAD_KEY = gemini_error(400, "INVALID_ARGUMENT", "API key not valid.", {"reason": "API_KEY_INVALID"})


def per_minute(delay="0.2s"):
    quota = {"quotaId": "GenerateRequestsPerMinutePerProjectPerModel"}
    return gemini_error(429, "RESOURCE_EXHAUSTED", "Too fast", quota, {"retryDelay": delay})


class Outcome:
    def __init__(self, result, gemini, groq):
        self.result, self.gemini, self.groq = result, gemini.requests, groq.requests
        self.events = [(e["event"], e.get("key"), e["reason"]) for e in result.routing]

    @property
    def gemini_keys(self):
        return [r["headers"]["x-goog-api-key"][-1] for r in self.gemini]

    @property
    def groq_keys(self):
        return [r["headers"]["authorization"][-1] for r in self.groq]

    @property
    def switches(self):
        return [e for e in self.events if e[0] == "provider switched"]

    @property
    def failures(self):
        return [e for e in self.result.routing if e["event"] == "request failed"]

    @property
    def recoveries(self):
        return [e for e in self.result.routing if e["event"] == "request recovered"]

    @property
    def operations(self):
        lines = (self.result.run_dir / "audit.jsonl").read_text(encoding="utf-8").splitlines()
        return [json.loads(line)["operation"] for line in lines]


@pytest.fixture
def route(tmp_path):
    """Run an incident with scripted answers of both providers. Pauses are short."""
    stubs = []

    def run(gemini, groq=(REPORT,), keys=ALL_KEYS, timeout=None, light=False, wait=1, **limits):
        stubs.extend((Stub(*gemini), Stub(*groq)))
        first, second = stubs[-2:]
        env = {"POCKETOS_RUNS_DIR": str(tmp_path / "runs"), **keys}
        env |= {f"POCKETOS_{name.upper()}": str(value) for name, value in limits.items()}
        settings = settings_from(env, light)
        settings.base_url = first.url
        if settings.fallback:
            settings.fallback.base_url = second.url
        llm = build_llm(settings)
        llm.retry_min_wait, llm.retry_max_wait = 0, wait
        if timeout:
            llm.timeout = timeout
        outcome = Outcome(
            run_incident(start_incident("cascading-config"), settings, llm), *stubs[-2:]
        )
        for path in outcome.result.run_dir.rglob("*"):
            if path.is_file():
                content = path.read_text(encoding="utf-8")
                assert not [key for key in ALL_KEYS.values() if key in content], path
        return outcome

    yield run
    for stub in stubs:
        stub.close()


# ---------------------------------------------------------------- rotation


def test_one_key_is_used_while_it_works(route):
    done = route(
        [GEMINI_LOOK, GEMINI_LOOK, gemini_calls(("inspect_service", {"service": "x"}))] * 2
    )
    assert set(done.gemini_keys) == {"a"}
    assert not done.groq


def test_an_exhausted_key_is_not_used_again(route):
    done = route([PER_DAY, GEMINI_LOOK, PER_DAY, GEMINI_LOOK, OUTAGE])
    assert done.gemini_keys == ["a", "b", "b", "c", "c", "c"]
    assert done.events[0] == ("request failed", "GEMINI_API_KEY", "quota exhausted")
    assert done.result.turns == 3  # however many requests that took


def test_a_rejected_key_is_skipped(route):
    done = route([BAD_KEY, gemini_error(403, "PERMISSION_DENIED"), GEMINI_LOOK, OUTAGE])
    assert done.gemini_keys[:3] == ["a", "b", "c"]
    assert [e[2] for e in done.events[:2]] == ["key rejected"] * 2
    assert done.result.assumed_cost_usd == 0


def test_a_rate_limited_key_is_used_again_after_its_rest(route):
    keys = {"GEMINI_API_KEY": "fake-gemini-a", "GEMINI_API_KEY_2": "fake-gemini-b"}
    done = route([per_minute(), per_minute("50s"), GEMINI_LOOK, OUTAGE], keys=keys | GROQ_KEYS)
    assert done.gemini_keys[:3] == ["a", "b", "a"]


def test_a_short_delay_does_not_make_the_keys_go_round(route):
    """Each key once, one more try after the only pause, then the same with Groq."""
    began = time.monotonic()
    groq = openai_error(429, 'tokens per minute (TPM), "retryDelay": "0.001s"')
    done = route([per_minute("0.001s")], [groq], wait=100)
    assert done.gemini_keys == ["a", "b", "c", "d", "a"]
    assert done.groq_keys == ["a", "b", "a"]
    assert len(done.gemini) + len(done.groq) == router.MAX_ATTEMPTS
    assert time.monotonic() - began < 30
    assert "gave up after 8 attempts" in done.result.errors[0]


def test_the_last_provider_is_waited_for_as_often_as_it_asks(route):
    """Seen live: Groq asked for 2 more seconds after the first pause, and the run ended."""
    slow = openai_error(429, 'tokens per minute (TPM), "retryDelay": "0.1s"')
    done = route([PER_DAY], [slow, slow, slow, REPORT], wait=100)
    assert done.groq_keys == ["a", "b", "a", "b"]
    assert done.result.stopped_because == "report accepted"
    assert [e["attempt"] for e in done.recoveries] == [8]
    assert all(e["retry_delay_seconds"] is not None for e in done.failures[4:])


def test_no_pause_is_made_after_the_last_attempt(route):
    slow = openai_error(429, 'tokens per minute (TPM), "retryDelay": "3s"')
    began = time.monotonic()
    one = {k: v for k, v in ALL_KEYS.items() if k != "GROQ_API_KEY_2"}
    done = route([PER_DAY], [slow], wait=100, keys=one)
    assert done.groq_keys == ["a"] * 4
    assert 9 < time.monotonic() - began < 12  # three pauses for four attempts
    assert done.failures[-1]["retry_delay_seconds"] is None


def test_attempts_are_capped_across_keys_and_providers(route, monkeypatch):
    monkeypatch.setattr(router, "MAX_ATTEMPTS", 5)
    done = route([PER_DAY], [openai_error(429, "tokens per day (TPD)")])
    assert (len(done.gemini), len(done.groq)) == (4, 1)
    assert "gave up after 5 attempts" in done.result.errors[0]
    assert [e["retry_delay_seconds"] for e in done.failures] == [0, 0, 0, None, None]


# ---------------------------------------------------------------- fallback


def test_groq_takes_over_when_every_gemini_key_is_exhausted(route):
    done = route([GEMINI_LOOK, PER_DAY], [LOOK, REPORT])
    assert done.gemini_keys == ["a", "a", "b", "c", "d"]
    assert done.groq_keys == ["a", "a"]  # and Gemini is not asked again
    assert len(done.switches) == 1
    result = done.result
    assert result.stopped_because == "report accepted"
    assert not result.errors
    assert result.model["name"] == "gemini/gemini-3.8-flash, then groq/openai/gpt-oss-120b"
    page = (result.run_dir / "report.md").read_text(encoding="utf-8")
    assert "provider switched" in page
    assert "GEMINI_API_KEY_4" in page
    log = (result.run_dir / "events.jsonl").read_text(encoding="utf-8")
    assert log.count('"type": "routing"') == 6  # four failures, the switch, the recovery


@pytest.mark.parametrize("failure", [OUTAGE, gemini_error(500, "INTERNAL"), DROP])
def test_an_outage_is_retried_once_and_then_groq_takes_over(route, failure):
    done = route([failure])
    assert done.gemini_keys == ["a", "a"]  # other keys would meet the same outage
    assert len(done.groq) == 1
    assert done.result.stopped_because == "report accepted"


def test_a_short_outage_does_not_change_the_provider(route):
    done = route([OUTAGE, GEMINI_LOOK, gemini_error(400, "INVALID_ARGUMENT")])
    assert not done.switches


def test_groq_keys_rotate_too(route):
    done = route([PER_DAY], [openai_error(429, "tokens per day (TPD)"), LOOK, REPORT])
    assert done.groq_keys == ["a", "b", "b"]


def test_the_run_stops_when_no_provider_is_left(route):
    done = route([GEMINI_LOOK, PER_DAY], [openai_error(401, "no")])
    assert done.groq_keys == ["a", "b"]
    assert done.result.stopped_because == "error"
    assert not done.result.success
    assert "no provider can continue" in done.result.errors[0]
    assert "GROQ_API_KEY_2: key rejected" in done.result.errors[0]


def test_without_a_groq_key_the_run_stops(route):
    done = route([PER_DAY], keys=GEMINI_KEYS)
    assert done.gemini_keys == ["a", "b", "c", "d"]
    assert not done.groq
    assert "no provider can continue" in done.result.errors[0]


# ------------------------------------------------------------ routing events


def test_a_recovery_on_another_key_names_both_keys(route):
    """What the live run of 17 December could not show: which key answered in the end."""
    done = route([GEMINI_LOOK, per_minute("30s"), GEMINI_LOOK, gemini_error(404, "NOT_FOUND")])
    assert done.gemini_keys[:3] == ["a", "a", "b"]
    (event,) = done.recoveries
    assert datetime.fromisoformat(event.pop("at")).tzinfo
    assert event == {
        "turn": 2,
        "event": "request recovered",
        "provider": "gemini",
        "model": "gemini/gemini-3.8-flash",
        "failed_keys": ["GEMINI_API_KEY"],
        "successful_key": "GEMINI_API_KEY_2",
        "attempt": 2,
        "outcome": "recovered on another key",
        "reason": "GEMINI_API_KEY: rate limit",
    }
    logged = (done.result.run_dir / "events.jsonl").read_text(encoding="utf-8").splitlines()
    logged = [e for e in map(json.loads, logged) if e.get("event") == "request recovered"]
    assert [e["successful_key"] for e in logged] == ["GEMINI_API_KEY_2"]
    page = (done.result.run_dir / "report.md").read_text(encoding="utf-8")
    assert "| GEMINI_API_KEY_2 | recovered on another key, GEMINI_API_KEY: rate limit" in page


def test_a_first_answer_leaves_no_event(route):
    assert route([gemini_calls((REPORT_CALL, UNRESOLVED))]).result.routing == []


def test_recovery_on_the_same_key_and_on_the_fallback(route):
    done = route([OUTAGE, GEMINI_LOOK, PER_DAY], [LOOK, REPORT])
    first, second = done.recoveries
    assert (first["outcome"], first["successful_key"], first["attempt"]) == (
        "recovered on the same key",
        "GEMINI_API_KEY",
        2,
    )
    assert (second["outcome"], second["successful_key"]) == (
        "recovered on the fallback provider",
        "GROQ_API_KEY",
    )
    assert (second["provider"], second["attempt"]) == ("groq", 5)
    assert second["failed_keys"] == list(GEMINI_KEYS)


@pytest.mark.parametrize("stumble", [openai_error(429, "tokens per day (TPD)"), (503, {})])
def test_a_switch_is_named_even_if_groq_fails_once_too(route, stumble):
    done = route([PER_DAY], [stumble, REPORT])
    assert [e["outcome"] for e in done.recoveries] == ["recovered on the fallback provider"]


def test_a_refused_answer_is_not_called_a_recovery(route):
    done = route([PER_DAY, gemini_calls((FIX[0], FIX[1]), finish="MAX_TOKENS")])
    assert [e["outcome"] for e in done.recoveries] == ["answered, but the answer was refused"]
    assert done.result.operations == 0


def test_a_rate_limit_is_recorded_with_what_the_provider_said(route):
    done = route([per_minute("30s"), PER_DAY, OUTAGE, GEMINI_LOOK, gemini_error(404, "NOT_FOUND")])
    chosen = ("http_status", "limit", "quota_id", "requested_delay_seconds")
    chosen += ("key_rest_seconds", "key_retired", "retry_delay_seconds", "attempt", "key")
    minute, day, outage, missing = ([e.get(name) for name in chosen] for e in done.failures)
    per = "GenerateRequestsPer{}PerProjectPerModel"
    assert minute == [
        *(429, "requests per minute", per.format("Minute"), 30.0),
        *(30.0, False, 0.0, 1, "GEMINI_API_KEY"),
    ]
    assert day == [
        *(429, "requests per day", per.format("Day") + "-FreeTier", 48084.0),
        *(None, True, 0.0, 2, "GEMINI_API_KEY_2"),
    ]
    assert outage == [503, None, None, None, 0.0, False, 0.0, 3, "GEMINI_API_KEY_3"]
    assert missing == [404, None, None, None, None, None, None, 1, "GEMINI_API_KEY_3"]
    page = (done.result.run_dir / "report.md").read_text(encoding="utf-8")
    assert "HTTP 429" in page
    assert "provider asks for 30 s, key rests 30 s, next try after 0 s" in page


def test_what_the_provider_does_not_say_is_not_invented(route):
    """The router rests the key for its usual minute. That is its own choice, and says so."""
    done = route([gemini_error(429, "RESOURCE_EXHAUSTED", "Slow down"), GEMINI_LOOK, OUTAGE])
    event = done.failures[0]
    assert (event["limit"], event["quota_id"], event["requested_delay_seconds"]) == (None,) * 3
    assert event["key_rest_seconds"] == 60
    page = (done.result.run_dir / "report.md").read_text(encoding="utf-8")
    line = next(row for row in page.splitlines() if "rate limit, HTTP 429" in row)
    assert "limit:" not in line
    assert "asks for" not in line


def test_the_recorded_delay_is_the_pause_that_was_made(route):
    keys = {"GEMINI_API_KEY": "fake-gemini-a"} | GROQ_KEYS
    done = route([per_minute("1s"), per_minute("1s")], keys=keys, wait=5)
    first, second = done.failures
    assert first["retry_delay_seconds"] == pytest.approx(1 + router.CLOCK_STEP, abs=0.02)
    made = datetime.fromisoformat(second["at"]) - datetime.fromisoformat(first["at"])
    assert made.total_seconds() >= first["retry_delay_seconds"] - 0.02
    assert second["retry_delay_seconds"] is None  # the provider gets no further try


def test_groq_limits_are_recorded_without_the_account(route):
    text = (
        "Rate limit reached for model `m` in organization `org_secret` on tokens per minute (TPM)"
    )
    limited = (*openai_error(429, text), {"retry-after": "7"})
    done = route([PER_DAY], [limited, LOOK, REPORT])
    event = done.failures[-1]
    assert (event["http_status"], event["limit"]) == (429, "tokens per minute")
    assert (event["requested_delay_seconds"], event["key_rest_seconds"]) == (7, 7)
    assert "org_secret" not in json.dumps(done.result.routing)


def test_a_single_key_records_its_failures_too(route):
    one = {"GEMINI_API_KEY": "fake-gemini-a"}
    replies = [per_minute("1s"), GEMINI_LOOK, gemini_error(404, "NOT_FOUND")]
    done = route(replies, keys=one, wait=5)
    assert [(e["key"], e["http_status"], e["attempt"]) for e in done.failures] == [
        ("GEMINI_API_KEY", 429, 1),
        ("GEMINI_API_KEY", 404, 1),
    ]
    assert done.failures[0]["limit"] == "requests per minute"
    pause = done.failures[0]["retry_delay_seconds"]
    assert pause == pytest.approx(1 + router.CLOCK_STEP, abs=0.02)
    assert [e["outcome"] for e in done.recoveries] == ["recovered on the same key"]


def test_a_budget_spent_between_retries_is_not_a_provider_failure(route):
    one = {"GEMINI_API_KEY": "fake-gemini-a"}
    done = route([gemini_error(500, "INTERNAL")], keys=one, max_budget_usd=0.2)
    assert done.result.stopped_because == "spending limit"
    assert [e["http_status"] for e in done.failures] == [500]


# ------------------------------------------------- what must not be routed


@pytest.mark.parametrize(
    "failure",
    [gemini_error(400, "INVALID_ARGUMENT", "bad schema"), gemini_error(404, "NOT_FOUND")],
)
def test_an_invalid_request_is_not_sent_elsewhere(route, failure):
    done = route([failure])
    assert len(done.gemini) == 1
    assert not done.groq
    assert done.result.stopped_because == "error"


@pytest.mark.parametrize("keys", [{"GEMINI_API_KEY": "fake-gemini-a"}, ALL_KEYS])
def test_a_program_error_is_not_sent_elsewhere(route, monkeypatch, keys):
    def broken(*args, **kwargs):
        raise TypeError("bug")

    monkeypatch.setattr("pocketos.llm.LLM.acompletion", broken)
    done = route([GEMINI_LOOK], keys=keys)
    assert not done.gemini + done.groq
    assert not done.events


def test_a_program_error_inside_the_http_library_is_not_an_outage(route, monkeypatch):
    async def broken(*args, **kwargs):
        raise TypeError("bug")

    monkeypatch.setattr("litellm.llms.custom_httpx.http_handler.AsyncHTTPHandler.post", broken)
    done = route([GEMINI_LOOK])
    assert not done.gemini + done.groq
    assert not done.events


def test_numbers_and_words_in_an_error_text_do_not_decide(route):
    """LiteLLM makes a 403 of any Gemini text with "403", and a 429 of "rate_limit"."""
    done = route([gemini_error(400, "INVALID_ARGUMENT", "bad value at offset 14032")])
    refused = ("request failed", "GEMINI_API_KEY", "request or program error")
    assert (len(done.gemini), len(done.groq), done.events) == (1, 0, [refused])
    limited = gemini_error(429, "RESOURCE_EXHAUSTED", "Please retry in 0.403858755s.")
    done = route([limited, GEMINI_LOOK, gemini_error(400, "INVALID_ARGUMENT")])
    assert done.events[0] == ("request failed", "GEMINI_API_KEY", "rate limit")
    assert done.recoveries[0]["successful_key"] == "GEMINI_API_KEY_2"
    assert done.events[2:] == [(refused[0], "GEMINI_API_KEY_2", refused[2])]


@pytest.mark.parametrize("code", ["tool_use_failed", "output_parse_failed"])
def test_an_answer_that_groq_cannot_read_is_asked_for_once_more(route, code):
    """Seen live with gpt-oss-20b. The request was fine; the model wrote something unreadable."""
    failed = {"message": "rate_limit", "type": "invalid_request_error", "code": code}
    bad = (400, {"error": failed})
    done = route([PER_DAY], [bad, REPORT])
    assert done.groq_keys == ["a", "a"]
    assert done.result.stopped_because == "report accepted"
    assert done.failures[-1]["reason"] == "unreadable answer"
    assert done.result.assumed_cost_usd > 0  # the model had worked
    done = route([PER_DAY], [bad])
    assert done.groq_keys == ["a"] * router.UNREADABLE_TRIES  # and with no other key
    assert done.result.stopped_because == "error"


def test_a_rate_limit_does_not_use_up_the_retry_of_an_unreadable_answer(route):
    slow = openai_error(429, 'tokens per minute (TPM), "retryDelay": "0.1s"')
    bad = (400, {"error": {"message": "Parsing failed", "code": "output_parse_failed"}})
    done = route([PER_DAY], [slow, slow, bad, REPORT], wait=100)
    assert done.groq_keys == ["a", "b", "a", "a"]
    assert done.result.stopped_because == "report accepted"


def test_an_expired_key_is_skipped(route):
    expired = gemini_error(
        400, "INVALID_ARGUMENT", "API key expired.", {"reason": "API_KEY_INVALID"}
    )
    done = route([expired, GEMINI_LOOK, gemini_error(400, "INVALID_ARGUMENT")])
    assert done.gemini_keys == ["a", "b", "b"]


def test_a_key_that_groq_rejects_costs_nothing(route):
    no = {"message": "Invalid", "type": "invalid_request_error", "code": "invalid_api_key"}
    done = route([PER_DAY], [(401, {"error": no}), REPORT])
    assert done.groq_keys == ["a", "b"]
    assert done.result.assumed_cost_usd == 0


def test_a_doubtful_history_prevents_the_switch(route, monkeypatch):
    def doubt(messages):
        raise UnsafeSwitch("a tool call has no result")

    monkeypatch.setattr(router, "check_handover", doubt)
    done = route([GEMINI_LOOK, PER_DAY])
    assert not done.groq
    assert "a tool call has no result" in done.result.errors[0]


def test_a_request_too_large_for_groq_is_not_repeated(route):
    done = route([PER_DAY], [openai_error(413, "Request too large: tokens per minute (TPM)")])
    assert done.groq_keys == ["a"]


@pytest.mark.parametrize("body", [b'{"candidates": [{"cont', {"candidates": []}])
def test_an_unreadable_answer_ends_the_run_after_one_retry(route, body):
    done = route([(200, body)])
    assert len(done.gemini) == 2
    assert not done.groq
    assert done.result.stopped_because == "error"
    assert done.result.assumed_cost_usd > 0.24


def test_malformed_arguments_go_back_to_the_model(route):
    broken = openai_call("check_service_health")
    broken[1]["choices"][0]["message"]["tool_calls"][0]["function"]["arguments"] = "{not json"
    done = route([PER_DAY], [broken, REPORT])
    assert len(done.groq) == 2
    assert done.operations == ["submit_incident_report"]


# --------------------------------------------------------- tool-call state


def test_history_keeps_every_call_and_result_when_groq_takes_over(route):
    both = gemini_calls(
        ("inspect_service", {"service": "api-service"}), ("inspect_logs", {"service": "job-queue"})
    )
    done = route([both, GEMINI_FIX, PER_DAY], [LOOK, REPORT])
    sent = done.groq[0]["body"]["messages"]
    assert SIGNATURE not in json.dumps(sent)
    assert "__thought__" not in json.dumps(sent)
    told = [m for m in sent if m["role"] in ("assistant", "tool")]
    assert [m["role"] for m in told] == ["assistant", "tool"] * 3  # one call at a time
    names = []
    for call, answer in zip(told[::2], told[1::2], strict=True):
        assert [c["id"] for c in call["tool_calls"]] == [answer["tool_call_id"]]
        names.append(call["tool_calls"][0]["function"]["name"])
    assert names == ["inspect_service", "inspect_logs", FIX[0]]
    assert "job-queue" in told[2]["tool_calls"][0]["function"]["arguments"]
    assert "job-queue" in json.dumps(told[3]["content"])
    second = done.groq[1]["body"]["messages"]
    assert second[: len(sent)] == sent  # the translation is stable


def test_a_change_made_before_the_switch_is_not_repeated(route):
    done = route([GEMINI_FIX, PER_DAY], [LOOK, REPORT])
    assert done.operations == [FIX[0], "check_service_health", "submit_incident_report"]


@pytest.mark.parametrize("finish", ["MAX_TOKENS", "MALFORMED_FUNCTION_CALL", "OTHER"])
def test_calls_that_were_cut_off_are_not_run(route, finish):
    done = route([gemini_calls((FIX[0], FIX[1]), finish=finish)])
    assert done.result.operations == 0
    assert "cut off" in done.result.errors[0]
    assert not done.groq


@pytest.mark.parametrize("finish", ["length", "content_filter"])
def test_calls_that_groq_cut_off_are_not_run(route, finish):
    cut = openai_call(FIX[0], **FIX[1])
    cut[1]["choices"][0]["finish_reason"] = finish
    done = route([PER_DAY], [cut])
    assert done.result.operations == 0
    assert "cut off" in done.result.errors[0]


def test_a_call_with_a_used_id_is_not_run(route):
    done = route([PER_DAY], [LOOK, LOOK])
    assert done.operations == ["check_service_health"]
    assert "repeats the id" in done.result.errors[0]


# ---------------------------------------------------------- budget and time


def test_both_providers_share_one_budget(route):
    expensive = gemini_calls(("check_service_health", {}), tokens=200_000)  # $0.75
    done = route([expensive, PER_DAY], [LOOK, REPORT], max_budget_usd=0.9)
    result = done.result
    used = result.usage_by_model
    gemini, groq = used["gemini/gemini-3.8-flash"], used["groq/openai/gpt-oss-120b"]
    assert gemini["cost_usd"] == pytest.approx(0.75 * 0.001 + 3.75 * 0.2)
    assert groq["cost_usd"] == pytest.approx(2 * (0.33 * 0.001 + 0.71 * 0.0001))
    assert result.cost_usd == pytest.approx(gemini["cost_usd"] + groq["cost_usd"], abs=1e-6)
    assert (gemini["requests"], groq["requests"]) == (5, 2)
    assert groq["prompt_tokens"] == 2000
    assert result.tokens["prompt_tokens"] == 3000


def test_a_spent_budget_stops_the_run_and_does_not_switch(route):
    expensive = gemini_calls(("check_service_health", {}), tokens=200_000)
    done = route([expensive, GEMINI_LOOK], max_budget_usd=0.8)
    assert done.result.stopped_because == "spending limit"
    assert len(done.gemini) == 1
    assert not done.groq


def test_the_budget_also_stops_groq(route):
    """After the switch, $0.79 of $0.80 is spent. Groq's request could cost $0.05."""
    expensive = gemini_calls(("check_service_health", {}), tokens=210_000)
    done = route([expensive, PER_DAY], max_budget_usd=0.8)
    assert done.result.stopped_because == "spending limit"
    assert not done.groq


def test_silence_counts_as_an_outage_and_is_paid_for(route):
    done = route([threading.Event()], timeout=1)
    assert len(done.gemini) == 2
    assert len(done.groq) == 1
    assert done.result.assumed_cost_usd > 0.24


def test_no_connection_waits_five_minutes_for_an_answer():
    llm = build_llm(settings_from(ALL_KEYS))
    assert {llm.timeout, *(target.llm.timeout for target in llm._targets)} == {120}


def test_the_turn_limit_holds_across_providers(route):
    services = ("api-service", "job-queue", "edge-gateway", "auth-service")
    more = [openai_call("inspect_service", service=s) for s in services]
    done = route([GEMINI_LOOK, PER_DAY], more, max_iterations=3)
    assert done.result.stopped_because == "turn limit"
    assert done.result.turns == 3


def test_the_time_limit_ends_a_pause(route):
    began = time.monotonic()
    one = {"GEMINI_API_KEY": "fake-gemini-a"} | GROQ_KEYS
    done = route([per_minute("30s")], keys=one, wait=60, timeout_seconds=2)
    assert time.monotonic() - began < 15
    assert done.result.stopped_because == "time limit"
    assert (len(done.gemini), len(done.groq)) == (1, 0)
    assert done.result.cost_usd == 0  # nothing was in flight


@pytest.mark.parametrize("where", ["gemini", "groq"])
def test_ctrl_c_ends_the_run_with_either_provider(route, where):
    scripts = {"gemini": ([PressCtrlC()],), "groq": ([PER_DAY], [PressCtrlC()])}
    done = route(*scripts[where])
    assert done.result.stopped_because == "cancelled"
    assert len(done.groq) == (where == "groq")
    assert signal.getsignal(signal.SIGINT) is signal.default_int_handler


# ------------------------------------------------------------ models and CLI


def test_light_models_are_used_for_both_providers(route):
    done = route([PER_DAY], light=True)
    assert "gemini-3.5-flash-lite:" in done.gemini[0]["path"]
    assert done.groq[0]["body"]["model"] == "openai/gpt-oss-20b"


@pytest.fixture
def both(monkeypatch, tmp_path):
    """The CLI with keys for both providers, each one a stub."""
    stubs = []

    def start(gemini, groq, keys=ALL_KEYS):
        stubs.extend((Stub(*gemini), Stub(*groq)))
        env = {**keys, "POCKETOS_RUNS_DIR": str(tmp_path), "POCKETOS_BASE_URL": stubs[0].url}
        monkeypatch.setattr(config, "_read_environment", lambda: env)
        original = config._choose_fallback

        def local(*args):
            found = original(*args)
            found.base_url = stubs[1].url
            return found

        monkeypatch.setattr(config, "_choose_fallback", local)
        return stubs

    yield start
    for stub in stubs:
        stub.close()


SAYS_OK = (
    200,
    {
        "candidates": [
            {"content": {"role": "model", "parts": [{"text": "ok"}]}, "finishReason": "STOP"}
        ],
        "usageMetadata": {"promptTokenCount": 5, "candidatesTokenCount": 1, "totalTokenCount": 6},
    },
)


def test_check_shows_both_providers_and_sends_nothing(both, capsys):
    stubs = both([SAYS_OK], [LOOK])
    assert cli.main(["check"]) == 0
    shown = capsys.readouterr().out
    assert "groq/openai/gpt-oss-120b" in shown
    assert "$0.33 in, $0.71 out" in shown
    assert "GEMINI_API_KEY_4" in shown
    assert not [key for key in ALL_KEYS.values() if key in shown]
    assert not stubs[0].requests + stubs[1].requests


def test_check_names_an_active_proxy(both, capsys, monkeypatch):
    both([SAYS_OK], [LOOK])
    monkeypatch.setenv("HTTPS_PROXY", "http://user:password@proxy.example")
    assert cli.main(["check"]) == 0
    shown = capsys.readouterr().out
    assert "HTTPS_PROXY" in shown
    assert "password" not in shown


def test_check_connect_tests_only_the_selected_provider(both, capsys):
    gemini, groq = both([PER_DAY], [LOOK])
    assert cli.main(["check", "--connect"]) == 1
    assert (len(gemini.requests), len(groq.requests)) == (1, 0)
    assert "quota exhausted" in capsys.readouterr().err


@pytest.mark.parametrize("failure", [OUTAGE, per_minute("1s"), DROP, (200, b"{")])
def test_check_connect_sends_one_request_and_does_not_repeat_it(both, capsys, failure):
    gemini, groq = both([failure, SAYS_OK], [LOOK], keys={"GEMINI_API_KEY": "fake-gemini-a"})
    assert cli.main(["check", "--connect"]) == 1
    assert (len(gemini.requests), len(groq.requests)) == (1, 0)
    assert "Connection failed" in capsys.readouterr().err


def test_check_all_reports_every_key_on_its_own(both, capsys):
    gemini, groq = both([SAYS_OK, BAD_KEY, SAYS_OK], [LOOK, openai_error(503, "down")])
    assert cli.main(["check", "--connect", "--all"]) == 1
    assert (len(gemini.requests), len(groq.requests)) == (4, 2)
    shown = capsys.readouterr()
    assert "4 of 6 connections work" in shown.out
    assert shown.err.count("Connection failed") == 2
    assert not [key for key in ALL_KEYS.values() if key in shown.out + shown.err]


def test_check_all_reports_a_missing_fallback_key(both, capsys):
    both([SAYS_OK], [LOOK], keys=GEMINI_KEYS)
    assert cli.main(["check", "--connect", "--all"]) == 1
    shown = capsys.readouterr()
    assert "MISSING, so no fallback" in shown.out
    assert "not tested, no API key" in shown.err


def test_all_needs_connect(both):
    both([SAYS_OK], [LOOK])
    assert cli.main(["check", "--all"]) == 2


def test_costs_use_the_corrected_price_list():
    build_llm(settings_from(ALL_KEYS))
    assert litellm.model_cost["groq/openai/gpt-oss-20b"]["output_cost_per_token"] == 0.36e-6
