"""POST /v1/evaluate — Confidence Evaluation Service."""

from __future__ import annotations

import asyncio

from fastapi import APIRouter, HTTPException

from trustmesh.config import get_settings
from trustmesh.contracts.evaluate import EvaluateRequest, EvaluateResponse
from trustmesh.relay.deps import get_relay_router
from trustmesh.scoring.audit_log import get_audit_log
from trustmesh.scoring.pipeline import evaluate, evaluate_async
from trustmesh.scoring.session_store import get_session_store

router = APIRouter(prefix="/v1", tags=["evaluate"])


@router.post("/evaluate", response_model=EvaluateResponse)
async def evaluate_endpoint(req: EvaluateRequest) -> EvaluateResponse:
    """Fast path is always local (ms). Verifier LLM only for VERIFY + high risk/doubt."""
    settings = get_settings()
    store = get_session_store()
    use_relay = (
        not settings.force_heuristic_verify
        and bool(settings.get_gemini_keys() or settings.get_groq_keys())
    )
    # Default: sync heuristics — milliseconds. Opt into LLM verify path only when needed.
    if not use_relay or settings.prefer_fast_evaluate:
        return evaluate(req, store=store)

    budget = max(6.0, float(settings.request_timeout_seconds))
    try:
        return await asyncio.wait_for(
            evaluate_async(req, store=store, relay=get_relay_router()),
            timeout=budget,
        )
    except (asyncio.TimeoutError, Exception):
        return evaluate(req, store=store)


@router.get("/trust-cards/{trust_card_id}")
async def get_trust_card(trust_card_id: str) -> dict:
    card = get_session_store().get_trust_card(trust_card_id)
    if card is None:
        raise HTTPException(status_code=404, detail="trust_card_not_found")
    return card


@router.get("/audit")
async def list_audit(session_id: str | None = None) -> dict:
    log = get_audit_log()
    return {
        "records": log.list_records(session_id=session_id),
        "chain": log.verify_chain(),
    }
