"""Acceptance tests A to J: requests in plain words, from the question to the answer.

The model is a script or a local stub, so these prove the execution loop, the tools, the state
and the limits. That a real model chooses well is shown by live runs only, see VALIDATION.md.
"""

import json
import threading

import pytest
from openhands.sdk.testing import TestLLM
from test_agent_loop import FIX, call, say
from test_limits_and_failures import LOOK
from test_router import ALL_KEYS, OUTAGE, PER_DAY, gemini_calls, per_minute

from pocketos import cli
from pocketos.config import settings_from
from pocketos.responder import build_llm
from pocketos.runner import answer_request
from pocketos.simulator.scenarios import start_incident
from pocketos.simulator.topology import build_platform
from pocketos.tools import TOOL_CLASSES
from provider_stub import Stub, openai_error

CHANGING = {tool.name for tool in TOOL_CLASSES if getattr(tool, "changes_state", False)}


def said(text):
    """A Gemini answer in words."""
    status, body = gemini_calls()
    body["candidates"][0]["content"]["parts"] = [{"text": text}]
    return status, body


@pytest.fixture
def ask(settings):
    def run(*replies, platform=None, request="a request", approve=None, **limits):
        llm = TestLLM.from_messages(list(replies))
        changed = settings.model_copy(update=limits)
        return answer_request(request, platform or build_platform(), changed, llm, approve=approve)

    return run


@pytest.fixture
def ask_providers(tmp_path):
    stubs = []

    def run(gemini, groq=(LOOK,), request="Is everything healthy?", **env):
        stubs.extend((Stub(*gemini), Stub(*groq)))
        settings = settings_from({**ALL_KEYS, "POCKETOS_RUNS_DIR": str(tmp_path / "runs"), **env})
        settings.base_url, settings.fallback.base_url = stubs[-2].url, stubs[-1].url
        llm = build_llm(settings)
        llm.retry_min_wait, llm.retry_max_wait = 0, 1
        result = answer_request(request, build_platform(), settings, llm)
        return result, stubs[-2].requests, stubs[-1].requests

    yield run
    for stub in stubs:
        stub.close()


def observations(result):
    lines = (result.run_dir / "events.jsonl").read_text(encoding="utf-8").splitlines()
    return [e for e in map(json.loads, lines) if e["type"] in ("observation", "tool_error")]


def plan(**steps):
    """update_plan with steps given as name=(status, result)."""
    listed = [
        {"id": name, "step": f"do {name}", "status": status, "result": result, "depends_on": []}
        for name, (status, result) in steps.items()
    ]
    return call("update_plan", steps=listed)


def test_a_simple_request_is_answered_in_one_turn(ask):
    result = ask(say("I can inspect a simulated platform."), request="What can you do?")
    assert result.complete
    assert result.answer == "I can inspect a simulated platform."
    assert (result.turns, result.operations, result.changes) == (1, 0, [])
    written = json.loads((result.run_dir / "answer.json").read_text(encoding="utf-8"))
    assert written["request"] == "What can you do?"
    assert written["complete"] is True


def test_b_several_steps_are_planned_and_tracked(ask):
    result = ask(
        plan(look=("in_progress", ""), read=("pending", "")),
        call("check_service_health"),
        plan(look=("done", "all healthy"), read=("in_progress", "")),
        call("inspect_configuration", service="api-service"),
        plan(look=("done", "all healthy"), read=("done", "port 5432")),
        say("All services are healthy and the port is 5432."),
    )
    assert result.complete
    assert result.operations == 2
    assert [(s["id"], s["status"]) for s in result.plan] == [("look", "done"), ("read", "done")]
    assert result.plan[0]["result"] == "all healthy"


def test_c_a_tool_is_checked_run_and_its_result_returned_to_the_model(ask_providers):
    wrong = gemini_calls(("inspect_service", {"name": "api-service"}))
    right = gemini_calls(("inspect_service", {"service": "api-service"}))
    result, sent, _ = ask_providers([wrong, right, said("It runs.")])
    assert result.complete
    assert result.operations == 1  # the call with a wrong argument did not reach the platform
    first, second = observations(result)
    assert first["type"] == "tool_error"
    assert json.loads(second["content"])["name"] == "api-service"
    assert "crash" not in second["content"]
    assert len(sent) == 3
    assert "listening_on" in json.dumps(sent[2]["body"]["contents"][-1])


def test_d_results_of_several_tools_stay_available(ask_providers):
    """Also G: the request and every earlier result are in the last request to the model."""
    calls = [
        gemini_calls(("discover_resources", {})),
        gemini_calls(("inspect_configuration", {"service": "api-service"})),
        gemini_calls(("inspect_dependencies", {"service": "api-service"})),
    ]
    result, sent, _ = ask_providers([*calls, said("done")], request="Trace the api-service")
    assert result.complete
    names = [o["tool"] for o in observations(result)]
    assert names == ["discover_resources", "inspect_configuration", "inspect_dependencies"]
    last = json.dumps(sent[-1]["body"])
    assert "Trace the api-service" in last
    for telling in ("postgres-primary", "DATABASE_URL", "depends_on"):
        assert telling in last


def test_e_a_failing_tool_is_reported_and_not_repeated_for_ever(ask):
    same = [call("inspect_service", service="no-such-service") for _ in range(20)]
    result = ask(*same)
    assert result.stopped_because == "agent repeated itself"
    assert result.turns < 8
    assert (result.complete, result.answer) == (False, None)
    assert all(o["is_error"] for o in observations(result))


def test_f_an_outage_of_gemini_is_survived(ask_providers):
    result, gemini, _ = ask_providers([OUTAGE, said("All healthy.")])
    assert result.complete
    assert len(gemini) == 2


def test_f_a_request_that_times_out_is_not_repeated_without_end(ask_providers, monkeypatch):
    monkeypatch.setattr("pocketos.responder.REQUEST_TIMEOUT", 1)
    result, gemini, groq = ask_providers([threading.Event()], [openai_error(503, "down")])
    assert (len(gemini), len(groq)) == (2, 4)
    assert (result.complete, result.answer) == (False, None)
    assert result.stopped_because == "error"


def test_h_an_answer_with_open_steps_is_not_complete(ask):
    result = ask(plan(look=("done", "ok"), fix=("pending", "")), say("I could not do the fix."))
    assert result.answer == "I could not do the fix."
    assert result.open_steps == ["fix"]
    assert not result.complete


def test_h_an_answer_that_was_cut_off_is_not_complete(ask_providers):
    cut = said("The primary database is used by")
    cut[1]["candidates"][0]["finishReason"] = "MAX_TOKENS"
    result, _, _ = ask_providers([cut])
    assert (result.complete, result.answer) == (False, None)
    assert "cut off" in result.errors[0]


@pytest.mark.parametrize(
    "arguments", [{"steps": ["look", "fix"]}, {"steps": None}, {"steps": [{"id": 5}]}]
)
def test_c_a_malformed_call_is_returned_to_the_model(ask, arguments):
    """Showing it in the terminal must not end the run either."""
    result = ask(call("update_plan", **arguments), call("inspect_service", service=5), say("ok"))
    assert result.complete
    assert len(observations(result)) == 2


def test_h_an_empty_answer_is_no_answer(ask):
    result = ask(*[say("") for _ in range(6)])
    assert (result.complete, result.answer) == (False, None)


@pytest.mark.real_quota
def test_i_spent_quotas_send_one_request_to_each_provider(ask_providers):
    spent = (*openai_error(429, "tokens per day (TPD)"), {"retry-after": "3600"})
    result, gemini, groq = ask_providers([PER_DAY], [spent])
    assert (len(gemini), len(groq)) == (1, 1)  # with six keys
    assert "no provider can continue" in result.errors[0]
    again, gemini, groq = ask_providers([said("x")], [spent])
    assert (len(gemini), len(groq)) == (0, 0)  # known from the first run
    assert not again.complete


@pytest.mark.real_quota
def test_i_an_endless_rate_limit_is_bounded(ask_providers):
    slow = (*openai_error(429, "tokens per minute (TPM)"), {"retry-after": "0.1"})
    result, gemini, groq = ask_providers([per_minute("0.1s")], [slow])
    assert len(gemini) + len(groq) <= 8
    assert not result.complete


def test_j_without_approval_there_is_no_tool_that_changes_anything(ask, ask_providers):
    platform = start_incident("cascading-config").platform
    before = platform.service("api-service").active_deployment.id
    result = ask(call(FIX[0], **FIX[1]), say("I cannot change it."), platform=platform)
    assert result.changes == []
    assert platform.service("api-service").active_deployment.id == before
    _, sent, _ = ask_providers([said("ok")])
    offered = {
        f["name"]
        for t in sent[0]["body"]["tools"]
        for f in t.get("functionDeclarations") or t["function_declarations"]
    }
    assert len(CHANGING) == 4
    assert not offered & CHANGING
    assert "check_service_health" in offered
    assert "submit_incident_report" not in offered


@pytest.mark.parametrize(("decision", "made"), [(None, [FIX[0]]), ("not now", [])])
def test_j_a_change_needs_the_consent_of_the_user(ask, decision, made):
    platform = start_incident("cascading-config").platform
    before = platform.service("api-service").active_deployment.id
    asked = []

    def approve(tool, arguments):
        asked.append((tool, arguments["service"]))
        return decision

    result = ask(
        call(FIX[0], **FIX[1]), say("That is what happened."), platform=platform, approve=approve
    )
    assert asked == [(FIX[0], "api-service")]
    assert result.changes == made
    assert (platform.service("api-service").active_deployment.id != before) is bool(made)


@pytest.mark.parametrize(
    ("limit", "stopped"),
    [({"max_iterations": 3}, "turn limit"), ({"timeout_seconds": 0.5}, "time limit")],
)
def test_j_turns_and_time_are_limited(ask, monkeypatch, limit, stopped):
    if "timeout_seconds" in limit:
        from test_limits_and_failures import slow_ticks

        slow_ticks(monkeypatch, 0.2)
    looks = [call("verify_recovery", window_seconds=60 * n) for n in range(5, 25)]
    result = ask(*looks, **limit)
    assert result.stopped_because == stopped
    assert (result.complete, result.answer) == (False, None)


def test_the_command_prints_the_answer_and_says_whether_it_is_complete(
    ask_providers, settings, monkeypatch, capsys
):
    stub = Stub(said("All services are healthy."))
    chosen = settings_from({"GEMINI_API_KEY": "fake-gemini-a"})
    chosen = chosen.model_copy(update={"base_url": stub.url, "runs_dir": settings.runs_dir})
    monkeypatch.setattr(cli, "load_settings", lambda light=False: chosen)
    assert cli.main(["ask", "Is everything healthy?"]) == 0
    shown = capsys.readouterr().out
    assert "All services are healthy." in shown
    assert "Changes made: none" in shown
    assert cli.main(["ask", " "]) == 2
    stub.close()
