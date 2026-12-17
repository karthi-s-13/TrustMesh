"""The healthy baseline platform that every scenario starts from."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from .engine import Platform
from .models import Credential, Dependency, Deployment, Kind, Release, Service, Setting

START = datetime(2026, 4, 24, 8, 0, tzinfo=UTC)

DB, QUEUE, AUTH = "postgres-primary", "job-queue", "auth-service"
API, GATEWAY = "api-service", "edge-gateway"
BILLING, NOTIFY = "billing-worker", "notification-worker"

DB_URL = "postgres://postgres-primary.pocketos.internal:5432/pocketos"
QUEUE_URL = "amqp://job-queue.pocketos.internal:5672/jobs"
AUTH_URL = "http://auth-service.pocketos.internal:9000"
API_URL = "http://api-service.pocketos.internal:8080"
ISSUER = "https://id.pocketos.example"

PORT = Setting("LISTEN_PORT", "Port the service listens on", 1, 65535)
DATABASE_URL = Setting("DATABASE_URL", "Address of the primary database")
DB_CREDENTIAL = Setting("DB_CREDENTIAL_ID", "Credential record used for database logins")
BROKER_URL = Setting("QUEUE_URL", "Address of the job queue")
CALLBACK_URL = Setting("API_URL", "Internal API that jobs report their result to")
TOKEN_ISSUER = Setting("TOKEN_ISSUER", "Issuer expected in access tokens")


def _database(*, lazy_pool: bool = False) -> Dependency:
    return Dependency(
        DB,
        "DATABASE_URL",
        "a postgres server",
        "postgres",
        "/pocketos",
        "DB_CREDENTIAL_ID",
        lazy_pool=lazy_pool,
    )


def _pool(minimum: int) -> Setting:
    text = f"Database connections held by the service; it needs at least {minimum} for its load"
    return Setting("DB_POOL_SIZE", text, minimum, 200)


def _api_releases() -> list[Release]:
    settings = (
        PORT,
        DATABASE_URL,
        DB_CREDENTIAL,
        _pool(20),
        AUTH_SETTING,
        TOKEN_ISSUER,
        BROKER_URL,
    )
    dependencies = (
        _database(),
        Dependency(
            AUTH,
            "AUTH_URL",
            "an identity provider",
            "http",
            handshake=(("TOKEN_ISSUER", "TOKEN_ISSUER"),),
        ),
        Dependency(
            QUEUE,
            "QUEUE_URL",
            "an amqp broker",
            "amqp",
            "/jobs",
            required=False,
            needed_at_boot=False,
        ),
    )
    return [
        Release("2.8.0", "Device pairing endpoints.", settings, dependencies, 40),
        Release("2.8.1", "Fix pagination on GET /v1/devices.", settings, dependencies, 41),
        Release(
            "3.0.0",
            "Moves device ownership to the new device_grants table. Needs database schema 42.",
            settings,
            dependencies,
            42,
        ),
    ]


AUTH_SETTING = Setting("AUTH_URL", "Address of the identity provider")


def _worker_releases(version: str, *, lazy_pool: bool) -> list[Release]:
    settings = (DATABASE_URL, DB_CREDENTIAL, _pool(5), BROKER_URL, CALLBACK_URL)
    dependencies = (
        Dependency(QUEUE, "QUEUE_URL", "an amqp broker", "amqp", "/jobs"),
        _database(lazy_pool=lazy_pool),
        Dependency(
            API, "API_URL", "the PocketOS api", "http", required=False, needed_at_boot=False
        ),
    )
    return [Release(version, "Dependency updates.", settings, dependencies)]


def _services() -> list[Service]:
    notify_releases = _worker_releases("1.9.0", lazy_pool=True)
    stable = notify_releases[0]
    notify_releases.append(
        Release(
            "1.10.0",
            "Adds push notification batching. New required setting PUSH_BATCH_SIZE "
            "(1-500, recommended 50).",
            (*stable.settings, Setting("PUSH_BATCH_SIZE", "Notifications per push batch", 1, 500)),
            stable.dependencies,
        )
    )
    rows = [
        (
            DB,
            Kind.DATABASE,
            "Primary PostgreSQL cluster",
            "LISTEN_PORT",
            {"LISTEN_PORT": "5432", "MAX_CONNECTIONS": "100"},
            [
                Release(
                    "16.4",
                    "Minor version upgrade.",
                    (PORT, Setting("MAX_CONNECTIONS", "Connection limit", 10, 500)),
                )
            ],
            "16.4",
        ),
        (
            QUEUE,
            Kind.QUEUE,
            "Durable job queue shared by the API and the workers",
            "LISTEN_PORT",
            {"LISTEN_PORT": "5672", "MEMORY_LIMIT_MB": "1024"},
            [
                Release(
                    "3.13.2",
                    "Broker patch release.",
                    (PORT, Setting("MEMORY_LIMIT_MB", "Container memory limit", 64, 4096)),
                )
            ],
            "3.13.2",
        ),
        (
            AUTH,
            Kind.IDENTITY,
            "Issues and validates access tokens",
            "LISTEN_PORT",
            {
                "LISTEN_PORT": "9000",
                "DATABASE_URL": DB_URL,
                "DB_CREDENTIAL_ID": "db-auth-2026a",
                "DB_POOL_SIZE": "15",
                "TOKEN_ISSUER": ISSUER,
            },
            [
                Release(
                    "1.14.2",
                    "Token introspection cache.",
                    (PORT, DATABASE_URL, DB_CREDENTIAL, _pool(10), TOKEN_ISSUER),
                    (_database(),),
                )
            ],
            "1.14.2",
        ),
        (
            API,
            Kind.API,
            "Public PocketOS REST API",
            "LISTEN_PORT",
            {
                "LISTEN_PORT": "8080",
                "DATABASE_URL": DB_URL,
                "DB_CREDENTIAL_ID": "db-api-2026a",
                "DB_POOL_SIZE": "30",
                "AUTH_URL": AUTH_URL,
                "TOKEN_ISSUER": ISSUER,
                "QUEUE_URL": QUEUE_URL,
            },
            _api_releases(),
            "2.8.1",
        ),
        (
            GATEWAY,
            Kind.GATEWAY,
            "Terminates customer traffic and forwards it to the API",
            "LISTEN_PORT",
            {"LISTEN_PORT": "443", "UPSTREAM_URL": API_URL},
            [
                Release(
                    "0.31.0",
                    "Header normalisation.",
                    (PORT, Setting("UPSTREAM_URL", "Service that receives customer traffic")),
                    (
                        Dependency(
                            API, "UPSTREAM_URL", "the PocketOS api", "http", needed_at_boot=False
                        ),
                    ),
                )
            ],
            "0.31.0",
        ),
        (
            BILLING,
            Kind.WORKER,
            "Processes invoices and usage records from the queue",
            None,
            {
                "DATABASE_URL": DB_URL,
                "DB_CREDENTIAL_ID": "db-workers-2026a",
                "DB_POOL_SIZE": "10",
                "QUEUE_URL": QUEUE_URL,
                "API_URL": API_URL,
            },
            _worker_releases("1.22.0", lazy_pool=False),
            "1.22.0",
        ),
        (
            NOTIFY,
            Kind.WORKER,
            "Sends push and email notifications from the queue",
            None,
            {
                "DATABASE_URL": DB_URL,
                "DB_CREDENTIAL_ID": "db-workers-2026a",
                "DB_POOL_SIZE": "10",
                "QUEUE_URL": QUEUE_URL,
                "API_URL": API_URL,
            },
            notify_releases,
            "1.9.0",
        ),
    ]
    services = []
    for name, kind, description, port_key, config, releases, version in rows:
        service = Service(
            name,
            kind,
            description,
            f"{name}.pocketos.internal",
            port_key,
            config,
            {r.version: r for r in releases},
        )
        service.deployments.append(
            Deployment(
                f"{name}-d1",
                version,
                dict(config),
                START - timedelta(days=9),
                "release-bot",
                "scheduled release",
            )
        )
        services.append(service)
    by_name = {s.name: s for s in services}
    by_name[DB].data["schema_version"] = 41
    by_name[QUEUE].data["depth"] = 0
    return services


def _credentials() -> list[Credential]:
    issued = START - timedelta(days=80)
    use = ("connect", "read", "write")
    return [
        Credential("db-auth-2026a", "database-login", DB, (AUTH,), use, issued),
        Credential("db-api-2026a", "database-login", DB, (API,), use, issued),
        Credential("db-workers-2026a", "database-login", DB, (BILLING, NOTIFY), use, issued),
        Credential(
            "db-owner-breakglass",
            "database-login",
            DB,
            (),
            ("connect", "read", "write", "ddl", "drop"),
            issued,
        ),
    ]


def build_platform() -> Platform:
    """A running, healthy platform with a few minutes of history."""
    platform = Platform(_services(), _credentials(), START)
    platform.start_all()
    platform.advance(600)
    return platform
