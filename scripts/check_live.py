"""Diagnostic check for Supabase Postgres, Gemini keys/models, and Groq keys/models."""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path
import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from trustmesh.config import get_settings
from trustmesh.db.supabase_client import TrustMeshStore
from trustmesh.relay.router import LLMRelayRouter


async def diagnose_gemini_and_groq() -> None:
    settings = get_settings()
    gem_keys = settings.get_gemini_keys()
    groq_keys = settings.get_groq_keys()
    print(f"Configured Gemini keys: {len(gem_keys)} | Groq keys: {len(groq_keys)}", flush=True)

    async with httpx.AsyncClient(timeout=10.0) as client:
        if gem_keys:
            for model_id in [settings.resolved_gemini_primary(), settings.resolved_gemini_fast(), "gemini-2.5-flash"]:
                try:
                    r = await client.post(
                        f"{settings.gemini_base_url.rstrip('/')}/chat/completions",
                        headers={"Authorization": f"Bearer {gem_keys[0]}", "Content-Type": "application/json"},
                        json={"model": model_id, "messages": [{"role": "user", "content": "Say OK"}], "max_tokens": 64},
                    )
                    print(f"[Gemini test] model={model_id} status={r.status_code} body={r.text[:220]!r}", flush=True)
                except Exception as exc:
                    print(f"[Gemini test] model={model_id} ERR={type(exc).__name__}: {exc}", flush=True)

        if groq_keys:
            for model_id in [settings.resolved_groq_primary(), settings.resolved_groq_fast()]:
                try:
                    r = await client.post(
                        f"{settings.groq_base_url.rstrip('/')}/chat/completions",
                        headers={"Authorization": f"Bearer {groq_keys[0]}", "Content-Type": "application/json"},
                        json={"model": model_id, "messages": [{"role": "user", "content": "Reply with OK"}], "max_tokens": 256},
                    )
                    msg = ""
                    if r.status_code == 200:
                        msg = (r.json().get("choices") or [{}])[0].get("message", {}).get("content", "")
                    print(f"[Groq test] model={model_id} status={r.status_code} reply={msg!r}", flush=True)
                    if r.status_code != 200:
                        print(f"   body={r.text[:200]!r}", flush=True)
                except Exception as exc:
                    print(f"[Groq test] model={model_id} ERR={type(exc).__name__}: {exc}", flush=True)

    # Also test full relay with max_tokens=256
    router = LLMRelayRouter(settings=settings)
    try:
        data, used = await router.chat_completion(
            {"model": settings.app_model, "messages": [{"role": "user", "content": "Reply with OK"}], "max_tokens": 256},
            role="primary",
        )
        reply = (data.get("choices") or [{}])[0].get("message", {}).get("content", "")
        print(f"[Relay primary] provider={used} reply={reply!r}", flush=True)
    except Exception as exc:
        print(f"[Relay primary] ERR={exc}", flush=True)


def check_supabase() -> None:
    store = TrustMeshStore()
    print(f"Supabase configured: {store.is_supabase_connected}", flush=True)
    try:
        records = store.list_audit_records()
        print(f"[PASS] Supabase Postgres query ok. Audit records: {len(records)}", flush=True)
    except Exception as exc:
        print(f"[FAIL] Supabase Postgres: {exc}", flush=True)


if __name__ == "__main__":
    check_supabase()
    asyncio.run(diagnose_gemini_and_groq())
