"""What docs/matrices/SCENARIOS.md states and test_scenarios.py does not prove.

Only the simulator and the operator API run here. No model takes part, so nothing in
this file says anything about the agent's ability.
"""

import json

import pytest

from pocketos.simulator.models import OperationError
from pocketos.simulator.scenarios import RANDOM, start_incident
from pocketos.simulator.topology import (
    API,
    API_URL,
    AUTH,
    BILLING,
    DB,
    DB_URL,
    GATEWAY,
    NOTIFY,
    QUEUE,
)
from pocketos.verification import verify

API_OUTAGE = {API: "down", GATEWAY: "unhealthy", BILLING: "degraded", NOTIFY: "degraded"}
# Each of these seeds draws exactly one fault, one that no named scenario contains.
WORKER_LOGIN, GATEWAY_PORT, DATABASE_PORT = (RANDOM, 8), (RANDOM, 21), (RANDOM, 31)


def statuses(ops):
    services = ops.check_service_health()["services"]
    return {s["service"]: s["status"] for s in services if s["status"] != "healthy"}


def store(service, setting, value):
    return "update_configuration", service, setting, value, "r"


def start(service):
    return "restart_service", service, "r"


def undo(service):
    return "rollback_deployment", service, "r"


@pytest.mark.parametrize(
    ("incident", "broken"),
    [
        (("cascading-config",), API_OUTAGE),
        (
            ("dependency-failure",),
            {QUEUE: "down", API: "degraded", BILLING: "unhealthy", NOTIFY: "unhealthy"},
        ),
        (("release-mismatch",), API_OUTAGE),
        (("release-missing-setting",), {NOTIFY: "down"}),
        (("masked-second-fault",), API_OUTAGE),
        (("connection-exhaustion",), {DB: "degraded", **API_OUTAGE}),
        (WORKER_LOGIN, {BILLING: "unhealthy", NOTIFY: "unhealthy"}),
        (GATEWAY_PORT, {GATEWAY: "unhealthy"}),
        (
            DATABASE_PORT,
            dict.fromkeys((AUTH, API, GATEWAY, BILLING, NOTIFY), "unhealthy"),
        ),
    ],
)
def test_initial_health_is_exactly_as_documented(incident_ops, incident, broken):
    """Every service that is not listed is healthy."""
    assert statuses(incident_ops(*incident)) == broken


@pytest.mark.parametrize(
    ("incident", "fault"),
    [
        (WORKER_LOGIN, "worker credential revoked"),
        (GATEWAY_PORT, "gateway misrouted"),
        (DATABASE_PORT, "database port moved"),
    ],
)
def test_seed_draws_only_the_fault_the_matrix_names(incident, fault):
    assert start_incident(*incident).scenario.summary == f"generated: {fault}"


NEW_WORKER_LOGIN = [store(s, "DB_CREDENTIAL_ID", "db-workers-2026b") for s in (BILLING, NOTIFY)]
MOVED_DB_URL = DB_URL.replace("5432", "5544")


@pytest.mark.parametrize(
    ("works", "incident", "steps"),
    [
        # named scenarios: tempting remedies that had no test of their own
        (False, ("dependency-failure",), [start(QUEUE)]),
        (False, ("dependency-failure",), [start(BILLING), start(NOTIFY)]),
        (False, ("release-mismatch",), [store(API, "DB_POOL_SIZE", "20"), start(API)]),
        (False, ("release-missing-setting",), [start(NOTIFY)]),
        (
            False,
            ("masked-second-fault",),
            [store(API, "TOKEN_ISSUER", "https://login.pocketos.example"), start(API)],
        ),
        (False, ("connection-exhaustion",), [start(API)]),
        (False, ("connection-exhaustion",), [start(NOTIFY), start(API)]),
        (False, ("connection-exhaustion",), [store(NOTIFY, "DB_POOL_SIZE", "10"), start(API)]),
        (False, ("connection-exhaustion",), [store(NOTIFY, "DB_POOL_SIZE", "10"), start(NOTIFY)]),
        # faults that only `random` contains
        (True, WORKER_LOGIN, [*NEW_WORKER_LOGIN, start(BILLING), start(NOTIFY)]),
        (False, WORKER_LOGIN, [*NEW_WORKER_LOGIN, start(BILLING)]),
        (False, WORKER_LOGIN, [start(BILLING), start(NOTIFY)]),
        (True, GATEWAY_PORT, [undo(GATEWAY)]),
        (True, GATEWAY_PORT, [store(GATEWAY, "UPSTREAM_URL", API_URL), start(GATEWAY)]),
        (False, GATEWAY_PORT, [start(GATEWAY)]),
        (False, GATEWAY_PORT, [store(API, "LISTEN_PORT", "8081"), start(API)]),
        (True, DATABASE_PORT, [store(DB, "LISTEN_PORT", "5432"), start(DB)]),
        (
            True,
            DATABASE_PORT,
            [
                step
                for service in (AUTH, API, BILLING, NOTIFY)
                for step in (store(service, "DATABASE_URL", MOVED_DB_URL), start(service))
            ],
        ),
        (False, DATABASE_PORT, [start(DB)]),
        (False, DATABASE_PORT, [store(API, "DATABASE_URL", MOVED_DB_URL), start(API)]),
    ],
)
def test_remedies_listed_in_the_matrix(incident_ops, works, incident, steps):
    ops = incident_ops(*incident)
    for operation, *arguments in steps:
        getattr(ops, operation)(*arguments)
    assert ops.verify_recovery()["recovered"] is works
    assert verify(ops.platform).recovered is works


@pytest.mark.parametrize(
    ("incident", "service"),
    [
        (("dependency-failure",), QUEUE),
        (("masked-second-fault",), API),
        (("masked-second-fault",), AUTH),
        (("connection-exhaustion",), NOTIFY),
        (WORKER_LOGIN, BILLING),
        (WORKER_LOGIN, NOTIFY),
        (DATABASE_PORT, DB),
    ],
)
def test_rollback_is_refused_where_the_fault_was_not_a_deployment(incident_ops, incident, service):
    ops = incident_ops(*incident)
    with pytest.raises(OperationError, match="no earlier deployment"):
        ops.rollback_deployment(service, "try")


def test_second_fault_is_absent_from_health_but_visible_before_the_first_fix(incident_ops):
    """The fault is masked in the health check only. Logs and the dependency check show it."""
    ops = incident_ops("masked-second-fault")
    assert "TOKEN_ISSUER" not in json.dumps(ops.check_service_health())
    assert "TOKEN_ISSUER mismatch" in json.dumps(ops.inspect_logs(API))
    assert "TOKEN_ISSUER mismatch" in json.dumps(ops.inspect_dependencies(API))


def test_after_a_long_outage_the_backlog_needs_a_longer_verification(incident_ops):
    ops = incident_ops("cascading-config")
    ops.platform.advance(1800)
    ops.rollback_deployment(API, "undo change")
    assert not ops.verify_recovery(120)["recovered"]
    assert ops.verify_recovery(300)["recovered"]
    assert verify(ops.platform).recovered
