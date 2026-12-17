"""The quota book: every model request is entered here before it is sent.

Providers count requests and tokens per project (Gemini) or organization (Groq), not per
key. Keys that share one share its limits, and so they have one scope here. The book is a
SQLite file that all runs on this machine use, because they use the same quotas. A request
is checked against the limits and entered in one transaction, so two callers cannot both
take the last place.

Windows are rolling: a request counts for the 60 seconds after it was sent, whatever became
of it. Keys are stored by variable name and a short hash, never in clear.
"""

from __future__ import annotations

import hashlib
import math
import sqlite3
import time
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import asdict, dataclass, replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

MINUTE = 60.0
DAY = 86400.0
WINDOW = MINUTE + 1  # the provider's clock starts when the request arrives, not when it leaves
LEARNED_FOR = DAY  # a limit that the provider stated is believed for this long
LOST_AFTER = 150.0  # a request that never reported back no longer holds a place
KEPT_FOR = 30 * DAY
BUSY_POLL = 0.5

TABLES = """
CREATE TABLE IF NOT EXISTS requests (
    id TEXT PRIMARY KEY, at REAL NOT NULL, run TEXT, provider TEXT NOT NULL,
    scope TEXT NOT NULL, model TEXT NOT NULL, key_name TEXT NOT NULL, key_id TEXT NOT NULL,
    attempt INTEGER, tokens INTEGER NOT NULL, input_tokens INTEGER, output_tokens INTEGER,
    waited REAL NOT NULL, duration REAL, status INTEGER, outcome TEXT);
CREATE INDEX IF NOT EXISTS by_scope ON requests (scope, model, at);
CREATE TABLE IF NOT EXISTS rests (
    subject TEXT, model TEXT, until REAL NOT NULL, reason TEXT NOT NULL,
    PRIMARY KEY (subject, model));
CREATE TABLE IF NOT EXISTS keys (
    key_id TEXT PRIMARY KEY, name TEXT NOT NULL, failures INTEGER NOT NULL DEFAULT 0,
    last_success REAL, last_error TEXT, last_error_at REAL);
CREATE TABLE IF NOT EXISTS limits (
    scope TEXT, model TEXT, name TEXT, value INTEGER NOT NULL, at REAL NOT NULL,
    PRIMARY KEY (scope, model, name));
"""


class QuotaBookError(Exception):
    """The book cannot be used. Nothing is sent then, because nothing would be counted."""


@dataclass(frozen=True)
class Limits:
    """What one scope may use of one model. None: no limit known, so none is applied."""

    rpm: int | None = None  # requests per minute
    tpm: int | None = None  # tokens per minute
    rpd: int | None = None  # requests per day
    tpd: int | None = None  # tokens per day
    rps: float | None = 1.0  # requests per second. Our own rule, against bursts
    source: str = "not set"

    def with_margin(self, share: float) -> Limits:
        """Stay below the provider's numbers. At least one request stays possible."""

        def part(value: int | None) -> int | None:
            return value if value is None else max(1, math.floor(value * share))

        parts = {name: part(getattr(self, name)) for name in ("rpm", "tpm", "rpd", "tpd")}
        return replace(self, **parts)


@dataclass(frozen=True)
class Ask:
    """A request that somebody wants to send."""

    provider: str
    model: str
    scope: str
    key_name: str
    key_id: str
    tokens: int  # estimated; corrected when the answer is there
    limits: Limits
    run: str | None = None
    attempt: int = 1
    waited: float = 0.0


@dataclass(frozen=True)
class Refusal:
    """It may not be sent now. `wait` is infinite if waiting does not help."""

    limit: str
    wait: float


def key_id(secret: str) -> str:
    return hashlib.sha256(secret.encode()).hexdigest()[:12]


def seconds_to_reset(provider: str, now: float) -> float:
    """Until the daily quota is full again. Gemini: midnight in California."""
    if provider != "gemini":
        return DAY
    try:
        zone = ZoneInfo("America/Los_Angeles")
    except ZoneInfoNotFoundError:
        zone = timezone(timedelta(hours=-8))  # an hour late in summer, never early
    here = datetime.fromtimestamp(now, zone)
    midnight = (here + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    return midnight.timestamp() - now


def day_start(provider: str, now: float) -> float:
    """Gemini counts calendar days. For others a rolling day is assumed."""
    return now - DAY if provider != "gemini" else now + seconds_to_reset(provider, now) - DAY


class QuotaBook:
    def __init__(
        self,
        path: Path,
        clock: Callable[[], float] = time.time,
        per_scope: int = 1,
        per_provider: int = 2,
    ):
        self.path = path
        self.clock = clock
        self.per_scope = per_scope
        self.per_provider = per_provider
        self._ready = False

    @contextmanager
    def _open(self) -> Iterator[sqlite3.Connection]:
        """One transaction. It holds the write lock from its start, so that a check and the
        entry that follows from it cannot be separated."""
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            connection = sqlite3.connect(self.path, timeout=15, isolation_level=None)
            try:
                connection.row_factory = sqlite3.Row
                if not self._ready:
                    connection.executescript(TABLES)
                    self._ready = True
                connection.execute("BEGIN IMMEDIATE")
                try:
                    yield connection
                except BaseException:
                    connection.execute("ROLLBACK")
                    raise
                connection.execute("COMMIT")
            finally:
                connection.close()
        except (sqlite3.Error, OSError) as error:
            raise QuotaBookError(
                f"cannot use the quota book {self.path}: {error}. No request is sent without it. "
                "If the file is damaged, stop all runs and delete it; today's counts are then lost."
            ) from error

    # ------------------------------------------------------------ one request

    def reserve(self, ask: Ask) -> str | Refusal:
        """Enter the request and return its id, or say what stands in the way."""
        with self._open() as book:
            now = self.clock()
            refusals = [r for r in self._checks(book, ask, now) if r]
            if refusals:
                return max(refusals, key=lambda refusal: refusal.wait)
            number = uuid.uuid4().hex[:12]
            book.execute(
                "INSERT INTO requests (id, at, run, provider, scope, model, key_name, key_id,"
                " attempt, tokens, waited) VALUES (:id, :at, :run, :provider, :scope, :model,"
                " :key_name, :key_id, :attempt, :tokens, :waited)",
                vars(ask) | {"id": number, "at": now},
            )
            book.execute("DELETE FROM requests WHERE at < ?", (now - KEPT_FOR,))
            return number

    def _checks(self, book: sqlite3.Connection, ask: Ask, now: float) -> Iterator[Refusal | None]:
        limits, mine = ask.limits, (ask.scope, ask.model)
        for rest in book.execute(
            "SELECT until, reason FROM rests WHERE until > ? AND model IN (?, '')"
            " AND subject IN (?, ?)",
            (now, ask.model, ask.scope, ask.key_id),
        ):
            yield Refusal(f"resting after: {rest['reason']}", rest["until"] - now)

        waiting = "outcome IS NULL AND at > ?"
        for column, value, most, name in (
            ("scope", ask.scope, self.per_scope, "requests in progress with this quota"),
            ("provider", ask.provider, self.per_provider, "requests in progress"),
        ):
            (busy,) = book.execute(
                f"SELECT COUNT(*) FROM requests WHERE {column} = ? AND {waiting}",
                (value, now - LOST_AFTER),
            ).fetchone()
            if busy >= most:
                yield Refusal(name, BUSY_POLL)

        # Entries from a moment ahead exist after the clock was set back. They count too.
        recent = book.execute(
            "SELECT at, tokens FROM requests WHERE scope = ? AND model = ?"
            " AND at > ? AND at < ? ORDER BY at",
            (*mine, now - WINDOW, now + WINDOW),
        ).fetchall()
        if limits.rps and recent:
            gap = recent[-1]["at"] + 1 / limits.rps - now
            yield Refusal("requests per second", gap) if gap > 0 else None
        if limits.rpm and len(recent) >= limits.rpm:
            yield Refusal("requests per minute", recent[-limits.rpm]["at"] + WINDOW - now)
        if limits.tpm:
            yield _token_wait(recent, ask.tokens, limits.tpm, now)

        start = day_start(ask.provider, now)
        count, tokens = book.execute(
            "SELECT COUNT(*), COALESCE(SUM(tokens), 0) FROM requests"
            " WHERE scope = ? AND model = ? AND at >= ?",
            (*mine, start),
        ).fetchone()
        if limits.rpd and count >= limits.rpd:
            yield Refusal("requests per day", seconds_to_reset(ask.provider, now))
        if limits.tpd and tokens and tokens + ask.tokens > limits.tpd:
            yield Refusal("tokens per day", seconds_to_reset(ask.provider, now))

    def settle(
        self,
        number: str,
        outcome: str,
        *,
        tokens: int | None = None,
        input_tokens: int | None = None,
        output_tokens: int | None = None,
        status: int | None = None,
        duration: float | None = None,
    ) -> None:
        """The request is over. Without reported tokens the estimate stays."""
        with self._open() as book:
            book.execute(
                "UPDATE requests SET outcome = ?, tokens = COALESCE(?, tokens), input_tokens = ?,"
                " output_tokens = ?, status = ?, duration = ? WHERE id = ?",
                (outcome, tokens, input_tokens, output_tokens, status, duration, number),
            )

    def cancel(self, number: str) -> None:
        """It was not sent after all."""
        with self._open() as book:
            book.execute("DELETE FROM requests WHERE id = ?", (number,))

    # ------------------------------------------------- keys, rests and limits

    def note_key(self, key: str, name: str, error: str | None) -> None:
        with self._open() as book:
            now = self.clock()
            book.execute(
                "INSERT INTO keys (key_id, name) VALUES (?, ?)"
                " ON CONFLICT (key_id) DO UPDATE SET name = excluded.name",
                (key, name),
            )
            if error is None:
                book.execute(
                    "UPDATE keys SET failures = 0, last_success = ? WHERE key_id = ?", (now, key)
                )
                book.execute("DELETE FROM rests WHERE subject = ?", (key,))
            else:
                book.execute(
                    "UPDATE keys SET failures = failures + 1, last_error = ?, last_error_at = ?"
                    " WHERE key_id = ?",
                    (error, now, key),
                )

    def rest(self, subject: str, model: str, seconds: float, reason: str) -> None:
        """Nothing is sent for this scope or key for a while. Model '' stands for all."""
        with self._open() as book:
            book.execute(
                "INSERT INTO rests VALUES (?, ?, ?, ?) ON CONFLICT (subject, model)"
                " DO UPDATE SET until = MAX(until, excluded.until), reason = excluded.reason",
                (subject, model, self.clock() + seconds, reason),
            )

    def learn_limit(self, scope: str, model: str, name: str, value: int) -> None:
        with self._open() as book:
            book.execute(
                "INSERT OR REPLACE INTO limits VALUES (?, ?, ?, ?, ?)",
                (scope, model, name, value, self.clock()),
            )

    def limits_for(self, scope: str, model: str, set_by_us: Limits) -> Limits:
        """The lower of ours and what the provider stated in the last day. To use a higher limit,
        set it in POCKETOS_LIMITS."""
        with self._open() as book:
            rows = book.execute(
                "SELECT name, value FROM limits WHERE scope = ? AND model = ? AND at > ?",
                (scope, model, self.clock() - LEARNED_FOR),
            ).fetchall()
        if not rows:
            return set_by_us
        stated = {
            row["name"]: row["value"]
            for row in rows
            if row["value"] < (getattr(set_by_us, row["name"]) or math.inf)
        }
        if not stated:
            return set_by_us
        names = ", ".join(sorted(stated))
        return replace(
            set_by_us, **stated, source=f"{set_by_us.source}; stated by the provider: {names}"
        )

    # ------------------------------------------------------------------ report

    def usage(self, scope: str, model: str, provider: str) -> dict[str, Any]:
        """What one scope has used of one model, in the last minute and today."""
        with self._open() as book:
            now = self.clock()

            def total(since: float) -> tuple[int, int]:
                return tuple(
                    book.execute(
                        "SELECT COUNT(*), COALESCE(SUM(tokens), 0) FROM requests"
                        " WHERE scope = ? AND model = ? AND at > ?",
                        (scope, model, since),
                    ).fetchone()
                )

            minute, day = total(now - MINUTE), total(day_start(provider, now))
            rest = book.execute(
                "SELECT MAX(until) FROM rests WHERE subject = ? AND model IN (?, '')",
                (scope, model),
            ).fetchone()[0]
        return {
            "requests_last_minute": minute[0],
            "tokens_last_minute": minute[1],
            "requests_today": day[0],
            "tokens_today": day[1],
            "rests_for_seconds": round(max(0.0, (rest or 0) - now), 1),
        }

    def key(self, key: str) -> dict[str, Any]:
        """What is known about one key, without the key."""
        with self._open() as book:
            row = book.execute("SELECT * FROM keys WHERE key_id = ?", (key,)).fetchone()
            rest = book.execute(
                "SELECT MAX(until) FROM rests WHERE subject = ?", (key,)
            ).fetchone()[0]
        known = dict(row) if row else {"failures": 0, "last_success": None, "last_error": None}
        return known | {"rests_for_seconds": round(max(0.0, (rest or 0) - self.clock()), 1)}

    def totals(self) -> list[dict[str, Any]]:
        """Requests and tokens of the last 24 hours, by model and outcome."""
        with self._open() as book:
            rows = book.execute(
                "SELECT model, COALESCE(outcome, 'no result') AS outcome, COUNT(*) AS requests,"
                " SUM(input_tokens) AS input_tokens, SUM(output_tokens) AS output_tokens"
                " FROM requests WHERE at > ? GROUP BY 1, 2 ORDER BY 1, 3 DESC",
                (self.clock() - DAY,),
            ).fetchall()
        return [dict(row) for row in rows]

    def requests(self, last: int, run: str | None = None) -> list[dict[str, Any]]:
        """The newest requests, newest first."""
        where = "WHERE run = ?" if run else ""
        with self._open() as book:
            rows = book.execute(
                f"SELECT * FROM requests {where} ORDER BY at DESC LIMIT ?",
                (*([run] if run else []), last),
            ).fetchall()
        return [dict(row) for row in rows]


def _token_wait(recent: list[sqlite3.Row], needed: int, most: int, now: float) -> Refusal | None:
    used = sum(row["tokens"] for row in recent)
    if used + needed <= most or not used:
        return None  # one that is larger than the limit is stopped by the caller, or tried alone
    for row in recent:
        used -= row["tokens"]
        if used + needed <= most or not used:
            return Refusal("tokens per minute", row["at"] + WINDOW - now)
    return None


def describe(limits: Limits) -> dict[str, Any]:
    return {name: value for name, value in asdict(limits).items() if value is not None}
