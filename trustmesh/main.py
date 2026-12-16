"""FastAPI application entrypoint for the TrustMesh Trust Plane."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from trustmesh import __version__
from trustmesh.adapters import demo_runner, gateway, llm_proxy, telemetry, tickets, tool_firewall
from trustmesh.db.supabase_client import TrustMeshStore, get_store
from trustmesh.engines.audit import verify_audit_chain


def create_app() -> FastAPI:
    """Create and configure the TrustMesh FastAPI instance."""
    app = FastAPI(
        title="TrustMesh — Agent-Agnostic Trust Plane",
        version=__version__,
        description="Zero-code Confidence Estimation, Verification, Policy Gate, and Audit Mesh.",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(llm_proxy.router)
    app.include_router(tool_firewall.router)
    app.include_router(gateway.router)
    app.include_router(telemetry.router)
    app.include_router(tickets.router)
    app.include_router(demo_runner.router)

    @app.get("/health")
    async def health(store: TrustMeshStore = Depends(get_store)) -> Dict[str, Any]:
        return {
            "status": "ok",
            "version": __version__,
            "supabase_connected": store.is_supabase_connected,
        }

    @app.get("/audit")
    async def get_audit_logs(
        session_id: Optional[str] = None,
        store: TrustMeshStore = Depends(get_store),
    ) -> List[Dict[str, Any]]:
        return store.list_audit_records(session_id=session_id)

    @app.get("/audit/verify")
    async def verify_audit(store: TrustMeshStore = Depends(get_store)) -> Dict[str, Any]:
        records = store.list_audit_records()
        valid, failed_seq, message = verify_audit_chain(records)
        return {
            "valid": valid,
            "record_count": len(records),
            "failed_seq_num": failed_seq,
            "message": message,
        }

    @app.get("/trust-memory")
    async def list_all_trust_memory(store: TrustMeshStore = Depends(get_store)) -> List[Dict[str, Any]]:
        if store._pg_conninfo is not None:
            with store._pg_connect() as conn, conn.cursor() as cur:
                cur.execute("select * from public.trust_memory order by updated_at desc")
                rows = cur.fetchall()
                for r in rows:
                    r["id"] = str(r["id"])
                    r["updated_at"] = str(r["updated_at"])
                return list(rows)
        if store._client is not None:
            return list(store._client.table("trust_memory").select("*").execute().data or [])
        return list(store._trust_memory.values())

    @app.get("/trust-memory/{agent_id}/{tool_name}")
    async def get_trust_memory_snapshot(
        agent_id: str,
        tool_name: str,
        domain: str = "fintech",
        store: TrustMeshStore = Depends(get_store),
    ) -> Dict[str, Any]:
        from dataclasses import asdict
        from trustmesh.engines.trust_memory import TrustMemoryEngine

        snap = TrustMemoryEngine(store).get_snapshot(agent_id, tool_name, domain=domain)
        return asdict(snap)

    @app.get("/eval/results")
    async def get_eval_results() -> Dict[str, Any]:
        import json
        from pathlib import Path

        res_path = Path("eval/benchmark_results.json")
        if not res_path.exists():
            return {"status": "not_run", "message": "Run eval/run_benchmark.py first."}
        return json.loads(res_path.read_text(encoding="utf-8"))

    return app


app = create_app()
