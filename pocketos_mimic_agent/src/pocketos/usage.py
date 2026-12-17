"""What the quota book says: limits, use, health of the keys, and the latest requests."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from .config import Route, Settings
from .providers import limits_of
from .quota import QuotaBook, describe, key_id
from .responder import open_book, scopes_of


def usage_report(settings: Settings, last: int = 20) -> dict[str, Any]:
    """Sends nothing. Keys appear by variable name and a short hash."""
    book = open_book(settings)
    routes = [route for route in (settings, settings.fallback) if route and route.keys]
    return {
        "book": str(book.path),
        "quota_share": settings.quota_share,
        "models": [_model(book, _route(route), settings) for route in routes],
        "last_24_hours": book.totals(),
        "requests": book.requests(last),
    }


def _route(route: Settings | Route) -> Route:
    return route.routes()[0] if isinstance(route, Settings) else route


def _model(book: QuotaBook, route: Route, settings: Settings) -> dict[str, Any]:
    assumed = limits_of(route.model, settings.limits)
    scopes = scopes_of(route)
    quotas = []
    for scope in dict.fromkeys(scopes.values()):
        limits = book.limits_for(scope, route.model, assumed)
        quotas.append(
            {
                "scope": scope,
                "limits": describe(limits),
                "enforced": describe(limits.with_margin(settings.quota_share)),
                "used": book.usage(scope, route.model, route.provider),
            }
        )
    keys = []
    for name, secret in route.keys.items():
        number = key_id(secret.get_secret_value())
        known = book.key(number)
        keys.append(
            {"name": name, "id": number, "scope": scopes[name], "health": _health(known)}
            | {k: known[k] for k in ("failures", "last_success", "last_error")}
        )
    return {"provider": route.provider, "model": route.model, "quotas": quotas, "keys": keys}


def _health(known: dict[str, Any]) -> str:
    if known["rests_for_seconds"]:
        return f"not used for {known['rests_for_seconds']:.0f} s"
    if known["failures"]:
        return f"last request failed ({known['last_error']})"
    return "works" if known["last_success"] else "not used yet"


def usage_text(report: dict[str, Any]) -> str:
    lines = [f"Quota book: {report['book']}"]
    for model in report["models"]:
        lines.append(f"\n{model['model']}")
        for quota in model["quotas"]:
            most, used = quota["enforced"], quota["used"]
            lines.append(f"  quota {quota['scope']}")
            for label, count, limit in (
                ("requests, last minute", "requests_last_minute", "rpm"),
                ("tokens, last minute", "tokens_last_minute", "tpm"),
                ("requests, today", "requests_today", "rpd"),
                ("tokens, today", "tokens_today", "tpd"),
            ):
                stated = quota["limits"].get(limit)
                room = f"of {most[limit]:,} (limit {stated:,})" if stated else "(no limit known)"
                lines.append(f"    {label:24}{used[count]:>9,} {room}")
            if used["rests_for_seconds"]:
                lines.append(f"    rests for {used['rests_for_seconds']:.0f} s")
            lines.append(f"    source of the limits: {quota['limits']['source']}")
        for key in model["keys"]:
            lines.append(f"  {key['name']:20}{key['id']}  {key['scope']:18}{key['health']}")
    lines.append("\nLast 24 hours, all models")
    for row in report["last_24_hours"]:
        tokens = f"{row['input_tokens'] or 0:,} tokens in, {row['output_tokens'] or 0:,} out"
        lines.append(f"  {row['model']:32}{row['requests']:>5} {row['outcome']}, {tokens}")
    lines.append("\nLatest requests, newest first")
    for row in report["requests"]:
        when = datetime.fromtimestamp(row["at"]).strftime("%d %b %H:%M:%S")
        lines.append(
            f"  {when}  {row['id']}  {row['model']:32}{row['key_name']:18}"
            f"try {row['attempt']}  {row['tokens']:>6} tokens  waited {row['waited']:.0f} s  "
            f"{row['status'] or '-'}  {row['outcome'] or 'no result'}"
        )
    return "\n".join(lines)
