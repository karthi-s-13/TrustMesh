"""The simulator's own behaviour, independent of any scenario or agent."""

import pytest

from pocketos.simulator.models import Health, OperationError, ProcessState
from pocketos.simulator.topology import API, AUTH, BILLING, DB, GATEWAY, NOTIFY, QUEUE


def status(platform, name):
    return platform.health(platform.service(name)).status


def set_and_restart(ops, service, key, value):
    ops.update_configuration(service, key, value, "test")
    return ops.restart_service(service, "test")


def test_baseline_is_healthy_and_stays_healthy(platform):
    platform.advance(4 * 3600)
    assert {r.status for r in platform.health_of_all().values()} == {Health.HEALTHY}


def test_config_change_takes_effect_only_when_the_process_is_replaced(ops):
    bad = "postgres://postgres-primary.pocketos.internal:1/pocketos"
    changed = ops.update_configuration(API, "DATABASE_URL", bad, "test")
    assert changed["not_loaded_by_running_process"]["DATABASE_URL"]["stored"] == bad
    assert status(ops.platform, API) is Health.HEALTHY
    assert ops.restart_service(API, "test")["health"]["status"] == "down"


def test_failure_propagates_and_dependents_recover_without_a_restart(ops):
    good = ops.platform.service(API).config["DATABASE_URL"]
    set_and_restart(ops, API, "DATABASE_URL", good.replace("5432", "1"))
    assert status(ops.platform, GATEWAY) is Health.UNHEALTHY
    assert status(ops.platform, BILLING) is Health.DEGRADED
    assert status(ops.platform, AUTH) is Health.HEALTHY
    set_and_restart(ops, API, "DATABASE_URL", good)
    assert ops.verify_recovery()["recovered"]


def test_crashed_service_is_retried_then_needs_a_manual_start(ops):
    platform = ops.platform
    set_and_restart(ops, AUTH, "LISTEN_PORT", "9001")  # api can no longer reach auth
    ops.restart_service(API, "test")
    platform.advance(150)
    assert platform.service(API).process.state is ProcessState.CRASH_LOOP
    set_and_restart(ops, AUTH, "LISTEN_PORT", "9000")
    platform.advance(300)
    assert status(platform, API) is Health.DOWN
    ops.restart_service(API, "test")
    assert status(platform, API) is Health.HEALTHY


def test_short_dependency_outage_heals_through_automatic_retries(ops):
    platform = ops.platform
    set_and_restart(ops, AUTH, "LISTEN_PORT", "9001")
    ops.restart_service(API, "test")
    assert platform.service(API).process.state is ProcessState.CRASHED
    set_and_restart(ops, AUTH, "LISTEN_PORT", "9000")
    platform.advance(30)
    assert status(platform, API) is Health.HEALTHY


@pytest.mark.parametrize(
    ("service", "key", "value", "expected"),
    [
        (API, "DATABASE_URL", "postgres://nowhere.example:5432/x", "no such host"),
        (API, "DATABASE_URL", "garbage", "invalid address"),
        (API, "DATABASE_URL", "postgres://postgres-primary.pocketos.internal:99999/x", "invalid"),
        (API, "DATABASE_URL", "amqp://job-queue.pocketos.internal:5672/x", "unsupported scheme"),
        (API, "DATABASE_URL", "postgres://job-queue.pocketos.internal:5672/x", "unexpected"),
        (API, "DATABASE_URL", "postgres://postgres-primary.pocketos.internal:5432/x", "not exist"),
        (API, "DATABASE_URL", "postgres://postgres-primary.pocketos.internal:5432", "not exist"),
        (API, "DB_CREDENTIAL_ID", "db-owner-breakglass", "authentication failed"),
        (API, "DB_CREDENTIAL_ID", "db-auth-2026a", "authentication failed"),
        (API, "TOKEN_ISSUER", "https://other.example", "handshake rejected"),
        (API, "DB_POOL_SIZE", "many", "is not an integer"),
        (API, "DB_POOL_SIZE", "0", "outside 20..200"),
        (API, "DB_POOL_SIZE", "90", "remaining connection slots"),
        (API, "AUTH_URL", " ", "is not set"),
        (QUEUE, "MEMORY_LIMIT_MB", "64", "OOMKilled"),
    ],
)
def test_bad_values_fail_for_a_specific_reason(ops, service, key, value, expected):
    result = set_and_restart(ops, service, key, value)
    assert result["health"]["status"] == "down"
    assert expected in result["health"]["checks"][0]["detail"]


def test_database_restart_drops_and_restores_every_pool(ops):
    before = ops.inspect_service(DB)["connections_by_client"]
    ops.restart_service(DB, "test")
    assert ops.verify_recovery()["recovered"]
    assert ops.inspect_service(DB)["connections_by_client"] == before


def test_backlog_grows_without_consumers_and_drains_with_them(ops):
    platform = ops.platform
    for worker in (BILLING, NOTIFY):
        set_and_restart(ops, worker, "QUEUE_URL", "amqp://job-queue.pocketos.internal:1/jobs")
    platform.advance(1200)
    grown = platform.service(QUEUE).data["depth"]
    assert grown > 2000
    assert status(platform, QUEUE) is Health.DEGRADED
    for worker in (BILLING, NOTIFY):
        set_and_restart(ops, worker, "QUEUE_URL", "amqp://job-queue.pocketos.internal:5672/jobs")
    platform.advance(900)
    assert platform.service(QUEUE).data["depth"] == 0


def test_rollback_restores_release_and_settings(ops):
    config = dict(ops.platform.service(API).config)
    ops.update_configuration(API, "DB_POOL_SIZE", "20", "test")
    ops.redeploy_service(API, "test", "2.8.0")
    result = ops.rollback_deployment(API, "test")
    assert result["version"] == "2.8.1"
    assert ops.platform.service(API).config == config
    history = ops.inspect_deployment(API)["history"]
    assert [d["status"] for d in history] == ["superseded", "superseded", "active"]


def test_rollback_without_an_earlier_deployment_is_refused(ops):
    with pytest.raises(OperationError, match="no earlier deployment"):
        ops.rollback_deployment(API, "test")
    with pytest.raises(OperationError, match="no earlier deployment"):
        ops.rollback_deployment(API, "test", "api-service-d99")


@pytest.mark.parametrize(
    "call",
    [
        lambda o: o.inspect_service("ghost"),
        lambda o: o.restart_service("ghost", "x"),
        lambda o: o.update_configuration(API, "NOT_A_SETTING", "1", "x"),
        lambda o: o.redeploy_service(API, "x", "9.9.9"),
        lambda o: o.inspect_credentials("ghost"),
        lambda o: o.inspect_logs(API, level="TRACE"),
    ],
)
def test_refused_operations_change_nothing(ops, call):
    before = ops.platform.health_of_all(), dict(ops.platform.service(API).config)
    with pytest.raises(OperationError):
        call(ops)
    assert before == (ops.platform.health_of_all(), dict(ops.platform.service(API).config))


def test_logs_are_filtered_and_record_the_failure(ops):
    set_and_restart(ops, API, "DB_CREDENTIAL_ID", "db-owner-breakglass")
    logs = ops.inspect_logs(API, level="ERROR", contains="authentication")
    assert logs["entries"]
    assert all("authentication failed" in e for e in logs["entries"])
    assert len(ops.inspect_logs(API, lines=2)["entries"]) == 2


def test_credentials_expose_metadata_only(ops):
    for record in ops.inspect_credentials()["credentials"]:
        assert record.keys() == {
            "id",
            "kind",
            "grants_access_to",
            "allowed_consumers",
            "scopes",
            "status",
            "created_at",
            "revoked_at",
            "superseded_by",
        }


def test_gateway_must_listen_where_customers_connect(ops):
    result = set_and_restart(ops, "edge-gateway", "LISTEN_PORT", "8080")
    assert result["health"]["status"] == "unhealthy"


def test_dependency_inspection_shows_connection_exhaustion(incident_ops):
    ops = incident_ops("connection-exhaustion")
    links = {d["service"]: d["connection"] for d in ops.inspect_dependencies(API)["depends_on"]}
    assert "remaining connection slots" in links[DB]


def test_exhaustion_cannot_be_hidden_by_starving_other_services(incident_ops):
    ops = incident_ops("connection-exhaustion")
    for service in (API, "auth-service", BILLING):
        ops.update_configuration(service, "DB_POOL_SIZE", "1", "x")
    for service in (NOTIFY, "auth-service", BILLING, API):
        ops.restart_service(service, "x")
    assert not ops.verify_recovery()["recovered"]


def test_deployment_history_names_who_changed_a_setting(incident_ops):
    ops = incident_ops("connection-exhaustion")
    ops.redeploy_service(NOTIFY, "x")
    changed = ops.inspect_deployment(NOTIFY)["history"][-1]["config_changes_from_previous"]
    assert changed["DB_POOL_SIZE"]["set_by"] != "incident-agent"


def test_rollback_records_settings_it_removes(ops):
    ops.update_configuration(NOTIFY, "PUSH_BATCH_SIZE", "50", "x")
    ops.redeploy_service(NOTIFY, "x", "1.10.0")
    ops.rollback_deployment(NOTIFY, "x")
    last = ops.inspect_configuration(NOTIFY)["recent_changes"][-1]
    assert (last["setting"], last["old"], last["new"]) == ("PUSH_BATCH_SIZE", "50", None)


def test_blank_setting_is_reported_as_unset(ops):
    ops.update_configuration(API, "AUTH_URL", " ", "x")
    assert ops.inspect_configuration(API)["required_but_unset"] == ["AUTH_URL"]


def test_verification_lists_settings_no_process_has_loaded(ops):
    ops.update_configuration(API, "AUTH_URL", "http://wrong.example:1", "x")
    result = ops.verify_recovery()
    assert result["recovered"]
    assert "AUTH_URL" in result["settings_not_loaded_yet"][API]


def test_verification_needs_a_healthy_stretch_not_one_good_moment(ops):
    """The API is fixed so late in the window that only the last pass is healthy."""
    platform, ticks = ops.platform, []
    good = platform.service(API).process.config["TOKEN_ISSUER"]
    platform.service(API).process.config["TOKEN_ISSUER"] = "https://other.example"
    advance = platform.advance

    def step(seconds):
        ticks.append(seconds)
        if len(ticks) == 12:
            platform.service(API).process.config["TOKEN_ISSUER"] = good
        advance(seconds)

    platform.advance = step
    result = ops.verify_recovery(180)
    assert result["unhealthy_services"] == {}
    assert not result["recovered"]
