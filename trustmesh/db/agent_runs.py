"""Local persistence for PocketOS (and future agent) runs — no TrustMesh evaluate.

Uses SQLite under data/ by default. Neon writes are refused when NEON_BRANCH=main.
"""

from __future__ import annotations

import json
import os
import sqlite3
import threading
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DB = REPO_ROOT / "data" / "agent_runs.sqlite3"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS agent_runs (
  id TEXT PRIMARY KEY,
  title TEXT NOT NULL,
  scenario TEXT,
  mode TEXT NOT NULL DEFAULT 'baseline',
  status TEXT NOT NULL DEFAULT 'running',
  summary TEXT,
  final_route TEXT,
  success INTEGER,
  result_json TEXT,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS agent_run_events (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  run_id TEXT NOT NULL,
  seq INTEGER NOT NULL,
  kind TEXT NOT NULL,
  title TEXT,
  body TEXT,
  payload_json TEXT,
  created_at TEXT NOT NULL,
  UNIQUE(run_id, seq)
);
CREATE INDEX IF NOT EXISTS idx_agent_run_events_run ON agent_run_events (run_id, seq);
"""


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


class AgentRunStore:
    def __init__(self, path: Path | None = None) -> None:
        self.path = Path(path or os.environ.get("AGENT_RUNS_DB") or DEFAULT_DB)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._seqs: Dict[str, int] = {}
        with self._connect() as conn:
            conn.executescript(_SCHEMA)

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path, timeout=30, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        return conn

    def start_run(
        self,
        run_id: str,
        *,
        title: str,
        scenario: str | None = None,
        mode: str = "baseline",
        summary: str = "running",
    ) -> Dict[str, Any]:
        now = _now()
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO agent_runs(id, title, scenario, mode, status, summary, created_at, updated_at)
                VALUES (?, ?, ?, ?, 'running', ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                  title=excluded.title,
                  scenario=excluded.scenario,
                  mode=excluded.mode,
                  status='running',
                  summary=excluded.summary,
                  updated_at=excluded.updated_at
                """,
                (run_id, title, scenario, mode, summary, now, now),
            )
            self._seqs[run_id] = 0
        return self.get_run(run_id) or {"id": run_id}

    def append_event(
        self,
        run_id: str,
        *,
        kind: str,
        title: str = "",
        body: str = "",
        payload: dict | None = None,
    ) -> int:
        with self._lock, self._connect() as conn:
            seq = self._seqs.get(run_id)
            if seq is None:
                row = conn.execute(
                    "SELECT COALESCE(MAX(seq), 0) AS m FROM agent_run_events WHERE run_id=?",
                    (run_id,),
                ).fetchone()
                seq = int(row["m"]) if row else 0
            seq += 1
            self._seqs[run_id] = seq
            now = _now()
            conn.execute(
                """
                INSERT INTO agent_run_events(run_id, seq, kind, title, body, payload_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run_id,
                    seq,
                    kind,
                    title,
                    body,
                    json.dumps(payload) if payload is not None else None,
                    now,
                ),
            )
            conn.execute(
                "UPDATE agent_runs SET updated_at=?, summary=? WHERE id=?",
                (now, (title or body or kind)[:200], run_id),
            )
            return seq

    def append_console_line(self, run_id: str, line: str) -> int:
        text = (line or "").strip("\n")
        if not text:
            return self._seqs.get(run_id, 0)
        first = text.splitlines()[0]
        title = first
        if "] " in first:
            title = first.split("] ", 1)[-1]
        kind = "console"
        upper = title.upper()
        for token in (
            "INCIDENT DETECTED",
            "INVESTIGATING",
            "RESULT RECEIVED",
            "ROOT CAUSE PROPOSED",
            "REMEDIATION SELECTED",
            "TOOL EXECUTED",
            "CHANGE NOT MADE",
            "PLAN UPDATED",
            "VERIFYING",
            "REPORT SUBMITTED",
            "INDEPENDENT VERIFICATION",
            "RESOLVED",
            "NEEDS CLARIFICATION",
            "UNRESOLVED",
            "AGENT STOPPED",
            "PROVIDER SWITCHED",
            "REQUEST FAILED",
            "REQUEST WAITS",
            "NO CAPACITY",
        ):
            if upper.startswith(token):
                kind = token.lower().replace(" ", "_")
                break
        return self.append_event(run_id, kind=kind, title=title[:240], body=text)

    def finish_run(
        self,
        run_id: str,
        *,
        success: bool,
        status: str,
        summary: str,
        final_route: str | None = None,
        result: dict | None = None,
    ) -> None:
        now = _now()
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                UPDATE agent_runs SET
                  status=?, success=?, summary=?, final_route=?, result_json=?, updated_at=?
                WHERE id=?
                """,
                (
                    status,
                    1 if success else 0,
                    summary[:500],
                    final_route,
                    json.dumps(result) if result is not None else None,
                    now,
                    run_id,
                ),
            )
        try:
            from trustmesh.db.neon_outbox import enqueue_run_sync

            snapshot = self.get_run(run_id)
            if snapshot:
                enqueue_run_sync(run_id, snapshot)
        except Exception:
            pass

    def list_runs(self, limit: int = 50) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT id, title, scenario, mode, status, summary, final_route, success,
                       created_at, updated_at
                FROM agent_runs
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [dict(r) for r in rows]

    def get_run(self, run_id: str) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM agent_runs WHERE id=?", (run_id,)).fetchone()
            if not row:
                return None
            events = conn.execute(
                """
                SELECT seq, kind, title, body, payload_json, created_at
                FROM agent_run_events
                WHERE run_id=?
                ORDER BY seq
                """,
                (run_id,),
            ).fetchall()
        data = dict(row)
        if data.get("result_json"):
            try:
                data["result"] = json.loads(data["result_json"])
            except json.JSONDecodeError:
                data["result"] = None
        else:
            data["result"] = None
        del data["result_json"]
        steps = []
        for ev in events:
            item = dict(ev)
            payload = None
            if item.get("payload_json"):
                try:
                    payload = json.loads(item["payload_json"])
                except json.JSONDecodeError:
                    payload = None
            steps.append(
                {
                    "id": f"e{item['seq']}",
                    "seq": item["seq"],
                    "kind": item["kind"],
                    "checkpoint": item["kind"],
                    "route": data.get("final_route") or data.get("status"),
                    "title": item["title"] or item["kind"],
                    "note": item["body"],
                    "payload": payload,
                    "created_at": item["created_at"],
                }
            )
        data["steps"] = steps
        data["events"] = steps
        return data


_store: AgentRunStore | None = None
_store_lock = threading.Lock()


def get_agent_run_store() -> AgentRunStore:
    global _store
    with _store_lock:
        if _store is None:
            _store = AgentRunStore()
        return _store


def neon_writes_allowed() -> bool:
    branch = (os.environ.get("NEON_BRANCH") or "").strip().lower()
    return bool(branch) and branch not in {"main", "production", "prod"}
