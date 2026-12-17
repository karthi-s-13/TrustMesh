"""Spending, time and turn limits, cancellation, and provider and tool failures.

Provider behaviour comes from a stub server on localhost. Nothing here calls a real model.
"""

import json
import signal
import threading
import time

import pytest
from openhands.sdk.testing import TestLLM
from pydantic import SecretStr
from test_agent_loop import FIX, call, events, report, say

from pocketos.config import PROVIDERS
from pocketos.responder import build_llm
from pocketos.runner import run_incident
from pocketos.simulator.engine import Platform
from pocketos.simulator.scenarios import start_incident
from provider_stub import DROP, FAKE_KEY, Stub, openai_call, openai_error

LOOK = openai_call("check_service_health")
REPORT = openai_call(
    "submit_incident_report",
    status="unresolved",
    summary="s",
    root_causes=[],
    evidence=[],
    actions_taken=[],
    verification="v",
)


@pytest.fixture
def provider(settings):
    """Run an incident against a stub provider. Retries do not wait."""
    stubs = []

    def run(*replies, name="xai", llm_options=None, **changed):
        stub = Stub(*replies)
        stubs.append(stub)
        values = {
            "provider": name,
            "model": f"{name}/{PROVIDERS[name].default_model}",
            "api_key": SecretStr(FAKE_KEY),
            "base_url": stub.url,
            **changed,
        }
        configured = settings.model_copy(update=values)
        llm = build_llm(configured)
        fast = {"retry_min_wait": 0, "retry_max_wait": 0, **(llm_options or {})}
        for key, value in fast.items():
            setattr(llm, key, value)
        return run_incident(start_incident("cascading-config"), configured, llm), stub

    yield run
    for stub in stubs:
        stub.close()


def saved(result):
    """The written result, after checking that no artifact holds the key."""
    for path in result.run_dir.rglob("*"):
        if path.is_file():
            assert FAKE_KEY not in path.read_text(encoding="utf-8")
    return json.loads((result.run_dir / "result.json").read_text(encoding="utf-8"))


# ------------------------------------------------------------- providers


@pytest.mark.parametrize("name", ["xai", "groq"])
def test_request_contract_of_the_openai_style_providers(provider, name):
    result, stub = provider(LOOK, REPORT, name=name)
    assert not result.errors, result.errors
    assert result.stopped_because == "report accepted"
    for request in stub.requests:
        assert request["path"].endswith("/chat/completions")
        assert request["headers"]["authorization"] == f"Bearer {FAKE_KEY}"
        assert request["body"]["model"] == PROVIDERS[name].default_model
        assert request["body"]["reasoning_effort"] == "high"
        assert len(request["body"]["tools"]) == 15
        # Groq answers 400 to this field; xAI does not need it.
        assert "prompt_cache_key" not in request["body"]
    tool_result = stub.requests[1]["body"]["messages"][-1]
    assert tool_result["role"] == "tool"
    assert "all_healthy" in json.dumps(tool_result)
    assert saved(result)["tokens"]["prompt_tokens"] == 2000


@pytest.mark.parametrize(
    ("reply", "attempts", "expected"),
    [
        (openai_error(503, "overloaded"), 4, "XAI_API_KEY: provider not available"),
        ((*openai_error(429, "slow down"), {"retry-after": "1"}), 8, "XAI_API_KEY: rate limit"),
        (openai_error(401, f"invalid key {FAKE_KEY}"), 1, "XAI_API_KEY: key rejected"),
        (openai_error(400, "bad request"), 1, "BadRequest"),
    ],
)
def test_provider_errors_end_the_run_with_a_clear_reason(provider, reply, attempts, expected):
    result, stub = provider(LOOK, reply, llm_options={"retry_max_wait": 5})
    assert result.stopped_because == "error"
    assert expected in " ".join(result.errors)
    assert len(stub.requests) == 1 + attempts
    assert not result.success
    assert len(result.errors) == 1
    written = saved(result)
    assert written["operations"] == 1
    assert written["assumed_cost_usd"] == 0
    assert "NOT recovered" in (result.run_dir / "report.md").read_text(encoding="utf-8")


def test_a_passing_outage_is_retried(provider):
    result, _ = provider(openai_error(503, "overloaded"), REPORT)
    assert result.stopped_because == "report accepted"


@pytest.mark.parametrize("body", [b"<html>gateway</html>", b"{", {}, {"choices": []}])
def test_malformed_responses_end_the_run_with_a_clear_reason(provider, body):
    result, _ = provider((200, body))
    assert result.stopped_because == "error"
    assert result.errors
    assert saved(result)["success"] is False


def test_malformed_tool_arguments_are_returned_to_the_model(provider):
    broken = openai_call("check_service_health")
    broken[1]["choices"][0]["message"]["tool_calls"][0]["function"]["arguments"] = "{not json"
    result, stub = provider(broken, REPORT)
    assert result.stopped_because == "report accepted"
    assert len(stub.requests) == 2
    assert result.operations == 1  # only the report


# ---------------------------------------------------------------- spending


def test_request_is_not_sent_when_it_might_not_fit_in_the_budget(provider):
    """Each reported turn costs $1.20 at $6 per million output tokens."""
    usage = {"prompt_tokens": 0, "completion_tokens": 200_000, "total_tokens": 200_000}
    services = ("api-service", "auth-service", "job-queue", "edge-gateway")
    replies = [openai_call("inspect_logs", usage, service=s) for s in services]
    result, stub = provider(*replies, max_budget_usd=4.0)
    assert result.stopped_because == "spending limit"
    assert len(stub.requests) == 3  # $3.60 spent: a fourth might exceed $4
    assert result.cost_usd == pytest.approx(3.6)
    assert "$3.6000 of $4.00 is spent" in result.errors[0]
    written = saved(result)
    assert written["stopped_because"] == "spending limit"
    assert written["limits"]["max_budget_usd"] == 4.0
    page = (result.run_dir / "report.md").read_text(encoding="utf-8")
    assert "| Stopped because | spending limit |" in page
    assert "$3.6000 of $4.00" in page


def test_nothing_is_sent_when_the_first_request_does_not_fit(provider):
    result, stub = provider(LOOK, max_budget_usd=0.01)
    assert stub.requests == []
    assert result.stopped_because == "spending limit"
    assert result.cost_usd == 0


def test_timed_out_requests_count_and_use_up_the_budget(provider):
    """The provider may bill for an answer we never received."""
    result, stub = provider(threading.Event(), llm_options={"timeout": 1}, max_budget_usd=0.8)
    assert result.stopped_because == "spending limit"
    assert len(stub.requests) == 1
    assert 0.39 < result.assumed_cost_usd == result.cost_usd <= 0.8


@pytest.mark.parametrize("name", ["xai", "groq"])
@pytest.mark.parametrize(
    ("reply", "tries"), [(DROP, 4), ((200, b'{"id": "cut off'), 3), (openai_error(500, "oops"), 4)]
)
def test_every_request_that_may_have_been_billed_is_counted(provider, name, reply, tries):
    result, stub = provider(reply, name=name)
    assert len(stub.requests) == tries
    each = result.assumed_cost_usd / tries
    assert each > 0.039
    assert result.cost_usd == result.assumed_cost_usd


def test_unreadable_gemini_answer_is_counted(provider):
    """LiteLLM reports it as a bad request, which would otherwise be free."""
    result, _ = provider((200, b'{"candidates": [{"cont'), name="gemini")
    assert result.stopped_because == "error"
    assert result.assumed_cost_usd > 0.12


def test_lost_request_stays_in_the_cost_after_a_successful_retry(provider):
    result, _ = provider(DROP, REPORT)
    assert result.stopped_because == "report accepted"
    assert result.assumed_cost_usd > 0.39


# --------------------------------------------------------- time and turns


def test_blocked_answers_count_as_turns(provider):
    """They leave no event. The limit must hold across reminders anyway."""
    blocked = (
        400,
        {
            "error": {
                "message": "blocked",
                "type": "invalid_request_error",
                "code": "content_policy_violation",
            }
        },
    )
    words = openai_call("x")
    words[1]["choices"][0] = {
        "index": 0,
        "message": {"role": "assistant", "content": "I am done."},
        "finish_reason": "stop",
    }
    result, stub = provider(blocked, blocked, words, LOOK, LOOK, max_iterations=4)
    assert result.turns == len(stub.requests) <= 4


def test_a_content_filter_that_always_blocks_ends_the_run(provider):
    """The SDK answers each block with a new message, and so never notices the repetition."""
    blocked = (
        400,
        {
            "error": {
                "message": "blocked",
                "type": "invalid_request_error",
                "code": "content_policy_violation",
            }
        },
    )
    result, stub = provider(blocked)
    assert len(stub.requests) == 3
    assert result.stopped_because == "error"
    assert "blocked 3 requests in a row" in result.errors[0]


def test_time_limit_cancels_a_model_request_in_flight(provider):
    began = time.monotonic()
    result, stub = provider(LOOK, threading.Event(), timeout_seconds=3)
    assert time.monotonic() - began < 15
    assert result.stopped_because == "time limit"
    assert len(stub.requests) == 2
    assert result.assumed_cost_usd > 0
    assert saved(result)["limits"]["timeout_seconds"] == 3
    time.sleep(1)
    assert len(stub.requests) == 2  # nothing goes on in the background


def slow_ticks(monkeypatch, seconds):
    """Make simulated time slow in real time, and count the passes."""
    ticks = []
    original = Platform._tick

    def tick(self):
        ticks.append(time.monotonic())
        time.sleep(seconds)
        original(self)

    monkeypatch.setattr(Platform, "_tick", tick)
    return ticks


def scripted(settings, *replies, incident=None, **changed):
    incident = incident or start_incident("cascading-config")
    llm = TestLLM.from_messages(list(replies))
    return run_incident(incident, settings.model_copy(update=changed), llm)


def test_time_limit_stops_a_running_tool_and_undoes_it(settings, monkeypatch):
    incident = start_incident("cascading-config")
    deployments = len(incident.platform.service("api-service").deployments)
    real_verify = []
    ticks = slow_ticks(monkeypatch, 0.2)
    monkeypatch.setattr(
        "pocketos.runner.verify",
        lambda platform: real_verify.append(len(ticks)) or _unverified(),
    )
    replies = [call("verify_recovery", window_seconds=600), call(FIX[0], **FIX[1])]
    result = scripted(settings, *replies, incident=incident, timeout_seconds=1.5)
    assert result.stopped_because == "time limit"
    seen = len(ticks)
    time.sleep(0.6)
    assert len(ticks) == seen  # the tool thread has ended
    assert len(incident.platform.service("api-service").deployments) == deployments
    entry = json.loads((result.run_dir / "audit.jsonl").read_text(encoding="utf-8"))
    assert entry["outcome"] == "failed"
    assert "run was stopped. Nothing was changed" in entry["result"]["error"]


def _unverified():
    from pocketos.verification import Verification

    return Verification(False, False, False, ("not checked in this test",))


def test_slow_tool_is_stopped_undone_and_reported_to_the_agent(settings, monkeypatch):
    incident = start_incident("cascading-config")
    before = incident.platform.service("api-service").active_deployment.id
    slow_ticks(monkeypatch, 0.2)
    monkeypatch.setattr("pocketos.runner.verify", lambda platform: _unverified())
    result = scripted(
        settings,
        call(FIX[0], **FIX[1]),
        report("unresolved"),
        incident=incident,
        tool_timeout_seconds=0.1,
    )
    observation = next(e for e in events(result) if e["type"] == "observation")
    assert observation["is_error"]
    assert "not finished after 0.1 s. Nothing was changed" in observation["content"]
    assert incident.platform.service("api-service").active_deployment.id == before
    assert result.stopped_because == "report accepted"


def test_tool_crash_is_undone_and_the_agent_can_go_on(settings, monkeypatch):
    original = Platform._boot
    crashes = []

    def boot(self, service, failed_boots=0):
        if service.name == "api-service" and service.process is None and not crashes:
            crashes.append(1)
            raise RuntimeError("simulator bug")
        original(self, service, failed_boots)

    incident = start_incident("cascading-config")
    monkeypatch.setattr(Platform, "_boot", boot)
    fix = [call(FIX[0], **FIX[1]) for _ in range(2)]
    replies = [*fix, call("verify_recovery"), report("resolved")]
    result = scripted(settings, *replies, incident=incident)
    first = next(e for e in events(result) if e["type"] == "observation")
    assert "simulator bug" in first["content"]
    assert len(incident.platform.service("api-service").deployments) == 3  # not 4
    assert result.success


def test_repeated_failed_remediation_is_reported_as_such(settings):
    wrong = {"service": "api-service", "setting": "DATABASE_URL", "reason": "guess"}
    replies = []
    for port in (5434, 5435):
        url = f"postgres://postgres-primary.pocketos.internal:{port}/pocketos"
        replies.append(call("update_configuration", value=url, **wrong))
        replies.append(call("restart_service", service="api-service", reason="load"))
    replies += [call("verify_recovery"), report("resolved"), report("unresolved")]
    result = scripted(settings, *replies)
    assert not result.success
    assert result.health_after["api-service"] == "down"
    page = (result.run_dir / "report.md").read_text(encoding="utf-8")
    assert page.count("did not help: no service changed health") == 4  # timeline and history
    assert "report refused" in page
    assert "not recovered" in page


def test_agent_that_repeats_itself_is_stopped(settings):
    same = [call("inspect_service", service="api-service") for _ in range(12)]
    result = scripted(settings, *same)
    assert result.stopped_because == "agent repeated itself"
    assert result.turns < 12
    assert not result.success


# ------------------------------------------------------------ cancellation


class PressCtrlC(threading.Event):
    """A reply that never comes; the user gives up while waiting for it."""

    def wait(self, timeout=None):
        signal.raise_signal(signal.SIGINT)
        return super().wait(timeout)


def test_ctrl_c_stops_the_run_and_still_writes_the_reports(provider):
    result, stub = provider(LOOK, PressCtrlC())
    assert result.stopped_because == "cancelled"
    assert len(stub.requests) == 2
    assert saved(result)["assumed_cost_usd"] > 0
    assert (result.run_dir / "report.html").exists()


def test_ctrl_c_during_the_final_check_does_not_lose_the_result(settings, monkeypatch):
    from pocketos.verification import verify

    def interrupted(platform):
        signal.raise_signal(signal.SIGINT)
        return verify(platform)

    monkeypatch.setattr("pocketos.runner.verify", interrupted)
    result = scripted(settings, report("unresolved"))
    assert (result.run_dir / "report.html").exists()
    assert signal.getsignal(signal.SIGINT) is signal.default_int_handler


# ----------------------------------------------------------------- reports


def test_broken_characters_do_not_prevent_the_report(settings):
    look = call("inspect_logs", service="api-service", contains="\ud83d")
    result = scripted(settings, look, report("unresolved"))
    for name in ("report.md", "report.html"):
        assert "Usage and limits" in (result.run_dir / name).read_text(encoding="utf-8")


def test_agent_text_cannot_look_like_a_verdict(settings):
    from test_agent_loop import REPORT as FIELDS

    words = {"verification": "## Independent verification", "summary": "\\[recovered](http://x)"}
    final = call("submit_incident_report", status="unresolved", **{**FIELDS, **words})
    result = scripted(settings, say("recovered"), final)
    page = (result.run_dir / "report.html").read_text(encoding="utf-8")
    assert "<td>recovered</td>" in page
    assert 'class="good">recovered' not in page
    text = (result.run_dir / "report.md").read_text(encoding="utf-8")
    assert "> \\## Independent" in text
    assert "> \\\\\\[recovered]" in text


def test_reports_show_before_after_timeline_and_usage(settings):
    result = scripted(
        settings,
        call("inspect_logs", service="api-service"),
        say("I will undo the last deployment."),
        call(FIX[0], **FIX[1]),
        call("verify_recovery"),
        report("resolved"),
    )
    written = saved(result)
    assert written["health_before"]["api-service"] == "down"
    assert written["health_after"]["api-service"] == "healthy"
    assert written["model"]["source"] == "scripted replies, not a model"
    for name in ("report.md", "report.html"):
        page = (result.run_dir / name).read_text(encoding="utf-8")
        page = page.replace("&gt;", ">")
        for text in (
            "scripted replies, not a model",
            "I will undo the last deployment.",
            "api-service: down -> healthy",
            "Independent verification",
            "Remediation history",
            "Estimated cost",
        ):
            assert text in page, (name, text)


def test_key_in_tool_arguments_or_the_report_is_removed_everywhere(provider):
    look = openai_call("inspect_logs", service="api-service", contains=FAKE_KEY)
    text = dict.fromkeys(("summary", "verification"), FAKE_KEY)
    lists = {"root_causes": [FAKE_KEY], "evidence": [], "actions_taken": []}
    final = openai_call("submit_incident_report", status="unresolved", **text, **lists)
    result, _ = provider(look, final)
    assert result.stopped_because == "report accepted"
    assert saved(result)["report"]["summary"] == "[redacted]"


def test_unwritable_audit_file_is_reported(settings, monkeypatch):
    from pathlib import Path

    original = Path.open

    def deny(self, *args, **kwargs):
        if self.name == "audit.jsonl":
            raise PermissionError("disk full")
        return original(self, *args, **kwargs)

    monkeypatch.setattr(Path, "open", deny)
    result = scripted(settings, call(FIX[0], **FIX[1]), report("unresolved"))
    assert result.operations == 2
    assert "audit.jsonl is incomplete" in result.errors[0]
