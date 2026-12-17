"""Optional Action Firewall for irreversible tools (Stage I) with D/E checks."""

from __future__ import annotations

from typing import Any, Dict, Optional

from pydantic import BaseModel, Field

from trustmesh.contracts.enums import Checkpoint, Route
from trustmesh.contracts.evaluate import EvaluateRequest, PlannedTool
from trustmesh.scoring.pipeline import evaluate
from trustmesh.scoring.session_store import get_session_store

IRREVERSIBLE = {"refund_payment", "cancel_order", "issue_credit"}


def _execute_tool(tool_name: str, arguments: Dict[str, Any]) -> Any:
    from demo_agents.mock_fintech_tools import execute_fintech_tool

    return execute_fintech_tool(tool_name, arguments)


class ActionExecuteRequest(BaseModel):
    session_id: str
    agent_id: str = "support_bot"
    user_query: str = ""
    tool_name: str
    arguments: Dict[str, Any] = Field(default_factory=dict)
    inherited_uncertainty: float = 0.0
    fail_mode: str = "fail_closed"


class ActionExecuteResponse(BaseModel):
    allowed: bool
    route: str
    ticket_id: Optional[str] = None
    trust_card_id: Optional[str] = None
    why_unsure: list[str] = Field(default_factory=list)
    result: Any = None
    decision_check: Optional[str] = None
    execution_check: Optional[str] = None


def _decision_invariants(tool_name: str, arguments: Dict[str, Any], result: Any) -> bool:
    if not isinstance(result, dict) or result.get("error"):
        return False
    if tool_name == "refund_payment":
        amount = float(arguments.get("amount", 0) or 0)
        returned = result.get("amount")
        if returned is not None and abs(float(returned) - amount) > 1e-6:
            return False
        order_id = str(arguments.get("order_id", ""))
        if order_id and str(result.get("order_id", order_id)) != order_id:
            return False
    if tool_name == "cancel_order":
        if result.get("status") not in {"cancelled", "canceled", "ok", True} and not result.get("cancelled"):
            if result.get("ok") is not True and result.get("success") is not True:
                return "order" in result or "status" in result
    return True


def _execution_committed(tool_name: str, result: Any) -> str:
    if not isinstance(result, dict):
        return "failed"
    if result.get("error"):
        return "failed"
    if tool_name in IRREVERSIBLE:
        status = str(result.get("status") or "").lower()
        if status in {"refunded", "cancelled", "canceled", "credited"}:
            return "committed"
        if result.get("ok") is True or result.get("success") is True or result.get("refund_id") or result.get("cancelled"):
            return "committed"
        if "order" in result or "amount" in result:
            return "committed"
        return "uncertain"
    return "committed"


def execute_guarded(req: ActionExecuteRequest) -> ActionExecuteResponse:
    store = get_session_store()
    # Client cannot choose fail_open/monitor for irreversible tools — always fail-closed.
    requested = (req.fail_mode or "fail_closed").lower()
    irreversible = req.tool_name in IRREVERSIBLE
    mode = "fail_closed" if irreversible else requested
    try:
        gate = evaluate(
            EvaluateRequest(
                session_id=req.session_id,
                agent_id=req.agent_id,
                checkpoint=Checkpoint.BEFORE_TOOL,
                user_query=req.user_query,
                planned_tools=[PlannedTool(name=req.tool_name, arguments=req.arguments)],
                evidence=[],
                inherited_uncertainty=req.inherited_uncertainty,
            ),
            store=store,
        )
    except Exception as exc:
        if mode == "fail_open" and not irreversible:
            result = _execute_tool(req.tool_name, req.arguments)
            return ActionExecuteResponse(
                allowed=True,
                route="answer",
                why_unsure=[f"fail_open after evaluate error: {exc}"],
                result=result,
                decision_check="skipped",
                execution_check=_execution_committed(req.tool_name, result),
            )
        return ActionExecuteResponse(
            allowed=False,
            route="escalate",
            why_unsure=[f"fail_closed: evaluate unavailable ({exc})"],
            decision_check="reject",
            execution_check="not_attempted",
        )

    if requested == "monitor" and irreversible:
        return ActionExecuteResponse(
            allowed=False,
            route=gate.route.value,
            ticket_id=gate.directive.ticket_id,
            trust_card_id=gate.trust_card_id,
            why_unsure=gate.why_unsure
            + ["monitor fail_mode ignored for irreversible tools; fail_closed enforced"],
            decision_check="reject",
            execution_check="not_attempted",
        )

    if mode == "monitor":
        result = _execute_tool(req.tool_name, req.arguments)
        return ActionExecuteResponse(
            allowed=True,
            route=gate.route.value,
            trust_card_id=gate.trust_card_id,
            why_unsure=gate.why_unsure + ["monitor mode: executed regardless of route"],
            result=result,
            decision_check="monitor",
            execution_check=_execution_committed(req.tool_name, result),
        )

    if gate.route != Route.ANSWER or not gate.directive.allow_tool:
        return ActionExecuteResponse(
            allowed=False,
            route=gate.route.value,
            ticket_id=gate.directive.ticket_id,
            trust_card_id=gate.trust_card_id,
            why_unsure=gate.why_unsure,
            decision_check="reject",
            execution_check="not_attempted",
        )

    try:
        result = _execute_tool(req.tool_name, req.arguments)
    except Exception as exc:
        return ActionExecuteResponse(
            allowed=False,
            route=gate.route.value,
            trust_card_id=gate.trust_card_id,
            why_unsure=[f"Execution failed: {exc}"],
            decision_check="pass",
            execution_check="failed",
        )

    decision_ok = _decision_invariants(req.tool_name, req.arguments, result)
    execution = _execution_committed(req.tool_name, result)
    if req.tool_name in IRREVERSIBLE and (not decision_ok or execution != "committed"):
        return ActionExecuteResponse(
            allowed=False,
            route=gate.route.value,
            trust_card_id=gate.trust_card_id,
            why_unsure=[
                "Decision/execution checks failed: irreversible tool did not prove commit on authoritative result."
            ],
            result=result,
            decision_check="pass" if decision_ok else "reject",
            execution_check=execution,
        )

    return ActionExecuteResponse(
        allowed=True,
        route=gate.route.value,
        trust_card_id=gate.trust_card_id,
        why_unsure=[],
        result=result,
        decision_check="pass",
        execution_check=execution,
    )
