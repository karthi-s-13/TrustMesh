"""Rules for the plan that the agent keeps for itself. A plan never touches the platform."""

from __future__ import annotations

from collections import Counter
from graphlib import CycleError, TopologicalSorter
from typing import Any

from .simulator.models import OperationError

Steps = list[dict[str, Any]]

MAX_STEPS = 20
OPEN = ("pending", "in_progress")
CLOSED = ("done", "failed", "dropped")


def check_plan(steps: Steps, previous: Steps | None) -> None:
    """Raise OperationError that names everything wrong with a plan."""
    if problems := _problems(steps, previous or []):
        raise OperationError("; ".join(problems))


def open_steps(steps: Steps) -> list[str]:
    return [s["id"] for s in steps if s["status"] in OPEN]


def overview(steps: Steps) -> dict[str, Any]:
    """How many steps have which status, and which of them can start now."""
    counts = Counter(s["status"] for s in steps)
    met = {s["id"] for s in steps if s["status"] in ("done", "dropped")}
    ready = [s["id"] for s in steps if s["status"] == "pending" and met.issuperset(s["depends_on"])]
    return {"steps": {k: counts[k] for k in OPEN + CLOSED if counts[k]}, "can_start": ready}


def _problems(steps: Steps, previous: Steps) -> list[str]:
    if not 1 <= len(steps) <= MAX_STEPS:
        return [f"a plan has 1 to {MAX_STEPS} steps, not {len(steps)}"]
    problems = []
    status = {s["id"]: s["status"] for s in steps}
    if len(status) < len(steps):
        twice = [name for name, count in Counter(s["id"] for s in steps).items() if count > 1]
        problems.append(f"step ids used more than once: {', '.join(twice)}")
    if missing := [s["id"] for s in previous if s["id"] not in status]:
        problems.append(
            f"steps missing from the new plan: {', '.join(missing)}. Keep them, or set them to "
            "dropped with the reason as result"
        )
    active = [s["id"] for s in steps if s["status"] == "in_progress"]
    if len(active) > 1:
        problems.append(f"only one step can be in_progress, not {len(active)}: {', '.join(active)}")
    for step in steps:
        name, needs = step["id"], step["depends_on"]
        if step["status"] in CLOSED and not step["result"].strip():
            problems.append(f"'{name}' is {step['status']} but has no result")
        if unknown := [n for n in needs if n not in status]:
            problems.append(f"'{name}' depends on unknown steps: {', '.join(unknown)}")
        unmet = [f"{n} ({status[n]})" for n in needs if status.get(n) in (*OPEN, "failed")]
        if step["status"] in ("in_progress", "done") and unmet:
            problems.append(
                f"'{name}' cannot be {step['status']} while it depends on {', '.join(unmet)}"
            )
    try:
        TopologicalSorter({s["id"]: s["depends_on"] for s in steps}).prepare()
    except CycleError as error:
        problems.append(f"steps depend on each other in a circle: {', '.join(error.args[1])}")
    return problems
