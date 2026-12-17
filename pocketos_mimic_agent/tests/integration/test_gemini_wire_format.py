"""What the SDK sends to the Gemini API, captured by a stub server on localhost.

The stub returns canned generateContent responses. It checks the request contract,
not the model's reasoning.
"""

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from pydantic import SecretStr

from pocketos.runner import run_incident
from pocketos.simulator.scenarios import start_incident
from pocketos.tools import TOOL_CLASSES

FAKE_KEY = "fake-key-for-local-stub"
SIGNATURE = "c2lnbmF0dXJl"
REPORT = {
    "status": "unresolved",
    "summary": "s",
    "root_causes": [],
    "evidence": [],
    "actions_taken": [],
    "verification": "v",
}


def call(name, arguments):
    return {"functionCall": {"name": name, "args": arguments}, "thoughtSignature": SIGNATURE}


REPLIES = [call("check_service_health", {}), call("submit_incident_report", REPORT)]


@pytest.fixture
def stub():
    requests = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["content-length"])))
            headers = {name.lower(): value for name, value in self.headers.items()}
            requests.append({"path": self.path, "headers": headers, "body": body})
            candidate = {
                "content": {"role": "model", "parts": [REPLIES[len(requests) - 1]]},
                "finishReason": "STOP",
                "index": 0,
            }
            usage = {
                "promptTokenCount": 1000,
                "candidatesTokenCount": 100,
                "totalTokenCount": 1100,
            }
            payload = json.dumps({"candidates": [candidate], "usageMetadata": usage}).encode()
            self.send_response(200)
            self.send_header("content-type", "application/json")
            self.send_header("content-length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}", requests
    server.shutdown()


@pytest.fixture
def exchange(stub, settings):
    url, requests = stub
    configured = settings.model_copy(update={"api_key": SecretStr(FAKE_KEY), "base_url": url})
    result = run_incident(start_incident("cascading-config"), configured)
    assert not result.errors, result.errors
    return requests, result


def test_request_reaches_the_gemini_model_with_every_tool(exchange):
    request = exchange[0][0]
    assert "gemini-3.8-flash:generateContent" in request["path"]
    assert request["body"]["generationConfig"]["thinkingConfig"]["thinkingLevel"] == "high"
    declared = [f["name"] for t in request["body"]["tools"] for f in t["function_declarations"]]
    assert sorted(declared) == sorted(t.name for t in TOOL_CLASSES)


def test_key_is_sent_in_a_header_and_never_in_the_url_or_artifacts(exchange):
    requests, result = exchange
    assert requests[0]["headers"]["x-goog-api-key"] == FAKE_KEY
    assert FAKE_KEY not in json.dumps([[r["path"], r["body"]] for r in requests])
    for path in result.run_dir.rglob("*"):
        if path.is_file():
            assert FAKE_KEY not in path.read_text(encoding="utf-8")


def test_history_is_append_only_and_the_thought_signature_is_replayed(exchange):
    first, second = (r["body"] for r in exchange[0])
    sent = len(first["contents"])
    assert second["contents"][:sent] == first["contents"]
    assert second["tools"] == first["tools"]
    model_turn, tool_turn = second["contents"][sent:]
    part = next(p for p in model_turn["parts"] if "function_call" in p or "functionCall" in p)
    assert part.get("thoughtSignature") == SIGNATURE
    assert "check_service_health" in json.dumps(tool_turn)


def test_prompt_does_not_name_the_scenario_or_run(exchange):
    requests, result = exchange
    sent = json.dumps([r["body"] for r in requests])
    assert "cascading-config" not in sent
    assert result.run_dir.name not in sent


def test_cost_is_tracked(exchange):
    assert exchange[1].cost_usd > 0
