"""What a person sees in the terminal while the agent works.

Each line is made from a real event: a tool call of the agent, the result of the simulator, or
the verdict of the independent check. The stage names only sort these events. "Why" is the
agent's own short summary of a call, or the reason that it has to give for a change.
"""

from __future__ import annotations

import json
import time
from collections import Counter
from collections.abc import Callable
from textwrap import shorten
from typing import Any

from .simulator.operations import Operations

WIDTH = 230
INDENT = " " * 11
CHECKS = ("check_service_health", "verify_recovery")


class Console:
    def __init__(self, say: Callable[[str], None]):
        self._say = say
        self._began = time.monotonic()
        self._seen: Counter[str] = Counter()  # results since the last change
        self._changed = False  # since the last look at the health
        self._diagnosed = False

    def stage(self, name: str, text: str = "", *details: str) -> None:
        clock = f"[{time.monotonic() - self._began:6.1f}s] "
        lines = [f"{clock}{name}{'  ' + _line(text) if text else ''}"]
        self._say("\n".join([*lines, *(INDENT + _line(detail) for detail in details if detail)]))

    def detected(self, severity: str, title: str, symptoms: str, health: dict[str, str]) -> None:
        broken = [f"{name}: {status}" for name, status in health.items() if status != "healthy"]
        self.stage("INCIDENT DETECTED", f"{severity} {title}", symptoms, ", ".join(broken))

    def called(self, tool: str, arguments: str, intent: str | None, thought: str) -> None:
        given = _loads(arguments)
        target = given.get("service", "")
        values = ", ".join(
            f"{name}={value}"
            for name, value in given.items()
            if name not in ("service", "reason", "summary", "security_risk")
        )
        call = " ".join(filter(None, (tool, target, f"({values})" if values else "")))
        why = f"Why: {given.get('reason') or intent or thought}"
        if tool in Operations.MUTATING:
            self._evidence()
            if not self._diagnosed:
                self._diagnosed = True
                self.stage("ROOT CAUSE PROPOSED", "as the agent states it", why[5:])
            self.stage("REMEDIATION SELECTED", call, why)
        elif tool == "verify_recovery":
            self.stage("VERIFYING", call, why)
        elif tool == "update_plan":
            steps = [
                f"[{s.get('status')}] {s.get('step') or s.get('id')}"
                for s in given.get("steps", ())
            ]
            self.stage("PLAN UPDATED", "", *steps)
        elif tool == "submit_incident_report":
            self._evidence()
            self.stage("REPORT SUBMITTED", f"the agent claims: {given.get('status')}")
        else:
            self.stage("INVESTIGATING", call, why)

    def returned(self, tool: str, text: str, failed: bool) -> None:
        if not failed and tool not in Operations.MUTATING | {"update_plan"}:
            self._seen[tool] += 1
        name = "RESULT RECEIVED"
        if tool in Operations.MUTATING:
            name = "CHANGE NOT MADE" if failed else "TOOL EXECUTED"
        data = _loads(text)
        self.stage(name, f"{tool}: {text if failed or not data else digest(data)}")
        if tool in Operations.MUTATING:
            self._changed = self._changed or not failed
            health = data.get("health")
            if isinstance(health, dict) and health.get("status") != "healthy":
                self._not_yet(_failing(health))
        elif tool in CHECKS and self._changed and not failed:
            self._changed = False
            broken = _unhealthy(data)
            if broken or not data.get("recovered", data.get("all_healthy")):
                self._not_yet(broken)

    def _not_yet(self, broken: str) -> None:
        self._changed = self._diagnosed = False
        self.stage("NOT RECOVERED YET", "the change was not enough", broken)

    def _evidence(self) -> None:
        if self._seen:
            counts = ", ".join(f"{n} {tool}" for tool, n in self._seen.items())
            self.stage("EVIDENCE COLLECTED", f"from {counts}")
            self._seen.clear()


def digest(data: dict[str, Any]) -> str:
    """The telling part of a result. The full one is in events.jsonl and in the report."""
    if "all_healthy" in data or "recovered" in data:
        good = data.get("recovered", data.get("all_healthy"))
        label = "recovered" if "recovered" in data else "all healthy"
        return f"{label}: {'yes' if good else 'NO'}. {_unhealthy(data)}".strip()
    if "entries" in data:
        entries = data["entries"]
        telling = [e for e in entries if any(w in str(e) for w in ("ERROR", "FATAL", "WARN"))]
        return f"{len(entries)} log lines, the last: {(telling or entries or ['none'])[-1]}"
    if "services" in data:
        names = (f"{s.get('name')} ({s.get('process')})" for s in data["services"])
        return ", ".join(names)
    if "settings" in data and isinstance(data["settings"], dict):
        values = (
            f"{name}={setting.get('value') if isinstance(setting, dict) else setting}"
            for name, setting in data["settings"].items()
        )
        return ", ".join(values)
    if "exit_reason" in data:
        facts = {k: data.get(k) for k in ("process", "version", "listening_on", "exit_reason")}
        told = ", ".join(f"{name}={value}" for name, value in facts.items() if value)
        return f"{data.get('name')}: {told}"
    if "depends_on" in data:
        links = (f"{d.get('service')}: {d.get('connection')}" for d in data["depends_on"])
        return f"{data.get('service')} depends on {'; '.join(links) or 'nothing'}"
    if isinstance(health := data.get("health"), dict):
        return f"{data.get('service')} is {data.get('process')}, {_failing(health)}"
    return json.dumps(data, ensure_ascii=False)


def _unhealthy(data: dict[str, Any]) -> str:
    if isinstance(listed := data.get("unhealthy_services"), dict):
        return "; ".join(f"{name}: {_flat(why)}" for name, why in listed.items())
    services = (s for s in data.get("services", ()) if s.get("status") != "healthy")
    return "; ".join(_failing(service) for service in services)


def _failing(service: dict[str, Any]) -> str:
    bad = [f"{c.get('name')}: {c.get('detail')}" for c in service.get("checks", ()) if not c["ok"]]
    return f"{service.get('service')} {service.get('status')}{f' ({bad[0]})' if bad else ''}"


def _flat(value: Any) -> str:
    return value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)


def _loads(text: str) -> dict[str, Any]:
    try:
        data = json.loads(text)
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def _line(text: str) -> str:
    """One printable line: the text comes from a model or a log."""
    clean = "".join(c if c.isprintable() else " " for c in text)
    return shorten(clean, WIDTH, placeholder=" ...")
