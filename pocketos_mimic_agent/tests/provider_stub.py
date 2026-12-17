"""A local stand-in for the provider APIs. It tests the connection, not any reasoning."""

import itertools
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

DROP = "drop"
NUMBERS = itertools.count()
FAKE_KEY = "fake-key-for-local-stub"
USAGE = {"prompt_tokens": 1000, "completion_tokens": 100, "total_tokens": 1100}


class Stub:
    """Answers each request with the next reply; the last one repeats.

    A reply is a (status, body) pair or a (status, body, headers) triple, a threading.Event
    to hang on until it is set, or DROP to close the connection without an answer.
    """

    def __init__(self, *replies):
        self.replies = list(replies)
        self.requests = []
        stub = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                length = int(self.headers.get("content-length", 0))
                body = json.loads(self.rfile.read(length) or "null")
                headers = {name.lower(): value for name, value in self.headers.items()}
                stub.requests.append({"path": self.path, "headers": headers, "body": body})
                reply = stub.replies[min(len(stub.requests), len(stub.replies)) - 1]
                if reply is DROP:
                    return
                if isinstance(reply, threading.Event):
                    reply.wait(30)
                    return
                status, content, *more = reply
                payload = content if isinstance(content, bytes) else json.dumps(content).encode()
                self.send_response(status)
                self.send_header("content-type", "application/json")
                self.send_header("content-length", str(len(payload)))
                for name, value in (more[0] if more else {}).items():
                    self.send_header(name, value)
                self.end_headers()
                self.wfile.write(payload)

            do_GET = do_POST  # what a client makes of a POST after some redirects

            def log_message(self, *args):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        for reply in self.replies:
            if isinstance(reply, threading.Event):
                reply.set()
        self.server.shutdown()
        self.server.server_close()


def openai_call(name, usage=USAGE, **arguments):
    """A chat completion, in the form Groq and xAI use, that calls one tool."""
    function = {"name": name, "arguments": json.dumps(arguments)}
    message = {
        "role": "assistant",
        "content": None,
        "tool_calls": [{"id": f"call_{next(NUMBERS)}", "type": "function", "function": function}],
    }
    body = {
        "id": f"response_{next(NUMBERS)}",
        "object": "chat.completion",
        "created": 1,
        "model": "m",
        "service_tier": "on_demand",  # Groq always sends it, and LiteLLM needs it
        "choices": [{"index": 0, "message": message, "finish_reason": "tool_calls"}],
    }
    return 200, body | ({"usage": usage} if usage else {})


def openai_error(status, message):
    return status, {"error": {"message": message, "type": "error", "code": str(status)}}
