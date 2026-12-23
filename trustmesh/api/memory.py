"""Neon-backed trust memory and eval run reads."""

from __future__ import annotations

from typing import Any, Dict, List

from fastapi import APIRouter

from trustmesh.db.neon_bridge import list_eval_runs, list_trust_memory_rows, neon_store_connected

router = APIRouter(prefix="/v1", tags=["memory"])


@router.get("/trust-memory")
async def get_trust_memory() -> Dict[str, Any]:
    return {
        "connected": neon_store_connected(),
        "rows": list_trust_memory_rows(),
    }


@router.get("/eval-runs")
async def get_eval_runs() -> List[Dict[str, Any]]:
    return list_eval_runs()
