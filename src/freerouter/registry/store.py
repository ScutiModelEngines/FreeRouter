"""The state file, and what is written to it: evidence, observations, cooldowns and learned windows."""
from __future__ import annotations

import asyncio
import json
import os
import tempfile
import time

from .model import (NO_EXPIRY, SIBLING_COOLDOWN_CAP, TIERS, RouteEvidence, RouteKey, _key_id, _MAX_HISTORY,
                    _number, _validate_key)
from .state import _empty_state, _normalise_state, load_state


class StoreMixin:
    """Needs ``_dir``, ``_path``, ``_lock``, ``_state``, ``_recent`` and ``discover``."""

    # ----- persistence -------------------------------------------------

    def _read_state_sync(self) -> dict:
        try:
            raw = json.loads(self._path.read_text(encoding="utf-8"))
        except (FileNotFoundError, ValueError):
            return _empty_state()
        return _normalise_state(raw)

    def _write_state_sync(self, state: dict) -> dict:
        """Write atomically and answer what is now on disk."""
        self._dir.mkdir(parents=True, exist_ok=True)
        state = _normalise_state(state)
        fd, name = tempfile.mkstemp(dir=self._dir, prefix=self._path.name, suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as file:
                json.dump(state, file, ensure_ascii=False, separators=(",", ":"))
            os.replace(name, self._path)
        except BaseException:
            try:
                os.unlink(name)
            except OSError:
                pass
            raise
        return state

    async def _load(self) -> dict:
        """The state in memory, read from disk the first time. Call with ``_lock`` held."""
        if self._state is None:
            self._state = await asyncio.to_thread(self._read_state_sync)
        return self._state

    async def _snapshot(self) -> dict:
        """The current state. Shared and replaced on each change: callers must not modify it."""
        if self._state is not None:
            return self._state
        async with self._lock:
            try:
                return await self._load()
            except OSError:  # not cached, so the next call reads again
                return _empty_state()

    async def _mutate(self, change):
        async def commit():
            async with self._lock:
                # Each section is copied, so ``change`` must replace nested values and not edit them.
                state = {name: dict(value) if isinstance(value, dict) else value
                         for name, value in (await self._load()).items()}
                result = change(state)
                self._state = await asyncio.to_thread(self._write_state_sync, state)
                return result

        # A cancelled caller must not release the lock while the thread still writes.
        return await asyncio.shield(commit())

    async def import_state(self, raw: object, fingerprints: dict[str, str]) -> None:
        """Replace the saved state with a moved one, old connection fingerprints mapped to new ones.

        Evidence whose fingerprint is not in the map is dropped.
        """
        state = load_state(raw)
        if not isinstance(fingerprints, dict) or not all(
                isinstance(value, str) and value for pair in fingerprints.items() for value in pair):
            raise ValueError("The fingerprint map is malformed.")
        state["evidence"] = {
            key_id: {**item, "connection_fingerprint": fingerprints[item["connection_fingerprint"]]}
            for key_id, item in state["evidence"].items() if item["connection_fingerprint"] in fingerprints
        }
        async def commit() -> None:
            async with self._lock:
                self._state = await asyncio.to_thread(self._write_state_sync, state)

        await asyncio.shield(commit())

    # ----- evidence and observations ----------------------------------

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

        await self._mutate(change)

    async def renew_expired(self) -> int:
        """Give every expired assignment its tier again with no expiry: the user's word that it is still free."""
        keys = {_key_id(RouteKey(row["router"], row["model_id"], row["upstream_id"]))
                for row in await self.list_candidates() if row["assignment_expired"]}
        if not keys:
            return 0

        def change(state: dict) -> int:
            found = keys & state["evidence"].keys()
            for key_id in found:
                state["evidence"][key_id] = {**state["evidence"][key_id], "free_verified_until": NO_EXPIRY}
            return len(found)

        return await self._mutate(change)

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
        """The ranking observations of the last 7 days (no learning runs), oldest first."""
        history = (await self._snapshot())["local"].get(_key_id(key), [])
        return sorted((dict(item) for item in self._recent(history, time.time())), key=lambda item: item["at"])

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

        await self._mutate(change)

    async def cooldown(self, key: RouteKey, *, until: float) -> None:
        _validate_key(key)
        until_value = _number(until, non_negative=False)
        if until_value is None:
            raise ValueError("until must be a Unix timestamp.")
        discovery = await self.discover(cached=True)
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

        def change(state: dict) -> None:
            cooldowns = state["cooldowns"]
            for name, value in windows.items():
                cooldowns[name] = max(value, cooldowns.get(name, 0.0))

        await self._mutate(change)

    async def wake(self, router: str) -> None:
        """A new account may answer where the others are limited, so the provider's cooldowns end."""
        def change(state: dict) -> None:
            state["cooldowns"] = {name: until for name, until in state["cooldowns"].items()
                                  if name.split(":")[1] != router}

        await self._mutate(change)

    async def rebind(self, before: str, after: str) -> None:
        """The first account of a connection was removed and the next took its place: its evidence stays."""
        def change(state: dict) -> None:
            state["evidence"] = {
                key_id: {**item, "connection_fingerprint": after} if item["connection_fingerprint"] == before else item
                for key_id, item in state["evidence"].items()}

        await self._mutate(change)

    # ----- learned context windows ------------------------------------

    @staticmethod
    def _window_name(key: RouteKey) -> str:
        return f"{key.router}|{key.model_id.casefold()}"

    async def window_limits(self) -> dict[str, int]:
        """The smallest prompt size (estimated tokens) each route is known to have rejected."""
        return dict((await self._snapshot()).get("windows", {}))

    async def note_window(self, key: RouteKey, tokens: int, *, fits: bool) -> None:
        """Learn from an answer: a rejected prompt lowers the route's known limit, one that fit lifts it."""
        name = self._window_name(key)
        known = (await self._snapshot()).get("windows", {}).get(name)
        if fits and (known is None or tokens < known) or not fits and known is not None and known <= tokens:
            return

        def change(state: dict) -> None:
            windows = state.setdefault("windows", {})
            if fits:
                windows.pop(name, None)
            else:
                windows[name] = min(int(tokens), windows.get(name, int(tokens)))

        await self._mutate(change)
