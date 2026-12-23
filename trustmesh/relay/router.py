"""Gemini + Groq OpenAI-compatible relay router with multi-key rotation and 429 failover."""

from __future__ import annotations

import asyncio
from typing import Any, Dict, List, Literal, Mapping, Optional, Tuple
import httpx

from trustmesh.config import Settings, get_settings

RelayRole = Literal["primary", "fast_sampler", "verifier"]
ProviderName = Literal["gemini", "groq"]

UNSUPPORTED_OPENAI_PARAMS = {"logprobs", "top_logprobs", "logit_bias"}


def sanitize_openai_payload(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Strip parameters rejected by Groq/Gemini OpenAI-compat and force n=1."""
    cleaned = {k: v for k, v in payload.items() if k not in UNSUPPORTED_OPENAI_PARAMS}
    cleaned["n"] = 1
    cleaned["stream"] = False
    return cleaned


def extract_bearer_token(headers: Mapping[str, str]) -> Optional[str]:
    """Read Bearer token from request headers when present."""
    for key, value in headers.items():
        if key.lower() == "authorization" and value.lower().startswith("bearer "):
            token = value[7:].strip()
            if token and token.lower() not in ("dummy", "none", "trustmesh"):
                return token
    return None


def infer_provider_from_key(api_key: str) -> Optional[ProviderName]:
    """Detect Gemini vs Groq API key by standard prefix."""
    if api_key.startswith("gsk_"):
        return "groq"
    if api_key.startswith("AIza") or api_key.startswith("AQ."):
        return "gemini"
    return None


class LLMRelayRouter:
    """Routes OpenAI-compatible chat requests across Gemini and Groq key pools."""

    def __init__(
        self,
        settings: Optional[Settings] = None,
        transport: Optional[httpx.AsyncBaseTransport] = None,
    ) -> None:
        self.settings = settings or get_settings()
        self._transport = transport

    def _provider_config(
        self,
        provider: ProviderName,
        role: RelayRole,
        passthrough_key: Optional[str] = None,
    ) -> Tuple[str, List[str], str]:
        """Return (base_url, rotated_api_keys, default_model) for provider & role."""
        inferred = infer_provider_from_key(passthrough_key) if passthrough_key else None

        if provider == "gemini":
            keys = self.settings.get_gemini_keys()
            if passthrough_key and (inferred == "gemini" or not keys):
                keys = list(dict.fromkeys([passthrough_key, *keys]))
            model = (
                self.settings.resolved_gemini_primary()
                if role == "primary"
                else self.settings.resolved_gemini_fast()
            )
            return self.settings.gemini_base_url.rstrip("/"), keys, model

        keys = self.settings.get_groq_keys()
        if passthrough_key and (inferred == "groq" or not keys):
            keys = list(dict.fromkeys([passthrough_key, *keys]))
        model = (
            self.settings.resolved_groq_primary()
            if role == "primary"
            else self.settings.resolved_groq_fast()
        )
        return self.settings.groq_base_url.rstrip("/"), keys, model

    def _route_order(
        self, role: RelayRole, passthrough_key: Optional[str] = None
    ) -> List[ProviderName]:
        """Determine primary and failover provider order by role or pass-through key prefix."""
        inferred = infer_provider_from_key(passthrough_key) if passthrough_key else None
        if role == "primary" and inferred:
            return [inferred, "groq" if inferred == "gemini" else "gemini"]
        if role == "primary":
            return ["gemini", "groq"]
        return ["groq", "gemini"]

    def _should_map_model(self, req_model: str, role: RelayRole) -> bool:
        """Map generic aliases (gpt-*, agent-primary) or non-primary roles to provider model."""
        if not req_model or role != "primary":
            return True
        return req_model.startswith("gpt-") or req_model == self.settings.app_model

    async def chat_completion(
        self,
        payload: Dict[str, Any],
        *,
        role: RelayRole = "primary",
        passthrough_key: Optional[str] = None,
    ) -> Tuple[Dict[str, Any], str]:
        """Forward sanitized chat completion with multi-key rotation and provider failover."""
        sanitized = sanitize_openai_payload(payload)
        errors: List[str] = []

        async with httpx.AsyncClient(
            timeout=self.settings.request_timeout_seconds,
            transport=self._transport,
        ) as client:
            for provider in self._route_order(role, passthrough_key):
                base_url, api_keys, default_model = self._provider_config(
                    provider, role, passthrough_key
                )
                if not api_keys:
                    errors.append(f"{provider}: missing API key")
                    continue

                req_body = dict(sanitized)
                req_model = str(req_body.get("model") or "")
                if self._should_map_model(req_model, role):
                    req_body["model"] = default_model

                key_budget = api_keys[:2] if role in {"verifier", "fast_sampler"} else api_keys[:3]
                for idx, api_key in enumerate(key_budget, start=1):
                    try:
                        resp = await client.post(
                            f"{base_url}/chat/completions",
                            headers={
                                "Authorization": f"Bearer {api_key}",
                                "Content-Type": "application/json",
                            },
                            json=req_body,
                        )
                        if resp.status_code in (401, 403, 404, 429, 500, 502, 503, 504):
                            errors.append(f"{provider}[key#{idx}]: HTTP {resp.status_code}")
                            continue
                        resp.raise_for_status()
                        data = resp.json()
                        return data, f"{provider}/{req_body['model']}#k{idx}"
                    except httpx.HTTPError as exc:
                        errors.append(f"{provider}[key#{idx}]: {exc}")
                        continue

        raise RuntimeError(f"All relay providers failed: {'; '.join(errors)}")

    async def sample_k(
        self,
        payload: Dict[str, Any],
        *,
        k: Optional[int] = None,
        role: RelayRole = "fast_sampler",
        passthrough_key: Optional[str] = None,
    ) -> List[Tuple[Dict[str, Any], str]]:
        """Run K parallel n=1 completions via asyncio.gather for Discrete SE."""
        count = k or self.settings.k_samples
        sampled_payload = dict(payload)
        if float(sampled_payload.get("temperature", 0.0)) == 0.0:
            sampled_payload["temperature"] = 0.7
        tasks = [
            self.chat_completion(sampled_payload, role=role, passthrough_key=passthrough_key)
            for _ in range(count)
        ]
        return list(await asyncio.gather(*tasks))
