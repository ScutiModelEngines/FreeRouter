"""What is learned about routes and saved: evidence, observations, cooldowns and context windows."""
from __future__ import annotations

import time

from .discovery import Catalog
from .history import recent
from .model import (NO_EXPIRY, SIBLING_COOLDOWN_CAP, TIERS, RouteEvidence, RouteKey, _key_id, _MAX_HISTORY,
                    _number, _validate_key)
from .state_file import StateFile


def window_name(key: RouteKey) -> str:
    return f"{key.router}|{key.model_id.casefold()}"


class RouteRecords:
    def __init__(self, file: StateFile, catalog: Catalog) -> None:
        self._file = file
        self._catalog = catalog

    async def put_evidence(self, evidence: RouteEvidence) -> None:
        if not isinstance(evidence, RouteEvidence):
            raise ValueError("evidence must be a RouteEvidence.")
        _validate_key(evidence.key)
        if evidence.benchmark_only or evidence.tier not in TIERS:
            raise ValueError("Unknown FreeModels tier.")
        if (not isinstance(evidence.connection_fingerprint, str)
                or not evidence.connection_fingerprint.strip()):
            raise ValueError("A connection fingerprint is required.")
        until = _number(evidence.free_verified_until, non_negative=False)
        if until is None or until <= 0:
            raise ValueError("free_verified_until must be a Unix timestamp.")
        key_id = _key_id(evidence.key)

        def change(state: dict) -> None:
            state["evidence"][key_id] = {
                "router": evidence.key.router, "model_id": evidence.key.model_id,
                "upstream_id": evidence.key.upstream_id, "tier": evidence.tier,
                "connection_fingerprint": evidence.connection_fingerprint,
                "free_verified_until": float(until), "assumed": evidence.assumed,
                "imported": evidence.imported,
            }

        await self._file.change(change)

    async def set_stopped(self, key: RouteKey, stopped: bool) -> None:
        """Keep one route out of Smart and of tests until the user allows it again."""
        _validate_key(key)

        def change(state: dict) -> None:
            state["stopped"] = [name for name in state["stopped"] if name != _key_id(key)] + [_key_id(key)] * stopped

        await self._file.change(change)

    async def renew(self, keys: set[RouteKey]) -> int:
        """Give assignments their tier again with no expiry: the user's word that they are still free."""
        if not keys:
            return 0

        def change(state: dict) -> int:
            found = {_key_id(key) for key in keys} & state["evidence"].keys()
            for key_id in found:
                state["evidence"][key_id] = {**state["evidence"][key_id], "free_verified_until": NO_EXPIRY}
            return len(found)

        return await self._file.change(change)

    async def record_probe(self, key: RouteKey, *, passed: bool, first_ms: float | None,
                           total_ms: float | None, benchmark_only: bool = False) -> None:
        await self._record(key, "learning" if benchmark_only else "probe", passed, first_ms, total_ms)

    async def record_chat(self, key: RouteKey, *, passed: bool, first_ms: float | None,
                          total_ms: float | None, speed: float | None = None) -> None:
        await self._record(key, "chat", passed, first_ms, total_ms, speed)

    async def record_timeout(self, key: RouteKey, total_ms: float) -> None:
        """An attempt that timed out: lowers the success rate, keeps the route in its tiers."""
        await self._record(key, "timeout", False, None, total_ms)

    async def observations(self, key: RouteKey) -> list[dict]:
        """The observations that rank the route (no learning runs), oldest first."""
        history = (await self._file.snapshot())["local"].get(_key_id(key), [])
        return sorted((dict(item) for item in recent(history, time.time())), key=lambda item: item["at"])

    async def _record(self, key: RouteKey, kind: str, passed: bool,
                      first_ms: float | None, total_ms: float | None, speed: float | None = None) -> None:
        _validate_key(key)
        if not isinstance(passed, bool):
            raise ValueError("passed must be true or false.")
        first = None if first_ms is None else _number(first_ms)
        total = None if total_ms is None else _number(total_ms)
        if (first_ms is not None and first is None) or (total_ms is not None and total is None):
            raise ValueError("Latency values must be non-negative finite numbers.")
        key_id = _key_id(key)
        now = time.time()

        def change(state: dict) -> None:
            item = {"kind": kind, "passed": passed, "first_ms": first,
                    "total_ms": total, "at": float(now)}
            if speed:
                item["tps"] = speed
            state["local"][key_id] = [*state["local"].get(key_id, []), item][-_MAX_HISTORY:]

        await self._file.change(change)

    async def cooldown(self, key: RouteKey, *, until: float, account_quota: bool = False) -> None:
        _validate_key(key)
        until_value = _number(until, non_negative=False)
        if until_value is None:
            raise ValueError("until must be a Unix timestamp.")
        discovery = await self._catalog.discover(cached=True)
        route = discovery.route(key.router, key.model_id)
        scope = f"router:{key.router}"
        if (route is not None and route.upstream_id == key.upstream_id
                and route.available and route.quota_pool):
            scope = f"pool:{key.router}:{route.quota_pool}"
        elif key.router in ("freellmapi", "omniroute", "freeclaudecode"):
            scope = f"route:{key.router}:{key.upstream_id.casefold()}:{key.model_id.casefold()}"
        # One model's limit (often a 24 h reset hint) may be its own: its upstream's other routes rest at most an hour.
        windows = {scope: float(until_value),
                   f"upstream:{key.router}:{key.upstream_id.casefold()}": min(
                       float(until_value), time.time() + SIBLING_COOLDOWN_CAP)}

        if account_quota and key.router == "freellmapi":
            windows = {scope: float(until_value)}
            if route and route.upstream_id == key.upstream_id and route.account_id:
                windows[f"account:{key.router}:{route.account_id}"] = float(until_value)

        def change(state: dict) -> None:
            cooldowns = state["cooldowns"]
            for name, value in windows.items():
                cooldowns[name] = max(value, cooldowns.get(name, 0.0))

        await self._file.change(change)

    async def wake(self, router: str) -> None:
        """A new account may answer where the others are limited, so the provider's cooldowns end."""
        def change(state: dict) -> None:
            state["cooldowns"] = {name: until for name, until in state["cooldowns"].items()
                                  if name.split(":")[1] != router}

        await self._file.change(change)

    async def rebind(self, before: str, after: str) -> None:
        """The first account of a connection was removed and the next took its place: its evidence stays."""
        def change(state: dict) -> None:
            state["evidence"] = {
                key_id: {**item, "connection_fingerprint": after} if item["connection_fingerprint"] == before else item
                for key_id, item in state["evidence"].items()}

        await self._file.change(change)

    async def window_limits(self) -> dict[str, int]:
        """The smallest prompt size (estimated tokens) each route is known to have rejected."""
        return dict((await self._file.snapshot()).get("windows", {}))

    async def note_window(self, key: RouteKey, tokens: int, *, fits: bool) -> None:
        """Learn from an answer: a rejected prompt lowers the route's known limit, one that fit lifts it."""
        name = window_name(key)
        known = (await self._file.snapshot()).get("windows", {}).get(name)
        if fits and (known is None or tokens < known) or not fits and known is not None and known <= tokens:
            return

        def change(state: dict) -> None:
            windows = state.setdefault("windows", {})
            if fits:
                windows.pop(name, None)
            else:
                windows[name] = min(int(tokens), windows.get(name, int(tokens)))

        await self._file.change(change)
