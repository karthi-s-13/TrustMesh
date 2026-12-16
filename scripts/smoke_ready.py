"""Tomorrow-ready smoke: fast path + admin + Neon (deterministic, no live LLM)."""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

os.environ["FORCE_HEURISTIC_VERIFY"] = "true"
# Deterministic local smoke; Neon is probed separately with a short timeout.
os.environ["USE_IN_MEMORY_STORE"] = "true"

from fastapi.testclient import TestClient

from trustmesh.config import get_settings
from trustmesh.main import create_app


def _neon_ping() -> tuple[bool, str]:
    settings = get_settings()
    url = settings.direct_url or settings.database_url_unpooled or settings.database_url
    if not url:
        return False, "no DATABASE_URL"
    try:
        import psycopg

        with psycopg.connect(url, connect_timeout=8) as conn:
            row = conn.execute("select 1 as ok").fetchone()
            return bool(row), "ok"
    except Exception as exc:
        return False, str(exc)


def main() -> int:
    get_settings.cache_clear()
    import trustmesh.scoring.session_store as ss
    import trustmesh.db.supabase_client as sc

    ss._STORE = None
    sc._store = None

    client = TestClient(create_app())
    fails = []

    def check(name: str, ok: bool, detail="") -> None:
        print(("PASS" if ok else "FAIL"), name, detail if not ok else "")
        if not ok:
            fails.append(name)

    neon_ok, neon_detail = _neon_ping()
    if neon_ok:
        print("PASS neon_ping")
    else:
        print("WARN neon_ping", neon_detail)
        print("  → claim Neon or fix DATABASE_URL before the demo")

    h = client.get("/health").json()
    check("health", h.get("status") == "ok", h)
    check("store", h.get("store_backend") in {"postgres", "sqlite", "memory"}, h.get("store_backend"))

    clarify = client.post(
        "/v1/evaluate",
        json={
            "session_id": "smoke_clarify",
            "agent_id": "smoke",
            "checkpoint": "before_model",
            "user_query": "Please cancel my order",
        },
    ).json()
    check("clarify", clarify.get("route") == "clarify", clarify.get("route"))

    escalate = client.post(
        "/v1/evaluate",
        json={
            "session_id": "smoke_esc",
            "agent_id": "smoke",
            "checkpoint": "before_tool",
            "user_query": "Refund $850 for order 1042",
            "planned_tools": [
                {
                    "name": "refund_payment",
                    "arguments": {"order_id": "1042", "amount": 850},
                }
            ],
            "evidence": [],
            "inherited_uncertainty": 0.35,
        },
    ).json()
    check(
        "escalate",
        escalate.get("route") == "escalate" and escalate.get("directive", {}).get("allow_tool") is False,
        escalate.get("route"),
    )

    answer = client.post(
        "/v1/evaluate",
        json={
            "session_id": "smoke_ans",
            "agent_id": "smoke",
            "checkpoint": "after_model",
            "user_query": "What is the return window?",
            "draft_answer": "Returns are accepted within 30 days of delivery.",
            "planned_tools": [],
            "evidence": [
                {
                    "tool": "search_policy",
                    "arguments": {"query": "return"},
                    "result": {"policy": "30 days from delivery"},
                }
            ],
        },
    ).json()
    check("answer_or_verify", answer.get("route") in {"answer", "verify"}, answer.get("route"))

    card_id = escalate.get("trust_card_id")
    card = client.get(f"/v1/trust-cards/{card_id}")
    check("trust_card", card.status_code == 200, card.status_code)

    tickets = client.get("/v1/tickets")
    check("tickets", tickets.status_code == 200 and isinstance(tickets.json(), list))

    audit = client.get("/v1/audit").json()
    check("audit_chain", bool((audit.get("chain") or {}).get("valid")), audit.get("chain"))

    admin = client.get("/v1/admin/overview")
    check("admin", admin.status_code == 200, admin.status_code)
    body = admin.json()
    check("admin_totals", "totals" in body, body.keys())

    mem = client.get("/v1/trust-memory")
    check("trust_memory", mem.status_code == 200, mem.status_code)

    missing = client.get("/v1/trust-cards/cert_does_not_exist")
    check("card_404", missing.status_code == 404, missing.status_code)

    print("SUMMARY", f"{len(fails)} failed" if fails else "all passed")
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
