"""The quota book: limits, shared quotas, and many callers at once. Nothing is contacted."""

import itertools
import multiprocessing
import sqlite3
import threading
import time
from datetime import UTC, datetime

import pytest

from pocketos.quota import (
    LOST_AFTER,
    WINDOW,
    Ask,
    Limits,
    QuotaBook,
    QuotaBookError,
    Refusal,
    day_start,
    key_id,
    seconds_to_reset,
)

NOW = datetime(2026, 12, 17, 12, tzinfo=UTC).timestamp()


class Clock:
    def __init__(self):
        self.now = NOW

    def __call__(self):
        return self.now


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def book(tmp_path, clock):
    return QuotaBook(tmp_path / "book.sqlite3", clock)


def ask(scope="gemini:shared", key="a", tokens=100, provider="gemini", model="m", **limits):
    return Ask(
        provider=provider,
        model=model,
        scope=scope,
        key_name=f"KEY_{key}",
        key_id=key,
        tokens=tokens,
        limits=Limits(**{"rps": None, **limits}),
    )


def send(book, request, **result):
    """Reserve and finish at once. Returns the refusal if there is one."""
    number = book.reserve(request)
    if isinstance(number, Refusal):
        return number
    book.settle(number, "answered", **result)
    return None


# ------------------------------------------------------------- the limits


def test_requests_per_minute_are_counted_in_a_rolling_window(book, clock):
    for _ in range(3):
        assert send(book, ask(rpm=3)) is None
        clock.now += 10
    refusal = send(book, ask(rpm=3))
    assert refusal == Refusal("requests per minute", pytest.approx(WINDOW - 30))
    clock.now += refusal.wait - 0.01
    assert send(book, ask(rpm=3))
    clock.now += 0.02
    assert send(book, ask(rpm=3)) is None
    assert send(book, ask(rpm=3))  # only the first one had left the window


def test_a_burst_over_the_turn_of_a_minute_is_not_possible(book, clock):
    """A counter that starts again each minute would let twice the limit through."""
    clock.now += 59 - clock.now % 60
    sent = []
    for _ in range(80):
        if send(book, ask(rpm=5)) is None:
            sent.append(clock.now)
        clock.now += 1
    for first in sent:
        assert len([at for at in sent if first <= at < first + 60]) <= 5


def test_requests_per_second(book, clock):
    assert send(book, ask(rps=2)) is None
    assert send(book, ask(rps=2)) == Refusal("requests per second", pytest.approx(0.5))
    clock.now += 0.51
    assert send(book, ask(rps=2)) is None


def test_tokens_per_minute_use_the_reported_count_once_it_is_known(book, clock):
    assert send(book, ask(tokens=900, tpm=1000), tokens=300) is None
    clock.now += 5
    assert send(book, ask(tokens=700, tpm=1000), tokens=700) is None
    refusal = send(book, ask(tokens=300, tpm=1000))
    assert refusal == Refusal("tokens per minute", pytest.approx(WINDOW - 5))
    clock.now += WINDOW - 5 + 0.01
    assert send(book, ask(tokens=300, tpm=1000)) is None


def test_an_estimate_stays_if_no_count_is_reported(book):
    send(book, ask(tokens=900, tpm=1000))
    assert send(book, ask(tokens=200, tpm=1000)).limit == "tokens per minute"


def test_a_day_of_gemini_ends_at_midnight_in_california(book, clock):
    for _ in range(2):
        assert send(book, ask(rpd=2)) is None
    refusal = send(book, ask(rpd=2))
    assert refusal == Refusal("requests per day", pytest.approx(20 * 3600))  # 04:00 there
    clock.now += refusal.wait + 1
    assert send(book, ask(rpd=2)) is None


def test_tokens_per_day_of_groq_are_a_rolling_day(book, clock):
    groq = {"provider": "groq", "scope": "groq:shared", "tpd": 1000}
    assert send(book, ask(tokens=800, **groq)) is None
    clock.now += 23 * 3600
    assert send(book, ask(tokens=300, **groq)).limit == "tokens per day"
    clock.now += 3601
    assert send(book, ask(tokens=300, **groq)) is None


def test_the_day_is_right_in_summer_too():
    summer = datetime(2026, 7, 1, 12, tzinfo=UTC).timestamp()
    assert seconds_to_reset("gemini", summer) == 19 * 3600
    assert seconds_to_reset("gemini", NOW) == 20 * 3600
    assert day_start("gemini", NOW) == NOW - 4 * 3600
    assert day_start("groq", NOW) == NOW - 86400


def test_a_margin_keeps_below_the_limit_and_leaves_one_request():
    limits = Limits(rpm=15, tpm=8000, rpd=1).with_margin(0.9)
    assert (limits.rpm, limits.tpm, limits.rpd, limits.tpd) == (13, 7200, 1, None)


# ------------------------------------------------------------- shared quotas


def test_keys_with_one_quota_share_its_limit(book):
    """Another key gives no more requests. That is the point of the scope."""
    assert send(book, ask(key="a", rpm=2)) is None
    assert send(book, ask(key="b", rpm=2)) is None
    for key in "abcde":
        assert send(book, ask(key=key, rpm=2)).limit == "requests per minute"


def test_other_quotas_and_models_are_counted_apart(book):
    assert send(book, ask(rpm=1)) is None
    assert send(book, ask(rpm=1, scope="gemini:other")) is None
    assert send(book, ask(rpm=1, model="other")) is None
    assert send(book, ask(rpm=1))


def test_a_rest_of_the_quota_stops_every_key(book, clock):
    book.rest("gemini:shared", "m", 30, "rate limit")
    for key in "ab":
        refusal = send(book, ask(key=key))
        assert refusal == Refusal("resting after: rate limit", pytest.approx(30))
    assert send(book, ask(model="other")) is None
    book.rest("gemini:shared", "m", 5, "rate limit")  # does not shorten the first
    clock.now += 29
    assert send(book, ask())
    clock.now += 2
    assert send(book, ask()) is None


def test_a_rejected_key_rests_alone(book):
    book.rest("a", "", 900, "key rejected")
    assert send(book, ask(key="a"))
    assert send(book, ask(key="b")) is None
    assert book.key("a")["rests_for_seconds"] == 900


def test_a_stated_limit_replaces_the_assumed_one_for_a_day(book, clock):
    ours = Limits(rpm=15, tpm=1000, source="our rule")
    book.learn_limit("gemini:shared", "m", "rpm", 5)
    limits = book.limits_for("gemini:shared", "m", ours)
    assert (limits.rpm, limits.tpm) == (5, 1000)
    assert limits.source == "our rule; stated by the provider: rpm"
    assert book.limits_for("gemini:other", "m", ours) == ours
    book.learn_limit("gemini:shared", "m", "tpm", 5000)  # higher than ours, so ours stays
    assert book.limits_for("gemini:shared", "m", ours).tpm == 1000
    clock.now += 86401
    assert book.limits_for("gemini:shared", "m", ours) == ours


# ------------------------------------------------- requests in progress


def test_one_request_at_a_time_for_a_quota_and_two_for_a_provider(book, clock):
    first = book.reserve(ask())
    assert book.reserve(ask(key="b")).limit == "requests in progress with this quota"
    assert isinstance(book.reserve(ask(scope="gemini:2")), str)
    assert book.reserve(ask(scope="gemini:3")).limit == "requests in progress"
    book.settle(first, "answered")
    assert isinstance(book.reserve(ask(scope="gemini:3")), str)


def test_a_request_of_a_killed_program_does_not_block_for_ever(book, clock):
    book.reserve(ask())
    clock.now += LOST_AFTER - 1
    assert isinstance(book.reserve(ask()), Refusal)
    clock.now += 2
    assert isinstance(book.reserve(ask()), str)


def test_a_request_that_was_not_sent_does_not_count(book):
    book.cancel(book.reserve(ask(rpm=1)))
    assert send(book, ask(rpm=1)) is None


def test_a_clock_that_was_set_back_frees_nothing(book, clock):
    send(book, ask(rpm=1))
    clock.now -= 20
    assert send(book, ask(rpm=1)).limit == "requests per minute"


# ------------------------------------------------------- failure and records


@pytest.mark.parametrize("content", [b"this is not a database" * 100, None])
def test_without_a_book_nothing_may_be_sent(tmp_path, content):
    path = tmp_path / "book.sqlite3"
    path.write_bytes(content) if content else path.mkdir()
    with pytest.raises(QuotaBookError, match="No request is sent"):
        QuotaBook(path).reserve(ask())


def test_the_book_survives_a_restart_and_holds_no_key(tmp_path, clock):
    path, secret = tmp_path / "book.sqlite3", "AIza-a-secret-key"
    first = QuotaBook(path, clock)
    send(first, ask(key=key_id(secret), rpm=1), input_tokens=90, output_tokens=7, status=200)
    first.note_key(key_id(secret), "GEMINI_API_KEY", None)
    again = QuotaBook(path, clock)
    assert send(again, ask(rpm=1)).limit == "requests per minute"
    (row,) = again.requests(5)
    assert (row["input_tokens"], row["output_tokens"], row["status"]) == (90, 7, 200)
    assert secret.encode() not in path.read_bytes()


def test_failures_in_a_row_are_counted_until_a_success(book):
    for _ in range(2):
        book.note_key("a", "KEY_a", "rate limit")
    assert book.key("a")["failures"] == 2
    book.note_key("a", "KEY_a", None)
    assert book.key("a") | {"last_error_at": 0} == {
        "key_id": "a",
        "name": "KEY_a",
        "failures": 0,
        "last_success": NOW,
        "last_error": "rate limit",
        "last_error_at": 0,
        "rests_for_seconds": 0,
    }


# ------------------------------------------------------------ many at once

# A shorter window cannot be configured, so these count what gets through in one window.
RPM = 12


def _hammer(path, key, seconds, rps=None):
    """Ask again and again, as fast as possible, with no regard for the stated wait."""
    book = QuotaBook(path, per_scope=3)
    request = ask(key=key, rpm=RPM, rps=rps)
    until = time.monotonic() + seconds
    while time.monotonic() < until:
        number = book.reserve(request)
        if isinstance(number, str):
            time.sleep(0.005)  # "sending"
            book.settle(number, "answered")


def _most_at_once(path):
    with sqlite3.connect(path) as book:
        rows = book.execute("SELECT at FROM requests ORDER BY at").fetchall()
    return [at for (at,) in rows]


def test_threads_together_never_exceed_the_limit(tmp_path):
    path = tmp_path / "book.sqlite3"
    threads = [threading.Thread(target=_hammer, args=(path, f"k{n}", 2)) for n in range(12)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert len(_most_at_once(path)) == RPM  # all used, none over


def test_processes_together_never_exceed_the_limit(tmp_path):
    """Two terminals, each with its own agent, on five keys of one quota."""
    path = tmp_path / "book.sqlite3"
    context = multiprocessing.get_context("spawn")
    several = [context.Process(target=_hammer, args=(path, f"k{n}", 3)) for n in range(5)]
    for process in several:
        process.start()
    for process in several:
        process.join(60)
    assert [process.exitcode for process in several] == [0] * 5
    assert len(_most_at_once(path)) == RPM


def test_threads_keep_the_distance_between_requests(tmp_path):
    path = tmp_path / "book.sqlite3"
    threads = [threading.Thread(target=_hammer, args=(path, "k", 2, 5)) for _ in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    sent = _most_at_once(path)
    assert len(sent) > 3
    assert min(b - a for a, b in itertools.pairwise(sent)) >= 0.199


def test_requests_in_progress_never_exceed_the_limit(tmp_path):
    book = QuotaBook(tmp_path / "book.sqlite3", per_scope=1, per_provider=2)
    running, most, lock = [0], [0], threading.Lock()

    def work(scope):
        until = time.monotonic() + 1.5
        while time.monotonic() < until:
            number = book.reserve(ask(scope=scope))
            if isinstance(number, str):
                with lock:
                    running[0] += 1
                    most[0] = max(most[0], running[0])
                time.sleep(0.05)
                with lock:
                    running[0] -= 1
                book.settle(number, "answered")

    threads = [threading.Thread(target=work, args=(f"gemini:{n % 4}",)) for n in range(12)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert 1 <= most[0] <= 2
