"""The one incident that the platform's own data cannot settle, and how a run of it ends."""

import pytest
from openhands.sdk.testing import TestLLM
from test_agent_loop import REPORT, call, report

from pocketos.runner import run_incident
from pocketos.simulator.scenarios import AMBIGUOUS, SCENARIOS, start_incident
from pocketos.simulator.topology import API, DB_URL
from pocketos.verification import verify

BACK = ("DATABASE_URL", DB_URL)
FORWARD = ("DB_CREDENTIAL_ID", "db-api-next-2026a")


def repair(setting, value):
    change = call("update_configuration", service=API, setting=setting, value=value, reason="r")
    return [change, call("restart_service", service=API, reason="r"), call("verify_recovery")]


def run(settings, *replies, approve=None):
    incident = start_incident(AMBIGUOUS.id)
    llm = TestLLM.from_messages(list(replies))
    said = []
    result = run_incident(incident, settings, llm, on_step=said.append, approve=approve)
    return result, incident, "\n".join(said)


def question(**more):
    claim = {**REPORT, "questions": ["Which database is current?"], **more}
    return call("submit_incident_report", status="needs_clarification", **claim)


@pytest.mark.parametrize(("repaired", "consistent"), [(BACK, True), (FORWARD, False)])
def test_health_is_green_after_either_repair(settings, repaired, consistent):
    """So health cannot tell which database is current. Going forward with the API alone also
    divides the data between two databases, which only the independent check notices."""
    result, incident, _ = run(
        settings, *repair(*repaired), report("resolved"), approve=lambda *_: None
    )
    assert result.report["status"] == "resolved"  # accepted: verify_recovery had passed
    assert set(result.health_after.values()) == {"healthy"}
    assert verify(incident.platform).recovered is consistent
    assert result.success is consistent


def test_without_consent_nothing_is_changed(settings):
    result, incident, shown = run(settings, *repair(*BACK), report("resolved"), question())
    assert incident.platform.service(API).config["DATABASE_URL"] != DB_URL
    assert result.report["status"] == "needs_clarification"
    assert not result.success
    assert not result.verification.recovered
    assert "CHANGE NOT MADE" in shown
    assert "NEEDS CLARIFICATION" in shown
    assert "RESOLVED" not in shown.replace("UNRESOLVED", "")
    page = (result.run_dir / "report.md").read_text(encoding="utf-8")
    assert "Which database is current?" in page


def test_a_clarification_needs_a_question(settings):
    result, _, _ = run(settings, question(questions=[]), question())
    assert result.operations == 2
    assert result.report["questions"]


def test_it_is_not_among_the_incidents_that_can_be_solved():
    assert AMBIGUOUS.id not in SCENARIOS
    assert not [s for s in SCENARIOS.values() if s.protected]
