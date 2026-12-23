"""The dashboard's numbers (/api/overview). Unknown numbers are null, never 0."""
from __future__ import annotations

import asyncio
import statistics
import time

import httpx
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Route

from ..auth import Auth
from ..choices import LABELS
from ..errors import RouterError
from ..provider_health import check_all, tile
from ..provider_history import ProviderHistory
from ..providers import PROVIDERS
from ..registry import TIERS, Registry, RouteKey, public_model_id
from ..registry.model import _key_id
from ..settings_db import SecretKeyError
from ..sources import SourceStore

HEALTH_TTL = 10.0
RECENT_ROUTES = 100
DOWN_AFTER = 900.0  # seconds of failed checks before the dashboard warns


async def _numbers(registry: Registry) -> tuple[list[dict], dict[tuple, list[dict]]]:
    """The catalog rows, and each row's observations inside the window the registry ranks by."""
    rows = await registry.list_candidates(cached=True)
    # The rows cannot tell "never tried" from "always failed", so the history itself is read.
    return rows, await asyncio.to_thread(_histories, registry, rows, (await registry._snapshot())["local"])


def _histories(registry: Registry, rows: list[dict], local: dict) -> dict[tuple, list[dict]]:
    now = time.time()
    history = {}
    for row in rows:
        if row["upstream_id"] is not None:
            key = RouteKey(row["router"], row["model_id"], row["upstream_id"])
            history[key.router, key.model_id] = registry._recent(local.get(_key_id(key), []), now)
    return history


def _overview(rows: list[dict], history: dict[tuple, list[dict]]) -> dict:
    def count(test) -> int | None:
        return sum(bool(test(row)) for row in rows) if rows else None

    seen = [item for items in history.values() for item in items]
    passed = [item for item in seen if item["passed"]]
    first = [item["first_ms"] for item in passed if item["first_ms"] is not None]
    used = sorted((row for row in rows if row["last_used_at"]), key=lambda row: row["last_used_at"], reverse=True)
    cooled = sorted((row for row in rows if row["available"] and row["cooled"]),
                    key=lambda row: row["cooldown_until"])
    return {
        "tiers": [{"id": public_model_id(tier), "label": LABELS[tier],
                   "available": any(row["smart_eligible"] and row["tier"] == tier for row in rows),
                   "routes": count(lambda row: row["qualified"] and row["tier"] == tier)}
                  for tier in TIERS],
        "routes": {"free": count(lambda row: row["free_verified"]),
                   "qualified": count(lambda row: row["qualified"]),
                   "expired_assignments": count(lambda row: row["assignment_expired"])},
        "recent": {"success_rate": len(passed) / len(seen) if seen else None,
                   "first_token_ms": statistics.median(first) if first else None},
        "recent_routes": [{"provider": row["router"], "model": row["model_id"], "last_used_at": row["last_used_at"],
                           "success_rate": row["recent_success_rate"]
                           if history.get((row["router"], row["model_id"])) else None,
                           "first_token_ms": row["first_token_ms"]}
                          for row in used[:RECENT_ROUTES]],
        "cooldowns": [{"provider": row["router"], "model": row["model_id"], "until": row["cooldown_until"]}
                      for row in cooled],
    }


def _down_since(checks: ProviderHistory, tiles: list[dict]) -> dict[str, float]:
    """The connected providers that have been down for a while. Blocking."""
    now = time.time()
    since = {item["id"]: checks.down_since(item["id"], now)
             for item in tiles if item["connected"] and item["healthy"] is False}
    return {name: at for name, at in since.items() if at is not None and now - at >= DOWN_AFTER}


def routes(auth: Auth, registry: Registry, sources: SourceStore, http: httpx.AsyncClient,
           checks: ProviderHistory) -> list[Route]:
    lock = asyncio.Lock()
    checked: tuple[float, list[bool | None]] = (0.0, [])

    async def health() -> list[bool | None]:
        nonlocal checked
        # Requests that arrive during a check wait for it instead of starting another.
        async with lock:
            if time.monotonic() >= checked[0]:
                results = await check_all(http)
                checked = (time.monotonic() + HEALTH_TTL, results)
            return checked[1]

    async def overview(request: Request) -> Response:
        await auth.require_admin(request)
        try:
            usable, (rows, history), healthy = await asyncio.gather(
                asyncio.to_thread(sources.load), _numbers(registry), health())
        except SecretKeyError as error:
            raise RouterError(503, str(error)) from None
        connected = {source.name for source in usable}
        tiles, numbers = await asyncio.to_thread(lambda: (
            [tile(provider, state, provider.id in connected, rows)
             for provider, state in zip(PROVIDERS.values(), healthy)], _overview(rows, history)))
        down = await asyncio.to_thread(_down_since, checks, tiles)
        tiles = [{**item, "down_since": down.get(item["id"])} for item in tiles]
        return JSONResponse({"providers": tiles, **numbers}, headers={"cache-control": "no-store"})

    return [Route("/api/overview", overview, methods=["GET"])]
