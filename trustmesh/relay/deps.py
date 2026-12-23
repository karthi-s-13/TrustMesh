"""Shared verifier relay dependency (TrustMesh-owned keys only)."""

from __future__ import annotations

from trustmesh.relay.router import LLMRelayRouter

_relay_router: LLMRelayRouter | None = None


def get_relay_router() -> LLMRelayRouter:
    global _relay_router
    if _relay_router is None:
        _relay_router = LLMRelayRouter()
    return _relay_router


def set_relay_router_for_tests(custom_router: LLMRelayRouter) -> None:
    global _relay_router
    _relay_router = custom_router
