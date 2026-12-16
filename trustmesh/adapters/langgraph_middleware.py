"""LangGraph-oriented evaluate hooks for teammate agent wiring.

Does not implement an agent — only checkpoint helpers that call TrustMesh.
"""

from __future__ import annotations

from typing import Any, Callable, Dict, List, Optional

from trustmesh.adapters.http_client import EvaluateClient
from trustmesh.contracts.enums import Route
from trustmesh.contracts.evaluate import EvaluateResponse, EvidenceItem, PlannedTool


def planned_tools_from_ai_message(message: Any) -> List[PlannedTool]:
    tool_calls = getattr(message, "tool_calls", None) or []
    out: List[PlannedTool] = []
    for tc in tool_calls:
        if isinstance(tc, dict):
            name = tc.get("name") or (tc.get("function") or {}).get("name")
            args = tc.get("args") or tc.get("arguments") or {}
            tid = tc.get("id")
        else:
            name = getattr(tc, "name", None)
            args = getattr(tc, "args", {}) or {}
            tid = getattr(tc, "id", None)
        if name:
            out.append(PlannedTool(id=tid, name=str(name), arguments=dict(args)))
    return out


class TrustMeshLangGraphHooks:
    def __init__(self, base_url: str = "http://127.0.0.1:8080", agent_id: str = "langgraph_agent") -> None:
        self.client = EvaluateClient(base_url)
        self.agent_id = agent_id
        self.inherited = 0.0
        self.evidence: List[EvidenceItem] = []

    def close(self) -> None:
        self.client.close()

    def before_model(self, *, session_id: str, user_query: str, messages: Optional[list] = None) -> EvaluateResponse:
        res = self.client.before_model(
            session_id=session_id,
            user_query=user_query,
            agent_id=self.agent_id,
            inherited_uncertainty=self.inherited,
            messages=messages or [],
        )
        self.inherited = res.propagated_uncertainty
        return res

    def after_model(
        self,
        *,
        session_id: str,
        user_query: str,
        message: Any,
    ) -> EvaluateResponse:
        content = getattr(message, "content", None)
        if not isinstance(content, str):
            content = str(content or "")
        planned = planned_tools_from_ai_message(message)
        res = self.client.after_model(
            session_id=session_id,
            user_query=user_query,
            draft_answer=content,
            planned_tools=planned,
            evidence=self.evidence,
            agent_id=self.agent_id,
            inherited_uncertainty=self.inherited,
        )
        self.inherited = res.propagated_uncertainty
        return res

    def before_tool(
        self,
        *,
        session_id: str,
        user_query: str,
        tool: PlannedTool,
    ) -> EvaluateResponse:
        res = self.client.before_tool(
            session_id=session_id,
            user_query=user_query,
            tool=tool,
            evidence=self.evidence,
            agent_id=self.agent_id,
            inherited_uncertainty=self.inherited,
        )
        self.inherited = res.propagated_uncertainty
        return res

    def after_tool(
        self,
        *,
        session_id: str,
        user_query: str,
        tool: PlannedTool,
        result: Any,
    ) -> EvaluateResponse:
        item = EvidenceItem(tool=tool.name, arguments=tool.arguments, result=result)
        self.evidence.append(item)
        res = self.client.after_tool(
            session_id=session_id,
            user_query=user_query,
            tool=tool,
            evidence=[item],
            agent_id=self.agent_id,
            inherited_uncertainty=self.inherited,
        )
        self.inherited = res.propagated_uncertainty
        return res

    @staticmethod
    def should_block(res: EvaluateResponse) -> bool:
        return res.route != Route.ANSWER or not res.directive.allow_tool

    def apply_directive_text(self, res: EvaluateResponse, fallback: str = "") -> str:
        return res.directive.replace_assistant_text or fallback
