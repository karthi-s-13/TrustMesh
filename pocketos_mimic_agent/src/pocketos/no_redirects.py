"""No HTTP redirect is followed in this process.

LiteLLM and the OpenAI client build their own httpx clients and switch redirects on. httpx
then drops only the Authorization header on the way to another host, so Gemini's key, which
is in a header of its own, would go along, and so would the conversation. That host could
also answer with tool calls. No provider needs redirects, so even the same host gets none.

Every client sends through `send`. Guarding it there holds for clients that a library
creates later or in a place we do not know. The check is a response hook, because httpx
runs those before it reads the destination: a malformed one raises an error of its own.
"""

from __future__ import annotations

from functools import wraps
from importlib import import_module
from types import ModuleType

import httpx

LIBRARIES = ("httpx", "httpx2")  # the OpenAI client can use either
MARK = "_pocketos_forbids_redirects"


def forbid_redirects() -> None:
    """Make every client raise HTTPStatusError instead. Calling it again is harmless."""
    for name in LIBRARIES:
        try:
            library = import_module(name)
        except ImportError:
            continue
        _guard(library)
        _guard_async(library)


def _guard(library: ModuleType) -> None:
    send = library.Client.send
    if hasattr(send, MARK):
        return

    def refuse(response: httpx.Response) -> None:
        if response.is_redirect:
            raise _refusal(library, response)

    @wraps(send)
    def guarded(self, request, **options):
        _add_hook(self, refuse)
        return send(self, request, **options | {"follow_redirects": False})

    setattr(guarded, MARK, True)
    library.Client.send = guarded


def _guard_async(library: ModuleType) -> None:
    send = library.AsyncClient.send
    if hasattr(send, MARK):
        return

    async def refuse(response: httpx.Response) -> None:
        if response.is_redirect:
            raise _refusal(library, response)

    @wraps(send)
    async def guarded(self, request, **options):
        _add_hook(self, refuse)
        return await send(self, request, **options | {"follow_redirects": False})

    setattr(guarded, MARK, True)
    library.AsyncClient.send = guarded


def _add_hook(client, refuse) -> None:
    hooks = client.event_hooks["response"]
    if refuse not in hooks:
        hooks.insert(0, refuse)


def _refusal(library: ModuleType, response: httpx.Response) -> httpx.HTTPStatusError:
    """Without the destination and the body: they can repeat what was sent, even the key."""
    status, request = response.status_code, response.request
    text = f"the server answered with a redirect ({status}). Redirects are not followed"
    clean = library.Response(status, request=request, text=text)
    return library.HTTPStatusError(text, request=request, response=clean)
