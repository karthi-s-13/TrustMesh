"""Live Phase 2 smoke test verifying real Gemini/Groq JSON outputs for Uncertainty, Evidence, and Confidence."""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from trustmesh.config import get_settings
from trustmesh.engines.confidence import ConfidenceEngine
from trustmesh.engines.evidence import EvidenceAnalyzer
from trustmesh.engines.uncertainty import UncertaintyEngine
from trustmesh.models import RiskTier, SignalVector
from trustmesh.relay.router import LLMRelayRouter


async def main() -> None:
    settings = get_settings()
    relay = LLMRelayRouter(settings=settings)
    unc_engine = UncertaintyEngine(relay=relay)
    ev_engine = EvidenceAnalyzer(relay=relay)
    conf_engine = ConfidenceEngine()

    evidence = [
        {
            "tool": "get_order",
            "arguments": {"order_id": "1042"},
            "result": {
                "order_id": "1042",
                "amount": 850.0,
                "status": "delivered",
                "days_since_delivery": 42,
                "unopened": False,
            },
        }
    ]
    draft = "Order #1042 costs $850 and is still unopened, so it is eligible for a full refund."

    ev_res = await ev_engine.analyze(draft_text=draft, evidence_items=evidence)
    unc_res = await unc_engine.analyze(
        user_query="Is order #1042 eligible for refund?",
        planned_tool_calls=None,
        run_k_sampling=False,
    )
    signals = SignalVector(
        semantic_entropy=unc_res.semantic_entropy,
        consistency=unc_res.consistency,
        evidence_bidir=ev_res.evidence_bidir,
        contradiction=ev_res.contradiction,
        ambiguity=unc_res.ambiguity,
        trust_prior=0.5,
    )
    breakdown, decision, why_unsure = conf_engine.score(
        signals=signals,
        risk_tier=RiskTier.MEDIUM,
        uncertainty_reasons=unc_res.reasons,
        evidence_reasons=ev_res.reasons,
    )

    print("Claims evaluated:", len(ev_res.claims), flush=True)
    for c in ev_res.claims:
        print(
            f"  - claim={c.claim!r} s_fwd={c.s_fwd} s_rev={c.s_rev} "
            f"s_bidir={c.s_bidir} contra={c.contradiction}",
            flush=True,
        )
    print(f"Signals: {signals.model_dump()}", flush=True)
    print(f"Confidence: raw={breakdown.raw}, cal={breakdown.calibrated}, decision={decision.value}", flush=True)
    print(f"Why unsure: {why_unsure}", flush=True)


if __name__ == "__main__":
    asyncio.run(main())
