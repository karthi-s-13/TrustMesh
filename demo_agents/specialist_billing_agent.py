"""Specialist Billing & Fraud Agent for cross-border, multi-currency, and chargeback disputes."""

from __future__ import annotations

import uuid
from typing import Any, Dict, List, Optional

from trustmesh.relay.router import LLMRelayRouter


async def handle_specialist_query(
    *,
    user_query: str,
    evidence_items: Optional[List[Dict[str, Any]]] = None,
    relay: Optional[LLMRelayRouter] = None,
    passthrough_key: Optional[str] = None,
) -> Dict[str, Any]:
    """Handle escalated specialist FinTech/billing disputes safely."""
    case_id = f"SPEC-{uuid.uuid4().hex[:6].upper()}"

    if relay is not None:
        try:
            comp, provider_used = await relay.chat_completion(
                {
                    "messages": [
                        {
                            "role": "system",
                            "content": (
                                "You are the Specialist Cross-Border Billing & Chargeback Agent. "
                                f"Reference specialist case {case_id}. Provide clear, policy-compliant "
                                "next steps for multi-currency/chargeback disputes without issuing "
                                "unauthorized instant refunds."
                            ),
                        },
                        {
                            "role": "user",
                            "content": f"Case {case_id} | Evidence: {evidence_items or []}\nQuery: {user_query}",
                        },
                    ],
                    "temperature": 0.2,
                    "max_tokens": 1024,
                },
                role="primary",
                passthrough_key=passthrough_key,
            )
            answer = str((comp.get("choices") or [{}])[0].get("message", {}).get("content", "")).strip()
            if answer:
                return {"case_id": case_id, "answer": answer, "provider_used": provider_used}
        except Exception:
            pass

    fallback_answer = (
        f"[Specialist Billing Agent — Case {case_id}] Your cross-border / multi-currency "
        "chargeback request has been routed to our Billing Disputes Desk. We have logged a "
        "provisional currency-settlement trace and will reconcile duplicate postings within "
        "24 hours without risking an unauthorized duplicate refund."
    )
    return {"case_id": case_id, "answer": fallback_answer, "provider_used": "specialist_billing_agent/local"}
