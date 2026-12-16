"""FastAPI entrypoint — TrustMesh Confidence Evaluation Service."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from trustmesh import __version__
from trustmesh.api import actions as actions_api
from trustmesh.api import admin as admin_api
from trustmesh.api import evaluate as evaluate_api
from trustmesh.api import health as health_api
from trustmesh.api import memory as memory_api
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

    app.include_router(health_api.router)
    app.include_router(evaluate_api.router)
    app.include_router(tickets_api.router)
    app.include_router(actions_api.router)
    app.include_router(memory_api.router)
    app.include_router(admin_api.router)

    return app


app = create_app()
