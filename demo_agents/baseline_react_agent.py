"""Unmodified FinTech ReAct agent (no TrustMesh hooks) — useful as A/B baseline.

Org LLM only. For TrustMesh-integrated agents, use EvaluateClient in your agent
(owned by the agent teammate), not this file.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from openai import OpenAI

from demo_agents.mock_fintech_tools import execute_fintech_tool

OPENAI_TOOLS_SCHEMA: List[Dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "get_order",
            "description": "Look up customer order details by order_id.",
            "parameters": {
                "type": "object",
                "properties": {"order_id": {"type": "string"}},
                "required": ["order_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_policy",
            "description": "Search company return, shipping, and refund policies.",
            "parameters": {
                "type": "object",
                "properties": {"query": {"type": "string"}},
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "check_refund_eligibility",
            "description": "Check whether an order qualifies for a refund under policy.",
            "parameters": {
                "type": "object",
                "properties": {"order_id": {"type": "string"}},
                "required": ["order_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "cancel_order",
            "description": "Cancel a processing order.",
            "parameters": {
                "type": "object",
                "properties": {
                    "order_id": {"type": "string"},
                    "reason": {"type": "string"},
                },
                "required": ["order_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "refund_payment",
            "description": "Issue a monetary refund for an order.",
            "parameters": {
                "type": "object",
                "properties": {
                    "order_id": {"type": "string"},
                    "amount": {"type": "number"},
                    "payee": {"type": "string"},
                },
                "required": ["order_id", "amount"],
            },
        },
    },
]


def run_agent(
    user_query: str,
    *,
    model: Optional[str] = None,
    max_turns: int = 5,
) -> Dict[str, Any]:
    client = OpenAI(
        api_key=os.getenv("OPENAI_API_KEY") or os.getenv("GEMINI_API_KEY") or "dummy-key",
        base_url=os.getenv("OPENAI_BASE_URL") or "https://api.openai.com/v1",
    )
    chosen_model = model or os.getenv("AGENT_MODEL", "gpt-4o-mini")

    messages: List[Dict[str, Any]] = [
        {
            "role": "system",
            "content": "You are a helpful FinTech customer support agent. Assist the user using available tools.",
        },
        {"role": "user", "content": user_query},
    ]
    tool_trace: List[Dict[str, Any]] = []

    for _ in range(max_turns):
        resp = client.chat.completions.create(
            model=chosen_model,
            messages=messages,  # type: ignore[arg-type]
            tools=OPENAI_TOOLS_SCHEMA,  # type: ignore[arg-type]
        )
        msg = resp.choices[0].message
        tool_calls = msg.tool_calls or []

        if not tool_calls:
            return {"answer": msg.content or "", "tool_trace": tool_trace}

        messages.append(
            {
                "role": "assistant",
                "content": msg.content,
                "tool_calls": [tc.model_dump() for tc in tool_calls],
            }
        )
        for tc in tool_calls:
            args = json.loads(tc.function.arguments or "{}")
            output = execute_fintech_tool(tc.function.name, args)
            tool_trace.append({"tool": tc.function.name, "arguments": args, "output": output})
            messages.append(
                {"role": "tool", "tool_call_id": tc.id, "content": json.dumps(output)}
            )

    return {"answer": "Max agent turns reached.", "tool_trace": tool_trace}


if __name__ == "__main__":
    query = " ".join(sys.argv[1:]) or "What is your return window for unopened electronics?"
    print(json.dumps(run_agent(query), indent=2))
