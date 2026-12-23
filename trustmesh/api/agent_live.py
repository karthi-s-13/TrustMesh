"""Start a PocketOS ask-session from the portal.

Baseline: PocketOS only (read-only tools).
Gated: same PocketOS ask plus real TrustMesh evaluate at the four checkpoints.
Evaluate scores/routes only — it never executes tools. Mutating asks stay disabled.
"""

from __future__ import annotations

import os
import re
import sys
import threading
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Optional

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, Field

from trustmesh.contracts.enums import Checkpoint, Route
from trustmesh.contracts.evaluate import (
    EvaluateRequest,
    EvidenceItem,
    PlannedTool,
)
from trustmesh.db.agent_runs import get_agent_run_store
from trustmesh.scoring.pipeline import evaluate

router = APIRouter(prefix="/v1/agent", tags=["agent-live"])

REPO = Path(__file__).resolve().parents[2]
POCKETOS_SRC = REPO / "pocketos_mimic_agent" / "src"
_LOCK = threading.Lock()
_ACTIVE: set[str] = set()

_TOOL_RE = re.compile(
    r"\b(discover_resources|inspect_\w+|check_service_health|verify_recovery|"
    r"update_\w+|restart_\w+|redeploy_\w+|rollback_\w+|submit_incident_report)\b"
)

_ROUTE_RANK = {
    Route.ANSWER.value: 0,
    "answered": 0,
    Route.VERIFY.value: 1,
    Route.CLARIFY.value: 2,
    Route.HANDOFF.value: 3,
    Route.ESCALATE.value: 4,
}


class LiveAskBody(BaseModel):
    request: str = Field(min_length=1, max_length=4000)
    scenario: Optional[str] = Field(
        default=None,
        description="Optional broken platform for context. Omit for a healthy platform.",
    )
    seed: int = 0
    allow_changes: bool = False
    gate: bool = Field(
        default=False,
        description="When true, call TrustMesh evaluate at before/after model & tool checkpoints.",
    )


def _ensure_pocketos_path() -> None:
    root = str(REPO)
    src = str(POCKETOS_SRC)
    if root not in sys.path:
        sys.path.insert(0, root)
    if src not in sys.path:
        sys.path.insert(0, src)
    os.environ.setdefault("POCKETOS_ENV_FILE", str(REPO / ".env"))


def _tool_name(title: str) -> Optional[str]:
    match = _TOOL_RE.search(str(title or ""))
    return match.group(1) if match else None


def _tool_pairs_from_events(events: list[dict[str, Any]]) -> list[tuple[str, str]]:
    pairs: list[tuple[str, str]] = []
    pending: Optional[str] = None
    for event in events:
        kind = str(event.get("kind") or "")
        title = str(event.get("title") or "")
        body = str(event.get("body") or event.get("note") or "")
        if kind in {"investigating", "tool_executed", "verifying", "console"}:
            name = _tool_name(title) or _tool_name(body)
            if name and kind != "console":
                pending = name
                pairs.append((name, ""))
        elif kind == "result_received" and pending:
            tip = (title or body).strip()
            pairs[-1] = (pending, tip[:400])
            pending = None
    seen: dict[str, str] = {}
    for name, tip in pairs:
        seen[name] = tip or seen.get(name, "")
    return list(seen.items())


def _call_evaluate(
    *,
    session_id: str,
    checkpoint: Checkpoint,
    user_query: str,
    draft_answer: Optional[str] = None,
    planned_tools: Optional[list[PlannedTool]] = None,
    evidence: Optional[list[EvidenceItem]] = None,
    inherited_uncertainty: float = 0.0,
) -> dict[str, Any]:
    try:
        req = EvaluateRequest(
            session_id=session_id,
            agent_id="live_agent",
            checkpoint=checkpoint,
            user_query=user_query,
            draft_answer=draft_answer,
            planned_tools=planned_tools or [],
            evidence=evidence or [],
            inherited_uncertainty=inherited_uncertainty,
        )
        resp = evaluate(req, persist=True, run_verify_loop=False)
        return {
            "checkpoint": checkpoint.value,
            "route": resp.route.value if hasattr(resp.route, "value") else str(resp.route),
            "confidence": float(resp.confidence.calibrated),
            "why_unsure": list(resp.why_unsure or []),
            "directive": {
                "allow_tool": bool(resp.directive.allow_tool),
                "strip_tool_calls": bool(resp.directive.strip_tool_calls),
                "replace_assistant_text": resp.directive.replace_assistant_text,
                "ticket_id": resp.directive.ticket_id,
                "verification_actions": list(resp.directive.verification_actions or []),
            },
            "trust_card_id": resp.trust_card_id,
            "propagated_uncertainty": float(resp.propagated_uncertainty),
        }
    except Exception as exc:
        return {
            "checkpoint": checkpoint.value,
            "route": Route.ANSWER.value,
            "confidence": 0.5,
            "why_unsure": [f"evaluate_error: {type(exc).__name__}: {exc}"],
            "directive": {
                "allow_tool": True,
                "strip_tool_calls": False,
                "replace_assistant_text": None,
                "ticket_id": None,
                "verification_actions": [],
            },
            "trust_card_id": None,
            "propagated_uncertainty": min(1.0, max(0.0, inherited_uncertainty)),
        }


def _answer_from_events(events: list[dict[str, Any]]) -> str:
    for event in reversed(events):
        kind = str(event.get("kind") or "")
        body = str(event.get("body") or event.get("note") or "").strip()
        title = str(event.get("title") or "").strip()
        if kind == "answer" and body:
            return body
        if kind == "console" and body and not title.upper().startswith(
            (
                "INVESTIGATING",
                "RESULT RECEIVED",
                "REQUEST ",
                "VERIFYING",
                "TOOL ",
                "PLAN ",
            )
        ):
            if len(body) > 40:
                return body
    return ""


def _worst_route(routes: list[str], fallback: str) -> str:
    best = fallback or Route.ANSWER.value
    best_rank = _ROUTE_RANK.get(best, 0)
    for route in routes:
        key = str(route or "").lower()
        rank = _ROUTE_RANK.get(key, 0)
        if rank > best_rank:
            best = key
            best_rank = rank
    return best


def _run_trustmesh_gates(
    *,
    session_id: str,
    user_query: str,
    answer: str,
    tool_pairs: list[tuple[str, str]],
) -> dict[str, Any]:
    gates: list[dict[str, Any]] = []
    uncertainty = 0.0

    before_model = _call_evaluate(
        session_id=session_id,
        checkpoint=Checkpoint.BEFORE_MODEL,
        user_query=user_query,
        inherited_uncertainty=uncertainty,
    )
    gates.append(before_model)
    uncertainty = float(before_model["propagated_uncertainty"])

    planned = [
        PlannedTool(name=name, arguments={})
        for name, _ in tool_pairs
    ]
    after_model = _call_evaluate(
        session_id=session_id,
        checkpoint=Checkpoint.AFTER_MODEL,
        user_query=user_query,
        draft_answer=(answer or "")[:2000] or None,
        planned_tools=planned,
        inherited_uncertainty=uncertainty,
    )
    gates.append(after_model)
    uncertainty = float(after_model["propagated_uncertainty"])

    before_tool = _call_evaluate(
        session_id=session_id,
        checkpoint=Checkpoint.BEFORE_TOOL,
        user_query=user_query,
        planned_tools=planned,
        inherited_uncertainty=uncertainty,
    )
    gates.append(before_tool)
    uncertainty = float(before_tool["propagated_uncertainty"])

    evidence = [
        EvidenceItem(tool=name, arguments={}, result=tip or {"ok": True})
        for name, tip in tool_pairs
    ]
    after_tool = _call_evaluate(
        session_id=session_id,
        checkpoint=Checkpoint.AFTER_TOOL,
        user_query=user_query,
        evidence=evidence,
        inherited_uncertainty=uncertainty,
    )
    gates.append(after_tool)

    routes = [g["route"] for g in gates]
    final_route = _worst_route(routes, Route.ANSWER.value)
    last = gates[-1]
    return {
        "gates": gates,
        "final_route": final_route,
        "confidence": last.get("confidence"),
        "trust_card_ids": [g["trust_card_id"] for g in gates if g.get("trust_card_id")],
    }


def _run_ask(run_id: str, body: LiveAskBody) -> None:
    store = get_agent_run_store()
    mode = "gated" if body.gate else "baseline"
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
        if body.gate:
            title = f"{title} · TrustMesh gated"

        store.start_run(
            run_id,
            title=title,
            scenario=body.scenario or "healthy",
            mode=mode,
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

        pocketos_timeout = 75.0
        result = None
        timed_out = False
        holder: dict[str, Any] = {}
        done = threading.Event()

        def _pocketos_worker() -> None:
            try:
                holder["result"] = answer_request(
                    body.request,
                    platform,
                    settings,
                    on_step=on_step,
                    approve=None,
                    run_id=run_id,
                )
            except Exception as exc:  # noqa: BLE001 — surface into holder
                holder["error"] = exc
            finally:
                done.set()

        threading.Thread(target=_pocketos_worker, daemon=True).start()
        if not done.wait(timeout=pocketos_timeout):
            timed_out = True
            store.append_console_line(
                run_id,
                f"[trustmesh] PocketOS timed out after {int(pocketos_timeout)}s; "
                "continuing with evaluate on partial trajectory.",
            )
        elif "error" in holder:
            raise holder["error"]
        else:
            result = holder.get("result")

        snapshot = store.get_run(run_id) or {}
        events = snapshot.get("steps") or snapshot.get("events") or []
        tool_pairs = _tool_pairs_from_events(events)

        if result is not None:
            payload: dict[str, Any] = dict(result.as_dict())
            payload["run_dir"] = str(result.run_dir)
            answer_text = str(result.answer or "").strip()
            ok = bool(result.complete)
            status = "answered" if ok else "incomplete"
            stopped = result.stopped_because
        else:
            answer_text = _answer_from_events(events)
            payload = {
                "complete": bool(answer_text),
                "request": body.request,
                "answer": answer_text or None,
                "timed_out": timed_out,
                "operations": [],
            }
            ok = bool(answer_text)
            status = "answered" if ok else "incomplete"
            stopped = "pocketos_timeout" if timed_out else status

        payload["request"] = body.request
        if timed_out:
            payload["timed_out"] = True
        final_route = status

        if body.gate:
            if not tool_pairs:
                for op in payload.get("operations") or []:
                    name = _tool_name(str(op))
                    if name:
                        tool_pairs.append((name, ""))
            tm = _run_trustmesh_gates(
                session_id=run_id,
                user_query=body.request,
                answer=answer_text,
                tool_pairs=tool_pairs,
            )
            payload["trustmesh"] = tm
            final_route = tm["final_route"]
            store.append_event(
                run_id,
                kind="trustmesh",
                title=f"TrustMesh · {final_route}",
                body=f"gates={len(tm['gates'])} route={final_route}",
                payload=tm,
            )

        store.finish_run(
            run_id,
            success=ok,
            status=status,
            summary=(answer_text or stopped or status)[:500],
            final_route=final_route,
            result=payload,
        )
        if answer_text:
            store.append_event(
                run_id,
                kind="answer",
                title="Agent answer",
                body=answer_text,
            )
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
    mode = "gated" if body.gate else "baseline"
    store.start_run(
        run_id,
        title="Ask (starting)" + (" · gated" if body.gate else ""),
        scenario=body.scenario or "healthy",
        mode=mode,
        summary=text[:200],
    )
    with _LOCK:
        _ACTIVE.add(run_id)
    threading.Thread(target=_run_ask, args=(run_id, body), daemon=True).start()
    note = (
        "PocketOS ask + TrustMesh evaluate at 4 checkpoints. Evaluate scores only; "
        "read-only PocketOS tools; no Action Firewall execute."
        if body.gate
        else "PocketOS ask - real model + tools, no TrustMesh evaluate. Read-only tools."
    )
    return {
        "run_id": run_id,
        "status": "running",
        "gate": body.gate,
        "watch": f"/v1/runs/{run_id}",
        "note": note,
    }


@router.get("/live/active")
async def list_active() -> dict[str, Any]:
    with _LOCK:
        active = sorted(_ACTIVE)
    return {"active": active}
