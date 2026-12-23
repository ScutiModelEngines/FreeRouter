"""Which models can serve a kind now. A model with a price is never listed."""
from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass

import httpx

from ..registry import connection_fingerprint
from ..registry.catalog_rows import _catalog_free_state, _normalise_routes_payload, _row_available
from ..registry.model import _COMBO_ID, _base_url, _valid_key_value
from ..sources import Source
from .kinds import Kind

TTL = 300.0
RETRY = 60.0  # seconds before a list that did not load is asked for again
_TIMEOUT = 15.0


@dataclass(frozen=True)
class MediaRoute:
    router: str
    model_id: str
    free: bool  # False: its price is not known for sure


def _parse(payload: object, kind: Kind) -> list[MediaRoute] | None:
    rows = _normalise_routes_payload(payload)
    if rows is None:
        return None
    routes: dict[str, MediaRoute] = {}
    paid: set[str] = set()
    for row in rows:
        model_id = row.get("id")
        if (not _valid_key_value(model_id) or _COMBO_ID.match(model_id) or row.get("type") == "combo"
                or not _row_available(row) or kind.subtype and row.get("subtype") != kind.subtype
                or row.get("api_format") == "decisions"):  # another wire format than /v1/systemone
            continue
        if _catalog_free_state(row) == "no":
            paid.add(model_id)
        # A zero token price proves nothing here: OpenRouter bills images, audio and reranks under other names.
        routes[model_id] = MediaRoute("omniroute", model_id, model_id.endswith(":free"))
    return [route for model_id, route in routes.items() if model_id not in paid]


class MediaCatalog:
    def __init__(self, http: httpx.AsyncClient) -> None:
        self._http = http
        self._lists: dict[tuple[str, str], tuple[float, list[MediaRoute]]] = {}  # until when, and the routes
        self._locks: dict[str, asyncio.Lock] = {}

    async def routes(self, kind: Kind, sources: list[Source]) -> list[MediaRoute]:
        found: list[MediaRoute] = []
        for source in sources:
            if source.name == "freellmapi":
                found.extend(MediaRoute(source.name, model, True) for model in kind.freellmapi)
            elif source.name == "omniroute":
                found.extend(MediaRoute(source.name, model, False) for model in kind.fixed)
                if kind.catalog:
                    found.extend(await self._listed(kind, source))
        return found

    async def _listed(self, kind: Kind, source: Source) -> list[MediaRoute]:
        name = (kind.id, connection_fingerprint(source))
        async with self._locks.setdefault(kind.id, asyncio.Lock()):
            until, routes = self._lists.get(name, (0.0, []))
            if time.monotonic() < until:
                return routes
            fresh = await self._load(kind, source)
            if fresh is not None:
                routes = fresh
            self._lists[name] = (time.monotonic() + (RETRY if fresh is None else TTL), routes)
            return routes

    async def _load(self, kind: Kind, source: Source) -> list[MediaRoute] | None:
        try:
            response = await self._http.get(f"{_base_url(source.url)}{kind.catalog}", timeout=_TIMEOUT,
                                            headers={"authorization": f"Bearer {source.key}"})
            return _parse(response.json(), kind) if response.status_code == 200 else None
        except (httpx.HTTPError, ValueError, RecursionError):
            return None
