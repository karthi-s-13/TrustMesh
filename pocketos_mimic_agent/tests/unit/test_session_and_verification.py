"""Audit trail, the 'resolved' gate, and the independent verdict."""

import json

import pytest

from pocketos.session import IncidentSession
from pocketos.simulator.models import OperationError
from pocketos.simulator.scenarios import start_incident
from pocketos.simulator.topology import API, AUTH, NOTIFY, QUEUE
from pocketos.verification import _transaction_problems, verify

REPORT = {"status": "resolved", "summary": "s", "root_causes": ["c"], "evidence": ["e"]}


def change(session, service, key, value, restart=True):
    arguments = {"service": service, "setting": key, "value": value, "reason": "test"}
    session.execute("update_configuration", arguments)
    if restart:
        session.execute("restart_service", {"service": service, "reason": "test"})


def test_resolved_needs_a_passing_verification_after_the_last_change(platform):
    session = IncidentSession(platform)
    assert "no passing verify_recovery" in session.submit_report(REPORT)
    session.execute("verify_recovery", {})
    session.execute("restart_service", {"service": NOTIFY, "reason": "test"})
    assert "no passing verify_recovery" in session.submit_report(REPORT)
    session.execute("verify_recovery", {})
    assert session.submit_report(REPORT) is None
    assert session.report == REPORT


def test_resolved_is_refused_while_anything_is_unhealthy():
    session = IncidentSession(start_incident("cascading-config").platform)
    assert not session.execute("verify_recovery", {})["recovered"]
    assert "not healthy" in session.submit_report(REPORT)
    assert session.report is None
    assert session.submit_report(REPORT | {"status": "unresolved"}) is None


def test_refused_change_does_not_void_a_verification(platform):
    session = IncidentSession(platform)
    session.execute("verify_recovery", {})
    with pytest.raises(OperationError):
        session.execute("restart_service", {"service": "ghost", "reason": "x"})
    assert session.submit_report(REPORT) is None


def test_audit_records_every_operation_with_its_real_effect(platform, tmp_path):
    path = tmp_path / "audit.jsonl"
    session = IncidentSession(platform, path)
    session.execute("inspect_service", {"service": API})
    change(session, API, "DATABASE_URL", "postgres://nowhere.example:5432/x")
    with pytest.raises(OperationError):
        session.execute("inspect_service", {"service": "ghost"})
    entries = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    assert [e["operation"] for e in entries] == [
        "inspect_service",
        "update_configuration",
        "restart_service",
        "inspect_service",
    ]
    assert [e["changes_state"] for e in entries] == [False, True, True, False]
    assert [e["outcome"] for e in entries] == ["ok", "ok", "ok", "refused"]
    assert entries[1]["health_changes"] == {}
    assert entries[2]["health_changes"][API] == {"before": "healthy", "after": "down"}
    assert entries == session.audit


def test_verification_passes_on_a_healthy_platform_and_does_not_touch_it(platform):
    before = platform.now, {n: s.process.started_at for n, s in platform.services.items()}
    assert verify(platform).recovered
    assert before == (
        platform.now,
        {n: s.process.started_at for n, s in platform.services.items()},
    )


def test_verification_catches_settings_that_would_break_the_next_restart(platform):
    session = IncidentSession(platform)
    change(session, API, "DATABASE_URL", "postgres://nowhere.example:5432/x", restart=False)
    assert session.execute("verify_recovery", {})["recovered"]
    result = verify(platform)
    assert result.stable
    assert not result.durable
    assert not result.recovered


def test_verification_catches_a_failure_that_has_not_happened_yet(platform):
    """Healthy now, but consumers are gone and the queue will run out of memory."""
    session = IncidentSession(platform)
    for worker in ("billing-worker", NOTIFY):
        change(session, worker, "QUEUE_URL", "amqp://job-queue.pocketos.internal:1/jobs")
    result = verify(platform)
    assert not result.stable
    assert any("not consumed" in p for p in result.problems)


def test_transaction_probe_does_not_rely_on_reported_health(platform, monkeypatch):
    session = IncidentSession(platform)
    change(session, AUTH, "TOKEN_ISSUER", "https://other.example")
    monkeypatch.setattr("pocketos.verification._unhealthy", lambda platform: [])
    result = verify(platform)
    assert result.stable
    assert not result.transaction
    assert any("rejects tokens" in p for p in result.problems)


def test_queue_depth_is_restored_state_not_reset_by_restart(platform):
    platform.service(QUEUE).data["depth"] = 5000
    IncidentSession(platform).execute("restart_service", {"service": QUEUE, "reason": "x"})
    assert platform.service(QUEUE).data["depth"] > 4000


@pytest.mark.parametrize(
    ("service", "key", "value"),
    [
        ("edge-gateway", "UPSTREAM_URL", "http://api-service.pocketos.internal:80800"),
        ("edge-gateway", "UPSTREAM_URL", "http://[api"),
        ("edge-gateway", "LISTEN_PORT", "8443"),
        ("api-service", "QUEUE_URL", "amqp://job-queue.pocketos.internal:x/jobs"),
        (NOTIFY, "API_URL", "http://api-service.pocketos.internal:99999"),
    ],
)
def test_transaction_probe_fails_cleanly_on_bad_addresses(
    platform, monkeypatch, service, key, value
):
    change(IncidentSession(platform), service, key, value)
    monkeypatch.setattr("pocketos.verification._unhealthy", lambda platform: [])
    result = verify(platform)
    assert not result.transaction


@pytest.mark.parametrize(
    ("operation", "arguments"),
    [
        ("update_configuration", {"setting": "DB_POOL_SIZE", "value": "10"}),
        ("restart_service", {}),
        ("redeploy_service", {}),
        ("rollback_deployment", {}),
    ],
)
def test_every_kind_of_change_voids_a_verification(platform, operation, arguments):
    session = IncidentSession(platform)
    session.execute("redeploy_service", {"service": NOTIFY, "reason": "test"})
    assert session.execute("verify_recovery", {})["recovered"]
    session.execute(operation, {"service": NOTIFY, "reason": "test", **arguments})
    assert "no passing verify_recovery" in session.submit_report(REPORT)


def test_nothing_runs_after_an_accepted_report(platform):
    session = IncidentSession(platform)
    assert session.submit_report(REPORT | {"status": "unresolved"}) is None
    with pytest.raises(OperationError, match="run is over"):
        session.execute("restart_service", {"service": NOTIFY, "reason": "test"})
    assert "already accepted" in session.submit_report(REPORT)
    assert session.report["status"] == "unresolved"


def test_partial_recovery_needs_an_improvement():
    session = IncidentSession(start_incident("masked-second-fault").platform)
    partial = REPORT | {"status": "partially_resolved"}
    assert "no service is healthier" in session.submit_report(partial)


def test_resolved_needs_content(platform):
    session = IncidentSession(platform)
    session.execute("verify_recovery", {})
    assert "empty fields: ['evidence']" in session.submit_report(REPORT | {"evidence": []})


@pytest.mark.parametrize(
    ("service", "key", "value"),
    [
        ("edge-gateway", "UPSTREAM_URL", "http://auth-service.pocketos.internal:9000"),
        ("api-service", "QUEUE_URL", "amqp://job-queue.pocketos.internal:1/jobs"),
        (NOTIFY, "DB_CREDENTIAL_ID", "db-api-2026a"),
    ],
)
def test_transaction_probe_checks_every_hop_and_login(platform, service, key, value):
    """Set directly on the process: the probe must not depend on boot or health checks."""
    platform.services[service].process.config[key] = value
    assert any(service in p for p in _transaction_problems(platform))


def test_a_key_in_tool_arguments_is_not_logged(platform, caplog):
    caplog.set_level("INFO")
    session = IncidentSession(
        platform, redact=lambda text: text.replace("secret-key", "[redacted]")
    )
    session.execute("restart_service", {"service": NOTIFY, "reason": "secret-key"})
    assert "[redacted]" in caplog.text
    assert "secret-key" not in caplog.text
