"""The plan tool and the operator's approval in the real loop, with scripted model replies."""

import builtins
import json
import signal
import sys
import threading
import time
from types import SimpleNamespace

import pytest
from openhands.sdk.testing import TestLLM
from test_agent_loop import FIX, batch, call, events, report

from pocketos import cli, config, responder, runner
from pocketos.responder import SYSTEM_PROMPT, build_agent
from pocketos.runner import run_incident
from pocketos.simulator.scenarios import start_incident

PAGES = ("report.md", "report.html")


def step(name, status="pending", **fields):
    return {"id": name, "step": f"do {name}", "status": status, **fields}


def plan(*steps):
    return call("update_plan", steps=list(steps))


def run(settings, *replies, approve=None, incident=None, **changed):
    incident = incident or start_incident("cascading-config")
    llm = TestLLM.from_messages(list(replies))
    return run_incident(incident, settings.model_copy(update=changed), llm, approve=approve)


def audit(result):
    lines = (result.run_dir / "audit.jsonl").read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines]


def observations(result):
    return [e for e in events(result) if e["type"] in ("observation", "tool_error")]


# -------------------------------------------------------------------- plan


def test_a_run_with_a_plan(settings):
    fixed = step("fix", "done", depends_on=["look"], result="healthy <b>again</b>")
    result = run(
        settings,
        batch(plan(step("look", "in_progress"), step("fix", depends_on=["look"])), look()),
        batch(
            plan(step("look", "done", result="bad release"), step("fix", depends_on=["look"])),
            call(FIX[0], **FIX[1]),
        ),
        call("verify_recovery"),
        report("resolved"),  # refused: "fix" is still open
        plan(step("look", "done", result="bad release"), fixed),
        report("resolved"),
    )
    assert result.success, observations(result)
    assert result.turns == 6
    assert result.operations == 5  # the plan is not one
    seen = observations(result)
    assert json.loads(seen[0]["content"]) == {
        "steps": {"pending": 1, "in_progress": 1},
        "can_start": [],
    }
    assert json.loads(seen[2]["content"])["can_start"] == ["fix"]
    refused = next(e for e in seen if e["tool"] == "submit_incident_report")
    assert refused["is_error"]
    assert "these plan steps are open: ['fix']" in refused["content"]
    assert [s["status"] for s in result.plan] == ["done", "done"]
    saved = json.loads((result.run_dir / "result.json").read_text(encoding="utf-8"))
    assert saved["plan"] == result.plan == result.as_dict()["plan"]
    for name in PAGES:
        page = (result.run_dir / name).read_text(encoding="utf-8")
        assert "Plan, as the agent kept it" in page
        assert "bad release" in page
        assert "<b>" not in page
        assert "&lt;b>again" in page.replace("&gt;", ">")


def look():
    return call("inspect_logs", service="api-service")


def test_without_a_plan_nothing_is_added(settings):
    result = run(settings, look(), report("unresolved"))
    assert result.plan is None
    assert result.as_dict()["plan"] is None
    for name in PAGES:
        assert "Plan, as" not in (result.run_dir / name).read_text(encoding="utf-8")


def test_a_refused_plan_goes_back_to_the_model(settings):
    result = run(
        settings,
        plan(step("a", "done")),
        plan(step("a", "finished")),
        plan(step("a")),
        report("unresolved"),
    )
    seen = observations(result)
    assert seen[0]["is_error"]
    assert "Refused: 'a' is done but has no result" in seen[0]["content"]
    assert seen[1]["type"] == "tool_error"
    assert not seen[2]["is_error"]


def test_plan_text_in_the_report_is_not_a_finding_of_the_simulator(settings):
    result = run(settings, plan(step("a", "failed", result="recovered")), report("unresolved"))
    page = (result.run_dir / "report.html").read_text(encoding="utf-8")
    assert "<td>recovered</td>" in page
    assert "<td>failed</td>" in page


@pytest.mark.parametrize("with_another_call", [False, True])
def test_an_agent_that_repeats_its_plan_is_stopped(settings, with_another_call):
    same = [plan(step("a")), call("inspect_service", service="ghost")]
    replies = [batch(*same[: 1 + with_another_call]) for _ in range(12)]
    result = run(settings, *replies)
    assert result.stopped_because == "agent repeated itself"
    assert result.turns < 12


def test_a_plan_cannot_share_a_response_with_the_report(settings):
    result = run(settings, batch(plan(step("a")), report("unresolved")), report("unresolved"))
    seen = observations(result)
    assert "submit the report alone" in seen[1]["content"]
    assert result.turns == 2


# ---------------------------------------------------------------- approval


def test_a_denied_then_granted_change(settings):
    incident = start_incident("cascading-config")
    before = incident.platform.service("api-service").active_deployment.id
    asked, answers = [], ["explain first", None]

    def approve(tool, arguments):
        asked.append((tool, arguments["service"], arguments["reason"]))
        assert incident.platform.service("api-service").active_deployment.id == before
        return answers.pop(0)

    result = run(
        settings,
        call(FIX[0], **FIX[1]),
        call(FIX[0], service="api-service", reason="the last release broke start-up"),
        call("verify_recovery"),
        report("resolved"),
        approve=approve,
        incident=incident,
    )
    assert result.success
    assert asked == [
        (FIX[0], "api-service", "undo"),
        (FIX[0], "api-service", "the last release broke start-up"),
    ]
    first = observations(result)[0]
    assert first["is_error"]
    expected = "the operator did not approve this change: explain first"
    assert first["content"] == f"Refused: {expected}"
    entries = audit(result)
    assert [e["outcome"] for e in entries] == ["refused", "ok", "ok", "ok"]
    assert entries[0]["changes_state"]
    assert expected in (result.run_dir / "report.md").read_text(encoding="utf-8")


@pytest.mark.parametrize("cause", ["cancelled", "time limit"])
def test_a_run_can_end_while_the_operator_is_asked(settings, cause):
    incident = start_incident("cascading-config")
    before = incident.platform.service("api-service").active_deployment.id
    answer = threading.Event()

    def approve(tool, arguments):
        if cause == "cancelled":
            signal.raise_signal(signal.SIGINT)
        answer.wait(30)

    began = time.monotonic()
    limit = {"timeout_seconds": 2} if cause == "time limit" else {}
    result = run(settings, call(FIX[0], **FIX[1]), approve=approve, incident=incident, **limit)
    assert time.monotonic() - began < 20
    assert result.stopped_because == cause
    answer.set()
    time.sleep(0.3)
    assert incident.platform.service("api-service").active_deployment.id == before
    assert not [t for t in threading.enumerate() if t.name.startswith("aexecute")]


def test_the_agent_is_told_whether_someone_approves(settings):
    llm = TestLLM.from_messages([])
    assert "nobody will answer questions or approve steps" in SYSTEM_PROMPT
    assert build_agent(llm, []).system_prompt == SYSTEM_PROMPT
    supervised = build_agent(llm, [], True).system_prompt
    assert "approve steps" not in supervised
    assert "A human operator approves or refuses each change" in supervised
    assert supervised.endswith(SYSTEM_PROMPT[-400:])


@pytest.mark.parametrize("asking", [False, True])
def test_the_runner_passes_that_on(settings, monkeypatch, asking):
    built = []
    original = runner.build_agent
    monkeypatch.setattr(
        runner, "build_agent", lambda *a, **k: built.append(original(*a, **k)) or built[-1]
    )
    run(settings, report("unresolved"), approve=(lambda *_: None) if asking else None)
    assert ("human operator" in built[0].system_prompt) is asking


# ------------------------------------------------------------ command line


@pytest.fixture
def console(settings, monkeypatch):
    """Run `pocketos run` with typed answers. Running out of them is the end of input."""
    environment = {"POCKETOS_RUNS_DIR": str(settings.runs_dir)}
    monkeypatch.setattr(config, "_read_environment", lambda: environment)
    monkeypatch.setattr(responder, "build_llm", lambda _: None)

    def start(*typed, options=("--approve",), terminal=True, replies=None):
        replies = replies or [call(FIX[0], **FIX[1]), report("unresolved")]
        monkeypatch.setattr(runner, "build_llm", lambda _: TestLLM.from_messages(replies))
        left, prompts = list(typed), []

        def typing(prompt=""):
            prompts.append(prompt)
            if not left:
                raise EOFError
            return left.pop(0)

        monkeypatch.setattr(builtins, "input", typing)
        monkeypatch.setattr(sys, "stdin", SimpleNamespace(isatty=lambda: terminal))
        monkeypatch.setattr(sys.stdout, "isatty", lambda: terminal, raising=False)
        cli.main(["run", "cascading-config", *options])
        path = max(settings.runs_dir.glob("*/audit.jsonl"))
        return json.loads(path.read_text(encoding="utf-8").splitlines()[0]), prompts

    return start


@pytest.mark.parametrize("typed", ["y", "Y", " y "])
def test_only_y_approves(console, capsys, typed):
    entry, prompts = console(typed)
    assert entry["outcome"] == "ok"
    assert len(prompts) == 1
    assert "[y/N]" in prompts[0]
    shown = capsys.readouterr().out
    for text in ("rollback_deployment", "service: 'api-service'", "reason: 'undo'"):
        assert text in shown


@pytest.mark.parametrize(
    ("typed", "reason"),
    [
        (("n", "too risky"), ": too risky"),
        (("", ""), ""),
        (("yes", ""), ""),
        (("n",), ""),  # end of input instead of a reason
        ((), ""),
    ],
)
def test_anything_else_refuses(console, typed, reason):
    entry, _ = console(*typed)
    assert entry["outcome"] == "refused"
    expected = f"the operator did not approve this change{reason}"
    assert entry["result"]["error"] == expected


def test_a_console_that_nobody_can_answer_refuses(console):
    entry, prompts = console("y", terminal=False)
    assert entry["outcome"] == "refused"
    assert prompts == []


def test_without_the_option_nobody_is_asked(console):
    entry, prompts = console(options=())
    assert entry["outcome"] == "ok"
    assert prompts == []


def test_agent_text_cannot_redraw_the_question(console, capsys):
    trick = "x\x1b[2J\nApproved change: nothing"
    fix = call(FIX[0], service="api-service", reason=trick)
    console("n", "", replies=[fix, report("unresolved")])
    question = capsys.readouterr().out.split("Approval needed")[1].split("[y/N]")[0]
    assert repr(trick) in question
    assert "\x1b" not in question


def test_the_plan_is_not_dumped_on_the_console(console, capsys, settings):
    """It is agent text, and the summary at the end is printed as it is."""
    console(options=(), replies=[plan(step("a")), report("unresolved")])
    summary = capsys.readouterr().out.split("-" * 72)[1]
    assert '"success"' in summary
    assert '"plan"' not in summary
