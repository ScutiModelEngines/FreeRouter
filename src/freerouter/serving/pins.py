"""Opaque tool-id bindings: public id -> upstream tool id, route and expiry. Never tool data."""
from __future__ import annotations

import asyncio
import json
import math
import time
from pathlib import Path

import anyio

from ..atomic_file import write_atomic
from ..providers import PROVIDER_IDS
from ..registry import RouteEvidence
from ..registry.model import _valid_key_value

def _clean(bindings: dict, now: float) -> dict[str, dict]:
    """Only well-formed, unexpired bindings."""
    cleaned: dict[str, dict] = {}
    for scope, items in bindings.items():
        if not isinstance(scope, str) or not isinstance(items, dict):
            continue
        bucket: dict[str, dict] = {}
        for public_id, item in items.items():
            if not isinstance(public_id, str) or not isinstance(item, dict):
                continue
            route = item.get("route")
            expires = item.get("expires")
            upstream_tool_id = item.get("upstream_tool_id")
            fingerprint = item.get("connection_fingerprint")
            if (not isinstance(route, dict) or not _valid_key_value(upstream_tool_id)
                    or not _valid_key_value(fingerprint)
                    or not isinstance(expires, (int, float)) or isinstance(expires, bool)
                    or not math.isfinite(float(expires)) or float(expires) <= now):
                continue
            router, model_id, upstream_id = route.get("router"), route.get("model_id"), route.get("upstream_id")
            if not (isinstance(router, str) and router in PROVIDER_IDS
                    and _valid_key_value(model_id) and _valid_key_value(upstream_id)):
                continue
            bucket[public_id] = {
                "upstream_tool_id": upstream_tool_id,
                "route": {"router": router, "model_id": model_id, "upstream_id": upstream_id},
                "connection_fingerprint": fingerprint,
                "expires": float(expires),
            }
        if bucket:
            cleaned[scope] = bucket
    return cleaned


class PinStore:
    def __init__(self, data_dir: Path) -> None:
        self._path = Path(data_dir) / "freemodels_pins.json"
        self._lock = asyncio.Lock()

    def _read_sync(self, now: float) -> dict:
        try:
            raw = json.loads(self._path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {"version": 1, "bindings": {}}
        if not isinstance(raw, dict) or not isinstance(raw.get("bindings"), dict):
            return {"version": 1, "bindings": {}}
        return {"version": 1, "bindings": _clean(raw["bindings"], now)}

    def _write_sync(self, data: dict) -> None:
        write_atomic(self._path, json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode())

    async def get_many(self, scope: str, ids: list[str]) -> dict[str, dict]:
        if not ids:
            return {}
        now = time.time()
        async with self._lock:
            data = await asyncio.to_thread(self._read_sync, now)
        bucket = data["bindings"].get(scope)
        if not isinstance(bucket, dict):
            return {}
        return {item_id: bucket[item_id] for item_id in ids if item_id in bucket}

    async def put(self, scope: str, evidence: RouteEvidence,
                  items: list[tuple[str, str]], expires: float) -> None:
        if not items:
            return
        route = evidence.key
        now = time.time()
        async with self._lock:
            data = await asyncio.to_thread(self._read_sync, now)
            bucket = data["bindings"].setdefault(scope, {})
            for public_id, upstream_tool_id in items:
                bucket[public_id] = {
                    "upstream_tool_id": upstream_tool_id,
                    "route": {"router": route.router, "model_id": route.model_id, "upstream_id": route.upstream_id},
                    "connection_fingerprint": evidence.connection_fingerprint,
                    "expires": float(expires),
                }
            # anyio, unlike asyncio.to_thread, holds the lock until the write ends even when the request is cancelled
            await anyio.to_thread.run_sync(self._write_sync, data)
