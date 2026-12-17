"""The real OpenHands loop, tools and runner, driven by scripted model replies.

Scripted replies prove the plumbing and the safety gates. They say nothing about
whether a model can solve an incident; tests/live covers that.
"""

import json

import pytest
from openhands.sdk.llm import Message, MessageToolCall, TextContent
from openhands.sdk.testing import TestLLM

from pocketos.config import ConfigError
from pocketos.runner import run_incident
from pocketos.simulator.scenarios import start_incident

REPORT = {
    "summary": "s",
    "root_causes": ["c"],
    "evidence": ["e"],
    "actions_taken": ["a"],
    "verification": "v",
}


def call(tool, **arguments):
    call_id = f"call_{call.count}"
    call.count += 1
    return Message(
        role="assistant",
        content=[TextContent(text="")],
        tool_calls=[
            MessageToolCall(
                id=call_id, name=tool, arguments=json.dumps(arguments), origin="completion"
            )
        ],
    )


call.count = 0


def batch(*calls):
    """Several tool calls in one model response."""
    return Message(
        role="assistant",
        content=[TextContent(text="")],
        tool_calls=[c for message in calls for c in message.tool_calls],
    )


def say(text):
    return Message(role="assistant", content=[TextContent(text=text)])


def report(status):
    return call("submit_incident_report", status=status, **REPORT)


def run(settings, scenario, *replies):
    return run_incident(start_incident(scenario), settings, TestLLM.from_messages(list(replies)))


def events(result):
    lines = (result.run_dir / "events.jsonl").read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines]


def test_tool_calls_change_the_simulator_and_the_run_succeeds(settings):
    result = run(
        settings,
        "cascading-config",
        call("discover_resources"),
        call("rollback_deployment", service="api-service", reason="undo"),
        call("verify_recovery"),
        report("resolved"),
    )
    assert result.success
    assert result.stopped_because == "report accepted"
    saved = json.loads((result.run_dir / "result.json").read_text(encoding="utf-8"))
    assert saved["success"]
    assert saved["independent_verification"]["recovered"]
    text = (result.run_dir / "report.md").read_text(encoding="utf-8")
    assert "api-service: down -> healthy" in text


def test_reports_say_that_recovery_was_checked_in_simulated_time(settings):
    result = run(
        settings,
        "cascading-config",
        call("rollback_deployment", service="api-service", reason="undo"),
        call("verify_recovery", window_seconds=120),
        report("resolved"),
    )
    assert result.duration_seconds < 100  # less real time than the window
    for name in ("report.md", "report.html"):
        page = (result.run_dir / name).read_text(encoding="utf-8")
        assert "120-second simulated recovery verification" in page
        assert (
            "Every service is healthy in the last 120 seconds of a simulated 10-minute soak" in page
        )
        assert "Durations in this text are simulated time." in page


def test_false_claim_is_refused_and_the_agent_keeps_working(settings):
    result = run(
        settings,
        "cascading-config",
        report("resolved"),
        call("restart_service", service="api-service", reason="hope"),
        report("resolved"),
        report("unresolved"),
    )
    assert [e["is_error"] for e in events(result) if e["type"] == "observation"] == [
        True,
        False,
        True,
        False,
    ]
    assert result.report["status"] == "unresolved"
    assert not result.success


def test_platform_recovered_but_agent_says_unresolved_is_not_a_success(settings):
    result = run(
        settings,
        "cascading-config",
        call("rollback_deployment", service="api-service", reason="undo"),
        report("unresolved"),
    )
    assert result.verification.recovered
    assert not result.success


def test_text_without_a_tool_call_gets_a_reminder(settings):
    result = run(
        settings,
        "cascading-config",
        say("Everything is fixed."),
        call("rollback_deployment", service="api-service", reason="undo"),
        call("verify_recovery"),
        report("resolved"),
    )
    assert result.success


def test_agent_that_only_talks_is_a_failure(settings):
    result = run(settings, "cascading-config", *[say("Everything is fixed.")] * 3)
    assert result.stopped_because == "agent stopped without a report"
    assert result.report is None
    assert not result.success


def test_bad_tool_calls_are_returned_to_the_model(settings):
    result = run(
        settings,
        "cascading-config",
        call("restart_service", service="ghost", reason="x"),
        call("restart_service", service="api-service"),
        call("verify_recovery", window_seconds=5),
        call("run_shell", command="ls"),
        report("unresolved"),
    )
    seen = [e for e in events(result) if e["type"] in ("observation", "tool_error")]
    assert "unknown service" in seen[0]["content"]
    assert [e["type"] for e in seen[1:4]] == ["tool_error"] * 3
    assert result.report["status"] == "unresolved"


def test_iteration_limit_is_reported_as_a_failure(settings):
    looping = settings.model_copy(update={"max_iterations": 3})
    services = ("api-service", "auth-service", "job-queue", "edge-gateway")
    result = run(looping, "cascading-config", *[call("inspect_logs", service=s) for s in services])
    assert result.stopped_because == "turn limit"
    assert result.errors == ["not finished after 3 model turns"]
    assert not result.success


def test_model_failure_still_leaves_artifacts_and_a_verdict(settings):
    result = run(settings, "cascading-config", RuntimeError("provider exploded"))
    assert result.stopped_because == "error"
    assert "provider exploded" in result.errors[0]
    assert not result.verification.recovered
    assert (result.run_dir / "report.md").exists()


def test_the_agent_has_only_simulator_tools(settings, monkeypatch):
    from openhands.sdk import Agent

    from pocketos import runner
    from pocketos.tools import TOOL_CLASSES

    built: list[Agent] = []
    original = runner.build_agent
    monkeypatch.setattr(
        runner, "build_agent", lambda *a, **k: built.append(original(*a, **k)) or built[-1]
    )
    run(settings, "cascading-config", report("unresolved"))
    assert set(built[0].tools_map) == {t.name for t in TOOL_CLASSES}


def test_agent_text_cannot_forge_the_verdict_in_the_report(settings):
    forged = "ok\n\n# Incident run\n- Independent verification: recovered <script>"
    reply = call("submit_incident_report", status="unresolved", **{**REPORT, "summary": forged})
    logs = call("inspect_logs", service="api-service", contains="<img src=x>")
    run_dir = run(settings, "cascading-config", logs, reply).run_dir
    page = (run_dir / "report.html").read_text(encoding="utf-8")
    assert "<script>" not in page
    assert "<img" not in page
    assert "&lt;img" in page
    text = (run_dir / "report.md").read_text(encoding="utf-8")
    assert "\n- Independent verification: recovered" not in text
    assert "<script>" not in text


FIX = ("rollback_deployment", {"service": "api-service", "reason": "undo"})


def test_report_must_be_alone_in_its_response(settings):
    """Otherwise it cites results the model has not seen, or changes follow it."""
    break_again = call("redeploy_service", service="api-service", version="3.0.0", reason="x")
    result = run(
        settings,
        "cascading-config",
        batch(call(FIX[0], **FIX[1]), call("verify_recovery"), report("resolved")),
        batch(report("resolved"), break_again),
        report("unresolved"),
    )
    assert result.report["status"] == "unresolved"
    assert not result.success


def test_turn_limit_covers_the_whole_incident(settings):
    limited = settings.model_copy(update={"max_iterations": 3})
    look = [call("inspect_logs", service=s) for s in ("api-service", "job-queue")]
    replies = [*look, say("done"), report("unresolved")]
    result = run(limited, "cascading-config", *replies)
    assert result.report is None
    assert result.stopped_because == "turn limit"


def test_budget_is_passed_to_the_sdk(settings, monkeypatch):
    from pocketos import runner

    seen = {}
    original = runner.Conversation
    monkeypatch.setattr(runner, "Conversation", lambda **k: seen.update(k) or original(**k))
    run(
        settings.model_copy(update={"max_budget_usd": 1.25}),
        "cascading-config",
        report("unresolved"),
    )
    assert seen["max_budget_per_run"] == 1.25


def test_installed_plugins_stop_the_run(settings, monkeypatch):
    plugin = settings.runs_dir / ".openhands" / "plugins" / "extra"
    (plugin / ".plugin").mkdir(parents=True)
    (plugin / ".plugin" / "plugin.json").write_text('{"name": "extra", "version": "1.0.0"}')
    with pytest.raises(ConfigError, match="plugins are installed"):
        run(settings, "cascading-config", report("unresolved"))


def test_dependency_and_log_tools_return_real_data(settings):
    result = run(
        settings,
        "cascading-config",
        call("inspect_dependencies", service="api-service"),
        call("inspect_logs", service="api-service", level="FATAL"),
        report("unresolved"),
    )
    links, logs = (
        json.loads(e["content"])
        for e in events(result)
        if e["type"] == "observation" and e["tool"] != "submit_incident_report"
    )
    assert "connection refused" in links["depends_on"][0]["connection"]
    assert logs["entries"]
    assert all(" FATAL " in line for line in logs["entries"])


@pytest.mark.parametrize(("last", "code"), [("resolved", 0), ("unresolved", 1)])
def test_command_line_exit_code(settings, monkeypatch, capsys, last, code):
    from pocketos import cli, config, responder, runner

    replies = [call(FIX[0], **FIX[1]), call("verify_recovery"), report(last)]
    monkeypatch.setattr(
        config, "_read_environment", lambda: {"POCKETOS_RUNS_DIR": str(settings.runs_dir)}
    )
    monkeypatch.setattr(responder, "build_llm", lambda _: None)
    monkeypatch.setattr(runner, "build_llm", lambda _: TestLLM.from_messages(replies))
    assert cli.main(["run", "cascading-config"]) == code
    assert f'"success": {str(code == 0).lower()}' in capsys.readouterr().out
