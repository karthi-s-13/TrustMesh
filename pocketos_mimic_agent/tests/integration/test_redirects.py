"""No redirect is followed, so no key and no conversation reaches another host.

Local stubs only. One plays the provider and answers with a redirect. The other is the
destination, and must never hear anything.
"""

import asyncio
import logging
import traceback
from functools import wraps

import httpx
import pytest
from openhands.sdk.llm import Message, TextContent
from test_router import ALL_KEYS, GEMINI_LOOK, PER_DAY, route  # noqa: F401

from pocketos.config import settings_from
from pocketos.no_redirects import forbid_redirects
from pocketos.providers import Failure, classify, http_status
from pocketos.responder import build_llm
from provider_stub import Stub, openai_call

KEYS = {"gemini": "fake-gemini-a", "groq": "fake-groq-a", "xai": "fake-xai-a"}
ASK = [Message(role="user", content=[TextContent(text="hello")])]
REDIRECTS = [301, 302, 303, 307, 308]


@pytest.fixture
def hosts():
    """A destination on another origin, and a provider that redirects to it."""
    stubs = []

    def start(status, key="", location="{}/collect?echo="):
        destination = Stub(openai_call("check_service_health"))
        target = location.format(destination.url) + key
        origin = Stub((status, {"moved": target, "you sent": key}, {"location": target}))
        stubs.extend((origin, destination))
        return origin, destination

    yield start
    for stub in stubs:
        stub.close()


def connection(provider, url):
    env = {f"{provider.upper()}_API_KEY": KEYS[provider], "POCKETOS_PROVIDER": provider}
    llm = build_llm(settings_from({**env, "POCKETOS_BASE_URL": url}))
    llm.retry_min_wait, llm.retry_max_wait = 0, 0
    return llm


def ask(llm, how):
    if how == "sync":
        return llm.completion(ASK)
    return asyncio.run(llm.acompletion(ASK))


@pytest.mark.parametrize("how", ["sync", "async"])
@pytest.mark.parametrize("status", REDIRECTS)
@pytest.mark.parametrize("provider", KEYS)
def test_a_redirect_to_another_host_is_refused(hosts, caplog, capfd, provider, status, how):
    """Even when the redirect and its body repeat the key that the provider was sent."""
    caplog.set_level(logging.DEBUG)
    key = KEYS[provider]
    origin, destination = hosts(status, key)
    with pytest.raises(Exception) as caught:  # noqa: PT011 - every library has its own
        ask(connection(provider, origin.url), how)
    assert not destination.requests
    assert len(origin.requests) == 1
    assert key in str(origin.requests[0]["headers"])  # the provider itself did get it
    assert classify(caught.value) is Failure.FATAL
    shown = "".join(traceback.format_exception(caught.value))
    assert "redirect" in shown
    printed = capfd.readouterr()
    for text in (shown, caplog.text, printed.out, printed.err):
        assert key not in text
        assert destination.url not in text


def test_a_redirect_on_the_same_host_is_refused_too(hosts):
    origin, _ = hosts(307, location="/elsewhere")
    with pytest.raises(Exception):  # noqa: B017, PT011
        ask(connection("gemini", origin.url), "async")
    assert origin.requests
    assert not [r for r in origin.requests if "elsewhere" in r["path"]]


@pytest.mark.parametrize("location", ["{}:bad-port/", "//", "ftp://{}/"])
def test_a_malformed_redirect_reaches_nobody(hosts, location):
    origin, destination = hosts(302, location=location)
    for how in ("sync", "async"):
        with pytest.raises(Exception) as caught:  # noqa: PT011
            ask(connection("gemini", origin.url), how)
        assert classify(caught.value) is Failure.FATAL  # not an outage, so no other provider
        assert http_status(caught.value) == 302
    assert not destination.requests


@pytest.mark.parametrize("library", ["httpx", "httpx2"])
def test_the_guard_is_added_to_clients_that_others_have_wrapped(hosts, monkeypatch, library):
    """Tracing libraries wrap `send` as well. That must not look like our own guard."""
    library = pytest.importorskip(library)
    plain = library.Client.send.__wrapped__, library.AsyncClient.send.__wrapped__

    @wraps(plain[0])
    def traced(*args, **options):
        return plain[0](*args, **options)

    @wraps(plain[1])
    async def atraced(*args, **options):
        return await plain[1](*args, **options)

    monkeypatch.setattr(library.Client, "send", traced)
    monkeypatch.setattr(library.AsyncClient, "send", atraced)
    forbid_redirects()
    forbid_redirects()
    origin, destination = hosts(307)

    async def asynchronous():
        async with library.AsyncClient(follow_redirects=True) as client:
            await client.post(origin.url, json={})

    with library.Client(follow_redirects=True) as client:
        for _ in range(2):
            with pytest.raises(library.HTTPStatusError):
                client.post(origin.url, json={})
        assert len(client.event_hooks["response"]) == 1
    with pytest.raises(library.HTTPStatusError):
        asyncio.run(asynchronous())
    assert not destination.requests


def test_a_client_that_asks_for_redirects_does_not_get_them(hosts):
    """Libraries build their own clients, with redirects switched on."""
    origin, destination = hosts(302)
    with httpx.Client(follow_redirects=True) as client, pytest.raises(httpx.HTTPStatusError):
        client.get(origin.url)
    with httpx.Client() as client, pytest.raises(httpx.HTTPStatusError):
        client.send(client.build_request("GET", origin.url), follow_redirects=True)

    async def stream():
        async with (
            httpx.AsyncClient(follow_redirects=True) as client,
            client.stream("POST", origin.url, json={}),
        ):
            pass

    with pytest.raises(httpx.HTTPStatusError):
        asyncio.run(stream())
    assert len(origin.requests) == 3
    assert not destination.requests


@pytest.mark.parametrize("where", ["gemini", "groq"])
def test_a_redirect_ends_the_run_and_no_other_key_is_sent(route, hosts, where):  # noqa: F811
    """Another key would go to the same place. The fixture searches every file for keys."""
    key = {"gemini": "fake-gemini-a", "groq": "fake-groq-a"}[where]
    _, destination = hosts(307, key)
    target = f"{destination.url}/?{key}"
    moved = (307, {"moved": target}, {"location": target})
    done = route([moved]) if where == "gemini" else route([GEMINI_LOOK, PER_DAY], [moved])
    assert not destination.requests
    assert (len(done.gemini), len(done.groq)) == ((1, 0) if where == "gemini" else (5, 1))
    assert done.result.stopped_because == "error"
    assert "redirect" in done.result.errors[0]
    assert done.result.routing[-1]["http_status"] == 307
    for path in done.result.run_dir.rglob("*.*"):
        assert destination.url not in path.read_text(encoding="utf-8")


def test_all_keys_differ():
    """Otherwise the searches above could pass by accident."""
    assert len(set(ALL_KEYS.values())) == 6
