"""Async Neon mirror for agent_runs — never blocks the hot path.

Local SQLite is source of truth. A background worker upserts finished runs to
Neon only when NEON_BRANCH is not main/prod.
"""

from __future__ import annotations

import json
import logging
import os
import sqlite3
import threading
import time
from typing import Any

from trustmesh.db.agent_runs import DEFAULT_DB, neon_writes_allowed

logger = logging.getLogger(__name__)

_OUTBOX_SCHEMA = """
CREATE TABLE IF NOT EXISTS agent_run_outbox (
  run_id TEXT PRIMARY KEY,
  payload_json TEXT NOT NULL,
  attempts INTEGER NOT NULL DEFAULT 0,
  last_error TEXT,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  synced_at TEXT
);
"""

_PG_SCHEMA = """
CREATE TABLE IF NOT EXISTS public.agent_runs (
  id TEXT PRIMARY KEY,
  title TEXT NOT NULL,
  scenario TEXT,
  mode TEXT NOT NULL DEFAULT 'baseline',
  status TEXT NOT NULL,
  summary TEXT,
  final_route TEXT,
  success BOOLEAN,
  result_json JSONB,
  events_json JSONB,
  created_at TIMESTAMPTZ,
  updated_at TIMESTAMPTZ
);
"""

_worker_started = False
_worker_lock = threading.Lock()


def _now() -> str:
    from datetime import UTC, datetime

    return datetime.now(UTC).isoformat(timespec="seconds")


def enqueue_run_sync(run_id: str, payload: dict[str, Any]) -> None:
    """Queue a finished run for Neon. No-op if Neon writes are blocked."""
    if not neon_writes_allowed():
        return
    path = DEFAULT_DB
    path.parent.mkdir(parents=True, exist_ok=True)
    now = _now()
    with sqlite3.connect(path, timeout=30) as conn:
        conn.executescript(_OUTBOX_SCHEMA)
        conn.execute(
            """
            INSERT INTO agent_run_outbox(run_id, payload_json, attempts, created_at, updated_at)
            VALUES (?, ?, 0, ?, ?)
            ON CONFLICT(run_id) DO UPDATE SET
              payload_json=excluded.payload_json,
              updated_at=excluded.updated_at,
              synced_at=NULL
            """,
            (run_id, json.dumps(payload), now, now),
        )
    ensure_outbox_worker()


def ensure_outbox_worker() -> None:
    global _worker_started
    if not neon_writes_allowed():
        return
    with _worker_lock:
        if _worker_started:
            return
        _worker_started = True
        threading.Thread(target=_worker_loop, name="neon-outbox", daemon=True).start()


def _worker_loop() -> None:
    while True:
        try:
            _drain_once()
        except Exception as exc:
            logger.warning("neon outbox drain failed: %s", type(exc).__name__)
        time.sleep(2.5)


def _drain_once() -> None:
    if not neon_writes_allowed():
        return
    path = DEFAULT_DB
    if not path.exists():
        return
    with sqlite3.connect(path, timeout=30) as conn:
        conn.row_factory = sqlite3.Row
        conn.executescript(_OUTBOX_SCHEMA)
        rows = conn.execute(
            """
            SELECT run_id, payload_json, attempts
            FROM agent_run_outbox
            WHERE synced_at IS NULL AND attempts < 8
            ORDER BY updated_at
            LIMIT 5
            """
        ).fetchall()
    if not rows:
        return

    for row in rows:
        run_id = row["run_id"]
        try:
            payload = json.loads(row["payload_json"])
            _upsert_neon(payload)
            with sqlite3.connect(path, timeout=30) as conn:
                conn.execute(
                    "UPDATE agent_run_outbox SET synced_at=?, updated_at=?, last_error=NULL WHERE run_id=?",
                    (_now(), _now(), run_id),
                )
        except Exception as exc:
            with sqlite3.connect(path, timeout=30) as conn:
                conn.execute(
                    """
                    UPDATE agent_run_outbox
                    SET attempts=attempts+1, last_error=?, updated_at=?
                    WHERE run_id=?
                    """,
                    (f"{type(exc).__name__}: {exc}"[:400], _now(), run_id),
                )


def _upsert_neon(payload: dict[str, Any]) -> None:
    database_url = (os.environ.get("DATABASE_URL") or "").strip()
    if not database_url:
        raise RuntimeError("DATABASE_URL unset")
    try:
        import psycopg
        from psycopg.types.json import Jsonb
    except ImportError as exc:
        raise RuntimeError("psycopg not installed") from exc

    from trustmesh.db.supabase_client import TrustMeshStore

    conninfo = TrustMeshStore._sanitize_pg_uri(database_url)
    with psycopg.connect(conninfo, prepare_threshold=None, connect_timeout=8) as conn:
        with conn.cursor() as cur:
            cur.execute(_PG_SCHEMA)
            cur.execute(
                """
                INSERT INTO public.agent_runs(
                  id, title, scenario, mode, status, summary, final_route, success,
                  result_json, events_json, created_at, updated_at
                ) VALUES (
                  %(id)s, %(title)s, %(scenario)s, %(mode)s, %(status)s, %(summary)s,
                  %(final_route)s, %(success)s, %(result_json)s, %(events_json)s,
                  %(created_at)s::timestamptz, %(updated_at)s::timestamptz
                )
                ON CONFLICT (id) DO UPDATE SET
                  title=EXCLUDED.title,
                  scenario=EXCLUDED.scenario,
                  mode=EXCLUDED.mode,
                  status=EXCLUDED.status,
                  summary=EXCLUDED.summary,
                  final_route=EXCLUDED.final_route,
                  success=EXCLUDED.success,
                  result_json=EXCLUDED.result_json,
                  events_json=EXCLUDED.events_json,
                  updated_at=EXCLUDED.updated_at
                """,
                {
                    "id": payload["id"],
                    "title": payload.get("title") or payload["id"],
                    "scenario": payload.get("scenario"),
                    "mode": payload.get("mode") or "baseline",
                    "status": payload.get("status") or "unknown",
                    "summary": payload.get("summary"),
                    "final_route": payload.get("final_route"),
                    "success": bool(payload.get("success")),
                    "result_json": Jsonb(payload.get("result") or {}),
                    "events_json": Jsonb(payload.get("steps") or payload.get("events") or []),
                    "created_at": payload.get("created_at") or _now(),
                    "updated_at": payload.get("updated_at") or _now(),
                },
            )
        conn.commit()
