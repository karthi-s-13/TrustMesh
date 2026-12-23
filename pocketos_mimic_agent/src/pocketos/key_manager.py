"""Which API key of one provider to use next."""

from __future__ import annotations

import math
import time
from collections.abc import Callable, Collection, Mapping

from pydantic import SecretStr

FOR_GOOD = math.inf


class KeyManager:
    """Stays on one key until it fails, then moves on. Keys are named by their variable.

    Keys with the same scope share a quota. Without scopes, every key has its own."""

    def __init__(
        self,
        keys: Mapping[str, SecretStr],
        clock: Callable[[], float] = time.monotonic,
        scopes: Mapping[str, str] | None = None,
    ):
        self._keys = dict(keys)
        self._scopes = dict(scopes or {name: name for name in keys})
        self._names = list(keys)
        self._usable_at = dict.fromkeys(keys, 0.0)
        self._clock = clock

    def __len__(self) -> int:
        return len(self._keys)

    @property
    def names(self) -> list[str]:
        return list(self._names)

    def current(self, skip: Collection[str] = ()) -> str | None:
        """The key to use now, or None while none is usable."""
        return next(iter(self.usable(skip)), None)

    def usable(self, skip: Collection[str] = ()) -> list[str]:
        """The keys that do not rest, the one in use first."""
        now = self._clock()
        return [n for n in self._names if self._usable_at[n] <= now and n not in skip]

    def scope(self, name: str) -> str:
        return self._scopes[name]

    def secret(self, name: str) -> SecretStr:
        return self._keys[name]

    def rest(self, name: str, seconds: float) -> None:
        """Do not use this key for a while, or FOR_GOOD. It goes to the end of the line."""
        self._usable_at[name] = self._clock() + seconds
        self._names.remove(name)
        self._names.append(name)

    def sharing(self, name: str) -> list[str]:
        """The keys with the same quota, this one included."""
        return [n for n in self._names if self._scopes[n] == self._scopes[name]]

    def rest_scope(self, name: str, seconds: float) -> None:
        """The same for every key that shares this key's quota. Another one would not help."""
        for other in self.sharing(name):
            self.rest(other, max(seconds, self._usable_at[other] - self._clock()))

    def wait(self) -> float:
        """Seconds until a key is usable. Infinite if none will be."""
        return max(0.0, min(self._usable_at.values()) - self._clock())
