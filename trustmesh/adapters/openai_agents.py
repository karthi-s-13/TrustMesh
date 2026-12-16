"""OpenAI Agents SDK-oriented evaluate hooks (teammate wiring helpers)."""

from __future__ import annotations

import json
from typing import Any, Dict, List, Optional

from trustmesh.adapters.http_client import EvaluateClient
from trustmesh.contracts.enums import Route
from trustmesh.contracts.evaluate import EvaluateResponse, EvidenceItem, PlannedTool


def tools_from_openai_tool_calls(tool_calls: Any) -> List[PlannedTool]:
    out: List[PlannedTool] = []
    for tc in tool_calls or []:
        if isinstance(tc, dict):
            fn = tc.get("function") or {}
            name = fn.get("name") or tc.get("name")
            raw = fn.get("arguments") or tc.get("arguments") or "{}"
            tid = tc.get("id")
        else:
            fn = getattr(tc, "function", None)
            name = getattr(fn, "name", None) if fn else getattr(tc, "name", None)
            raw = getattr(fn, "arguments", "{}") if fn else "{}"
            tid = getattr(tc, "id", None)
        try:
            args = json.loads(raw) if isinstance(raw, str) else dict(raw or {})
        except json.JSONDecodeError:
            args = {}
        if name:
            out.append(PlannedTool(id=tid, name=str(name), arguments=args))
    return out


class TrustMeshOpenAIAgentsHooks:
    def __init__(self, base_url: str = "http://127.0.0.1:8080", agent_id: str = "openai_agents") -> None:
        self.client = EvaluateClient(base_url)
        self.agent_id = agent_id
        self.inherited = 0.0
        self.evidence: List[EvidenceItem] = []

    def close(self) -> None:
        self.client.close()

    def gate_user_message(self, *, session_id: str, user_query: str) -> EvaluateResponse:
        res = self.client.before_model(
            session_id=session_id,
            user_query=user_query,
            agent_id=self.agent_id,
            inherited_uncertainty=self.inherited,
        )
        self.inherited = res.propagated_uncertainty
        return res

    def gate_assistant_message(
        self,
        *,
        session_id: str,
        user_query: str,
        content: Optional[str],
        tool_calls: Any = None,
    ) -> EvaluateResponse:
        res = self.client.after_model(
            session_id=session_id,
            user_query=user_query,
            draft_answer=content,
            planned_tools=tools_from_openai_tool_calls(tool_calls),
            evidence=self.evidence,
            agent_id=self.agent_id,
            inherited_uncertainty=self.inherited,
        )
        self.inherited = res.propagated_uncertainty
        return res

    def gate_tool(
        self,
        *,
        session_id: str,
        user_query: str,
        name: str,
        arguments: Dict[str, Any],
        tool_call_id: Optional[str] = None,
    ) -> EvaluateResponse:
        tool = PlannedTool(id=tool_call_id, name=name, arguments=arguments)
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

    def remember_tool_result(
        self,
        *,
        session_id: str,
        user_query: str,
        name: str,
        arguments: Dict[str, Any],
        result: Any,
        tool_call_id: Optional[str] = None,
    ) -> EvaluateResponse:
        tool = PlannedTool(id=tool_call_id, name=name, arguments=arguments)
        item = EvidenceItem(tool=name, arguments=arguments, result=result)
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
    def allowed(res: EvaluateResponse) -> bool:
        return res.route == Route.ANSWER and res.directive.allow_tool
