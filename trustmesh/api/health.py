"""Health endpoint for the Confidence Evaluation Service."""

from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter

from trustmesh import __version__
from trustmesh.config import get_settings

router = APIRouter(tags=["health"])


@router.get("/health")
async def health() -> Dict[str, Any]:
    settings = get_settings()
    verifier_configured = bool(settings.get_gemini_keys() or settings.get_groq_keys())
    from trustmesh.scoring.session_store import get_session_store_backend, get_session_store_error

    store_backend = get_session_store_backend()
    store_error = get_session_store_error()
    neon_legacy = False
    try:
        from trustmesh.db.neon_bridge import neon_store_connected

        neon_legacy = neon_store_connected()
    except Exception:
        neon_legacy = False
    return {
        "status": "ok",
        "version": __version__,
        "service": "confidence_evaluation",
        "verifier_configured": verifier_configured,
        "store_backend": store_backend,
        "store_error": store_error,
        "neon_legacy_tables": neon_legacy,
        "neon_branch": settings.neon_branch or None,
    }
