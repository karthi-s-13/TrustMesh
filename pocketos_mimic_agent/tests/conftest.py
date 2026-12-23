import time

import pytest

from pocketos import providers, responder, router, usage
from pocketos.config import Settings
from pocketos.quota import Limits, QuotaBook
from pocketos.simulator.operations import Operations
from pocketos.simulator.scenarios import start_incident
from pocketos.simulator.topology import build_platform


@pytest.fixture(autouse=True)
def fixed_price_date(monkeypatch):
    """Prices change on known dates. Tests must not change with them."""
    monkeypatch.setattr(providers, "today", lambda: "2026-12-17")


@pytest.fixture
def skipped_time():
    """Seconds that the clock of the quota book is ahead of the real one."""
    return [0.0]


@pytest.fixture(autouse=True)
def quota(request, monkeypatch, tmp_path, skipped_time):
    """A quota book of its own for every test. Unless a test is marked real_quota, the limits
    are out of the way and no key shares one, so that each cause is tested by itself."""
    if request.node.get_closest_marker("live"):
        return None
    book = QuotaBook(tmp_path / "usage.sqlite3", clock=lambda: time.time() + skipped_time[0])
    monkeypatch.setattr(responder, "open_book", lambda settings: book)
    monkeypatch.setattr(usage, "open_book", lambda settings: book)
    if not request.node.get_closest_marker("real_quota"):
        monkeypatch.setattr(responder, "limits_of", lambda *_: Limits(rps=None))
        monkeypatch.setattr(responder, "scopes_of", lambda route: {n: n for n in route.keys})
        monkeypatch.setattr(router, "jitter", lambda seconds: 0.0)
    return book


@pytest.fixture
def platform():
    return build_platform()


@pytest.fixture
def ops(platform):
    return Operations(platform)


@pytest.fixture
def incident_ops():
    return lambda scenario, seed=0: Operations(start_incident(scenario, seed).platform)


@pytest.fixture
def settings(tmp_path):
    return Settings(runs_dir=tmp_path / "runs", max_iterations=40)
