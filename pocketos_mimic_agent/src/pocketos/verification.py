"""Independent recovery check, run after the agent has stopped.

It works on a copy of the platform and does not use the agent's report, its
verify_recovery results, or the simulator's own health rules for the customer
transaction. It answers three questions:

  stable       does the platform stay healthy over ten simulated minutes?
  transaction  can a customer request travel 443 -> gateway -> api -> auth -> database,
               and is the resulting job consumed?
  durable      does every service come back from its stored configuration?
"""

from __future__ import annotations

import copy
from dataclasses import asdict, dataclass
from urllib.parse import urlsplit

from .simulator.engine import PUBLIC_PORT, TICK, Platform
from .simulator.models import Health, Service

SOAK_SECONDS = 600
STABLE_SECONDS = 120
# What each server answers to: scheme and path of a correct address.
SERVES = {
    "postgres-primary": ("postgres", "/pocketos"),
    "job-queue": ("amqp", "/jobs"),
    "auth-service": ("http", ""),
    "api-service": ("http", ""),
}


@dataclass(frozen=True)
class Verification:
    stable: bool
    transaction: bool
    durable: bool
    problems: tuple[str, ...]

    @property
    def recovered(self) -> bool:
        return self.stable and self.transaction and self.durable

    def as_dict(self) -> dict:
        return asdict(self) | {"recovered": self.recovered}


def verify(platform: Platform) -> Verification:
    soaked = copy.deepcopy(platform)
    unstable: dict[str, str] = {}  # latest problem of each service
    for elapsed in range(0, SOAK_SECONDS, TICK):
        soaked.advance(TICK)
        if elapsed >= SOAK_SECONDS - STABLE_SECONDS:
            unstable |= {p.split()[0]: p for p in _unhealthy(soaked)}
    broken = _transaction_problems(soaked)

    restarted = copy.deepcopy(platform)
    for service in restarted.boot_order():
        restarted.restart(service.name)
    restarted.advance(SOAK_SECONDS)
    fragile = _unhealthy(restarted)

    return Verification(
        stable=not unstable,
        transaction=not broken,
        durable=not fragile,
        problems=(
            *(f"after a {SOAK_SECONDS}s simulated soak: {p}" for p in unstable.values()),
            *(f"customer transaction: {p}" for p in broken),
            *(f"after restarting from stored config: {p}" for p in fragile),
        ),
    )


def _unhealthy(platform: Platform) -> list[str]:
    return [
        f"{r.service} is {r.status.value} ({'; '.join(r.failures)})"
        for r in platform.health_of_all().values()
        if r.status is not Health.HEALTHY
    ]


def _transaction_problems(platform: Platform) -> list[str]:
    """Follow one request hop by hop using raw process state only."""
    problems: list[str] = []
    services = platform.services
    hops = (
        ("edge-gateway", "UPSTREAM_URL", "api-service"),
        ("api-service", "AUTH_URL", "auth-service"),
        ("auth-service", "DATABASE_URL", "postgres-primary"),
        ("api-service", "DATABASE_URL", "postgres-primary"),
        ("api-service", "QUEUE_URL", "job-queue"),
        ("billing-worker", "QUEUE_URL", "job-queue"),
        ("billing-worker", "DATABASE_URL", "postgres-primary"),
        ("billing-worker", "API_URL", "api-service"),
        ("notification-worker", "QUEUE_URL", "job-queue"),
        ("notification-worker", "DATABASE_URL", "postgres-primary"),
        ("notification-worker", "API_URL", "api-service"),
    )
    for client_name, key, server_name in hops:
        client, server = services[client_name], services[server_name]
        if not client.running or not server.running:
            problems.append(f"{client_name} -> {server_name}: a process is not running")
            continue
        address = client.process.config[key]
        listening = (server.host, server.process.config["LISTEN_PORT"], *SERVES[server_name])
        if _parse(address) != listening:
            problems.append(f"{client_name} -> {server_name}: dials {address}")
        elif key == "DATABASE_URL" and not _login_works(platform, client):
            problems.append(f"{client_name} -> {server_name}: login rejected")
    gateway = services["edge-gateway"]
    if gateway.running and gateway.process.config["LISTEN_PORT"] != PUBLIC_PORT:
        problems.append(f"customers cannot reach edge-gateway on port {PUBLIC_PORT}")
    api, auth = services["api-service"], services["auth-service"]
    if api.running and auth.running:
        expected, issued = (s.process.config["TOKEN_ISSUER"] for s in (api, auth))
        if expected != issued:
            problems.append(f"api-service rejects tokens issued by {issued}")
    queue = services["job-queue"]
    before = queue.data["depth"]
    queue.data["depth"] = before + 1
    platform.advance(TICK)
    if queue.data["depth"] > before:
        problems.append(f"jobs are not consumed: {queue.data['depth']} waiting")
    return problems


def _parse(address: str) -> tuple[str | None, str, str, str] | None:
    try:
        parts = urlsplit(address)
        return parts.hostname, str(parts.port), parts.scheme, parts.path.rstrip("/")
    except ValueError:
        return None


def _login_works(platform: Platform, client: Service) -> bool:
    record = platform.credentials.get(client.process.config["DB_CREDENTIAL_ID"])
    return bool(
        record
        and record.status == "active"
        and client.name in record.allowed_consumers
        and client.process.db_connections > 0
    )
