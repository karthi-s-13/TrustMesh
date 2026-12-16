"""Apply supabase/schema.sql to DIRECT_URL (or DATABASE_URL) and verify tables exist."""

from __future__ import annotations

import sys
from pathlib import Path
import psycopg

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from trustmesh.config import get_settings


def main() -> None:
    settings = get_settings()
    conn_url = settings.direct_url or settings.database_url
    if not conn_url:
        raise RuntimeError("Neither DIRECT_URL nor DATABASE_URL is configured in .env")

    schema_path = Path(__file__).resolve().parent / "schema.sql"
    sql = schema_path.read_text(encoding="utf-8")

    with psycopg.connect(conn_url, autocommit=True) as conn, conn.cursor() as cur:
        cur.execute(sql)
        cur.execute(
            """
            select table_name from information_schema.tables
            where table_schema = 'public'
            order by table_name
            """
        )
        tables = [row[0] for row in cur.fetchall()]
    print("Connected to Supabase Postgres. Public tables:", tables)


if __name__ == "__main__":
    main()
