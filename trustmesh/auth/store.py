"""Demo/production-ready-ish auth store: users + hashed API keys (in-memory PoC)."""

from __future__ import annotations

import hashlib
import hmac
import secrets
import threading
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Dict, List, Optional


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def hash_secret(value: str, *, salt: str = "") -> str:
    material = f"{salt}:{value}".encode("utf-8")
    return hashlib.sha256(material).hexdigest()


@dataclass
class UserRecord:
    id: str
    email: str
    password_hash: str
    created_at: str = field(default_factory=_utc_now)


@dataclass
class ApiKeyRecord:
    id: str
    user_id: str
    label: str
    prefix: str
    hint: str
    key_hash: str
    created_at: str = field(default_factory=_utc_now)
    revoked: bool = False


class AuthStore:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._users_by_email: Dict[str, UserRecord] = {}
        self._users_by_id: Dict[str, UserRecord] = {}
        self._keys: Dict[str, ApiKeyRecord] = {}
        self._key_hash_index: Dict[str, str] = {}
        self._sessions: Dict[str, str] = {}

    def register(self, email: str, password: str) -> UserRecord:
        email_n = email.strip().lower()
        if not email_n or len(password) < 8:
            raise ValueError("invalid_credentials")
        with self._lock:
            if email_n in self._users_by_email:
                raise ValueError("email_taken")
            user = UserRecord(
                id=secrets.token_hex(8),
                email=email_n,
                password_hash=hash_secret(password, salt=email_n),
            )
            self._users_by_email[email_n] = user
            self._users_by_id[user.id] = user
            return user

    def login(self, email: str, password: str) -> tuple[UserRecord, str]:
        email_n = email.strip().lower()
        with self._lock:
            user = self._users_by_email.get(email_n)
            if user is None:
                raise ValueError("invalid_login")
            expected = hash_secret(password, salt=email_n)
            if not hmac.compare_digest(expected, user.password_hash):
                raise ValueError("invalid_login")
            token = secrets.token_urlsafe(24)
            self._sessions[token] = user.id
            return user, token

    def user_from_session(self, token: str) -> Optional[UserRecord]:
        with self._lock:
            uid = self._sessions.get(token or "")
            if not uid:
                return None
            return self._users_by_id.get(uid)

    def create_api_key(self, user_id: str, label: str = "Default") -> tuple[ApiKeyRecord, str]:
        raw = f"tm_{secrets.token_urlsafe(24)}"
        key_hash = hash_secret(raw)
        rec = ApiKeyRecord(
            id=secrets.token_hex(6),
            user_id=user_id,
            label=(label or "Default").strip() or "Default",
            prefix=raw[:10],
            hint=raw[-4:],
            key_hash=key_hash,
        )
        with self._lock:
            self._keys[rec.id] = rec
            self._key_hash_index[key_hash] = rec.id
        return rec, raw

    def list_api_keys(self, user_id: str) -> List[ApiKeyRecord]:
        with self._lock:
            rows = [k for k in self._keys.values() if k.user_id == user_id]
        return sorted(rows, key=lambda k: k.created_at, reverse=True)

    def revoke_api_key(self, user_id: str, key_id: str) -> Optional[ApiKeyRecord]:
        with self._lock:
            rec = self._keys.get(key_id)
            if rec is None or rec.user_id != user_id:
                return None
            rec.revoked = True
            return rec

    def resolve_api_key(self, raw_key: str) -> Optional[ApiKeyRecord]:
        if not raw_key:
            return None
        key_hash = hash_secret(raw_key)
        with self._lock:
            kid = self._key_hash_index.get(key_hash)
            if not kid:
                return None
            rec = self._keys.get(kid)
            if rec is None or rec.revoked:
                return None
            return rec


_STORE: Optional[AuthStore] = None
_STORE_LOCK = threading.Lock()


def get_auth_store() -> AuthStore:
    global _STORE
    with _STORE_LOCK:
        if _STORE is None:
            _STORE = AuthStore()
        return _STORE


def reset_auth_store_for_tests() -> None:
    global _STORE
    with _STORE_LOCK:
        _STORE = AuthStore()
