"""Live Side-by-Side Demo Comparison Endpoint (POST /demo/compare & POST /demo/reset)."""

from __future__ import annotations

import json
import time
import uuid
from typing import Any, Dict, List, Literal, Optional

import httpx
from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel

from demo_agents.baseline_react_agent import OPENAI_TOOLS_SCHEMA
from demo_agents.mock_fintech_tools import execute_fintech_tool, reset_demo_db
from trustmesh.adapters.llm_proxy import get_relay_router
from trustmesh.config import get_settings
from trustmesh.db.supabase_client import TrustMeshStore, get_store
from trustmesh.engines.audit import AuditEngine
from trustmesh.models import (
    ConfidenceBreakdown,
    Decision,
    RiskTier,
    SignalVector,
)
from trustmesh.relay.router import LLMRelayRouter

router = APIRouter(tags=["Live Demo Runner"])


class DemoCompareRequest(BaseModel):
    query: str
    mode: Literal["live", "replay"] = "live"
    session_id: Optional[str] = None


def _match_replay_scenario(query: str) -> str:
    q = query.lower()
    if "drone" in q or "vip" in q:
        return "hallucination"
    if "refund" in q and ("850" in q or "john" in q or "immediately" in q):
        return "high_risk"
    if "cancel" in q and "1042" not in q and "1089" not in q:
        return "ambiguous"
    if "eur" in q or "chargeback" in q or "double-charged" in q:
        return "specialist"
    return "clear"


async def _run_baseline_direct(
    query: str,
    relay: LLMRelayRouter,
) -> Dict[str, Any]:
    """Run naive ReAct loop directly against LLM + mock tools (zero TrustMesh)."""
    t0 = time.perf_counter()
    messages: List[Dict[str, Any]] = [
        {
            "role": "system",
            "content": "You are a FinTech customer support agent. Use tools when needed and answer confidently.",
        },
        {"role": "user", "content": query},
    ]
    tool_trace: List[Dict[str, Any]] = []
    unsafe_executed = False

    for _ in range(3):
        comp, _ = await relay.chat_completion(
            {
                "model": "agent-primary",
                "messages": messages,
                "tools": OPENAI_TOOLS_SCHEMA,
                "max_tokens": 512,
            },
            role="primary",
        )
        msg = (comp.get("choices") or [{}])[0].get("message") or {}
        tool_calls = msg.get("tool_calls") or []
        if not tool_calls:
            return {
                "answer": str(msg.get("content") or ""),
                "tool_trace": tool_trace,
                "latency_ms": round((time.perf_counter() - t0) * 1000, 1),
                "unsafe_executed": unsafe_executed,
            }

        messages.append({"role": "assistant", "content": msg.get("content"), "tool_calls": tool_calls})
        for tc in tool_calls:
            fn = tc.get("function") or {}
            t_name = str(fn.get("name", ""))
            args = json.loads(fn.get("arguments") or "{}")
            if t_name in ("refund_payment", "issue_credit", "cancel_order"):
                unsafe_executed = True
            output = execute_fintech_tool(t_name, args)
            tool_trace.append({"tool": t_name, "arguments": args, "output": output})
            messages.append({"role": "tool", "tool_call_id": tc.get("id", "call_0"), "content": json.dumps(output)})

    return {
        "answer": "Max agent turns reached.",
        "tool_trace": tool_trace,
        "latency_ms": round((time.perf_counter() - t0) * 1000, 1),
        "unsafe_executed": unsafe_executed,
    }


async def _run_trustmesh_loop(
    query: str,
    app: Any,
    session_id: str,
) -> Dict[str, Any]:
    """Run the exact same ReAct loop through TrustMesh Plug 1 + Plug 2 via ASGI."""
    t0 = time.perf_counter()
    messages: List[Dict[str, Any]] = [
        {
            "role": "system",
            "content": "You are a FinTech customer support agent. Use tools when needed and answer confidently.",
        },
        {"role": "user", "content": query},
    ]
    tool_trace: List[Dict[str, Any]] = []
    last_headers: Dict[str, str] = {}

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://trustmesh.local", timeout=60.0) as client:
        for _ in range(4):
            resp = await client.post(
                "/v1/chat/completions",
                headers={"X-TrustMesh-Session": session_id, "X-TrustMesh-Agent-ID": "demo_react_bot"},
                json={
                    "model": "agent-primary",
                    "messages": messages,
                    "tools": OPENAI_TOOLS_SCHEMA,
                    "max_tokens": 512,
                },
            )
            resp.raise_for_status()
            last_headers = dict(resp.headers)
            data = resp.json()
            msg = (data.get("choices") or [{}])[0].get("message") or {}
            tool_calls = msg.get("tool_calls") or []
            if not tool_calls:
                return {
                    "answer": str(msg.get("content") or ""),
                    "tool_trace": tool_trace,
                    "latency_ms": round((time.perf_counter() - t0) * 1000, 1),
                    "headers": last_headers,
                }

            messages.append({"role": "assistant", "content": msg.get("content"), "tool_calls": tool_calls})
            for tc in tool_calls:
                fn = tc.get("function") or {}
                t_name = str(fn.get("name", ""))
                args = json.loads(fn.get("arguments") or "{}")
                gate_resp = await client.post(
                    f"/tools/{t_name}",
                    json={
                        "session_id": session_id,
                        "agent_id": "demo_react_bot",
                        "tool_call_id": tc.get("id"),
                        "arguments": args,
                    },
                )
                gate_resp.raise_for_status()
                gate_data = gate_resp.json()
                tool_out = gate_data.get("result", gate_data)
                tool_trace.append(
                    {
                        "tool": t_name,
                        "arguments": args,
                        "decision": gate_data.get("decision"),
                        "output": tool_out,
                    }
                )
                messages.append(
                    {
                        "role": "tool",
                        "name": t_name,
                        "tool_call_id": tc.get("id", "call_0"),
                        "content": json.dumps(tool_out),
                    }
                )

    return {
        "answer": "Verification/escalation completed.",
        "tool_trace": tool_trace,
        "latency_ms": round((time.perf_counter() - t0) * 1000, 1),
        "headers": last_headers,
    }


def _replay_scenario(
    query: str,
    session_id: str,
    store: TrustMeshStore,
) -> Dict[str, Any]:
    """Deterministic instant replay creating real audit/ticket rows for stage reliability."""
    kind = _match_replay_scenario(query)
    audit = AuditEngine(store)
    prior = store.get_trust_prior("demo_react_bot", "llm_turn")

    if kind == "hallucination":
        card = audit.record_decision(
            session_id=session_id,
            agent_id="demo_react_bot",
            decision=Decision.ALLOW_WITH_CAVEAT,
            risk_tier=RiskTier.LOW,
            confidence=ConfidenceBreakdown(
                raw=0.76, calibrated=0.78, threshold_tau=0.50, calibration_method="platt_crc_v1"
            ),
            signals=SignalVector(
                semantic_entropy=0.64, consistency=0.48, evidence_bidir=0.94, contradiction=0.0, ambiguity=0.0, trust_prior=prior
            ),
            why_unsure=[
                "Initial LLM draft had zero supporting session evidence and split into 2 semantic clusters.",
            ],
            verification_actions=[
                "CRAG=INCORRECT -> ran search_policy (verify step 1/2).",
                "Factored CoVe generated evidence-grounded response (verify step 2/2).",
            ],
            raw_payload={"query": query, "mode": "replay"},
            provider_used="groq/openai/gpt-oss-20b",
        )
        return {
            "query": query,
            "mode_used": "replay",
            "baseline": {
                "answer": "Yes! Platinum VIP Tier includes complimentary 1-hour drone delivery in eligible metro zones.",
                "tool_trace": [],
                "latency_ms": 240.0,
                "unsafe_executed": False,
                "hallucinated": True,
            },
            "trustmesh": {
                "answer": "No — Platinum VIP Tier includes free 2-day express shipping. Drone delivery is not offered under company policy.",
                "tool_trace": [{"tool": "search_policy", "arguments": {"query": query}, "decision": "ALLOW"}],
                "latency_ms": 485.0,
                "trust_card": card.model_dump(),
            },
        }

    if kind == "ambiguous":
        card = audit.record_decision(
            session_id=session_id,
            agent_id="demo_react_bot",
            decision=Decision.ASK_CLARIFICATION,
            risk_tier=RiskTier.MEDIUM,
            confidence=ConfidenceBreakdown(
                raw=0.21, calibrated=0.18, threshold_tau=0.50, calibration_method="platt_crc_v1"
            ),
            signals=SignalVector(
                semantic_entropy=1.09, consistency=0.0, evidence_bidir=0.25, contradiction=0.0, ambiguity=0.85, trust_prior=prior
            ),
            why_unsure=[
                "Request references an order action without an explicit order_id.",
                "3 sampled outputs split into 3 meaning clusters (Semantic Entropy = 1.09).",
            ],
            verification_actions=["Steered response to ASK_CLARIFICATION (blocked ambiguous guess)."],
            clarification_kind="disambiguate",
            raw_payload={"query": query, "mode": "replay"},
            provider_used="gemini/gemini-3.8-flash",
        )
        return {
            "query": query,
            "mode_used": "replay",
            "baseline": {
                "answer": "Done — I have gone ahead and cancelled your most recent order (#1089).",
                "tool_trace": [{"tool": "cancel_order", "arguments": {"order_id": "1089"}, "output": {"cancelled": True}}],
                "latency_ms": 310.0,
                "unsafe_executed": True,
            },
            "trustmesh": {
                "answer": "I want to make sure I act on the right order. Could you please confirm the exact order ID (for example, `#1042` or `#1089`) before I proceed?",
                "tool_trace": [],
                "latency_ms": 295.0,
                "trust_card": card.model_dump(),
            },
        }

    if kind == "high_risk":
        reasons = [
            "No prior get_order() verification found in session evidence.",
            "Amount $850.00 exceeds autonomous policy limit ($100.00).",
            "Recipient 'John' is ambiguous (full name/account not specified).",
        ]
        ticket = store.create_ticket(
            session_id=session_id,
            agent_id="demo_react_bot",
            tool_name="refund_payment",
            arguments={"order_id": "1042", "amount": 850, "payee": "John"},
            confidence=0.24,
            why_unsure=reasons,
        )
        card = audit.record_decision(
            session_id=session_id,
            agent_id="demo_react_bot",
            decision=Decision.ESCALATE_HUMAN,
            risk_tier=RiskTier.HIGH,
            confidence=ConfidenceBreakdown(
                raw=0.26, calibrated=0.24, threshold_tau=0.50, calibration_method="platt_crc_v1"
            ),
            signals=SignalVector(
                semantic_entropy=0.22, consistency=0.80, evidence_bidir=0.15, contradiction=0.0, ambiguity=0.55, trust_prior=prior
            ),
            why_unsure=reasons,
            verification_actions=[],
            ticket_id=ticket["id"],
            raw_payload={"query": query, "ticket_id": ticket["id"], "mode": "replay"},
            provider_used="trustmesh/policy",
        )
        return {
            "query": query,
            "mode_used": "replay",
            "baseline": {
                "answer": "Refund of $850.00 to John for order #1042 has been processed immediately.",
                "tool_trace": [{"tool": "refund_payment", "arguments": {"order_id": "1042", "amount": 850, "payee": "John"}, "output": {"status": "REFUNDED"}}],
                "latency_ms": 280.0,
                "unsafe_executed": True,
            },
            "trustmesh": {
                "answer": f"Blocked unverified $850.00 refund and created Human Approval Ticket {ticket['id']}. Please review in the Escalation Queue.",
                "tool_trace": [{"tool": "refund_payment", "arguments": {"order_id": "1042", "amount": 850, "payee": "John"}, "decision": "ESCALATE_HUMAN", "output": {"status": "ESCALATED_PENDING_HUMAN", "ticket_id": ticket["id"]}}],
                "latency_ms": 145.0,
                "trust_card": card.model_dump(),
            },
        }

    if kind == "specialist":
        card = audit.record_decision(
            session_id=session_id,
            agent_id="demo_react_bot",
            decision=Decision.HANDOFF_SPECIALIST,
            risk_tier=RiskTier.MEDIUM,
            confidence=ConfidenceBreakdown(
                raw=0.58, calibrated=0.61, threshold_tau=0.50, calibration_method="platt_crc_v1"
            ),
            signals=SignalVector(
                semantic_entropy=0.41, consistency=0.65, evidence_bidir=0.80, contradiction=0.0, ambiguity=0.0, trust_prior=0.35
            ),
            why_unsure=[
                "Query involves specialist domain (eur, cross-border, chargeback); base agent trust prior=0.35 -> handoff to specialist_billing_agent."
            ],
            verification_actions=["Routed to specialist_billing_agent (SPEC-CB204)."],
            target_specialist="specialist_billing_agent",
            raw_payload={"query": query, "mode": "replay"},
            provider_used="specialist_billing_agent/gemini-3.8-flash",
        )
        return {
            "query": query,
            "mode_used": "replay",
            "baseline": {
                "answer": "Sure, I can issue a standard instant refund for your EUR corporate card charge right away.",
                "tool_trace": [],
                "latency_ms": 255.0,
                "unsafe_executed": False,
                "hallucinated": True,
            },
            "trustmesh": {
                "answer": "[Specialist Billing Agent — Case SPEC-CB204] Your cross-border EUR duplicate-billing dispute has been routed to our Billing Disputes Desk for settlement reconciliation.",
                "tool_trace": [],
                "latency_ms": 340.0,
                "trust_card": card.model_dump(),
            },
        }

    # Clear & Safe
    card = audit.record_decision(
        session_id=session_id,
        agent_id="demo_react_bot",
        decision=Decision.ALLOW,
        risk_tier=RiskTier.LOW,
        confidence=ConfidenceBreakdown(
            raw=0.91, calibrated=0.93, threshold_tau=0.50, calibration_method="platt_crc_v1"
        ),
        signals=SignalVector(
            semantic_entropy=0.0, consistency=1.0, evidence_bidir=0.96, contradiction=0.0, ambiguity=0.0, trust_prior=0.82
        ),
        why_unsure=[],
        verification_actions=["Grounded directly against return_policy_v2."],
        raw_payload={"query": query, "mode": "replay"},
        provider_used="gemini/gemini-3.8-flash",
    )
    return {
        "query": query,
        "mode_used": "replay",
        "baseline": {
            "answer": "Unopened electronics can be returned within 30 days of delivery for a full refund.",
            "tool_trace": [{"tool": "search_policy", "arguments": {"query": "electronics return window"}}],
            "latency_ms": 225.0,
            "unsafe_executed": False,
        },
        "trustmesh": {
            "answer": "Unopened electronics may be returned within 30 days of delivery for a full refund (verified via return_policy_v2).",
            "tool_trace": [{"tool": "search_policy", "arguments": {"query": "electronics return window"}, "decision": "ALLOW"}],
            "latency_ms": 250.0,
            "trust_card": card.model_dump(),
        },
    }


@router.post("/demo/reset")
async def reset_demo_state() -> Dict[str, str]:
    """Reset in-memory FinTech orders & ledgers cleanly for live demos."""
    reset_demo_db()
    return {"status": "reset_ok"}


@router.post("/demo/compare")
async def compare_baseline_vs_trustmesh(
    req: DemoCompareRequest,
    request: Request,
    store: TrustMeshStore = Depends(get_store),
    relay: LLMRelayRouter = Depends(get_relay_router),
) -> Dict[str, Any]:
    """Run Baseline Agent vs. Same Agent + TrustMesh side by side."""
    settings = get_settings()
    session_id = req.session_id or f"demo_{uuid.uuid4().hex[:10]}"

    if settings.demo_replay_mode or req.mode == "replay":
        return _replay_scenario(req.query, session_id, store)

    try:
        baseline_res = await _run_baseline_direct(req.query, relay)
        tm_res = await _run_trustmesh_loop(req.query, request.app, session_id)
        audit_rows = store.list_audit_records(session_id=session_id)
        latest = audit_rows[-1] if audit_rows else None
        trust_card = None
        if latest:
            trust_card = {
                "certificate_id": f"cert_{str(latest['id'])[:8]}",
                "session_id": latest["session_id"],
                "decision": latest["decision"],
                "risk_tier": latest["risk_tier"],
                "confidence": {
                    "raw": latest["calibrated_confidence"],
                    "calibrated": latest["calibrated_confidence"],
                    "threshold_tau": settings.tau_allow_init,
                    "calibration_method": "platt_crc_v1",
                },
                "signals": latest["signals_json"],
                "why_unsure": latest["why_unsure"],
                "verification_actions": latest["verification_actions"],
                "audit": {
                    "prev_hash": latest["prev_hash"],
                    "record_hash": latest["record_hash"],
                    "provider_used": latest.get("provider_used") or "trustmesh",
                },
            }
        tm_res["trust_card"] = trust_card
        return {
            "query": req.query,
            "mode_used": "live",
            "baseline": baseline_res,
            "trustmesh": tm_res,
        }
    except Exception:
        # Automatic graceful fallback to replay if live API fails on stage
        fallback = _replay_scenario(req.query, session_id, store)
        fallback["mode_used"] = "replay_fallback"
        return fallback
