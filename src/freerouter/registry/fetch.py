"""Asks one provider for its model list. Only GET requests, never a generation request."""
from __future__ import annotations

import asyncio
import time
from dataclasses import replace

import httpx

from ..sources import Source
from .catalog import _parse_catalog
from .catalog_rows import _normalise_routes_payload
from .model import _base_url, _CatalogRoute, _valid_key_value

_REFUSAL_TIME = 5.0  # seconds


async def load_catalog(client: httpx.AsyncClient, router: Source,
                       include_unavailable: bool) -> dict[str, _CatalogRoute] | None:
    """With the next account when one is refused. A slow provider is down, not refusing."""
    started = time.monotonic()
    for key in router.keys:
        parsed = await _load(client, replace(router, key=key, others=()), include_unavailable)
        if parsed is not None or time.monotonic() - started > _REFUSAL_TIME:
            return parsed
    return None


async def _load(client: httpx.AsyncClient, router: Source, include_unavailable: bool) -> dict[str, _CatalogRoute] | None:
    combo_names: set[str] = set()
    base = _base_url(router.url)
    if router.name == "omniroute":
        combo_names, payload = await asyncio.gather(
            _omni_combos(client, router),
            _get_json(client, f"{base}/v1/models", router.key, params={"kind": "chat"}),
        )
    elif router.name == "freellmapi":
        payload = await _get_json(
            client, f"{base}/v1/models", router.key, params={"available": "true"})
    elif router.name in ("freeclaudecode", "openllm"):
        payload = await _get_json(client, f"{base}/v1/models", router.key)
    else:
        return None
    if combo_names is None or payload is None:
        return None
    parsed = await asyncio.to_thread(_parse_catalog, router.name, payload, combo_names, router.free_models)
    if include_unavailable and _normalise_routes_payload(payload) is not None:
        broader = await _unavailable_catalog(client, router)
        for model_id, route in (await asyncio.to_thread(
                _parse_catalog, router.name, broader, combo_names, router.free_models)).items():
            if route.direct:
                # Supplemental IDs are for display only; never promote them to callable routes.
                parsed.setdefault(model_id, replace(route, available=False))
    return parsed


async def _unavailable_catalog(client: httpx.AsyncClient, router: Source) -> object:
    base = _base_url(router.url)
    if router.name == "freellmapi":
        return await _get_json(client, f"{base}/v1/models", router.key, params={"available": "false"})
    payload = await _get_json(client, f"{base}/api/models/catalog", router.key, params={"includeHidden": "1"})
    buckets = payload.get("catalog") if isinstance(payload, dict) else None
    if not isinstance(buckets, dict):
        return None
    return {"data": [{**model, "owned_by": provider} for provider, bucket in buckets.items()
                     if isinstance(bucket, dict) and isinstance(bucket.get("models"), list)
                     for model in bucket["models"] if isinstance(model, dict) and model.get("type") == "chat"]}


async def _get_json(client: httpx.AsyncClient, url: str, key: str,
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


async def _omni_combos(client: httpx.AsyncClient, router: Source) -> set[str] | None:
    names: set[str] = set()
    base = _base_url(router.url)
    offset = 0
    for _ in range(20):
        payload = await _get_json(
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
