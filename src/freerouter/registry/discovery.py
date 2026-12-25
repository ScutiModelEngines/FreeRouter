"""The routes of every connected provider, with their cache."""
from __future__ import annotations

import asyncio
import time
from collections.abc import Callable

import httpx

from ..sources import Source
from .fetch import load_catalog
from .model import _CatalogRoute, _Discovery, connection_fingerprint

_CATALOG_TIMEOUT = 20.0
_DISCOVERY_TTL = 10.0


class Catalog:
    def __init__(self, load_sources: Callable[[], list[Source]],
                 transport: httpx.AsyncBaseTransport | None = None) -> None:
        self._load_sources = load_sources  # blocking: always called through asyncio.to_thread
        self._transport = transport
        self._lock = asyncio.Lock()
        self._cache: dict[bool, tuple[float, _Discovery]] = {}
        self._renewing: dict[bool, bool] = {}
        self._tasks: set[asyncio.Task] = set()

    async def connection_fingerprint(self, router: str) -> str | None:
        routers = await asyncio.to_thread(self._load_sources)
        for entry in routers:
            if entry.name == router:
                return connection_fingerprint(entry)
        return None

    def invalidate(self) -> None:
        # A discovery already in flight must not repopulate the new cache.
        self._cache = {}

    async def discover(self, *, include_unavailable: bool = False, cached: bool = False) -> _Discovery:
        if not cached:
            return await self._fetch(include_unavailable=include_unavailable)
        now = time.monotonic()
        hit = self._cache.get(include_unavailable)
        if hit is not None:
            if hit[0] <= now:  # stale: answer now, renew behind the caller so no request waits on the routers
                self._renew(include_unavailable)
            return hit[1]
        async with self._lock:
            hit = self._cache.get(include_unavailable)
            if hit is not None:
                return hit[1]
            return await self.reload(include_unavailable)

    async def reload(self, include_unavailable: bool) -> _Discovery:
        cache = self._cache
        discovery = await self._fetch(include_unavailable=include_unavailable)
        # Do not cache an empty answer: a briefly down router should be retried on the next call.
        if discovery.routes or not discovery.routers:
            cache[include_unavailable] = (time.monotonic() + _DISCOVERY_TTL, discovery)
        return discovery

    def _renew(self, include_unavailable: bool) -> None:
        if self._renewing.get(include_unavailable):
            return

        async def renew() -> None:
            try:
                await self.reload(include_unavailable)
            except Exception:
                pass  # the stale answer stays until the next try
            finally:
                self._renewing[include_unavailable] = False

        self._renewing[include_unavailable] = True
        self._tasks.add(task := asyncio.create_task(renew()))
        task.add_done_callback(self._tasks.discard)

    async def _fetch(self, *, include_unavailable: bool = False) -> _Discovery:
        routers = await asyncio.to_thread(self._load_sources)
        router_map = {router.name: router for router in routers}
        fingerprints = {name: connection_fingerprint(router) for name, router in router_map.items()}
        routes: dict[tuple[str, str], _CatalogRoute] = {}
        if not routers:
            return _Discovery(router_map, fingerprints, routes)
        async with httpx.AsyncClient(transport=self._transport, timeout=_CATALOG_TIMEOUT,
                                     follow_redirects=False, trust_env=False) as client:
            loaded = await asyncio.gather(*(load_catalog(client, router, include_unavailable) for router in routers))
        for router, parsed in zip(routers, loaded):
            for model_id, route in (parsed or {}).items():
                routes[(router.name, model_id)] = route
        return _Discovery(router_map, fingerprints, routes)
