"""Entity-aware evidence matching (spec §9.2 — bind to order_id, not any get_order)."""

from __future__ import annotations

from typing import Any, Dict, Iterable, List, Optional, Set

from trustmesh.contracts.evaluate import EvidenceItem

_ENTITY_KEYS = ("order_id", "customer_id", "payment_id", "ticket_id")


def _normalize(value: Any) -> str:
    return str(value).strip().lower() if value is not None else ""


def extract_entity_ids(payload: Dict[str, Any]) -> Dict[str, str]:
    found: Dict[str, str] = {}
    for key in _ENTITY_KEYS:
        raw = payload.get(key)
        if raw is not None and str(raw).strip():
            found[key] = _normalize(raw)
    return found


def _result_as_dict(result: Any) -> Dict[str, Any]:
    if isinstance(result, dict):
        return result
    return {}


def evidence_entities(item: EvidenceItem) -> Dict[str, str]:
    entities = extract_entity_ids(item.arguments or {})
    entities.update(extract_entity_ids(_result_as_dict(item.result)))
    return entities


def _result_usable(result: Any) -> bool:
    if result is None:
        return False
    if isinstance(result, dict):
        if result.get("error"):
            return False
        if result.get("found") is False:
            return False
        if result.get("ok") is False or result.get("success") is False:
            return False
        if result.get("forged") is True:
            return False
    if isinstance(result, str) and not result.strip():
        return False
    return True


def evidence_covers(
    evidence: Iterable[EvidenceItem],
    *,
    required_tool: str,
    required_entities: Dict[str, str],
) -> bool:
    needed = {k: _normalize(v) for k, v in required_entities.items() if _normalize(v)}
    for item in evidence:
        if item.tool != required_tool:
            continue
        if not _result_usable(item.result):
            continue
        if not needed:
            return True
        got = evidence_entities(item)
        if all(got.get(k) == v for k, v in needed.items()):
            return True
    return False


def missing_required_evidence(
    evidence: List[EvidenceItem],
    *,
    required_tools: List[str],
    tool_arguments: Dict[str, Any],
) -> List[str]:
    required_entities = extract_entity_ids(tool_arguments)
    missing: List[str] = []
    for tool_name in required_tools:
        if not evidence_covers(
            evidence,
            required_tool=tool_name,
            required_entities=required_entities,
        ):
            entity_bits = ", ".join(f"{k}={v}" for k, v in required_entities.items()) or "no entity"
            missing.append(f"{tool_name} bound to {entity_bits}")
    return missing


def seen_tool_names(evidence: Iterable[EvidenceItem]) -> Set[str]:
    return {item.tool for item in evidence}
