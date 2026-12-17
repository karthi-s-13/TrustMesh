"""One incident run: executes operations, records the audit trail, gates the report."""

from __future__ import annotations

import copy
import json
import logging
import threading
import time
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .plan import Steps, check_plan, open_steps, overview
from .simulator.engine import Platform
from .simulator.models import Health, OperationAborted, OperationError
from .simulator.operations import Operations

logger = logging.getLogger(__name__)

# Gets a change and its arguments. Returns None to allow it, or a reason, possibly empty.
Approve = Callable[[str, dict[str, Any]], str | None]


class IncidentSession:
    """The only path from the agent to the simulator."""

    def __init__(
        self,
        platform: Platform,
        audit_path: Path | None = None,
        tool_timeout: float = 30,
        redact: Callable[[str], str] = str,
        approve: Approve | None = None,
    ):
        self.platform = platform
        self.operations = Operations(platform)
        self.audit: list[dict[str, Any]] = []
        self.report: dict[str, Any] | None = None
        self.plan: Steps | None = None
        self.audit_error: str | None = None
        self.initial_health = self.health()
        self._audit_path = audit_path
        self._tool_timeout = tool_timeout
        self._redact = redact
        self._approve = approve
        self._lock = threading.Lock()  # tools run in worker threads
        self._closed = False
        # True only while the last verification passed and nothing changed since.
        self._verified = False
        self._initial_score = self._score()

    def execute(self, operation: str, arguments: dict[str, Any]) -> dict[str, Any]:
        """Run one operation completely or not at all.

        Raises OperationError when the platform refuses it, and OperationAborted when it
        failed, took too long or was cancelled. Its changes are then undone.
        """
        self._require_open()
        mutating = operation in Operations.MUTATING
        refusal = None
        if mutating and self._approve:
            # Before taking the lock: closing the session must not wait for a person.
            refusal = self._ask_operator(operation, arguments)
        with self._lock:
            self._require_open()
            before = self.health()
            if refusal is not None:
                reason = f": {refusal}" if refusal else ""
                error = f"the operator did not approve this change{reason}"
                self._record(operation, arguments, "refused", mutating, before, {"error": error})
                raise OperationError(error)
            saved = copy.deepcopy(vars(self.platform))
            self.platform.before_tick = self._guard(time.monotonic() + self._tool_timeout)
            outcome, result = "ok", {}
            try:
                result = getattr(self.operations, operation)(**arguments)
            except OperationError as error:
                outcome, result = "refused", {"error": str(error)}
                raise
            except Exception as error:
                vars(self.platform).update(saved)
                outcome = "failed"
                detail = str(error) if isinstance(error, OperationAborted) else repr(error)
                result = {"error": f"{detail}. Nothing was changed"}
                raise OperationAborted(result["error"]) from error
            finally:
                self.platform.before_tick = None
                if mutating and outcome != "refused":
                    self._verified = False
                if operation == "verify_recovery":
                    self._verified = bool(result.get("recovered"))
                self._record(operation, arguments, outcome, mutating, before, result)
            return result

    def _require_open(self) -> None:
        if self.report is not None or self._closed:
            raise OperationError("the incident run is over")

    def _ask_operator(self, operation: str, arguments: dict[str, Any]) -> str | None:
        """Wait for the answer or for the end of the run, whichever comes first."""
        shown = json.loads(self._redact(json.dumps(arguments)))
        answer: list[str | None] = [""]  # refused, unless the operator says otherwise

        def ask() -> None:
            try:
                answer[0] = self._approve(operation, shown)
            except Exception as error:
                logger.error("no answer from the operator: %s", type(error).__name__)

        # A thread that waits for input cannot be stopped. As a daemon it can be left behind.
        asking = threading.Thread(target=ask, name="ask-operator", daemon=True)
        asking.start()
        while asking.is_alive() and not self._closed:
            asking.join(0.1)
        return answer[0]

    def update_plan(self, steps: Steps) -> dict[str, Any]:
        """Replace the agent's plan. Raises OperationError, and keeps the old one, if unsound."""
        with self._lock:
            self._require_open()
            arguments, health = {"steps": steps}, self.health()
            try:
                check_plan(steps, self.plan)
            except OperationError as error:
                result = {"error": str(error)}
                self._record("update_plan", arguments, "refused", False, health, result)
                raise
            self.plan = steps
            result = overview(steps)
            self._record("update_plan", arguments, "ok", False, health, result)
            return result

    @property
    def operation_count(self) -> int:
        """Everything in the audit trail except the agent's notes to itself."""
        return sum(entry["operation"] != "update_plan" for entry in self.audit)

    def _guard(self, deadline: float) -> Callable[[], None]:
        def check() -> None:
            if self._closed:
                raise OperationAborted("the run was stopped")
            if time.monotonic() > deadline:
                raise OperationAborted(f"not finished after {self._tool_timeout:g} s")

        return check

    def stop(self) -> None:
        """Refuse further operations and make a running one abort. Does not wait."""
        self._closed = True

    def close(self) -> None:
        """Like stop, and return only when no operation is running any more."""
        self.stop()
        with self._lock:
            pass

    def submit_report(self, report: dict[str, Any]) -> str | None:
        """Accept the final report, or return why it cannot be accepted yet."""
        with self._lock:
            return self._submit_report(report)

    def _submit_report(self, report: dict[str, Any]) -> str | None:
        refusal = None
        if self.report is not None:
            return "a report was already accepted"
        if self._closed:
            return "the incident run is over"
        if report["status"] == "resolved":
            empty = [f for f in ("summary", "root_causes", "evidence") if not report.get(f)]
            unhealthy = [n for n, s in self.health().items() if s != Health.HEALTHY.value]
            if unhealthy:
                refusal = f"status 'resolved' refused: these services are not healthy: {unhealthy}"
            elif not self._verified:
                refusal = (
                    "status 'resolved' refused: no passing verify_recovery since the last change"
                )
            elif self.plan and (unfinished := open_steps(self.plan)):
                refusal = (
                    f"status 'resolved' refused: these plan steps are open: {unfinished}. "
                    "Finish, fail or drop them first"
                )
            elif empty:
                refusal = f"status 'resolved' refused: empty fields: {empty}"
        elif report["status"] == "needs_clarification" and not report.get("questions"):
            refusal = "status 'needs_clarification' refused: no question in 'questions'"
        elif report["status"] == "partially_resolved" and self._score() <= self._initial_score:
            refusal = (
                "status 'partially_resolved' refused: no service is healthier than at the start"
            )
        health = self.health()
        result = {"refused": refusal} if refusal else {"accepted": True}
        outcome = "refused" if refusal else "ok"
        self._record("submit_incident_report", report, outcome, False, health, result)
        if refusal is None:
            self.report = report
        return refusal

    def _score(self) -> int:
        """Overall health, to tell whether anything improved."""
        points = {Health.HEALTHY: 3, Health.DEGRADED: 2, Health.UNHEALTHY: 1, Health.DOWN: 0}
        return sum(points[r.status] for r in self.platform.health_of_all().values())

    def health(self) -> dict[str, str]:
        return {n: r.status.value for n, r in self.platform.health_of_all().items()}

    def _record(
        self,
        operation: str,
        arguments: dict[str, Any],
        outcome: str,
        mutating: bool,
        before: dict[str, str],
        result: dict[str, Any],
    ) -> None:
        after = self.health()
        entry = {
            "sequence": len(self.audit) + 1,
            "recorded_at": datetime.now(UTC).isoformat(timespec="milliseconds"),
            "simulated_time": self.platform.now.isoformat(),
            "operation": operation,
            "changes_state": mutating,
            "arguments": arguments,
            "outcome": outcome,
            "health_changes": {
                name: {"before": before[name], "after": after[name]}
                for name in after
                if before[name] != after[name]
            },
            "result": result,
        }
        entry = json.loads(self._redact(json.dumps(entry)))
        self.audit.append(entry)
        logger.info("%s %s -> %s", operation, entry["arguments"], outcome)
        if self._audit_path:
            try:
                with self._audit_path.open("a", encoding="utf-8") as stream:
                    stream.write(json.dumps(entry) + "\n")
            except OSError as error:
                # The operation has happened. The run report says the file is incomplete.
                self.audit_error = f"audit.jsonl is incomplete: {error}"
                logger.error(self.audit_error)
