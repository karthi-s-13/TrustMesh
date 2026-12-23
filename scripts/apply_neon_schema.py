"""Apply Neon schemas (legacy TrustMeshStore tables + tm_* evaluate store)."""

from __future__ import annotations

import sys
from pathlib import Path

import psycopg

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from trustmesh.config import get_settings
from trustmesh.scoring.postgres_store import SCHEMA_SQL, PostgresSessionStore


def _run_sql(conn, sql: str) -> None:
    statements = [s.strip() for s in sql.split(";") if s.strip()]
    for stmt in statements:
        conn.execute(stmt)


def main() -> None:
    settings = get_settings()
    conn_url = settings.direct_url or settings.database_url_unpooled or settings.database_url
    if not conn_url:
        raise RuntimeError("DATABASE_URL / DIRECT_URL missing")

    legacy = (ROOT / "supabase" / "schema_neon.sql").read_text(encoding="utf-8")
    with psycopg.connect(conn_url, autocommit=True) as conn:
        _run_sql(conn, legacy)
        _run_sql(conn, SCHEMA_SQL)
        rows = conn.execute(
            """
            SELECT table_name FROM information_schema.tables
            WHERE table_schema = 'public'
            ORDER BY table_name
            """
        ).fetchall()
    tables = [r[0] for r in rows]
    print("Neon public tables:", tables)
    store = PostgresSessionStore(settings.database_url)
    print("Evaluate store ready:", type(store).__name__)


if __name__ == "__main__":
    main()
