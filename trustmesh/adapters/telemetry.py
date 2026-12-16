"""Mode B: Zero-Key Telemetry Observer endpoint (POST /telemetry)."""

from __future__ import annotations

from typing import Dict

from fastapi import APIRouter, Depends

from trustmesh.db.supabase_client import TrustMeshStore, get_store
from trustmesh.engines.audit import redact_secrets
from trustmesh.models import TelemetryEvent

router = APIRouter(tags=["Mode B - Zero-Key Telemetry"])


@router.post("/telemetry")
async def ingest_telemetry(
    event: TelemetryEvent,
    store: TrustMeshStore = Depends(get_store),
) -> Dict[str, str]:
    """Record sanitized reasoning/draft traces without ever accepting LLM API keys."""
    sanitized_payload = redact_secrets(event.payload)
    sanitized_meta = redact_secrets(event.model_metadata)
    store.add_trace(
        event.session_id,
        event.event_type,
        {"agent_id": event.agent_id, "payload": sanitized_payload, "meta": sanitized_meta},
    )
    return {"status": "recorded", "session_id": event.session_id}
