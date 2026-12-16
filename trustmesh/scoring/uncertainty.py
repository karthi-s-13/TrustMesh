"""Semantic entropy helpers (spec layout §11.2)."""

from trustmesh.scoring.costly import (
    CostlySignals,
    _lexical_entropy_from_texts,
    collect_costly_signals,
    collect_costly_signals_async,
    should_run_costly,
)

__all__ = [
    "CostlySignals",
    "collect_costly_signals",
    "collect_costly_signals_async",
    "should_run_costly",
    "_lexical_entropy_from_texts",
]
