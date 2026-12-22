"""Signed-in admin sessions, kept in the data folder so a redeploy signs nobody out."""
from __future__ import annotations

import asyncio
import hashlib
import json
import os
import tempfile
import time
from pathlib import Path


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class AdminSessions:
    """Token digests and their expiry times. The token itself is never stored."""

    def __init__(self, data_dir: Path | str, ttl: int) -> None:
        self._path = Path(data_dir) / "admin_sessions.json"
        self._ttl = ttl
        self._lock = asyncio.Lock()
        self._expires = self._read()

    def _read(self) -> dict[str, float]:
        try:
            saved = json.loads(self._path.read_text(encoding="utf-8"))
            return {str(digest): float(expires) for digest, expires in saved.items()}
        except (OSError, ValueError, TypeError, AttributeError):
            return {}  # unreadable means signed out, never signed in

    def _write(self, saved: dict[str, float]) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        handle, name = tempfile.mkstemp(dir=self._path.parent, prefix=self._path.name, suffix=".tmp")
        try:
            with os.fdopen(handle, "w", encoding="utf-8") as file:
                json.dump(saved, file, separators=(",", ":"))
            os.replace(name, self._path)
        finally:
            Path(name).unlink(missing_ok=True)

    async def _save(self) -> None:
        async with self._lock:
            now = time.time()
            self._expires = {digest: expires for digest, expires in self._expires.items() if expires > now}
            await asyncio.to_thread(self._write, dict(self._expires))

    def has(self, token: str) -> bool:
        return self._expires.get(_digest(token), 0) > time.time()

    async def add(self, token: str) -> None:
        self._expires[_digest(token)] = time.time() + self._ttl
        await self._save()

    async def remove(self, token: str) -> None:
        if self._expires.pop(_digest(token), None) is not None:
            await self._save()

    async def clear(self) -> None:
        self._expires.clear()
        await self._save()
