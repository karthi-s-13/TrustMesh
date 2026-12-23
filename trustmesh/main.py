"""FastAPI entrypoint — TrustMesh Confidence Evaluation Service."""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from trustmesh import __version__
from trustmesh.api import actions as actions_api
from trustmesh.api import admin as admin_api
from trustmesh.api import auth as auth_api
from trustmesh.api import evaluate as evaluate_api
from trustmesh.api import health as health_api
from trustmesh.api import memory as memory_api
from trustmesh.api import agent_live as agent_live_api
from trustmesh.api import runs as runs_api
from trustmesh.api import tickets as tickets_api


def create_app() -> FastAPI:
    app = FastAPI(
        title="TrustMesh — Confidence Evaluation Service",
        version=__version__,
        description=(
            "Evaluate agent checkpoints for calibrated confidence, explainable "
            "Trust Cards, and routes (answer / verify / clarify / handoff / escalate)."
        ),
    )

    from trustmesh.config import get_settings

    settings = get_settings()
    origins = [o.strip() for o in (settings.cors_origins or "").split(",") if o.strip()]
    if not origins:
        origins = [
            "http://127.0.0.1:5173",
            "http://localhost:5173",
            "http://127.0.0.1:5174",
            "http://localhost:5174",
            "http://127.0.0.1:4173",
            "http://localhost:4173",
        ]
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def api_key_gate(request: Request, call_next):
        path = request.url.path
        if not path.startswith("/v1/"):
            return await call_next(request)
        if path.startswith("/v1/auth/"):
            return await call_next(request)

        auth = request.headers.get("authorization") or ""
        provided = request.headers.get("x-trustmesh-key") or ""
        bearer = auth[7:].strip() if auth.lower().startswith("bearer ") else ""
        token = provided or bearer

        from trustmesh.auth.store import get_auth_store

        settings_local = get_settings()
        ops_key = (settings_local.trustmesh_api_key or "").strip()
        require = bool(getattr(settings_local, "trustmesh_require_api_key", False)) or bool(ops_key)

        if token.startswith("tm_"):
            rec = get_auth_store().resolve_api_key(token)
            if rec is None:
                return JSONResponse(status_code=401, content={"detail": "unauthorized"})
            request.state.user_id = rec.user_id
            request.state.api_key_id = rec.id
            return await call_next(request)

        if ops_key:
            if token != ops_key:
                return JSONResponse(status_code=401, content={"detail": "unauthorized"})
            return await call_next(request)

        if require and not token:
            return JSONResponse(status_code=401, content={"detail": "unauthorized"})
        return await call_next(request)

    app.include_router(health_api.router)
    app.include_router(auth_api.router)
    app.include_router(evaluate_api.router)
    app.include_router(tickets_api.router)
    app.include_router(actions_api.router)
    app.include_router(memory_api.router)
    app.include_router(admin_api.router)
    app.include_router(runs_api.router)
    app.include_router(agent_live_api.router)

    try:
        from trustmesh.db.neon_outbox import ensure_outbox_worker

        ensure_outbox_worker()
    except Exception:
        pass

    return app


app = create_app()
