"""Deterministic simulator of a small platform.

Health is always computed from state: loaded configuration, process state,
dependency connections, credentials and capacity. Nothing in this module knows
about scenarios.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager
from datetime import datetime, timedelta
from urllib.parse import urlsplit

from .models import (
    Check,
    ConfigChange,
    Credential,
    Dependency,
    Deployment,
    Health,
    HealthReport,
    Kind,
    LogEntry,
    OperationError,
    Process,
    ProcessState,
    Release,
    Service,
)

TICK = 15  # seconds between orchestrator passes
MAX_FAILED_BOOTS = 5
RESERVED_DB_CONNECTIONS = 3
LAZY_POOL_STEP = 10
PUBLIC_PORT = "443"  # where customers connect
QUEUE_INFLOW = 40  # jobs per tick
WORKER_THROUGHPUT = 150  # jobs per tick for each working consumer
QUEUE_BACKLOG_LIMIT = 2000
QUEUE_BASE_MB = 80
QUEUE_MB_PER_JOB = 0.1

ROUTINE_LOGS = {
    Kind.DATABASE: ("checkpoint complete: wrote 412 buffers", "autovacuum: table devices"),
    Kind.QUEUE: ("flow control inactive", "segment compaction finished"),
    Kind.IDENTITY: ("issued 184 access tokens", "clock skew against ntp pool 12ms"),
    Kind.API: ("slow query 412ms on GET /v1/devices", "served 9120 requests in last minute"),
    Kind.WORKER: ("batch committed", "job retried once: webhook timeout"),
    Kind.GATEWAY: ("tls session cache 71% full", "access log rotated"),
}


class Platform:
    """The simulated infrastructure and the operations it accepts."""

    def __init__(
        self, services: Iterable[Service], credentials: Iterable[Credential], now: datetime
    ):
        self.services = {s.name: s for s in services}
        self.credentials = {c.id: c for c in credentials}
        self.now = now
        self.before_tick: Callable[[], None] | None = None  # may raise to stop an operation
        self._pending_seconds = 0
        self._ticks = 0
        self._last_status: dict[str, tuple[Health, tuple[str, ...]]] = {}
        self._reports: dict[str, HealthReport] | None = None

    # ---------------------------------------------------------------- lookups

    def service(self, name: str) -> Service:
        try:
            return self.services[name]
        except KeyError:
            raise OperationError(
                f"unknown service {name!r}; known services: {', '.join(self.services)}"
            ) from None

    def release(self, service: Service) -> Release:
        return service.releases[service.active_deployment.version]

    def boot_order(self) -> list[Service]:
        """Services with each one after everything it depends on."""
        ordered: dict[str, Service] = {}

        def visit(service: Service, trail: tuple[str, ...]) -> None:
            if service.name in ordered or service.name in trail:
                return
            for dependency in self.release(service).dependencies:
                visit(self.services[dependency.target], (*trail, service.name))
            ordered[service.name] = service

        for service in self.services.values():
            visit(service, ())
        return list(ordered.values())

    def endpoint(self, service: Service) -> str | None:
        """Address the service listens on now, or None when nothing is listening."""
        if not service.running or service.port_key is None:
            return None
        return f"{service.host}:{service.process.config.get(service.port_key)}"

    def log(self, service: Service, level: str, message: str) -> None:
        service.logs.append(LogEntry(self.now, level, message))

    # ------------------------------------------------------------ connections

    def connection_error(
        self, client: Service, config: dict[str, str], dependency: Dependency
    ) -> str | None:
        """Why `client` cannot use a dependency with `config`, or None if it can."""
        address = config.get(dependency.address_key, "")
        try:
            parts = urlsplit(address)
            host, port = parts.hostname, parts.port
        except ValueError:
            host = port = None
        if not host or not port:
            return f"invalid address in {dependency.address_key}: {address!r}"
        if parts.scheme != dependency.scheme:
            return (
                f"invalid address in {dependency.address_key}: unsupported scheme "
                f"{parts.scheme!r}, the client speaks {dependency.scheme!r}"
            )
        target = next((s for s in self.services.values() if s.host == host), None)
        if target is None:
            return f"lookup {host}: no such host"
        if self.endpoint(target) != f"{host}:{port}":
            return f"dial tcp {host}:{port}: connect: connection refused"
        wanted = self.services[dependency.target]
        if target is not wanted and not target.kind is wanted.kind is Kind.DATABASE:
            return f"{host}:{port}: unexpected protocol, peer is not {dependency.purpose}"
        if dependency.credential_key:
            used = config.get(dependency.credential_key, "")
            if not self._accepts(target, client, used):
                return f"{host}:{port}: authentication failed for credential {used!r}"
        if parts.path.rstrip("/") != dependency.path:
            return f"{host}:{port}: {parts.path or '/'!r} does not exist on this server"
        for client_key, server_key in dependency.handshake:
            ours, theirs = config.get(client_key), target.process.config.get(server_key)
            if ours != theirs:
                return (
                    f"{host}:{port}: handshake rejected: {client_key} mismatch, "
                    f"sent {ours!r}, peer uses {theirs!r}"
                )
        if not self.health(target).serving:
            return f"{host}:{port}: upstream responded 503 service unavailable"
        return None

    def _accepts(self, target: Service, client: Service, credential_id: str) -> bool:
        credential = self.credentials.get(credential_id)
        return (
            credential is not None
            and credential.status == "active"
            and credential.issued_for == target.name
            and client.name in credential.allowed_consumers
        )

    def _database_dependency(self, service: Service, release: Release) -> Dependency | None:
        return next(
            (d for d in release.dependencies if self.services[d.target].kind is Kind.DATABASE),
            None,
        )

    def _database_used(self, dependency: Dependency, config: dict[str, str]) -> Service:
        """The database that the configured address names, or else the usual one."""
        try:
            host = urlsplit(config.get(dependency.address_key, "")).hostname
        except ValueError:
            host = None
        databases = (s for s in self.services.values() if s.kind is Kind.DATABASE)
        return next((s for s in databases if s.host == host), self.services[dependency.target])

    def db_connections_in_use(self, database: Service) -> int:
        return sum(
            s.process.db_connections
            for s in self.services.values()
            if s.running
            and (d := self._database_dependency(s, s.process.release))
            and self._database_used(d, s.process.config) is database
        )

    def _free_db_connections(self, database: Service) -> int:
        limit = _integer(database.process.config.get("MAX_CONNECTIONS"))
        return max(0, limit - RESERVED_DB_CONNECTIONS - self.db_connections_in_use(database))

    def pool_error(self, service: Service, process: Process) -> str | None:
        """Why a running database has too few free connections for a process, or None."""
        dependency = self._database_dependency(service, process.release)
        if dependency is None:
            return None
        database = self._database_used(dependency, process.config)
        wanted = _integer(process.config.get("DB_POOL_SIZE")) - process.db_connections
        free = self._free_db_connections(database)
        enough = process.db_connections or free if dependency.lazy_pool else free >= wanted
        if wanted <= 0 or enough:
            return None
        return (
            f"FATAL from {database.host}: remaining connection slots are reserved "
            f"(pool needs {wanted}, {free} available)"
        )

    def _acquire_pool(self, service: Service, process: Process) -> str | None:
        """Take database connections for a process. Returns an error when starved."""
        dependency = self._database_dependency(service, process.release)
        if dependency is None:
            return None
        if error := self.pool_error(service, process):
            return error
        wanted = _integer(process.config.get("DB_POOL_SIZE")) - process.db_connections
        if dependency.lazy_pool:
            free = self._free_db_connections(self._database_used(dependency, process.config))
            wanted = min(wanted, free, LAZY_POOL_STEP)
        process.db_connections += max(0, wanted)
        return None

    # ----------------------------------------------------------------- health

    @contextmanager
    def _unchanging(self) -> Iterator[None]:
        """Reuse health reports while nothing changes. Saves repeated dependency walks."""
        self._reports = {}
        try:
            yield
        finally:
            self._reports = None

    def health(self, service: Service) -> HealthReport:
        if self._reports is None:
            return self._evaluate(service)
        if service.name not in self._reports:
            self._reports[service.name] = self._evaluate(service)
        return self._reports[service.name]

    def _evaluate(self, service: Service) -> HealthReport:
        process = service.process
        if process is None or process.state is not ProcessState.RUNNING:
            reason = process.exit_reason if process else "never started"
            return HealthReport(service.name, Health.DOWN, (Check("process", False, reason),))
        checks = [Check("process", True, "running")]
        for dependency in process.release.dependencies:
            error = self.connection_error(service, process.config, dependency)
            checks.append(
                Check(
                    f"dependency {dependency.target}",
                    error is None,
                    error or "connected",
                    critical=dependency.required,
                )
            )
        checks.extend(self._capacity_checks(service, process))
        failed = [c for c in checks if not c.ok]
        if any(c.critical for c in failed):
            status = Health.UNHEALTHY
        else:
            status = Health.DEGRADED if failed else Health.HEALTHY
        return HealthReport(service.name, status, tuple(checks))

    def _capacity_checks(self, service: Service, process: Process) -> Iterable[Check]:
        dependency = self._database_dependency(service, process.release)
        if dependency and self.connection_error(service, process.config, dependency) is None:
            pool = _integer(process.config.get("DB_POOL_SIZE"))
            held = process.db_connections
            ok = held > 0 if dependency.lazy_pool else held >= pool
            yield Check("database pool", ok, f"{held} of {pool} connections open")
        if service.kind is Kind.GATEWAY:
            port = process.config.get(service.port_key)
            detail = f"customers connect to port {PUBLIC_PORT}, listening on {port}"
            yield Check("public listener", port == PUBLIC_PORT, detail)
        if service.kind is Kind.DATABASE:
            limit = _integer(process.config.get("MAX_CONNECTIONS"))
            used = self.db_connections_in_use(service)
            ok = used < limit - RESERVED_DB_CONNECTIONS
            yield Check("connection slots", ok, f"{used} of {limit} in use", critical=False)
        if service.kind is Kind.QUEUE:
            depth = service.data["depth"]
            ok = depth <= QUEUE_BACKLOG_LIMIT
            detail = f"{depth} jobs waiting (alert above {QUEUE_BACKLOG_LIMIT})"
            yield Check("backlog", ok, detail, critical=False)

    def health_of_all(self) -> dict[str, HealthReport]:
        with self._unchanging():
            return {s.name: self.health(s) for s in self.services.values()}

    # -------------------------------------------------------------- processes

    def _boot_error(self, service: Service, release: Release, config: dict[str, str]) -> str | None:
        """First reason a new process would exit during start-up."""
        for setting in release.settings:
            value = config.get(setting.key)
            if value is None or not value.strip():
                return f"config error: required setting {setting.key} is not set"
            if setting.numeric:
                if not value.isdecimal():
                    return f"config error: {setting.key}={value!r} is not an integer"
                if not setting.minimum <= int(value) <= setting.maximum:
                    return (
                        f"config error: {setting.key}={value} is outside "
                        f"{setting.minimum}..{setting.maximum}"
                    )
        for dependency in release.dependencies:
            if dependency.needed_at_boot and (
                error := self.connection_error(service, config, dependency)
            ):
                return f"cannot reach {dependency.target}: {error}"
        if release.minimum_schema is not None:
            database = self.services[self._database_dependency(service, release).target]
            actual = database.data["schema_version"]
            if actual < release.minimum_schema:
                return (
                    f"migration check failed: release {release.version} needs database schema "
                    f">= {release.minimum_schema}, found {actual}"
                )
        return self._memory_error(service, config)

    def _memory_error(self, service: Service, config: dict[str, str]) -> str | None:
        if service.kind is not Kind.QUEUE:
            return None
        used = math.ceil(QUEUE_BASE_MB + service.data["depth"] * QUEUE_MB_PER_JOB)
        limit = _integer(config.get("MEMORY_LIMIT_MB"))
        if used > limit:
            return f"OOMKilled: resident memory {used}MB exceeded limit {limit}MB (exit 137)"
        return None

    def _boot(self, service: Service, failed_boots: int = 0) -> None:
        """Start a process from the stored config and the active deployment."""
        release, config = self.release(service), dict(service.config)
        process = Process(ProcessState.RUNNING, release, config, self.now)
        self.log(service, "INFO", f"starting {service.name} {release.version}")
        error = self._boot_error(service, release, config) or self._acquire_pool(service, process)
        service.process = process
        if error:
            self._crash(service, error, failed_boots + 1)
            return
        for dependency in release.dependencies:
            if dependency.needed_at_boot:
                address = urlsplit(config[dependency.address_key]).netloc
                self.log(service, "INFO", f"connected to {dependency.target} at {address}")
        self.log(service, "INFO", f"ready, listening on {self.endpoint(service) or 'no port'}")

    def _crash(self, service: Service, reason: str, failed_boots: int) -> None:
        process = service.process
        process.state = ProcessState.CRASHED
        process.exit_reason = reason
        process.failed_boots = failed_boots
        process.db_connections = 0
        self.log(service, "FATAL", reason)
        if failed_boots >= MAX_FAILED_BOOTS:
            process.state = ProcessState.CRASH_LOOP
            self.log(
                service,
                "ERROR",
                f"orchestrator: {failed_boots} failed starts, automatic restarts suspended",
            )
        if service.kind is Kind.DATABASE:
            self._drop_connections(service)

    def _drop_connections(self, database: Service) -> None:
        for other in self.services.values():
            used = other.process and self._database_dependency(other, other.process.release)
            if used and self._database_used(used, other.process.config) is database:
                other.process.db_connections = 0

    def _replace_process(self, service: Service) -> None:
        """Stop the current process, then start a new one after a short gap."""
        self.log(service, "INFO", "received SIGTERM, shutting down")
        service.process = None
        if service.kind is Kind.DATABASE:
            self._drop_connections(service)
        self.advance(TICK)
        self._boot(service)
        self.advance(TICK)

    # ------------------------------------------------------------------- time

    def advance(self, seconds: int) -> None:
        self._pending_seconds += seconds
        while self._pending_seconds >= TICK:
            if self.before_tick:
                self.before_tick()
            self._pending_seconds -= TICK
            self.now += timedelta(seconds=TICK)
            self._tick()

    def _tick(self) -> None:
        self._ticks += 1
        order = self.boot_order()
        for service in order:
            process = service.process
            if process and process.state is ProcessState.CRASHED:
                self._boot(service, process.failed_boots)
            elif service.running:
                dependency = self._database_dependency(service, process.release)
                if dependency and not self.connection_error(service, process.config, dependency):
                    self._acquire_pool(service, process)
        for service in order:
            if service.kind is Kind.QUEUE and service.running:
                self._run_queue(service)
        with self._unchanging():
            for service in order:
                self._record_health(service)

    def _run_queue(self, queue: Service) -> None:
        with self._unchanging():
            capacity = sum(
                WORKER_THROUGHPUT
                for s in self.services.values()
                if s.kind is Kind.WORKER
                and self.health(s).status is Health.HEALTHY
                and any(d.target == queue.name for d in s.process.release.dependencies)
            )
        queue.data["depth"] = max(0, queue.data["depth"] + QUEUE_INFLOW - capacity)
        if error := self._memory_error(queue, queue.process.config):
            self._crash(queue, error, queue.process.failed_boots + 1)

    def _record_health(self, service: Service) -> None:
        if service.process is None:
            return
        report = self.health(service)
        current = (report.status, tuple(report.failures))
        changed = self._last_status.get(service.name) != current
        self._last_status[service.name] = current
        if report.status is Health.HEALTHY:
            if changed:
                self.log(service, "INFO", "health probe passing")
            elif self._ticks % 8 == 0:
                routine = ROUTINE_LOGS[service.kind]
                self.log(service, "INFO", routine[self._ticks // 8 % len(routine)])
        elif service.running and (changed or self._ticks % 4 == 0):
            level = "WARN" if report.status is Health.DEGRADED else "ERROR"
            for failure in report.failures:
                self.log(service, level, failure)

    # ------------------------------------------------------ change operations

    def set_config(self, name: str, key: str, value: str, author: str, reason: str) -> str | None:
        """Store a setting. A running process keeps its loaded value until replaced."""
        service = self.service(name)
        known = {s.key for r in service.releases.values() for s in r.settings} | set(service.config)
        if key not in known:
            raise OperationError(f"{name} has no setting {key!r}; settings: {sorted(known)}")
        old = service.config.get(key)
        service.config[key] = value
        service.config_changes.append(ConfigChange(self.now, key, old, value, author, reason))
        self.advance(5)
        return old

    def restart(self, name: str) -> None:
        self._replace_process(self.service(name))

    def deploy(self, name: str, version: str | None, author: str, reason: str) -> Deployment:
        """Create a deployment from the stored config and start it."""
        service = self.service(name)
        version = version or service.active_deployment.version
        if version not in service.releases:
            raise OperationError(
                f"{name} has no release {version!r}; releases: {', '.join(service.releases)}"
            )
        deployment = self._activate(service, version, dict(service.config), author, reason)
        self._replace_process(service)
        return deployment

    def rollback(
        self, name: str, deployment_id: str | None, author: str, reason: str
    ) -> Deployment:
        """Re-activate the version and config of an earlier deployment."""
        service = self.service(name)
        earlier = service.deployments[: service.deployments.index(service.active_deployment)]
        if deployment_id is None:
            target = earlier[-1] if earlier else None
        else:
            target = next((d for d in earlier if d.id == deployment_id), None)
        if target is None:
            raise OperationError(
                f"{name} has no earlier deployment {deployment_id or ''}".rstrip()
                + f"; earlier deployments: {[d.id for d in earlier]}"
            )
        why = f"rollback to {target.id}"
        for key in sorted(service.config.keys() | target.config.keys()):
            old, new = service.config.get(key), target.config.get(key)
            if old != new:
                service.config_changes.append(ConfigChange(self.now, key, old, new, author, why))
        service.config = dict(target.config)
        deployment = self._activate(
            service,
            target.version,
            dict(target.config),
            author,
            f"{why}: {reason}",
        )
        self._replace_process(service)
        return deployment

    def _activate(
        self, service: Service, version: str, config: dict[str, str], author: str, reason: str
    ) -> Deployment:
        for deployment in service.deployments:
            deployment.status = "superseded"
        deployment = Deployment(
            f"{service.name}-d{len(service.deployments) + 1}",
            version,
            config,
            self.now,
            author,
            reason,
        )
        service.deployments.append(deployment)
        return deployment

    def rotate_credential(self, old_id: str, new_id: str, *, revoke: bool = True) -> None:
        """Issue a replacement credential. Consumers must be pointed at it separately."""
        old = self.credentials[old_id]
        self.credentials[new_id] = Credential(
            new_id, old.kind, old.issued_for, old.allowed_consumers, old.scopes, self.now
        )
        old.superseded_by = new_id
        if revoke:
            old.status, old.revoked_at = "revoked", self.now

    def start_all(self) -> None:
        for service in self.boot_order():
            self._boot(service)


def _integer(value: str | None) -> int:
    return int(value) if value and value.isdecimal() else 0
