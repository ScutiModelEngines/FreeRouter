"""The routing state in one JSON file, read once and kept in memory.

It never holds API keys, prompts, tool arguments or tool results.
"""
from __future__ import annotations

import asyncio
import json
from pathlib import Path

from ..atomic_file import write_atomic
from .state import _empty_state, _normalise_state


class StateFile:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.lock = asyncio.Lock()
        self._state: dict | None = None

    def _read(self) -> dict:
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (FileNotFoundError, ValueError):
            return _empty_state()
        return _normalise_state(raw)

    def _write(self, state: dict) -> dict:
        # Loaded state is normalised once, and every change keeps its shape: skip the full scan on each write.
        write_atomic(self.path, json.dumps(state, ensure_ascii=False, separators=(",", ":")).encode())
        return state

    async def _load(self) -> dict:
        """The state in memory, read from disk the first time. Call with ``lock`` held."""
        if self._state is None:
            self._state = await asyncio.to_thread(self._read)
        return self._state

    async def snapshot(self) -> dict:
        """The current state. Shared and replaced on each change: callers must not modify it."""
        if self._state is not None:
            return self._state
        async with self.lock:
            try:
                return await self._load()
            except OSError:  # not cached, so the next call reads again
                return _empty_state()

    async def change(self, change):
        async def commit():
            async with self.lock:
                # Each section is copied, so ``change`` must replace nested values and not edit them.
                state = {name: dict(value) if isinstance(value, dict) else value
                         for name, value in (await self._load()).items()}
                result = change(state)
                self._state = await asyncio.to_thread(self._write, state)
                return result

        # A cancelled caller must not release the lock while the thread still writes.
        return await asyncio.shield(commit())
