"""OpenRouter's public prices, for its models that a provider lists without one."""
from __future__ import annotations

import asyncio
import time

import httpx

from .catalog_rows import _catalog_free_state, _normalise_routes_payload
from .model import OPENROUTER_PRICING_URL, PRICING_TTL, _Discovery


class PublicPrices:
    def __init__(self, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self._transport = transport
        self._lock = asyncio.Lock()
        self._prices: dict[str, str] = {}
        self._retry_at = 0.0
        self.checked_at = 0.0

    def get(self, public_id: str | None) -> str | None:
        return self._prices.get(public_id)

    async def refresh(self, discovery: _Discovery) -> None:
        if not any(r.available and r.free_state is None and r.public_price_id for r in discovery.routes.values()):
            return
        async with self._lock:
            now = time.time()
            if now < max(self._retry_at, self.checked_at + PRICING_TTL):
                return
            self._retry_at = now + 60
            try:
                async with httpx.AsyncClient(transport=self._transport, timeout=5, trust_env=False) as client:
                    response = await client.get(OPENROUTER_PRICING_URL)
                    response.raise_for_status()
                    rows = _normalise_routes_payload(response.json())
            except (httpx.HTTPError, OSError, ValueError):
                return
            if rows is None:
                return
            prices: dict[str, str] = {}
            for row in rows:
                model_id = row.get("id")
                pricing = row.get("pricing")
                if not isinstance(model_id, str) or not isinstance(pricing, dict):
                    continue
                status = _catalog_free_state({"pricing": pricing})
                if status == "no" or (status == "yes" and ":free" == model_id[-5:]):
                    # Only the explicit free variant has portable public pricing.
                    if prices.get(model_id) != "no":
                        prices[model_id] = status
            self._prices = prices
            self.checked_at = now
