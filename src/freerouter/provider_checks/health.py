"""How one provider is doing right now: its health answer and its routes. Unknown numbers are None, never 0."""
from __future__ import annotations

import asyncio

import httpx

from ..providers import PROVIDERS, Provider

HEALTH_TIMEOUT = 3.0


async def _answers(http: httpx.AsyncClient, provider: Provider) -> bool | None:
    if provider.health_url is None:
        return None
    try:
        async with asyncio.timeout(HEALTH_TIMEOUT):
            # Only the status matters, so the body is never read. No key is sent.
            async with http.stream("GET", provider.health_url, follow_redirects=False) as response:
                return response.is_success
    except (TimeoutError, httpx.HTTPError, httpx.InvalidURL, OSError):
        return False


async def check_all(http: httpx.AsyncClient) -> list[bool | None]:
    """In the order of PROVIDERS."""
    return await asyncio.gather(*(_answers(http, provider) for provider in PROVIDERS.values()))


def tile(provider: Provider, healthy: bool | None, connected: bool, rows: list[dict]) -> dict:
    own = [row for row in rows if row["router"] == provider.id] if connected else []
    usable = sum(row["available"] for row in own)
    if provider.health_url is None and connected:
        healthy = bool(own)  # a hosted provider answers when its model list could be read
    return {"id": provider.id, "label": provider.label, "dashboard": provider.dashboard, "port": provider.port,
            "connected": connected, "healthy": healthy,
            "available": usable if own else None,
            "disabled": len(own) - usable if own else None,
            "cooled": sum(row["available"] and row["cooled"] for row in own) if own else None}
