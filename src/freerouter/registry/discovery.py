"""Fetching the providers' model lists and public prices, with their caches."""
from __future__ import annotations

import asyncio
import time
from dataclasses import replace

import httpx

from ..sources import Source
from .catalog import _parse_catalog
from .catalog_rows import _catalog_free_state, _normalise_routes_payload
from .model import (OPENROUTER_PRICING_URL, PRICING_TTL, _base_url, _CatalogRoute, _Discovery, _valid_key_value,
                    connection_fingerprint)


_CATALOG_TIMEOUT = 20.0
_REFUSAL_TIME = 5.0  # seconds
_WARM_UP_RETRIES = (5, 10, 20, 40, 80)  # seconds between the tries
_DISCOVERY_TTL = 10.0


class DiscoveryMixin:
    """Needs the caches, locks, ``_transport`` and ``_load_sources`` set by ``Registry``."""

    async def _refresh_pricing(self, discovery: _Discovery) -> None:
        if not any(r.available and r.free_state is None and r.public_price_id for r in discovery.routes.values()):
            return
        async with self._pricing_lock:
            now = time.time()
            if now < max(self._pricing_retry_at, self._pricing_checked_at + PRICING_TTL):
                return
            self._pricing_retry_at = now + 60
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
            self._public_prices = prices
            self._pricing_checked_at = now

    async def connection_fingerprint(self, router: str) -> str | None:
        """The current saved connection fingerprint for one router, or None."""
        routers = await asyncio.to_thread(self._load_sources)
        for entry in routers:
            if entry.name == router:
                return connection_fingerprint(entry)
        return None

    async def fingerprints(self) -> dict[str, str]:
        """The current fingerprint of every saved connection, by provider."""
        sources = await asyncio.to_thread(self._load_sources)
        return {source.name: connection_fingerprint(source) for source in sources}

    # ----- catalog discovery ------------------------------------------

    def invalidate_discovery(self) -> None:
        # A discovery already in flight must not repopulate the new cache.
        self._discovery_cache = {}

    async def discover(self, *, include_unavailable: bool = False, cached: bool = False) -> _Discovery:
        if not cached:
            return await self._discover_fresh(include_unavailable=include_unavailable)
        now = time.monotonic()
        hit = self._discovery_cache.get(include_unavailable)
        if hit is not None:
            if hit[0] <= now:  # stale: answer now, renew behind the caller so no request waits on the routers
                self._renew_discovery(include_unavailable)
            return hit[1]
        async with self._discovery_lock:
            hit = self._discovery_cache.get(include_unavailable)
            if hit is not None:
                return hit[1]
            return await self._store_discovery(include_unavailable)

    async def warm_up(self) -> None:
        """Loads the catalog at startup, again for a while when a provider lists nothing yet: it may start later."""
        for delay in (0, *_WARM_UP_RETRIES):
            await asyncio.sleep(delay)
            try:
                discovery = await (self._store_discovery(False) if delay else self.discover(cached=True))
                await self._refresh_pricing(discovery)
                await self._snapshot()
            except Exception:
                continue  # the first request that needs the catalog loads it
            if discovery.routers.keys() <= {route.router for route in discovery.routes.values()}:
                return

    async def _store_discovery(self, include_unavailable: bool) -> _Discovery:
        cache = self._discovery_cache
        discovery = await self._discover_fresh(include_unavailable=include_unavailable)
        # Do not cache an empty answer: a briefly down router should be retried on the next call.
        if discovery.routes or not discovery.routers:
            cache[include_unavailable] = (time.monotonic() + _DISCOVERY_TTL, discovery)
        return discovery

    def _renew_discovery(self, include_unavailable: bool) -> None:
        if self._discovery_renewing.get(include_unavailable):
            return

        async def renew() -> None:
            try:
                await self._store_discovery(include_unavailable)
            except Exception:
                pass  # the stale answer stays until the next try
            finally:
                self._discovery_renewing[include_unavailable] = False

        self._discovery_renewing[include_unavailable] = True
        self._tasks.add(task := asyncio.create_task(renew()))
        task.add_done_callback(self._tasks.discard)

    async def _discover_fresh(self, *, include_unavailable: bool = False) -> _Discovery:
        routers = await asyncio.to_thread(self._load_sources)
        router_map = {router.name: router for router in routers}
        fingerprints = {name: connection_fingerprint(router) for name, router in router_map.items()}
        routes: dict[tuple[str, str], _CatalogRoute] = {}
        if not routers:
            return _Discovery(router_map, fingerprints, routes)
        async with httpx.AsyncClient(transport=self._transport, timeout=_CATALOG_TIMEOUT,
                                     follow_redirects=False, trust_env=False) as client:
            async def load(router: Source) -> dict[str, _CatalogRoute] | None:
                combo_names: set[str] = set()
                base = _base_url(router.url)
                if router.name == "omniroute":
                    combo_names, payload = await asyncio.gather(
                        self._omni_combos(client, router),
                        self._get_json(client, f"{base}/v1/models", router.key, params={"kind": "chat"}),
                    )
                elif router.name == "freellmapi":
                    payload = await self._get_json(
                        client, f"{base}/v1/models", router.key, params={"available": "true"})
                elif router.name in ("freeclaudecode", "openllm"):
                    payload = await self._get_json(client, f"{base}/v1/models", router.key)
                else:
                    return None
                if combo_names is None or payload is None:
                    return None
                parsed = await asyncio.to_thread(_parse_catalog, router.name, payload, combo_names)
                if include_unavailable and _normalise_routes_payload(payload) is not None:
                    broader = await self._unavailable_catalog(client, router)
                    for model_id, route in (await asyncio.to_thread(
                            _parse_catalog, router.name, broader, combo_names)).items():
                        if route.direct:
                            # Supplemental IDs are for display only; never promote them to callable routes.
                            parsed.setdefault(model_id, replace(route, available=False))
                return parsed

            async def load_any(router: Source) -> dict[str, _CatalogRoute] | None:
                """With the next account when one is refused. A slow provider is down, not refusing."""
                started = time.monotonic()
                for key in router.keys:
                    parsed = await load(replace(router, key=key, others=()))
                    if parsed is not None or time.monotonic() - started > _REFUSAL_TIME:
                        return parsed
                return None

            loaded = await asyncio.gather(*(load_any(router) for router in routers))
        for router, parsed in zip(routers, loaded):
            if not parsed:
                continue
            for model_id, route in parsed.items():
                routes[(router.name, model_id)] = route
        return _Discovery(router_map, fingerprints, routes)

    async def _unavailable_catalog(self, client: httpx.AsyncClient, router: Source) -> object:
        base = _base_url(router.url)
        if router.name == "freellmapi":
            return await self._get_json(client, f"{base}/v1/models", router.key, params={"available": "false"})
        payload = await self._get_json(client, f"{base}/api/models/catalog", router.key, params={"includeHidden": "1"})
        buckets = payload.get("catalog") if isinstance(payload, dict) else None
        if not isinstance(buckets, dict):
            return None
        return {"data": [{**model, "owned_by": provider} for provider, bucket in buckets.items()
                         if isinstance(bucket, dict) and isinstance(bucket.get("models"), list)
                         for model in bucket["models"] if isinstance(model, dict) and model.get("type") == "chat"]}

    async def _get_json(self, client: httpx.AsyncClient, url: str, key: str,
                        *, params: dict | None = None) -> object | None:
        try:
            response = await client.get(url, params=params, headers={"Authorization": f"Bearer {key}"})
        except (httpx.HTTPError, OSError, ValueError):
            return None
        if response.status_code != 200:
            return None
        try:
            return await asyncio.to_thread(response.json)
        except (ValueError, TypeError):
            return None

    async def _omni_combos(self, client: httpx.AsyncClient, router: Source) -> set[str] | None:
        names: set[str] = set()
        base = _base_url(router.url)
        offset = 0
        for _ in range(20):
            payload = await self._get_json(
                client, f"{base}/api/combos", router.key, params={"limit": 200, "offset": offset})
            if isinstance(payload, dict):
                combos = payload.get("combos")
                total = payload.get("total")
            elif isinstance(payload, list):
                combos, total = payload, None
            else:
                return None
            if not isinstance(combos, list):
                return None
            for combo in combos:
                if not isinstance(combo, dict):
                    return None
                ids = [combo.get(field) for field in ("name", "id")]
                callable_ids = {value for value in ids if _valid_key_value(value)}
                if not callable_ids:
                    return None
                names.update(callable_ids)
            offset += len(combos)
            if total is None and len(combos) < 200:
                return names
            if total is not None:
                if type(total) is not int or total < offset:
                    return None
                if offset == total:
                    return names
                if not combos:
                    return None
        return None
