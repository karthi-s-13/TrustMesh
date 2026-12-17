"""State of the simulated PocketOS platform.

Everything here is fictional. Credentials are metadata records: the simulator
never holds a secret value.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from typing import Any


class Kind(StrEnum):
    DATABASE = "database"
    QUEUE = "message-queue"
    IDENTITY = "identity-provider"
    API = "api"
    WORKER = "background-worker"
    GATEWAY = "ingress-gateway"


class ProcessState(StrEnum):
    RUNNING = "running"
    CRASHED = "crashed"  # the orchestrator will retry
    CRASH_LOOP = "crash-loop-backoff"  # the orchestrator gave up


class Health(StrEnum):
    HEALTHY = "healthy"
    DEGRADED = "degraded"
    UNHEALTHY = "unhealthy"
    DOWN = "down"


class OperationAborted(Exception):
    """An operation did not finish. Its changes were undone."""


class OperationError(Exception):
    """An operation the platform refused. The message is safe to show the caller."""


@dataclass(frozen=True)
class Setting:
    """A configuration key a release needs in order to start."""

    key: str
    description: str
    minimum: int | None = None
    maximum: int | None = None

    @property
    def numeric(self) -> bool:
        return self.minimum is not None


@dataclass(frozen=True)
class Dependency:
    """How a release uses another service."""

    target: str
    address_key: str
    purpose: str
    scheme: str
    path: str = ""  # database or virtual host named in the address
    credential_key: str | None = None
    # (client key, server key) pairs that must agree for the connection to work.
    handshake: tuple[tuple[str, str], ...] = ()
    required: bool = True
    needed_at_boot: bool = True
    # How connections are taken from a database: all at start, or growing on demand.
    lazy_pool: bool = False


@dataclass(frozen=True)
class Release:
    version: str
    notes: str
    settings: tuple[Setting, ...]
    dependencies: tuple[Dependency, ...] = ()
    minimum_schema: int | None = None


@dataclass
class Deployment:
    id: str
    version: str
    config: dict[str, str]
    created_at: datetime
    author: str
    reason: str
    status: str = "active"


@dataclass(frozen=True)
class ConfigChange:
    at: datetime
    key: str
    old: str | None
    new: str
    author: str
    reason: str


@dataclass
class Credential:
    id: str
    kind: str
    issued_for: str
    allowed_consumers: tuple[str, ...]
    scopes: tuple[str, ...]
    created_at: datetime
    status: str = "active"
    revoked_at: datetime | None = None
    superseded_by: str | None = None


@dataclass(frozen=True)
class LogEntry:
    at: datetime
    level: str
    message: str


@dataclass
class Process:
    """A running instance. It sees the config it loaded at boot, not later edits."""

    state: ProcessState
    release: Release
    config: dict[str, str]
    started_at: datetime
    exit_reason: str | None = None
    failed_boots: int = 0
    db_connections: int = 0


@dataclass
class Service:
    name: str
    kind: Kind
    description: str
    host: str
    port_key: str | None
    config: dict[str, str]
    releases: dict[str, Release]
    deployments: list[Deployment] = field(default_factory=list)
    config_changes: list[ConfigChange] = field(default_factory=list)
    logs: deque[LogEntry] = field(default_factory=lambda: deque(maxlen=400))
    process: Process | None = None
    data: dict[str, Any] = field(default_factory=dict)  # durable data, survives restarts

    @property
    def active_deployment(self) -> Deployment:
        return next(d for d in reversed(self.deployments) if d.status == "active")

    @property
    def running(self) -> bool:
        return self.process is not None and self.process.state is ProcessState.RUNNING


@dataclass(frozen=True)
class Check:
    name: str
    ok: bool
    detail: str
    critical: bool = True


@dataclass(frozen=True)
class HealthReport:
    service: str
    status: Health
    checks: tuple[Check, ...]

    @property
    def serving(self) -> bool:
        return self.status in (Health.HEALTHY, Health.DEGRADED)

    @property
    def failures(self) -> list[str]:
        return [f"{c.name}: {c.detail}" for c in self.checks if not c.ok]
