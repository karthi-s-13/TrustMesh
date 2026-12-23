"""Postgres init failure must fall back to SQLite, not crash evaluate."""

from __future__ import annotations

import os

import trustmesh.scoring.session_store as ss


def test_bad_database_url_falls_back_to_sqlite(monkeypatch):
    monkeypatch.setenv("USE_IN_MEMORY_STORE", "false")
    monkeypatch.setenv("FORCE_HEURISTIC_VERIFY", "true")
    monkeypatch.setenv(
        "DATABASE_URL",
        "postgresql://nobody:wrong@this-host-does-not-exist.invalid/db",
    )
    from trustmesh.config import get_settings

    get_settings.cache_clear()
    ss._STORE = None
    ss._STORE_BACKEND = "unset"
    ss._STORE_ERROR = None

    store = ss.get_session_store()
    assert type(store).__name__ == "SqliteSessionStore"
    assert ss.get_session_store_backend() == "sqlite"
    assert ss.get_session_store_error()


def test_in_memory_flag_still_wins(monkeypatch):
    monkeypatch.setenv("USE_IN_MEMORY_STORE", "true")
    from trustmesh.config import get_settings

    get_settings.cache_clear()
    ss._STORE = None
    store = ss.get_session_store()
    assert type(store).__name__ == "InMemorySessionStore"
    assert ss.get_session_store_backend() == "memory"
