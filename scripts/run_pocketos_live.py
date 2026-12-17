"""Run PocketOS without TrustMesh evaluate; stream console lines into the agent_runs DB."""

from __future__ import annotations

import argparse
import json
import os
import sys
import uuid
from datetime import UTC, datetime
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
POCKETOS = REPO / "pocketos_mimic_agent"
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(POCKETOS / "src"))

os.environ.setdefault("POCKETOS_ENV_FILE", str(REPO / ".env"))


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scenario", nargs="?", default="cascading-config")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--full", action="store_true", help="use default (non-light) models")
    args = parser.parse_args()
    light = not args.full

    from pocketos.config import load_settings
    from pocketos.responder import build_llm
    from pocketos.runner import run_incident
    from pocketos.simulator.scenarios import start_incident
    from trustmesh.db.agent_runs import get_agent_run_store, neon_writes_allowed

    store = get_agent_run_store()
    settings = load_settings(light)
    build_llm(settings)
    settings.runs_dir.mkdir(parents=True, exist_ok=True)

    incident = start_incident(args.scenario, args.seed)
    stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
    run_id = f"pocketos-{stamp}-{uuid.uuid4().hex[:6]}"
    title = f"PocketOS {incident.scenario.id}"
    store.start_run(
        run_id,
        title=title,
        scenario=incident.scenario.id,
        mode="baseline",
        summary="starting",
    )
    print(f"Recording to {store.path}", flush=True)
    neon = (
        "allowed"
        if neon_writes_allowed()
        else "blocked (NEON_BRANCH=main; using local SQLite only)"
    )
    print(f"Neon writes: {neon}", flush=True)
    print(f"Live run id: {run_id}", flush=True)
    print("Open dashboard → Runs (polls /v1/runs)", flush=True)

    def on_step(line: str) -> None:
        print(line, flush=True)
        store.append_console_line(run_id, line)

    print(f"Running {incident.scenario.id} with {settings.model} (light={light})", flush=True)
    result = run_incident(incident, settings, on_step=on_step, run_id=run_id)

    payload = dict(result.as_dict())
    payload["run_dir"] = str(result.run_dir)
    if result.success:
        status, route, summary = "resolved", "resolved", "resolved + independent verification passed"
    elif result.report and result.report.get("status") == "needs_clarification":
        status, route, summary = "needs_clarification", "clarify", "needs clarification"
    else:
        status = "failed"
        route = (result.report or {}).get("status") or result.stopped_because
        summary = result.stopped_because

    store.finish_run(
        run_id,
        success=result.success,
        status=status,
        summary=summary,
        final_route=route,
        result=payload,
    )
    questions = (result.report or {}).get("questions") or []
    if questions:
        lines = [
            (q if isinstance(q, str) else (q.get("text") if isinstance(q, dict) else str(q)))
            for q in questions
        ]
        store.append_event(
            run_id,
            kind="questions",
            title="QUESTIONS FOR A PERSON",
            body="\n".join(f"- {line}" for line in lines if line),
        )
    store.append_console_line(run_id, f"[done] status={status} success={result.success}")

    print("-" * 72, flush=True)
    print(json.dumps(payload, indent=2), flush=True)
    print(f"DB run id: {run_id}", flush=True)
    print(f"Report: {result.run_dir / 'report.html'}", flush=True)
    return 0 if result.success else 1


if __name__ == "__main__":
    raise SystemExit(main())
