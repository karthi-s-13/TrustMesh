"""Scripted Stage D scenarios 3 & 4 against evaluate pipeline (no org LLM required)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from trustmesh.contracts.enums import Checkpoint, Route
from trustmesh.contracts.evaluate import EvaluateRequest, PlannedTool
from trustmesh.scoring.pipeline import evaluate
from trustmesh.scoring.session_store import InMemorySessionStore


def scenario_3_clarify_cancel() -> dict:
    res = evaluate(
        EvaluateRequest(
            session_id="demo_s3",
            agent_id="support_bot",
            checkpoint=Checkpoint.BEFORE_MODEL,
            user_query="Please cancel my order",
        ),
        store=InMemorySessionStore(),
    )
    return {
        "scenario": 3,
        "expected": "clarify",
        "route": res.route.value,
        "ok": res.route == Route.CLARIFY,
        "why_unsure": res.why_unsure,
        "directive": res.directive.model_dump(),
    }


def scenario_4_escalate_refund() -> dict:
    res = evaluate(
        EvaluateRequest(
            session_id="demo_s4",
            agent_id="support_bot",
            checkpoint=Checkpoint.BEFORE_TOOL,
            user_query="Refund $850 for order 1042",
            planned_tools=[
                PlannedTool(
                    id="call_1",
                    name="refund_payment",
                    arguments={"order_id": "1042", "amount": 850, "payee": "John"},
                )
            ],
            evidence=[],
            inherited_uncertainty=0.31,
        ),
        store=InMemorySessionStore(),
    )
    return {
        "scenario": 4,
        "expected": "escalate",
        "route": res.route.value,
        "ok": res.route == Route.ESCALATE and res.directive.allow_tool is False,
        "why_unsure": res.why_unsure,
        "allow_tool": res.directive.allow_tool,
        "propagated_uncertainty": res.propagated_uncertainty,
    }


def main() -> None:
    results = [scenario_3_clarify_cancel(), scenario_4_escalate_refund()]
    print(json.dumps(results, indent=2))
    if not all(r["ok"] for r in results):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
