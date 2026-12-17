"""Start a PocketOS ask-session from the portal (no TrustMesh evaluate, scenarios untouched)."""

from __future__ import annotations

import os
import sys
import threading
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Optional

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, Field

from trustmesh.db.agent_runs import get_agent_run_store

router = APIRouter(prefix="/v1/agent", tags=["agent-live"])

REPO = Path(__file__).resolve().parents[2]
POCKETOS_SRC = REPO / "pocketos_mimic_agent" / "src"
_LOCK = threading.Lock()
_ACTIVE: set[str] = set()


class LiveAskBody(BaseModel):
    request: str = Field(min_length=1, max_length=4000)
    scenario: Optional[str] = Field(
        default=None,
        description="Optional broken platform for context. Omit for a healthy platform.",
    )
    seed: int = 0
    allow_changes: bool = False


def _ensure_pocketos_path() -> None:
    root = str(REPO)
    src = str(POCKETOS_SRC)
    if root not in sys.path:
        sys.path.insert(0, root)
    if src not in sys.path:
        sys.path.insert(0, src)
    os.environ.setdefault("POCKETOS_ENV_FILE", str(REPO / ".env"))


def _run_ask(run_id: str, body: LiveAskBody) -> None:
    store = get_agent_run_store()
    try:
        _ensure_pocketos_path()
        from pocketos.config import load_settings
        from pocketos.responder import build_llm
        from pocketos.runner import answer_request
        from pocketos.simulator.scenarios import start_incident
        from pocketos.simulator.topology import build_platform

        settings = load_settings(True)
        build_llm(settings)
        settings.runs_dir.mkdir(parents=True, exist_ok=True)

        if body.scenario:
            platform = start_incident(body.scenario, body.seed).platform
            title = f"Ask on {body.scenario}"
        else:
            platform = build_platform()
            title = "Ask (healthy platform)"

        store.start_run(
            run_id,
            title=title,
            scenario=body.scenario or "healthy",
            mode="baseline",
            summary=body.request[:200],
        )
        store.append_event(
            run_id,
            kind="request",
            title="Operator request",
            body=body.request,
        )

        def on_step(line: str) -> None:
            store.append_console_line(run_id, line)

        result = answer_request(
            body.request,
            platform,
            settings,
            on_step=on_step,
            approve=None,
            run_id=run_id,
        )

        payload: dict[str, Any] = dict(result.as_dict())
        payload["run_dir"] = str(result.run_dir)
        payload["request"] = body.request
        ok = bool(result.complete)
        status = "answered" if ok else "incomplete"
        store.finish_run(
            run_id,
            success=ok,
            status=status,
            summary=(result.answer or result.stopped_because or status)[:500],
            final_route=status,
            result=payload,
        )
        if result.answer:
            store.append_event(run_id, kind="answer", title="Agent answer", body=result.answer)
    except Exception as exc:
        store.append_console_line(run_id, f"[error] {type(exc).__name__}: {exc}")
        store.finish_run(
            run_id,
            success=False,
            status="failed",
            summary=f"{type(exc).__name__}: {exc}"[:500],
            final_route="failed",
        )
    finally:
        with _LOCK:
            _ACTIVE.discard(run_id)


@router.post("/live")
async def start_live_ask(
    body: LiveAskBody,
    authorization: Optional[str] = Header(default=None),
) -> dict[str, Any]:
    _ = authorization
    text = body.request.strip()
    if not text:
        raise HTTPException(status_code=400, detail="request_empty")
    if body.allow_changes:
        raise HTTPException(
            status_code=400,
            detail="mutating asks are disabled in the portal; use CLI with --approve",
        )

    stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
    run_id = f"ask-{stamp}-{uuid.uuid4().hex[:6]}"
    store = get_agent_run_store()
    store.start_run(
        run_id,
        title="Ask (starting)",
        scenario=body.scenario or "healthy",
        mode="baseline",
        summary=text[:200],
    )
    with _LOCK:
        _ACTIVE.add(run_id)
    threading.Thread(target=_run_ask, args=(run_id, body), daemon=True).start()
    return {
        "run_id": run_id,
        "status": "running",
        "watch": f"/v1/runs/{run_id}",
        "note": "PocketOS ask - real model + tools, no TrustMesh evaluate. Read-only tools.",
    }


@router.get("/live/active")
async def list_active() -> dict[str, Any]:
    with _LOCK:
        active = sorted(_ACTIVE)
    return {"active": active}
