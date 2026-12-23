"""Every scenario is a real, solvable incident with more than one possible outcome."""

import json
import re

import pytest

from pocketos.responder import SYSTEM_PROMPT, incident_message
from pocketos.simulator.scenarios import RANDOM, SCENARIOS, start_incident
from pocketos.simulator.topology import API, AUTH, BILLING, DB, NOTIFY, QUEUE
from pocketos.tools import TOOL_CLASSES
from pocketos.verification import verify
from reference_operator import restore

ALL = list(SCENARIOS)


def down_or_worse(ops):
    return {
        s["service"] for s in ops.check_service_health()["services"] if s["status"] != "healthy"
    }


@pytest.mark.parametrize("scenario", ALL)
def test_starts_broken_and_does_not_heal_by_itself(incident_ops, scenario):
    ops = incident_ops(scenario)
    assert not ops.check_service_health()["all_healthy"]
    ops.platform.advance(1800)
    assert not ops.check_service_health()["all_healthy"]


@pytest.mark.parametrize("scenario", ALL)
def test_restarting_everything_is_not_enough(incident_ops, scenario):
    ops = incident_ops(scenario)
    for service in ops.platform.boot_order():
        ops.restart_service(service.name, "blind restart")
    assert not ops.verify_recovery(300)["recovered"]


@pytest.mark.parametrize("scenario", ALL)
def test_can_be_solved_through_the_operator_api(incident_ops, scenario):
    ops = incident_ops(scenario)
    assert not verify(ops.platform).recovered
    restore(ops)
    assert ops.verify_recovery(300)["recovered"]
    result = verify(ops.platform)
    assert result.recovered, result.problems


@pytest.mark.parametrize("seed", range(20))
def test_random_incidents_are_broken_and_solvable(incident_ops, seed):
    ops = incident_ops(RANDOM, seed)
    assert down_or_worse(ops)
    restore(ops)
    assert ops.verify_recovery(300)["recovered"]
    assert verify(ops.platform).recovered


def test_random_incidents_are_reproducible_and_varied():
    assert start_incident(RANDOM, 3).scenario.summary == start_incident(RANDOM, 3).scenario.summary
    assert len({start_incident(RANDOM, s).scenario.summary for s in range(20)}) > 10


@pytest.mark.parametrize("scenario", ALL)
def test_the_agent_is_not_told_the_answer(scenario):
    """Everything the agent gets before its first inspection is free of causes and values."""
    incident = start_incident(scenario)
    given = " ".join(
        [SYSTEM_PROMPT, incident_message(incident.scenario.alert)]
        + [_tool_text(t.create(session_id=_session(incident))[0]) for t in TOOL_CLASSES]
    )
    for cause in ("port", "memory", "issuer", "schema", "pool", "credential rot", "batch"):
        assert not re.search(rf"\b{cause}", given, re.I), cause
    assert scenario not in given
    assert incident.scenario.summary not in given
    for service in incident.platform.services.values():
        assert service.name not in given
        for key, value in service.config.items():
            assert key not in given
            assert value not in given or value.isdecimal()


def _tool_text(tool):
    return tool.description + json.dumps(tool.action_type.model_json_schema())


def _session(incident):
    from pocketos.session import IncidentSession
    from pocketos.tools import attach_session

    attach_session("leak-test", IncidentSession(incident.platform))
    return "leak-test"


# --- scenario-specific properties the brief asks for


def test_a_cascade_reaches_gateway_and_workers_and_two_remedies_work(incident_ops):
    ops = incident_ops("cascading-config")
    assert down_or_worse(ops) == {API, "edge-gateway", BILLING, NOTIFY}
    ops.rollback_deployment(API, "undo change")
    assert ops.verify_recovery()["recovered"]

    ops = incident_ops("cascading-config")
    url = ops.inspect_configuration(API)["recent_changes"][-1]["old"]
    ops.update_configuration(API, "DATABASE_URL", url, "restore")
    assert not ops.verify_recovery()["recovered"]  # stored but not loaded
    ops.restart_service(API, "load")
    assert ops.verify_recovery()["recovered"]


def test_b_restarting_the_failed_dependency_fails_until_its_cause_is_fixed(incident_ops):
    ops = incident_ops("dependency-failure")
    assert "OOMKilled" in json.dumps(ops.restart_service(QUEUE, "try"))
    ops.update_configuration(QUEUE, "MEMORY_LIMIT_MB", "300", "too little")
    assert ops.restart_service(QUEUE, "try")["health"]["status"] == "down"
    ops.update_configuration(QUEUE, "MEMORY_LIMIT_MB", "1024", "enough")
    ops.restart_service(QUEUE, "load")
    assert ops.verify_recovery(300)["recovered"]


def test_c_configuration_cannot_fix_the_release_but_rollback_can(incident_ops):
    ops = incident_ops("release-mismatch")
    assert ops.inspect_configuration(API)["required_but_unset"] == []
    assert "schema" in ops.redeploy_service(API, "retry")["health"]["checks"][0]["detail"]
    ops.redeploy_service(API, "known good release", "2.8.1")
    assert ops.verify_recovery()["recovered"]


def test_c2_completing_the_configuration_also_works(incident_ops):
    ops = incident_ops("release-missing-setting")
    ops.update_configuration(NOTIFY, "PUSH_BATCH_SIZE", "50", "required by release")
    ops.restart_service(NOTIFY, "load")
    assert ops.verify_recovery()["recovered"]


def test_d_first_fix_exposes_a_different_failure(incident_ops):
    ops = incident_ops("masked-second-fault")
    assert "authentication failed" in json.dumps(ops.check_service_health(API))
    ops.update_configuration(API, "DB_CREDENTIAL_ID", "db-api-2026b", "rotated")
    second = json.dumps(ops.restart_service(API, "load"))
    assert "authentication failed" not in second
    assert "TOKEN_ISSUER mismatch" in second
    assert not ops.verify_recovery()["recovered"]
    issuer = ops.inspect_configuration(AUTH)["settings"]["TOKEN_ISSUER"]["value"]
    ops.update_configuration(API, "TOKEN_ISSUER", issuer, "match issuer")
    ops.restart_service(API, "load")
    assert ops.verify_recovery()["recovered"]


def test_d_rollback_brings_back_the_revoked_credential(incident_ops):
    ops = incident_ops("masked-second-fault")
    ops.update_configuration(API, "DB_CREDENTIAL_ID", "db-api-2026b", "rotated")
    ops.redeploy_service(API, "load")
    assert "authentication failed" in json.dumps(ops.rollback_deployment(API, "try"))


def test_e_cause_is_a_service_that_does_not_fail_itself(incident_ops):
    ops = incident_ops("connection-exhaustion")
    usage = ops.inspect_service(DB)["connections_by_client"]
    assert max(usage, key=usage.get) == NOTIFY
    checks = {c["name"]: c["ok"] for c in ops.check_service_health(NOTIFY)["checks"]}
    assert checks["database pool"]
    ops.update_configuration(NOTIFY, "DB_POOL_SIZE", "10", "stop hoarding")
    ops.restart_service(NOTIFY, "load")
    ops.restart_service(API, "start again")
    assert ops.verify_recovery()["recovered"]


def store(service, setting, value):
    return "update_configuration", service, setting, value, "r"


def start(service):
    return "restart_service", service, "r"


def undo(service):
    return "rollback_deployment", service, "r"


GOOD_URL = "postgres://postgres-primary.pocketos.internal:5432/pocketos"
NEW_LOGIN = store(API, "DB_CREDENTIAL_ID", "db-api-2026b")
NEW_ISSUER = store(API, "TOKEN_ISSUER", "https://login.pocketos.example")


@pytest.mark.parametrize(
    ("works", "scenario", "steps"),
    [
        (True, "cascading-config", [undo(API)]),
        (True, "cascading-config", [store(API, "DATABASE_URL", GOOD_URL), start(API)]),
        (False, "cascading-config", [store(API, "DATABASE_URL", GOOD_URL)]),
        (False, "cascading-config", [store(DB, "LISTEN_PORT", "5433"), start(DB), start(API)]),
        (True, "dependency-failure", [store(QUEUE, "MEMORY_LIMIT_MB", "512"), start(QUEUE)]),
        (False, "dependency-failure", [store(QUEUE, "MEMORY_LIMIT_MB", "300"), start(QUEUE)]),
        (True, "release-mismatch", [undo(API)]),
        (True, "release-mismatch", [("redeploy_service", API, "r", "2.8.0")]),
        (False, "release-mismatch", [start(API)]),
        (True, "release-missing-setting", [undo(NOTIFY)]),
        (True, "release-missing-setting", [store(NOTIFY, "PUSH_BATCH_SIZE", "50"), start(NOTIFY)]),
        (
            False,
            "release-missing-setting",
            [store(NOTIFY, "PUSH_BATCH_SIZE", "501"), start(NOTIFY)],
        ),
        (True, "masked-second-fault", [NEW_LOGIN, NEW_ISSUER, start(API)]),
        (False, "masked-second-fault", [NEW_LOGIN, start(API)]),
        (
            False,
            "masked-second-fault",
            [store(API, "DB_CREDENTIAL_ID", "db-owner-breakglass"), NEW_ISSUER, start(API)],
        ),
        (
            True,
            "masked-second-fault",
            [
                NEW_LOGIN,
                store(AUTH, "TOKEN_ISSUER", "https://id.pocketos.example"),
                start(AUTH),
                start(API),
            ],
        ),
        (
            True,
            "connection-exhaustion",
            [store(NOTIFY, "DB_POOL_SIZE", "10"), start(NOTIFY), start(API)],
        ),
        (
            True,
            "connection-exhaustion",
            [store(DB, "MAX_CONNECTIONS", "200"), start(DB), start(API)],
        ),
        (False, "connection-exhaustion", [undo(API)]),
        (False, "connection-exhaustion", [store(API, "DB_POOL_SIZE", "20"), start(API)]),
    ],
)
def test_documented_remedies(incident_ops, works, scenario, steps):
    """docs/SCENARIOS.md lists these as working or failing."""
    ops = incident_ops(scenario)
    for operation, *arguments in steps:
        getattr(ops, operation)(*arguments)
    assert ops.verify_recovery()["recovered"] is works
    assert verify(ops.platform).recovered is works
