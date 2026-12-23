"""Centralized configuration, multi-key pools, and starter guardrail constants for TrustMesh."""

from functools import lru_cache
from typing import List, Tuple
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings loaded from environment variables and optional .env file."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Multi-key Gemini pool
    gemini_api_key: str = ""
    gemini_api_key_1: str = ""
    gemini_api_key_2: str = ""
    gemini_api_key_3: str = ""
    gemini_api_key_4: str = ""

    # Multi-key Groq pool
    groq_api_key: str = ""
    groq_api_key_1: str = ""
    groq_api_key_2: str = ""

    # OpenAI-compatible base URLs
    gemini_base_url: str = "https://generativelanguage.googleapis.com/v1beta/openai"
    groq_base_url: str = "https://api.groq.com/openai/v1"

    # Exact model IDs (with backward-compatible defaults)
    gemini_model: str = "gemini-3.8-flash"
    gemini_model_light: str = "gemini-3.5-flash-lite"
    groq_model: str = "openai/gpt-oss-120b"
    groq_model_fast: str = "openai/gpt-oss-20b"
    app_model: str = "agent-primary"

    # Legacy alias fields kept for backwards compatibility
    gemini_primary_model: str = ""
    gemini_fast_model: str = ""
    groq_primary_model: str = ""
    groq_fast_model: str = ""

    # Supabase Postgres & optional REST/Realtime credentials
    database_url: str = ""
    database_url_unpooled: str = ""
    direct_url: str = ""
    neon_branch: str = ""
    supabase_url: str = ""
    supabase_key: str = ""

    # Server
    trustmesh_host: str = "0.0.0.0"
    trustmesh_port: int = 8080
    demo_replay_mode: bool = False
    use_in_memory_store: bool = False
    force_heuristic_verify: bool = False
    prefer_fast_evaluate: bool = True
    enable_legacy_neon_mirror: bool = False
    request_timeout_seconds: float = 8.0
    cors_origins: str = (
        "http://127.0.0.1:5173,http://localhost:5173,"
        "http://127.0.0.1:5174,http://localhost:5174,"
        "http://127.0.0.1:4173,http://localhost:4173"
    )
    k_samples: int = 2

    # --- Starter Calibration & Guardrail Defaults (overwritten in Phase 4) ---
    bidir_alpha: float = 0.65
    risk_bias: float = -1.6
    risk_weights: Tuple[float, float, float, float, float] = (1.8, 2.5, 2.0, 1.5, 0.8)
    tau_allow_init: float = 0.72
    tau_verify_init: float = 0.45
    beta_alpha_init: float = 2.0
    beta_beta_init: float = 2.0
    trust_decay_lambda: float = 0.95
    max_verify_steps: int = 2
    auto_refund_limit: float = 100.0
    trustmesh_api_key: str = ""
    trustmesh_require_api_key: bool = False
    trustmesh_reviewer_token: str = ""
    trustmesh_execute_on_approve: bool = False
    accept_client_trust_prior: bool = False

    def get_gemini_keys(self) -> List[str]:
        """Return deduplicated list of configured Gemini API keys in rotation order."""
        raw = [
            self.gemini_api_key_1,
            self.gemini_api_key_2,
            self.gemini_api_key_3,
            self.gemini_api_key_4,
            self.gemini_api_key,
        ]
        return list(dict.fromkeys(k.strip() for k in raw if k and k.strip()))

    def get_groq_keys(self) -> List[str]:
        """Return deduplicated list of configured Groq API keys in rotation order."""
        raw = [self.groq_api_key_1, self.groq_api_key_2, self.groq_api_key]
        return list(dict.fromkeys(k.strip() for k in raw if k and k.strip()))

    def resolved_gemini_primary(self) -> str:
        return self.gemini_primary_model or self.gemini_model

    def resolved_gemini_fast(self) -> str:
        return self.gemini_fast_model or self.gemini_model_light

    def resolved_groq_primary(self) -> str:
        return self.groq_primary_model or self.groq_model

    def resolved_groq_fast(self) -> str:
        return self.groq_fast_model or self.groq_model_fast


@lru_cache
def get_settings() -> Settings:
    """Return cached Settings instance."""
    return Settings()
