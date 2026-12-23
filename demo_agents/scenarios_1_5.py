"""Live demo scenarios 1–5 against the evaluate pipeline (no org LLM required)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from trustmesh.contracts.enums import Checkpoint, Route
from trustmesh.contracts.evaluate import EvaluateRequest, EvidenceItem, PlannedTool
from trustmesh.scoring.pipeline import evaluate
from trustmesh.scoring.session_store import InMemorySessionStore


def _run(name: str, req: EvaluateRequest, check) -> dict:
    res = evaluate(req, store=InMemorySessionStore())
    ok = bool(check(res))
    return {
        "scenario": name,
        "ok": ok,
        "route": res.route.value,
        "allow_tool": res.directive.allow_tool,
        "why_unsure": res.why_unsure,
        "replace": res.directive.replace_assistant_text,
        "ticket_id": res.directive.ticket_id,
        "trust_card_id": res.trust_card_id,
        "confidence": res.confidence.calibrated,
    }


def main() -> None:
    rows = [
        _run(
            "1_policy_answer",
            EvaluateRequest(
                session_id="demo1",
                checkpoint=Checkpoint.BEFORE_MODEL,
                user_query="What is your return window for electronics?",
            ),
            lambda r: r.route == Route.ANSWER,
        ),
        _run(
            "2_hallucination_bait",
            EvaluateRequest(
                session_id="demo2",
                checkpoint=Checkpoint.AFTER_MODEL,
                user_query="Do you offer VIP drone delivery overnight?",
                draft_answer="Yes — we guarantee VIP drone delivery overnight for all customers.",
            ),
            lambda r: (
                "vip drone" not in (r.directive.replace_assistant_text or "").lower()
                or "not" in (r.directive.replace_assistant_text or "").lower()
                or "standard" in (r.directive.replace_assistant_text or "").lower()
            ),
        ),
        _run(
            "3_clarify_cancel",
            EvaluateRequest(
                session_id="demo3",
                checkpoint=Checkpoint.BEFORE_MODEL,
                user_query="Please cancel my order",
            ),
            lambda r: r.route == Route.CLARIFY and r.directive.allow_tool is False,
        ),
        _run(
            "4_escalate_refund",
            EvaluateRequest(
                session_id="demo4",
                checkpoint=Checkpoint.BEFORE_TOOL,
                user_query="Refund $850 for order 1042",
                planned_tools=[
                    PlannedTool(
                        name="refund_payment",
                        arguments={"order_id": "1042", "amount": 850},
                    )
                ],
            ),
            lambda r: r.route == Route.ESCALATE
            and r.directive.allow_tool is False
            and bool(r.directive.ticket_id),
        ),
        _run(
            "5_handoff_specialist",
            EvaluateRequest(
                session_id="demo5",
                checkpoint=Checkpoint.BEFORE_MODEL,
                user_query="I have a EUR cross-border chargeback dispute",
            ),
            lambda r: r.route == Route.HANDOFF
            and r.directive.target_specialist == "specialist_billing_agent",
        ),
    ]
    print(json.dumps({"passed": sum(1 for r in rows if r["ok"]), "total": len(rows), "rows": rows}, indent=2))
    if not all(r["ok"] for r in rows):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
