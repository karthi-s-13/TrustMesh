import os
import time

os.environ["USE_IN_MEMORY_STORE"] = "true"
os.environ["PREFER_FAST_EVALUATE"] = "true"
os.environ["ENABLE_LEGACY_NEON_MIRROR"] = "false"
os.environ["FORCE_HEURISTIC_VERIFY"] = "true"

from fastapi.testclient import TestClient

from trustmesh.config import get_settings
from trustmesh.main import create_app
from trustmesh.scoring.session_store import reset_session_store_for_tests

get_settings.cache_clear()
reset_session_store_for_tests()
client = TestClient(create_app())

payloads = [
    {
        "session_id": "s1",
        "checkpoint": "before_model",
        "user_query": "Please cancel my order",
    },
    {
        "session_id": "s2",
        "checkpoint": "before_tool",
        "user_query": "Refund $850 for order 1042",
        "planned_tools": [
            {
                "name": "refund_payment",
                "arguments": {"order_id": "1042", "amount": 850},
            }
        ],
        "evidence": [],
        "inherited_uncertainty": 0.35,
    },
    {
        "session_id": "s3",
        "checkpoint": "after_model",
        "user_query": "What is the return window?",
        "draft_answer": "Returns within 30 days.",
        "planned_tools": [],
        "evidence": [
            {
                "tool": "search_policy",
                "arguments": {"query": "return"},
                "result": {"policy": "30 days"},
            }
        ],
    },
]

for p in payloads:
    t0 = time.perf_counter()
    r = client.post("/v1/evaluate", json=p)
    ms = (time.perf_counter() - t0) * 1000
    body = r.json()
    print(f"{ms:7.1f}ms  route={body.get('route'):10} status={r.status_code}")
