"""Checks every connected provider at a fixed interval and saves what it found. Sends no generation request."""
from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Callable

import httpx

from .health import check_all, tile
from .history import ProviderHistory
from ..providers import PROVIDERS
from ..registry import Registry
from ..sources import Source
from ..tier_watch import TierWatch

INTERVAL = 300.0  # seconds; the Analysis page names it too
FIRST_CHECK = 60.0  # the stack may still be starting

log = logging.getLogger("uvicorn.error")


class ProviderWatch:
    def __init__(self, registry: Registry, load_sources: Callable[[], list[Source]], http: httpx.AsyncClient,
                 history: ProviderHistory, tiers: TierWatch) -> None:
        self._registry = registry
        self._load_sources = load_sources  # blocking
        self._http = http
        self._history = history
        self._tiers = tiers
        self._task: asyncio.Task | None = None

    async def start(self) -> None:
        if self._task is None or self._task.done():
            self._task = asyncio.create_task(self._loop())

    async def stop(self) -> None:
        task, self._task = self._task, None
        if task is not None:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    async def run_once(self) -> None:
        # Not the cached rows: those are as old as the last check when nobody uses FreeRouter.
        sources, rows, answers = await asyncio.gather(
            asyncio.to_thread(self._load_sources), self._registry.list_candidates(), check_all(self._http))
        connected = {source.name for source in sources}
        tiles = [tile(provider, answer, True, rows) for provider, answer in zip(PROVIDERS.values(), answers)
                 if provider.id in connected]
        await asyncio.to_thread(self._history.add, time.time(),
                                [(item["id"], item["healthy"], item["cooled"]) for item in tiles])
        await asyncio.to_thread(self._tiers.check, rows)

    async def _loop(self) -> None:
        await asyncio.sleep(FIRST_CHECK)
        while True:
            try:
                await self.run_once()
            except Exception as error:  # the text may quote a header or an answer: log the type only
                log.error("Provider check failed: %s", type(error).__name__)
            await asyncio.sleep(INTERVAL)
