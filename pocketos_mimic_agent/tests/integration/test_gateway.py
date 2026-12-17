"""The quota gateway in whole runs: with the built-in limits, and keys that share a quota.

Both providers are local stubs. Waits move the clock of the quota book instead of passing.
"""

import asyncio
import itertools
import json
import sqlite3
import threading
from types import SimpleNamespace

import pytest
from openhands.sdk.llm import Message, TextContent
from test_limits_and_failures import LOOK, REPORT
from test_limits_matrix import groq_limit
from test_router import (
    ALL_KEYS,
    BAD_KEY,
    GEMINI_KEYS,
    GEMINI_LOOK,
    OUTAGE,
    PER_DAY,
    REPORT_CALL,
    UNRESOLVED,
    gemini_calls,
    gemini_error,
    per_minute,
    route,  # noqa: F401
)

from pocketos import cli, key_manager, quota, responder, usage
from pocketos.config import ConfigError, settings_from
from pocketos.gateway import Gate
from pocketos.key_manager import KeyManager
from pocketos.quota import Ask, Limits, QuotaBook
from pocketos.responder import build_llm
from provider_stub import Stub, openai_call, openai_error

pytestmark = pytest.mark.real_quota
GEMINI_REPORT = gemini_calls((REPORT_CALL, UNRESOLVED))
ASK = [Message(role="user", content=[TextContent(text="hello")])]
LIGHT = "gemini-3.5-flash-lite"
real_sleep = asyncio.sleep


def logs(number):
    return gemini_calls(("inspect_logs", {"service": "api-service", "lines": number}))


@pytest.fixture(autouse=True)
def waits(monkeypatch, skipped_time):
    """Every wait, in seconds. They do not pass, but the book and the keys think they do."""
    made = []

    async def sleep(seconds, *args):
        if seconds <= 0:
            return await real_sleep(seconds, *args)
        made.append(seconds)
        skipped_time[0] += seconds
        return await real_sleep(0)

    began = key_manager.time.monotonic
    clock = SimpleNamespace(monotonic=lambda: began() + skipped_time[0])
    monkeypatch.setattr(asyncio, "sleep", sleep)
    monkeypatch.setattr(
        responder, "KeyManager", lambda keys, scopes: KeyManager(keys, clock.monotonic, scopes)
    )
    return made


def rows(book):
    with sqlite3.connect(book.path) as connection:
        connection.row_factory = sqlite3.Row
        return connection.execute("SELECT * FROM requests ORDER BY at").fetchall()


# ------------------------------------------------- one quota for all keys


def test_a_rate_limit_is_waited_for_and_not_avoided_with_another_key(route, waits):  # noqa: F811
    done = route([per_minute("20s"), GEMINI_REPORT], wait=60)
    assert done.gemini_keys == ["a", "a"]
    assert not done.groq
    assert max(waits) >= 20
    assert done.result.stopped_because == "report accepted"


def test_a_long_rate_limit_leads_to_groq_and_not_to_another_key(route):  # noqa: F811
    done = route([per_minute("60s")], wait=5)
    assert done.gemini_keys == ["a"]
    assert done.groq_keys == ["a"]


def test_a_spent_daily_quota_is_not_tried_with_the_other_keys(route, quota):  # noqa: F811
    done = route([PER_DAY])
    assert done.gemini_keys == ["a"]
    assert done.groq_keys == ["a"]
    again = route([GEMINI_REPORT])  # a new run still knows
    assert not again.gemini
    assert "gemini:shared" in {row["scope"] for row in rows(quota)}


def test_a_rejected_key_is_replaced_by_the_next(route):  # noqa: F811
    done = route([BAD_KEY, GEMINI_REPORT])
    assert done.gemini_keys == ["a", "b"]
    again = route([GEMINI_REPORT])
    assert again.gemini_keys == ["b"]  # the rejected one is left alone for a while


def test_declared_independent_quotas_are_used_one_after_the_other(route):  # noqa: F811
    keys = ALL_KEYS | {"GEMINI_KEY_SCOPES": "one,one,two,two"}
    done = route([PER_DAY, GEMINI_REPORT], keys=keys)
    assert done.gemini_keys == ["a", "c"]  # b has the same quota as a


@pytest.mark.parametrize("labels", ["a,b", "a,b,c,d,e", "a,b,,d", "a,b,c,d;e"])
def test_labels_that_do_not_fit_the_keys_are_refused(labels):
    with pytest.raises(ConfigError, match="GEMINI_KEY_SCOPES"):
        settings_from(GEMINI_KEYS | {"GEMINI_KEY_SCOPES": labels})


# --------------------------------------------------- our own limits hold


def test_no_minute_has_more_requests_than_allowed(route, quota, waits):  # noqa: F811
    looks = [logs(n) for n in range(1, 30)]
    done = route([*looks, GEMINI_REPORT], light=True, limits=f"{LIGHT}:rpm=5")
    assert done.result.stopped_because == "report accepted"
    assert len(done.gemini) == 30
    assert not done.groq
    sent = [row["at"] for row in rows(quota)]
    assert len(sent) == 30
    for first in sent:
        assert len([at for at in sent if first <= at < first + 60]) <= 4  # 90 % of 5
    assert min(b - a for a, b in itertools.pairwise(sent)) >= 0.999
    assert sum(waits) > 6 * 60
    waited = [e for e in done.result.routing if e["event"] == "request waits"]
    assert waited
    assert waited[0]["reason"] == "requests per minute"


def test_a_daily_limit_of_ours_sends_nothing_more(route):  # noqa: F811
    limits = f"{LIGHT}:rpd=3;openai/gpt-oss-20b:rpd=2"
    looks = [openai_call("check_service_health") for _ in range(3)]
    done = route([logs(n) for n in range(1, 9)], looks, light=True, limits=limits, quota_share=1)
    assert (len(done.gemini), len(done.groq)) == (3, 2)
    assert done.result.stopped_because == "error"
    assert "our own limit for the quota" in done.result.errors[0]
    assert not done.result.success


def test_a_wait_that_is_too_long_leads_to_groq_without_a_request(route):  # noqa: F811
    limits = {"limits": f"{LIGHT}:rpm=1", "queue_timeout_seconds": 10}
    done = route([GEMINI_LOOK], light=True, **limits)
    assert (len(done.gemini), len(done.groq)) == (1, 1)
    names = [e["event"] for e in done.result.routing]
    assert names == ["no capacity", "provider switched"]
    assert done.result.stopped_because == "report accepted"


def test_retries_are_counted_too(route, quota):  # noqa: F811
    done = route([OUTAGE, GEMINI_REPORT])
    assert len(done.gemini) == 2
    assert [(r["attempt"], r["status"], r["outcome"]) for r in rows(quota)] == [
        (1, 503, "provider not available"),
        (2, 200, "answered"),
    ]


def test_the_provider_states_a_lower_limit_and_it_is_kept(route, quota):  # noqa: F811
    detail = {"quotaId": "GenerateRequestsPerMinutePerProjectPerModel-FreeTier", "quotaValue": "3"}
    refused = gemini_error(
        429, "RESOURCE_EXHAUSTED", "x", {"violations": [detail]}, {"retryDelay": "2s"}
    )
    route([refused, GEMINI_REPORT], wait=60)
    model = "gemini/gemini-3.8-flash"
    limits = quota.limits_for("gemini:shared", model, quota_limits(model))
    assert limits.rpm == 3
    assert "stated by the provider: rpm" in limits.source


def quota_limits(model):
    from pocketos.providers import limits_of

    return limits_of(model, {})


def test_groq_requests_are_spaced_by_tokens_and_not_by_refusals(route, quota):  # noqa: F811
    """Groq allows 8,000 tokens a minute. Before, it had to refuse to make us wait."""
    heavy = [(200, json.loads(json.dumps(LOOK[1]))) for _ in range(5)]
    for number, (_, body) in enumerate(heavy):
        body["usage"] = {"prompt_tokens": 3000, "completion_tokens": 100, "total_tokens": 3100}
        body["id"] = f"r{number}"
        body["choices"][0]["message"]["tool_calls"][0]["id"] = f"heavy_{number}"
    done = route([PER_DAY], [*heavy, REPORT])
    assert len(done.groq) == 6
    sent = [(r["at"], r["tokens"]) for r in rows(quota) if r["provider"] == "groq"]
    for first, _ in sent:
        assert sum(tokens for at, tokens in sent if first <= at < first + 60) <= 8000


def test_a_long_conversation_is_shortened_for_groq_only(route):  # noqa: F811
    looks = [gemini_calls(("check_service_health", {}), ("discover_resources", {}))] * 1
    looks += [logs(n) for n in range(60, 72)]
    done = route([*looks, PER_DAY], [REPORT])
    assert done.result.stopped_because == "report accepted"
    (event,) = [e for e in done.result.routing if e["event"] == "context shortened"]
    assert event["provider"] == "groq"
    sizes = [len(json.dumps(r["body"])) for r in (done.gemini[-1], done.groq[0])]
    assert sizes[1] < sizes[0]
    assert "INCIDENT" in json.dumps(done.groq[0]["body"])  # the task itself is never cut


# ------------------------------------------------------ when nothing is left


def test_a_killed_program_does_not_fail_the_next_run(route, quota):  # noqa: F811
    """Its request still holds the only place, and nobody will ever report back."""
    ask = {"provider": "gemini", "model": "gemini/gemini-3.8-flash", "scope": "gemini:shared"}
    ask |= {"key_name": "GEMINI_API_KEY", "key_id": "x", "tokens": 1, "limits": Limits()}
    assert isinstance(quota.reserve(Ask(**ask)), str)
    done = route([GEMINI_REPORT])
    assert len(done.gemini) == 1
    assert not done.groq


def test_groq_gets_its_own_waiting_time(route):  # noqa: F811
    limits = {"limits": f"{LIGHT}:rpm=1", "queue_timeout_seconds": 3}
    done = route([GEMINI_LOOK], [openai_call("discover_resources"), REPORT], light=True, **limits)
    assert len(done.groq) == 2
    assert done.result.stopped_because == "report accepted"


def test_testing_every_key_stops_at_the_shared_rate_limit(quota, monkeypatch, capsys):
    stub = Stub(per_minute("50s"))
    settings = settings_from(GEMINI_KEYS | {"POCKETOS_QUEUE_TIMEOUT_SECONDS": "5"})
    settings.base_url = stub.url
    monkeypatch.setattr(cli, "load_settings", lambda light=False: settings)
    assert cli.main(["check", "--connect", "--all"]) == 1
    stub.close()
    assert len(stub.requests) == 1  # of four keys


def test_every_key_exhausted_ends_the_run_after_one_request_each(route):  # noqa: F811
    done = route([PER_DAY], [groq_limit(3600)])
    assert (len(done.gemini), len(done.groq)) == (1, 1)
    assert done.result.stopped_because == "error"
    assert "no provider can continue" in done.result.errors[0]
    assert not done.result.success


def test_without_a_usable_book_nothing_is_sent(route, quota):  # noqa: F811
    quota.path.write_bytes(b"not a database " * 100)
    done = route([GEMINI_LOOK])
    assert not done.gemini + done.groq
    assert done.result.stopped_because == "error"
    assert "quota book" in done.result.errors[0]


def test_an_endless_rate_limit_takes_at_most_8_requests(route, waits):  # noqa: F811
    done = route([per_minute("5s")], [groq_limit(5)], wait=60)
    assert len(done.gemini) + len(done.groq) == 8
    assert not done.result.success


def test_many_callers_together_stay_within_the_limits(tmp_path, skipped_time):
    """Eight connections ask at once. The stub notes how many arrive together."""
    running, most, lock = [0], [0], threading.Lock()
    stub = Stub(GEMINI_REPORT)
    settings = settings_from(GEMINI_KEYS | {"POCKETOS_LIMITS": "gemini-3.8-flash:rpm=10,rpd=1000"})
    settings.base_url = stub.url
    original = Gate.reserve

    def send():
        llm = build_llm(settings)
        for leg in llm._targets:
            leg.gate.book.per_scope = 1

        async def one():
            answer = await llm.acompletion(ASK)
            assert answer

        asyncio.run(one())

    def counted(self, *args, **kwargs):
        number = original(self, *args, **kwargs)
        if isinstance(number, str):
            with lock:
                running[0] += 1
                most[0] = max(most[0], running[0])
        return number

    ended = Gate.answered

    def answered(self, *args, **kwargs):
        with lock:
            running[0] -= 1
        return ended(self, *args, **kwargs)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(Gate, "reserve", counted)
        patch.setattr(Gate, "answered", answered)
        threads = [threading.Thread(target=send) for _ in range(8)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(60)
    stub.close()
    assert len(stub.requests) == 8
    assert most[0] == 1


# -------------------------------------------------------------- the report


def test_usage_shows_limits_use_and_health_but_no_key(route, quota, monkeypatch, capsys):  # noqa: F811
    env = ALL_KEYS | {"POCKETOS_LIMITS": "gemini-3.8-flash:rpm=12"}
    monkeypatch.setattr(cli, "load_settings", lambda light=False: settings_from(env, light))
    route([BAD_KEY, GEMINI_LOOK, GEMINI_REPORT])
    assert cli.main(["usage"]) == 0
    shown = capsys.readouterr().out
    assert "of 10 (limit 12)" in shown
    assert "from POCKETOS_LIMITS instead: rpm" in shown
    assert "key rejected" in shown
    assert cli.main(["usage", "--json"]) == 0
    printed = capsys.readouterr().out
    report = json.loads(printed)
    (first, second) = report["models"]
    assert first["quotas"][0]["used"]["requests_today"] == 3
    health = {key["name"]: key["health"] for key in first["keys"]}
    assert health["GEMINI_API_KEY"].startswith("not used for")
    assert health["GEMINI_API_KEY_2"] == "works"
    assert health["GEMINI_API_KEY_3"] == "not used yet"
    assert second["provider"] == "groq"
    assert len(report["requests"]) == 3
    assert sum(row["input_tokens"] or 0 for row in report["last_24_hours"]) == 2000
    for text in (shown, printed, quota.path.read_bytes().decode("latin-1")):
        assert not [key for key in ALL_KEYS.values() if key in text]


def test_the_connection_test_is_counted_and_respects_the_quota(quota, monkeypatch, capsys):
    stub = Stub(GEMINI_REPORT)
    env = GEMINI_KEYS | {"POCKETOS_LIMITS": "gemini-3.8-flash:rpd=1"}
    settings = settings_from(env)
    settings.base_url = stub.url
    monkeypatch.setattr(cli, "load_settings", lambda light=False: settings)
    assert cli.main(["check", "--connect"]) == 0
    assert cli.main(["check", "--connect"]) == 1
    stub.close()
    assert len(stub.requests) == 1
    assert "Nothing was sent, to stay within the quota" in capsys.readouterr().err


def test_a_book_of_another_runs_folder_is_the_same(monkeypatch):
    monkeypatch.undo()
    books = [
        responder.open_book(settings_from({"POCKETOS_RUNS_DIR": folder})) for folder in ("a", "b")
    ]
    assert isinstance(books[0], QuotaBook)
    assert books[0].path == books[1].path
    assert usage.open_book is responder.open_book
    assert quota.WINDOW > 60


def test_a_server_error_at_groq_is_retried_with_growing_waits(route, waits):  # noqa: F811
    done = route([PER_DAY], [openai_error(503, "down")])
    assert len(done.groq) == 4
    assert done.result.stopped_because == "error"
