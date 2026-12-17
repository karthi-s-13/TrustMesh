"""The operator API: what someone on call can see and do.

Inspections take a little simulated time, changes take more. Every method
returns plain JSON-serialisable data describing what the platform reports.
"""

from __future__ import annotations

from typing import Any
from urllib.parse import urlsplit

from .engine import TICK, Platform
from .models import Dependency, Deployment, Health, HealthReport, OperationError, Service

AUTHOR = "incident-agent"
LEVELS = ("INFO", "WARN", "ERROR", "FATAL")
INSPECTION_SECONDS = 5
STABLE_TICKS = 3  # consecutive healthy passes required at the end of a verification

Result = dict[str, Any]


class Operations:
    MUTATING = frozenset(
        {"update_configuration", "restart_service", "redeploy_service", "rollback_deployment"}
    )

    def __init__(self, platform: Platform):
        self.platform = platform

    # ------------------------------------------------------------ inspection

    def discover_resources(self) -> Result:
        self.platform.advance(INSPECTION_SECONDS)
        return {
            "time": _time(self.platform.now),
            "services": [
                {
                    "name": s.name,
                    "kind": s.kind.value,
                    "description": s.description,
                    "version": s.active_deployment.version,
                    "process": s.process.state.value if s.process else "stopped",
                }
                for s in self.platform.services.values()
            ],
            "credentials": list(self.platform.credentials),
        }

    def inspect_service(self, service: str) -> Result:
        target = self._inspect(service)
        process = target.process
        result = {
            "name": target.name,
            "kind": target.kind.value,
            "version": target.active_deployment.version,
            "process": process.state.value,
            "started_at": _time(process.started_at),
            "failed_starts": process.failed_boots,
            "exit_reason": process.exit_reason,
            "listening_on": self.platform.endpoint(target),
            "settings_not_loaded_yet": self._pending(target),
        }
        if "schema_version" in target.data:
            result["schema_version"] = target.data["schema_version"]
            result["connections_by_client"] = {
                s.name: s.process.db_connections
                for s in self.platform.services.values()
                if s.running
                and s.process.db_connections
                and urlsplit(s.process.config.get("DATABASE_URL", "")).hostname == target.host
            }
        if "depth" in target.data:
            result["jobs_waiting"] = target.data["depth"]
        return result

    def inspect_configuration(self, service: str) -> Result:
        target = self._inspect(service)
        descriptions = {s.key: s.description for s in self.platform.release(target).settings}
        return {
            "service": target.name,
            "settings": {
                key: {"value": value, "description": descriptions.get(key, "")}
                for key, value in target.config.items()
            },
            "required_but_unset": [k for k in descriptions if not target.config.get(k, "").strip()],
            "not_loaded_by_running_process": self._pending(target),
            "recent_changes": [
                {
                    "time": _time(c.at),
                    "setting": c.key,
                    "old": c.old,
                    "new": c.new,
                    "author": c.author,
                    "reason": c.reason,
                }
                for c in target.config_changes[-10:]
            ],
        }

    def inspect_logs(
        self, service: str, lines: int = 40, level: str = "INFO", contains: str | None = None
    ) -> Result:
        if level not in LEVELS:
            raise OperationError(f"level must be one of {', '.join(LEVELS)}")
        target = self._inspect(service)
        wanted = LEVELS[LEVELS.index(level) :]
        entries = [
            e
            for e in target.logs
            if e.level in wanted and (not contains or contains.lower() in e.message.lower())
        ]
        return {
            "service": target.name,
            "matching_entries": len(entries),
            "entries": [f"{_time(e.at)} {e.level} {e.message}" for e in entries[-max(1, lines) :]],
        }

    def inspect_dependencies(self, service: str) -> Result:
        target = self._inspect(service)
        config = target.process.config

        def connection(dependency: Dependency) -> str:
            error = self.platform.connection_error(target, config, dependency)
            if error is None and dependency.address_key == "DATABASE_URL":
                error = self.platform.pool_error(target, target.process)
            return error or "ok"

        return {
            "service": target.name,
            "depends_on": [
                {
                    "service": d.target,
                    "configured_address": config.get(d.address_key),
                    "credential": config.get(d.credential_key) if d.credential_key else None,
                    "required": d.required,
                    "connection": connection(d),
                }
                for d in target.process.release.dependencies
            ],
            "used_by": [
                s.name
                for s in self.platform.services.values()
                if any(d.target == target.name for d in self.platform.release(s).dependencies)
            ],
        }

    def inspect_credentials(self, credential_id: str | None = None) -> Result:
        records = self.platform.credentials
        if credential_id is not None and credential_id not in records:
            raise OperationError(
                f"unknown credential {credential_id!r}; known credentials: {', '.join(records)}"
            )
        self.platform.advance(INSPECTION_SECONDS)
        chosen = [records[credential_id]] if credential_id else list(records.values())
        return {
            "note": "Metadata only. Secret values are never available.",
            "credentials": [
                {
                    "id": c.id,
                    "kind": c.kind,
                    "grants_access_to": c.issued_for,
                    "allowed_consumers": list(c.allowed_consumers),
                    "scopes": list(c.scopes),
                    "status": c.status,
                    "created_at": _time(c.created_at),
                    "revoked_at": _time(c.revoked_at) if c.revoked_at else None,
                    "superseded_by": c.superseded_by,
                }
                for c in chosen
            ],
        }

    def inspect_deployment(self, service: str) -> Result:
        target = self._inspect(service)
        history = []
        previous: Deployment | None = None
        for deployment in target.deployments:
            before = previous.config if previous else deployment.config
            history.append(
                {
                    "id": deployment.id,
                    "version": deployment.version,
                    "status": deployment.status,
                    "created_at": _time(deployment.created_at),
                    "author": deployment.author,
                    "reason": deployment.reason,
                    "config_changes_from_previous": {
                        k: {
                            "old": before.get(k),
                            "new": deployment.config.get(k),
                            "set_by": self._setting_author(target, k, deployment),
                        }
                        for k in sorted(before.keys() | deployment.config.keys())
                        if before.get(k) != deployment.config.get(k)
                    },
                }
            )
            previous = deployment
        return {
            "service": target.name,
            "active_deployment": target.active_deployment.id,
            "process": target.process.state.value,
            "history": history[-10:],
            "available_releases": [
                {
                    "version": r.version,
                    "notes": r.notes,
                    "required_settings": [s.key for s in r.settings],
                    "minimum_database_schema": r.minimum_schema,
                }
                for r in target.releases.values()
            ],
        }

    def check_service_health(self, service: str | None = None) -> Result:
        if service is not None:
            target = self._inspect(service)
            return _health(self.platform.health(target))
        self.platform.advance(INSPECTION_SECONDS)
        reports = self.platform.health_of_all()
        return {
            "all_healthy": all(r.status is Health.HEALTHY for r in reports.values()),
            "services": [_health(r) for r in reports.values()],
        }

    # --------------------------------------------------------------- changes

    def update_configuration(self, service: str, setting: str, value: str, reason: str) -> Result:
        old = self.platform.set_config(service, setting, value, AUTHOR, reason)
        return {
            "service": service,
            "setting": setting,
            "old": old,
            "new": value,
            "note": "Stored. The running process keeps its old value until it is restarted or "
            "redeployed.",
            "not_loaded_by_running_process": self._pending(self.platform.service(service)),
        }

    def restart_service(self, service: str, reason: str) -> Result:
        self.platform.service(service)
        self.platform.restart(service)
        return self._outcome(service)

    def redeploy_service(self, service: str, reason: str, version: str | None = None) -> Result:
        deployment = self.platform.deploy(service, version, AUTHOR, reason)
        return {"deployment": deployment.id, "version": deployment.version} | self._outcome(service)

    def rollback_deployment(
        self, service: str, reason: str, deployment_id: str | None = None
    ) -> Result:
        deployment = self.platform.rollback(service, deployment_id, AUTHOR, reason)
        return {"deployment": deployment.id, "version": deployment.version} | self._outcome(service)

    # ---------------------------------------------------------- verification

    def verify_recovery(self, window_seconds: int = 180) -> Result:
        """Watch the platform for a while. Recovery means healthy and still healthy at the end."""
        streak, problems = 0, {}
        ticks = max(STABLE_TICKS, window_seconds // TICK)
        for _ in range(ticks):
            self.platform.advance(TICK)
            reports = self.platform.health_of_all()
            problems = {
                r.service: {"status": r.status.value, "failing_checks": r.failures}
                for r in reports.values()
                if r.status is not Health.HEALTHY
            }
            streak = 0 if problems else streak + 1
        return {
            "recovered": streak >= STABLE_TICKS,
            "observed_seconds": ticks * TICK,
            "healthy_for_last_seconds": streak * TICK,
            "unhealthy_services": problems,
            "settings_not_loaded_yet": {
                s.name: pending
                for s in self.platform.services.values()
                if (pending := self._pending(s))
            },
        }

    # --------------------------------------------------------------- helpers

    def _inspect(self, name: str) -> Service:
        service = self.platform.service(name)
        self.platform.advance(INSPECTION_SECONDS)
        return service

    def _pending(self, service: Service) -> dict[str, dict[str, str | None]]:
        loaded = service.process.config
        return {
            k: {"loaded": loaded.get(k), "stored": service.config.get(k)}
            for k in sorted(loaded.keys() | service.config.keys())
            if loaded.get(k) != service.config.get(k)
        }

    def _setting_author(self, service: Service, key: str, deployment: Deployment) -> str:
        changes = (c for c in reversed(service.config_changes) if c.key == key)
        return next((c.author for c in changes if c.at <= deployment.created_at), deployment.author)

    def _outcome(self, name: str) -> Result:
        service = self.platform.service(name)
        return {
            "service": name,
            "process": service.process.state.value,
            "health": _health(self.platform.health(service)),
        }


def _time(moment) -> str:
    return moment.strftime("%Y-%m-%dT%H:%M:%SZ")


def _health(report: HealthReport) -> Result:
    return {
        "service": report.service,
        "status": report.status.value,
        "checks": [{"name": c.name, "ok": c.ok, "detail": c.detail} for c in report.checks],
    }
