"""FreeModels pinned named models: which named models the picker lists above the unpinned ones."""
from __future__ import annotations

import asyncio
import json
from pathlib import Path

import anyio

from .atomic_file import write_atomic
from .choices import AUTO, DEFAULT_PINNED, TIERS, _SLUG, catalog_name_choice
from .errors import RouterError

MAX_PINNED = 20


class PinnedModels:
    """Pinned named-model slugs. Never saved yet means the maintained named models are pinned."""

    def __init__(self, data_dir: Path) -> None:
        self._path = Path(data_dir) / "freemodels_pinned.json"
        self._lock = asyncio.Lock()

    def _read_sync(self) -> list[str]:
        try:
            raw = json.loads(self._path.read_text(encoding="utf-8"))
            items = raw["pinned"]
        except (OSError, ValueError, KeyError, TypeError):
            return list(DEFAULT_PINNED)
        if not isinstance(items, list):
            return list(DEFAULT_PINNED)
        # A pin saved under an old spelling moves to the model that spelling now belongs to.
        choices = (catalog_name_choice(item) for item in items if isinstance(item, str) and _SLUG.match(item))
        return [choice for choice in dict.fromkeys(choices) if choice]

    def _write_sync(self, items: list[str]) -> None:
        write_atomic(self._path, json.dumps({"pinned": items}, separators=(",", ":")).encode())

    async def get(self) -> list[str]:
        async with self._lock:
            return await asyncio.to_thread(self._read_sync)

    async def set(self, choice: str, pinned: bool) -> list[str]:
        if choice in TIERS or choice == AUTO or not _SLUG.match(choice):
            raise ValueError("Only a named model can be pinned.")
        async with self._lock:
            items = await asyncio.to_thread(self._read_sync)
            items = [item for item in items if item != choice]
            if pinned:
                if len(items) >= MAX_PINNED:
                    raise RouterError(400, f"Only {MAX_PINNED} models can be pinned. Unpin one first.")
                items.append(choice)
            await anyio.to_thread.run_sync(self._write_sync, items)
            return items
