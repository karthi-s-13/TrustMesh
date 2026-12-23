"""Settings: which model runs the agent, its credentials, and the run limits.

Values come from the process environment, then pocketos_mimic_agent/.env, then the file
named by POCKETOS_ENV_FILE. Files are only read. Their content is not exported to
the process environment, so unrelated secrets in a shared file stay out of it.
"""

from __future__ import annotations

import os
import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from dotenv import dotenv_values
from pydantic import BaseModel, Field, SecretStr, ValidationError, field_validator

PROJECT_ROOT = Path(__file__).resolve().parents[2]


class ConfigError(Exception):
    """The run cannot start because of missing or invalid settings."""


@dataclass(frozen=True)
class Provider:
    """`PREFIX_API_KEY`, `PREFIX_API_KEY_2` and so on, and `PREFIX_MODEL` configure it."""

    prefix: str
    default_model: str
    max_output_tokens: int | None = None  # None: the SDK's default
    note: str = ""
    key_slots: int = 1
    light_variable: str = ""
    light_model: str = ""


# Keys are LiteLLM's provider names, which start every model id.
PROVIDERS = {
    "gemini": Provider(
        "GEMINI",
        "gemini-3.8-flash",
        32768,
        key_slots=5,
        light_variable="GEMINI_MODEL_LIGHT",
        light_model="gemini-3.5-flash-lite",
    ),
    "groq": Provider(
        "GROQ",
        "openai/gpt-oss-120b",
        note="Groq is not xAI's Grok; that is 'xai'.",
        key_slots=2,
        light_variable="GROQ_MODEL_FAST",
        light_model="openai/gpt-oss-20b",
    ),
    "xai": Provider(
        "XAI", "grok-4.7", 32768, "Grok needs an xAI key; a Groq key belongs to 'groq'."
    ),
}
ALIASES = {"grok": "xai"}
DEFAULT_PROVIDER = "gemini"
# The one switch whose effect on the conversation is known. See providers.py.
FALLBACKS = {"gemini": "groq"}
SCOPE_LABEL = re.compile(r"[A-Za-z0-9_-]{1,24}")
LIMIT_NAMES = {"rpm", "tpm", "rpd", "tpd", "rps"}
KEY_STARTS = {"AIza": "gemini", "gsk_": "groq", "xai-": "xai"}


class Route(BaseModel):
    """A model and the keys that may be used for it, by variable name."""

    provider: str
    model: str
    keys: dict[str, SecretStr] = {}
    base_url: str | None = None
    scopes: dict[str, str] = {}  # which keys share a quota, if that was configured


class Settings(BaseModel):
    provider: str = DEFAULT_PROVIDER
    model: str = f"{DEFAULT_PROVIDER}/{PROVIDERS[DEFAULT_PROVIDER].default_model}"
    api_key: SecretStr | None = None
    keys: dict[str, SecretStr] = {}  # all of the provider's keys; api_key is the first
    base_url: str | None = None
    scopes: dict[str, str] = {}
    fallback: Route | None = None
    limits: dict[str, dict[str, int | float]] = {}  # by model, from POCKETOS_LIMITS
    quota_share: float = Field(default=0.9, gt=0, le=1)
    # Longer than quota.LOST_AFTER, so that a killed program does not fail the next run.
    queue_timeout_seconds: float = Field(default=240, ge=0, le=3600)
    effort: str = Field(default="high", pattern="^(low|medium|high)$")
    max_iterations: int = Field(default=80, ge=1, le=500)
    max_budget_usd: float = Field(default=5.0, gt=0, allow_inf_nan=False)
    timeout_seconds: float = Field(default=1800, gt=0, le=14400, allow_inf_nan=False)
    tool_timeout_seconds: float = Field(default=30, gt=0, le=600, allow_inf_nan=False)
    runs_dir: Path = PROJECT_ROOT / "runs"
    # Not inside runs_dir and not configurable: runs with another folder use the same quotas.
    quota_book: Path = PROJECT_ROOT / "runs" / "usage.sqlite3"

    @field_validator("base_url")
    @classmethod
    def _encrypted(cls, url: str | None) -> str | None:
        """Over plain http, the key and the conversation are readable on the way."""
        try:
            parts = urlsplit(url or "https://default")
            local = parts.hostname in ("127.0.0.1", "localhost", "::1")
        except ValueError:
            raise ValueError("is not a valid address") from None
        if "@" in parts.netloc:  # it would be shown, and httpx refuses it beside a key
            raise ValueError("must not contain a user name or password")
        if parts.hostname and (parts.scheme == "https" or (parts.scheme == "http" and local)):
            return url
        raise ValueError("must start with https://, except for this machine")

    def require_key(self) -> SecretStr:
        if self.api_key is None:
            provider = PROVIDERS[self.provider]
            raise ConfigError(
                f"no API key for provider '{self.provider}': {provider.prefix}_API_KEY is not set. "
                "Set it in the environment or in pocketos_mimic_agent/.env, or point POCKETOS_ENV_FILE "
                f"at a file that has it (see .env.example). {provider.note}".rstrip()
            )
        return self.api_key

    def routes(self) -> list[Route]:
        """The provider, then its fallback if that has a key."""
        keys = self.keys or {f"{PROVIDERS[self.provider].prefix}_API_KEY": self.require_key()}
        shared = {"base_url": self.base_url, "scopes": self.scopes}
        first = Route(provider=self.provider, model=self.model, keys=keys, **shared)
        return [first, self.fallback] if self.fallback and self.fallback.keys else [first]

    def secrets(self) -> set[str]:
        held = [self.api_key, *self.keys.values()]
        held += self.fallback.keys.values() if self.fallback else []
        return {key.get_secret_value() for key in held if key}


def load_settings(light: bool = False) -> Settings:
    return settings_from(_read_environment(), light)


def settings_from(env: Mapping[str, str], light: bool = False) -> Settings:
    """`light` selects the small model of the provider and of its fallback, for testing."""
    provider, model = _choose_model(env, light)
    keys = _find_keys(env, provider)
    values = {
        "provider": provider,
        "model": model,
        "api_key": next(iter(keys.values()), None),
        "keys": keys,
        "scopes": _find_scopes(env, provider, keys),
        "limits": _find_limits(env),
        "fallback": _choose_fallback(env, provider, light),
    }
    for field in (
        "base_url",
        "effort",
        "max_iterations",
        "max_budget_usd",
        "timeout_seconds",
        "tool_timeout_seconds",
        "runs_dir",
        "quota_share",
        "queue_timeout_seconds",
    ):
        if value := env.get(f"POCKETOS_{field.upper()}"):
            values[field] = value
    if "runs_dir" in values:
        values["runs_dir"] = PROJECT_ROOT / Path(values["runs_dir"]).expanduser()
    try:
        return Settings(**values)
    except ValidationError as error:
        # Not str(error): that would repeat input values.
        problems = (f"POCKETOS_{str(e['loc'][0]).upper()}: {e['msg']}" for e in error.errors())
        raise ConfigError("; ".join(problems)) from None


def _read_environment() -> dict[str, str]:
    own = _present(dotenv_values(PROJECT_ROOT / ".env")) | _present(os.environ)
    shared = own.get("POCKETOS_ENV_FILE")
    if not shared:
        return own
    path = Path(shared).expanduser()
    if not path.is_file():
        raise ConfigError(f"POCKETOS_ENV_FILE does not name a file: {path}")
    return _present(dotenv_values(path)) | own


def _present(values: Mapping[str, str | None]) -> dict[str, str]:
    return {name: value.strip() for name, value in values.items() if value and value.strip()}


def _choose_model(env: Mapping[str, str], light: bool) -> tuple[str, str]:
    """POCKETOS_MODEL decides if set; otherwise POCKETOS_PROVIDER and its model variable."""
    model = env.get("POCKETOS_MODEL")
    requested = env.get("POCKETOS_PROVIDER", "").lower()
    requested = ALIASES.get(requested, requested)
    name = model.partition("/")[0] if model else requested or DEFAULT_PROVIDER
    if name not in PROVIDERS:
        raise ConfigError(
            f"unsupported provider '{_shown(name)}'. Use one of {', '.join(PROVIDERS)}; POCKETOS_MODEL "
            "has the form provider/model."
        )
    if model and requested and requested != name:
        raise ConfigError(f"POCKETOS_PROVIDER is '{requested}' but POCKETOS_MODEL is '{model}'")
    if model and light:
        raise ConfigError("--light and POCKETOS_MODEL both choose a model. Use only one of them.")
    return name, model or _model_of(env, name, light)


def _model_of(env: Mapping[str, str], name: str, light: bool) -> str:
    provider = PROVIDERS[name]
    if light and not provider.light_model:
        raise ConfigError(f"provider '{name}' has no light model")
    if light:
        chosen = env.get(provider.light_variable, provider.light_model)
    else:
        chosen = env.get(f"{provider.prefix}_MODEL", provider.default_model)
    return f"{name}/{chosen.removeprefix(f'{name}/')}"


def _choose_fallback(env: Mapping[str, str], provider: str, light: bool) -> Route | None:
    possible = FALLBACKS.get(provider)
    wanted = env.get("POCKETOS_FALLBACK_PROVIDER", possible or "none").lower()
    if wanted not in ("none", *FALLBACKS.values()):
        raise ConfigError(
            f"POCKETOS_FALLBACK_PROVIDER must be groq or none, not '{_shown(wanted)}'"
        )
    if wanted != possible:
        return None
    keys = _find_keys(env, wanted)
    scopes = _find_scopes(env, wanted, keys)
    return Route(provider=wanted, model=_model_of(env, wanted, light), keys=keys, scopes=scopes)


def _shown(value: str) -> str:
    """Not a long value: it may be a key in the wrong place."""
    return value if len(value) <= 20 else "(hidden)"


def _find_keys(env: Mapping[str, str], name: str) -> dict[str, str]:
    """The keys that are set. The same key in two variables counts once."""
    provider = PROVIDERS[name]
    first = f"{provider.prefix}_API_KEY"
    keys: dict[str, str] = {}
    for variable in (first, *(f"{first}_{n}" for n in range(2, provider.key_slots + 1))):
        owner = KEY_STARTS.get(env.get(variable, "")[:4], name)
        if owner != name:
            raise ConfigError(f"{variable} holds a key of {owner}. It was not sent anywhere.")
        if variable in env and env[variable] not in keys.values():
            keys[variable] = env[variable]
    return keys


def _find_scopes(env: Mapping[str, str], name: str, keys: Mapping[str, str]) -> dict[str, str]:
    """GEMINI_KEY_SCOPES=a,a,b: the first two keys share a quota, the third has its own."""
    variable = f"{PROVIDERS[name].prefix}_KEY_SCOPES"
    if not (stated := env.get(variable)):
        return {}
    labels = [label.strip() for label in stated.split(",")]
    if len(labels) != len(keys) or not all(SCOPE_LABEL.fullmatch(label) for label in labels):
        raise ConfigError(
            f"{variable} needs one short label for each of the {len(keys)} keys that are set, in "
            "their order and separated by commas. Keys of the same project get the same label."
        )
    return dict(zip(keys, labels, strict=True))


def _find_limits(env: Mapping[str, str]) -> dict[str, dict[str, float]]:
    """POCKETOS_LIMITS=gemini-3.5-flash-lite:rpm=15,tpm=250000;openai/gpt-oss-20b:tpm=8000"""
    limits: dict[str, dict[str, float]] = {}
    for part in filter(None, map(str.strip, env.get("POCKETOS_LIMITS", "").split(";"))):
        model, _, values = part.rpartition(":")
        try:
            pairs = dict(value.split("=") for value in values.split(","))
            numbers = {name.strip(): float(value) for name, value in pairs.items()}
        except ValueError:
            numbers = {}
        whole = all(v.is_integer() and v >= 1 for n, v in numbers.items() if n != "rps")
        if not model or not numbers or not numbers.keys() <= LIMIT_NAMES or not whole:
            raise ConfigError(
                "POCKETOS_LIMITS must look like model:rpm=15,tpm=250000 with ; between models. "
                f"The names are {', '.join(sorted(LIMIT_NAMES))}."
            )
        if not numbers.get("rps", 1) > 0:
            raise ConfigError("POCKETOS_LIMITS: rps must be more than 0")
        limits[model] = {n: v if n == "rps" else int(v) for n, v in numbers.items()}
    return limits
