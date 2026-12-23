"""Hook adapter helpers for LangGraph / OpenAI Agents wiring."""

from __future__ import annotations

from trustmesh.adapters.langgraph_middleware import planned_tools_from_ai_message
from trustmesh.adapters.openai_agents import tools_from_openai_tool_calls


def test_langgraph_tool_parse():
    class Msg:
        tool_calls = [{"name": "get_order", "args": {"order_id": "1042"}, "id": "1"}]

    tools = planned_tools_from_ai_message(Msg())
    assert len(tools) == 1
    assert tools[0].name == "get_order"
    assert tools[0].arguments["order_id"] == "1042"


def test_openai_tool_parse():
    tools = tools_from_openai_tool_calls(
        [{"id": "call_1", "function": {"name": "refund_payment", "arguments": '{"amount": 40}'}}]
    )
    assert tools[0].name == "refund_payment"
    assert tools[0].arguments["amount"] == 40
