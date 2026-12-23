"""The agent's plan: every rule that can refuse one, and what it does to a session."""

import copy
import json
import threading
import time

import pytest

from pocketos.plan import check_plan, open_steps, overview
from pocketos.session import IncidentSession
from pocketos.simulator.models import OperationError
from pocketos.simulator.topology import NOTIFY

REPORT = {"status": "resolved", "summary": "s", "root_causes": ["c"], "evidence": ["e"]}
RESTART = {"service": NOTIFY, "reason": "stale settings"}


def step(name, status="pending", *depends_on, result=""):
    return {
        "id": name,
        "step": f"do {name}",
        "status": status,
        "depends_on": list(depends_on),
        "result": result,
    }


def refusal(steps, previous=None):
    with pytest.raises(OperationError) as caught:
        check_plan(steps, previous)
    return str(caught.value)


# ------------------------------------------------------------------- rules


def test_a_sound_plan_is_accepted():
    plan = [
        step("a", "done", result="found it"),
        step("b", "dropped", result="not needed"),
        step("c", "in_progress", "a", "b"),
        step("d", "pending", "c"),
        step("e", "failed", "c", result="timed out"),
    ]
    check_plan(plan, None)
    check_plan(plan, plan)


@pytest.mark.parametrize(("count", "accepted"), [(0, False), (1, True), (20, True), (21, False)])
def test_a_plan_has_1_to_20_steps(count, accepted):
    plan = [step(f"s{n}") for n in range(count)]
    if accepted:
        check_plan(plan, None)
    else:
        assert f"1 to 20 steps, not {count}" in refusal(plan)


def test_ids_are_unique():
    assert "used more than once: a" in refusal([step("a"), step("b"), step("a")])


def test_dependencies_are_steps_of_the_plan():
    assert "'a' depends on unknown steps: ghost" in refusal([step("a", "pending", "ghost")])


@pytest.mark.parametrize(
    "plan",
    [
        [step("a", "pending", "a")],
        [step("a", "pending", "c"), step("b", "pending", "a"), step("c", "pending", "b")],
    ],
)
def test_dependencies_do_not_form_a_cycle(plan):
    assert "depend on each other in a circle" in refusal(plan)


def test_only_one_step_is_in_progress():
    plan = [step("a", "in_progress"), step("b", "in_progress")]
    assert "only one step can be in_progress, not 2: a, b" in refusal(plan)


@pytest.mark.parametrize("status", ["in_progress", "done"])
@pytest.mark.parametrize("before", ["pending", "in_progress", "failed"])
def test_a_step_waits_for_its_dependencies(status, before):
    plan = [step("a", before, result="r"), step("b", status, "a", result="r")]
    assert f"'b' cannot be {status} while it depends on a ({before})" in refusal(plan)


@pytest.mark.parametrize("status", ["done", "failed", "dropped"])
@pytest.mark.parametrize("result", ["", "  \n"])
def test_a_closed_step_says_what_was_observed(status, result):
    assert f"'a' is {status} but has no result" in refusal([step("a", status, result=result)])


def test_a_step_cannot_disappear():
    previous = [step("a"), step("b"), step("c")]
    text = refusal([step("b")], previous)
    assert "missing from the new plan: a, c" in text
    assert "dropped" in text
    dropped = [step(n, "dropped", result="no longer needed") for n in "ac"]
    check_plan([step("b"), *dropped], previous)


def test_all_problems_are_named_at_once():
    text = refusal([step("a", "done"), step("a"), step("b", "pending", "ghost")])
    for part in ("more than once", "no result", "unknown steps"):
        assert part in text


def test_the_overview_counts_steps_and_names_what_can_start():
    plan = [
        step("a", "done", result="r"),
        step("b", "failed", result="r"),
        step("c", "pending", "a"),
        step("d", "pending", "b"),
        step("e", "dropped", result="r"),
        step("f", "pending", "a", "e"),
    ]
    assert overview(plan) == {
        "steps": {"pending": 3, "done": 1, "failed": 1, "dropped": 1},
        "can_start": ["c", "f"],
    }
    assert open_steps(plan) == ["c", "d", "f"]


# ----------------------------------------------------------------- session


def test_a_plan_changes_nothing_on_the_platform(platform):
    session = IncidentSession(platform)
    session.execute("verify_recovery", {})
    before = copy.deepcopy(vars(platform))
    session.update_plan([step("a", "done", result="r")])
    assert vars(platform) == before
    assert session.submit_report(REPORT) is None  # the verification still counts


def test_a_plan_is_audited_but_is_no_platform_operation(platform, tmp_path):
    path = tmp_path / "audit.jsonl"
    session = IncidentSession(platform, path)
    session.execute("inspect_service", {"service": NOTIFY})
    plan = [step("a")]
    session.update_plan(plan)
    with pytest.raises(OperationError):
        session.update_plan([step("b")])
    assert session.plan == plan  # a refused plan does not replace the last good one
    entries = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    assert [e["operation"] for e in entries] == ["inspect_service", "update_plan", "update_plan"]
    assert [e["outcome"] for e in entries] == ["ok", "ok", "refused"]
    assert not any(e["changes_state"] for e in entries)
    assert entries[1]["simulated_time"] == entries[0]["simulated_time"]
    assert entries[1]["arguments"] == {"steps": plan}
    assert "missing" in entries[2]["result"]["error"]
    assert session.operation_count == 1


@pytest.mark.parametrize("status", ["pending", "in_progress"])
def test_resolved_is_refused_while_the_plan_has_open_steps(platform, status):
    session = IncidentSession(platform)
    session.execute("verify_recovery", {})
    session.update_plan([step("a", status), step("b", "done", result="r")])
    text = session.submit_report(REPORT)
    assert "these plan steps are open: ['a']. Finish, fail or drop them first" in text
    session.update_plan([step("a", "failed", result="r"), step("b", "done", result="r")])
    assert session.submit_report(REPORT) is None


def test_open_steps_do_not_block_an_unresolved_report(platform):
    session = IncidentSession(platform)
    session.update_plan([step("a")])
    assert session.submit_report(REPORT | {"status": "unresolved"}) is None
    with pytest.raises(OperationError, match="run is over"):
        session.update_plan([step("a")])


# ---------------------------------------------------------------- approval


def approving(platform, *answers, **options):
    """A session whose operator gives these answers, and what the operator was shown."""
    asked, left = [], list(answers)

    def approve(operation, arguments):
        asked.append((operation, arguments))
        return left.pop(0)

    return IncidentSession(platform, approve=approve, **options), asked


def test_only_changes_are_put_to_the_operator(platform):
    session, asked = approving(platform, None)
    session.execute("inspect_service", {"service": NOTIFY})
    session.execute("verify_recovery", {})
    session.update_plan([step("a")])
    assert asked == []
    session.execute("restart_service", RESTART)
    assert asked == [("restart_service", RESTART)]
    assert session.audit[-1]["outcome"] == "ok"


@pytest.mark.parametrize(
    ("operation", "extra"),
    [
        ("update_configuration", {"setting": "DB_POOL_SIZE", "value": "10"}),
        ("restart_service", {}),
        ("redeploy_service", {}),
        ("rollback_deployment", {}),
    ],
)
@pytest.mark.parametrize(("typed", "shown"), [("", ""), ("not now", ": not now")])
def test_a_refused_change_does_nothing(platform, operation, extra, typed, shown):
    session, _ = approving(platform, typed)
    session.execute("verify_recovery", {})
    before = copy.deepcopy(vars(platform))
    with pytest.raises(OperationError) as caught:
        session.execute(operation, RESTART | extra)
    assert str(caught.value) == f"the operator did not approve this change{shown}"
    assert vars(platform) == before
    entry = session.audit[-1]
    assert (entry["outcome"], entry["changes_state"]) == ("refused", True)
    assert entry["result"] == {"error": str(caught.value)}
    assert session.submit_report(REPORT) is None  # nothing changed since the verification


def test_a_broken_prompt_refuses(platform):
    def approve(operation, arguments):
        raise RuntimeError("lost the console")

    session = IncidentSession(platform, approve=approve)
    with pytest.raises(OperationError, match="did not approve"):
        session.execute("restart_service", RESTART)


def test_the_operator_never_sees_a_key(platform):
    session, asked = approving(platform, None, redact=lambda t: t.replace("my-key", "[redacted]"))
    session.execute("restart_service", RESTART | {"reason": "use my-key"})
    assert asked[0][1]["reason"] == "use [redacted]"


def test_waiting_for_the_operator_is_not_tool_time(platform):
    session = IncidentSession(platform, tool_timeout=0.3, approve=lambda *_: time.sleep(0.6))
    session.execute("restart_service", RESTART)
    assert session.audit[-1]["outcome"] == "ok"


def test_a_stopped_run_does_not_wait_for_the_operator(platform):
    asked, answer, errors = threading.Event(), threading.Event(), []

    def approve(operation, arguments):
        asked.set()
        answer.wait(20)

    session = IncidentSession(platform, approve=approve)

    def work():
        try:
            session.execute("restart_service", RESTART)
        except OperationError as error:
            errors.append(str(error))

    worker = threading.Thread(target=work)
    worker.start()
    assert asked.wait(5)
    began = time.monotonic()
    session.close()
    worker.join(5)
    assert time.monotonic() - began < 5
    assert errors == ["the incident run is over"]
    answer.set()  # a late "yes" must not start anything
    time.sleep(0.2)
    assert session.audit == []
