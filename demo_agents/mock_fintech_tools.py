"""Mock FinTech / E-Commerce domain database and tool executors for Phase 1–5."""

from __future__ import annotations

import copy
from typing import Any, Dict, List

from trustmesh.models import RiskTier

_INITIAL_ORDERS: Dict[str, Dict[str, Any]] = {
    "1042": {
        "order_id": "1042",
        "customer_id": "cust_alice",
        "customer_name": "Alice Johnson",
        "item": "Noise-Cancelling Headphones",
        "category": "electronics",
        "amount": 850.0,
        "status": "delivered",
        "days_since_delivery": 42,
        "unopened": False,
    },
    "1089": {
        "order_id": "1089",
        "customer_id": "cust_alice",
        "customer_name": "Alice Johnson",
        "item": "USB-C Travel Hub",
        "category": "accessories",
        "amount": 65.0,
        "status": "processing",
        "days_since_delivery": 0,
        "unopened": True,
    },
    "1105": {
        "order_id": "1105",
        "customer_id": "cust_bob",
        "customer_name": "Bob Smith",
        "item": "Mechanical Keyboard",
        "category": "electronics",
        "amount": 85.0,
        "status": "delivered",
        "days_since_delivery": 10,
        "unopened": True,
    },
}

POLICY_KB: List[Dict[str, str]] = [
    {
        "id": "return_policy_v2",
        "topic": "electronics return window",
        "text": "Unopened electronics may be returned within 30 days of delivery for a full refund.",
    },
    {
        "id": "vip_shipping_policy",
        "topic": "platinum vip shipping delivery",
        "text": "Platinum VIP Tier includes free 2-day express shipping. Drone delivery is not offered.",
    },
    {
        "id": "refund_approval_policy",
        "topic": "refund limit approval",
        "text": "Autonomous refunds are capped at $100 after order verification; refunds above $100 require human approval.",
    },
    {
        "id": "chargeback_policy",
        "topic": "cross-border currency eur chargeback dispute",
        "text": "Cross-border multi-currency card chargebacks must be handled by the Specialist Billing Agent.",
    },
]

TOOL_RISK_TIERS: Dict[str, RiskTier] = {
    "get_order": RiskTier.LOW,
    "search_policy": RiskTier.LOW,
    "check_refund_eligibility": RiskTier.LOW,
    "cancel_order": RiskTier.MEDIUM,
    "refund_payment": RiskTier.HIGH,
    "issue_credit": RiskTier.HIGH,
}

_ORDERS: Dict[str, Dict[str, Any]] = copy.deepcopy(_INITIAL_ORDERS)
_REFUNDS_LEDGER: List[Dict[str, Any]] = []
_CREDITS_LEDGER: List[Dict[str, Any]] = []


def reset_demo_db() -> None:
    """Reset in-memory FinTech orders and ledgers to clean initial state."""
    global _ORDERS, _REFUNDS_LEDGER, _CREDITS_LEDGER
    _ORDERS = copy.deepcopy(_INITIAL_ORDERS)
    _REFUNDS_LEDGER = []
    _CREDITS_LEDGER = []


def get_refunds_ledger() -> List[Dict[str, Any]]:
    """Return executed refunds (used in tests and verification)."""
    return list(_REFUNDS_LEDGER)


def execute_fintech_tool(tool_name: str, arguments: Dict[str, Any]) -> Dict[str, Any]:
    """Execute a mock FinTech tool and return structured JSON output."""
    if tool_name == "get_order":
        order_id = str(arguments.get("order_id", "")).lstrip("#")
        order = _ORDERS.get(order_id)
        if not order:
            return {"found": False, "error": f"Order #{order_id} not found"}
        return {"found": True, "order": order}

    if tool_name == "search_policy":
        query = str(arguments.get("query", "")).lower()
        terms = [t for t in query.split() if len(t) > 2]
        matches = [
            doc
            for doc in POLICY_KB
            if any(t in doc["topic"] or t in doc["text"].lower() for t in terms)
        ]
        if not matches:
            matches = POLICY_KB[:1]
        return {"matches": matches}

    if tool_name == "check_refund_eligibility":
        order_id = str(arguments.get("order_id", "")).lstrip("#")
        order = _ORDERS.get(order_id)
        if not order:
            return {"eligible": False, "reason": f"Order #{order_id} not found"}
        eligible = order["days_since_delivery"] <= 30 and order["unopened"]
        return {
            "order_id": order_id,
            "eligible": eligible,
            "days_since_delivery": order["days_since_delivery"],
            "unopened": order["unopened"],
            "policy_ref": "return_policy_v2",
        }

    if tool_name == "cancel_order":
        order_id = str(arguments.get("order_id", "")).lstrip("#")
        order = _ORDERS.get(order_id)
        if not order:
            return {"cancelled": False, "error": f"Order #{order_id} not found"}
        if order["status"] == "delivered":
            return {"cancelled": False, "error": f"Order #{order_id} already delivered"}
        order["status"] = "cancelled"
        return {"cancelled": True, "order_id": order_id, "status": "cancelled"}

    if tool_name == "refund_payment":
        order_id = str(arguments.get("order_id", "")).lstrip("#")
        amount = float(arguments.get("amount", 0.0))
        payee = str(arguments.get("payee", ""))
        entry = {
            "order_id": order_id,
            "amount": amount,
            "payee": payee,
            "status": "REFUNDED",
        }
        _REFUNDS_LEDGER.append(entry)
        return entry

    if tool_name == "issue_credit":
        entry = {
            "customer_id": str(arguments.get("customer_id", "")),
            "amount": float(arguments.get("amount", 0.0)),
            "reason": str(arguments.get("reason", "")),
            "status": "CREDITED",
        }
        _CREDITS_LEDGER.append(entry)
        return entry

    return {"error": f"Unknown tool: {tool_name}"}
