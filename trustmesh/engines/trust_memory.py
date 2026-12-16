"""Trust Memory Engine: Time-decaying Bayesian Beta priors, cold-start variance, and Reflexion."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from trustmesh.config import get_settings
from trustmesh.db.supabase_client import TrustMeshStore


@dataclass
class TrustPriorSnapshot:
    """Posterior reliability mean, cold-start variance, and past failure reflections."""

    alpha: float
    beta: float
    mean: float
    variance: float
    is_cold_start: bool
    reflexion_notes: List[str] = field(default_factory=list)


class TrustMemoryEngine:
    """Manages Bayesian Beta reputation and Reflexion guardrails per (agent, tool, domain)."""

    def __init__(self, store: TrustMeshStore) -> None:
        self._store = store

    def get_snapshot(
        self,
        agent_id: str,
        tool_name: str,
        domain: str = "fintech",
    ) -> TrustPriorSnapshot:
        """Compute Beta posterior mean, variance, and retrieve Reflexion failure notes."""
        settings = get_settings()
        alpha = settings.beta_alpha_init
        beta = settings.beta_beta_init
        notes: List[str] = []

        # Query store directly when available (Supabase PG / REST / in-memory)
        key = f"{agent_id}::{tool_name}::{domain}"
        if self._store._pg_conninfo is not None:
            with self._store._pg_connect() as conn, conn.cursor() as cur:
                cur.execute(
                    """
                    select alpha, beta, reflexion_notes from public.trust_memory
                    where agent_id = %s and tool_name = %s and domain = %s
                    """,
                    (agent_id, tool_name, domain),
                )
                row = cur.fetchone()
                if row:
                    alpha = float(row["alpha"])
                    beta = float(row["beta"])
                    notes = [str(n.get("note", "")) for n in (row.get("reflexion_notes") or []) if isinstance(n, dict)]
        elif self._store._client is not None:
            res = (
                self._store._client.table("trust_memory")
                .select("*")
                .eq("agent_id", agent_id)
                .eq("tool_name", tool_name)
                .eq("domain", domain)
                .execute()
            )
            if res.data:
                row = res.data[0]
                alpha = float(row["alpha"])
                beta = float(row["beta"])
                notes = [str(n.get("note", "")) for n in (row.get("reflexion_notes") or []) if isinstance(n, dict)]
        else:
            row = self._store._trust_memory.get(key)
            if row:
                alpha = float(row["alpha"])
                beta = float(row["beta"])
                notes = [str(n.get("note", "")) for n in (row.get("reflexion_notes") or []) if isinstance(n, dict)]

        total = alpha + beta
        mean = round(alpha / total, 4) if total > 0 else 0.5
        variance = round((alpha * beta) / ((total**2) * (total + 1.0)), 4) if total > 0 else 0.05
        # Cold start when few observations exist beyond initial Beta(2, 2) -> total <= 6.0
        is_cold_start = total <= 6.0

        return TrustPriorSnapshot(
            alpha=round(alpha, 4),
            beta=round(beta, 4),
            mean=mean,
            variance=variance,
            is_cold_start=is_cold_start,
            reflexion_notes=[n for n in notes if n],
        )

    def record_outcome(
        self,
        *,
        agent_id: str,
        tool_name: str,
        success: float,
        domain: str = "fintech",
        evaluator_confidence: float = 1.0,
        reflexion_note: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Apply confidence-gated Bayesian Beta update and optionally store Reflexion note."""
        return self._store.update_trust_memory(
            agent_id=agent_id,
            tool_name=tool_name,
            success=success,
            domain=domain,
            evaluator_confidence=evaluator_confidence,
            reflexion_note=reflexion_note,
        )
