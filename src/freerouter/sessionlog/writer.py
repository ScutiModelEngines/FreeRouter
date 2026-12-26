"""A bounded queue in front of the store, so recording never delays or fails a request."""
from __future__ import annotations

import asyncio
import logging
from collections import deque
from dataclasses import replace
from typing import Any

from .mask import mask, mask_text
from .record import TurnRecord
from .store import SessionStore

MAX_RECORDS = 200
MAX_BYTES = 128 * 1024 * 1024
DEFAULT_LIMIT_GB = 20
PRUNE_EVERY = 50  # records between size checks while the queue stays busy

log = logging.getLogger("uvicorn.error")


def _weight(record: TurnRecord) -> int:
    """About the memory a queued record holds: its string lengths plus a little for every value."""
    total = 0
    stack: list[Any] = [record.request, record.response, record.error]
    while stack:
        value = stack.pop()
        total += 16
        if isinstance(value, str):
            total += len(value)
        elif isinstance(value, dict):
            stack.extend(value.values())
        elif isinstance(value, list):
            stack.extend(value)
    return total


class SessionLog:
    def __init__(self, store: SessionStore, settings: Any) -> None:
        self._store = store
        self._settings = settings
        self._queue: deque[tuple[TurnRecord, int]] = deque()
        self._bytes = 0
        self._wake = asyncio.Event()
        self._task: asyncio.Task | None = None
        self._filling: asyncio.Task | None = None
        self._closing = False
        self.dropped = 0

    def record(self, record: TurnRecord) -> None:
        try:
            weight = _weight(record)
            if self._closing or len(self._queue) >= MAX_RECORDS or self._bytes + weight > MAX_BYTES:
                self.dropped += 1
                return
            self._queue.append((record, weight))
            self._bytes += weight
            self._wake.set()
        except Exception as error:
            self._drop(error)

    async def start(self) -> None:
        if self._task is None:
            self._closing = False
            self._task = asyncio.create_task(self._run())
            self._filling = asyncio.create_task(self._fill())

    async def stop(self) -> None:
        """Write what is queued, then end."""
        self._closing = True
        self._wake.set()
        filling, self._filling = self._filling, None
        if filling is not None:
            await filling  # ends after its current batch
        task, self._task = self._task, None
        if task is not None:
            await task
        else:
            await self._drain()

    async def _fill(self) -> None:
        """Count and encrypt older turns once, in small batches between the normal writes."""
        after: int | None = 0
        try:
            while after is not None and not self._closing:
                after = await asyncio.to_thread(self._store.fill_stats, after)
            while not self._closing and await asyncio.to_thread(self._store.seal_old):
                pass
        except Exception as error:
            log.warning("Updating older session records failed: %s", type(error).__name__)

    async def _run(self) -> None:
        await self._prune()
        while True:
            await self._wake.wait()
            self._wake.clear()
            await self._drain()
            if self._closing:
                return

    async def _drain(self) -> None:
        written = 0
        while self._queue:
            record, weight = self._queue.popleft()
            try:
                await asyncio.to_thread(self._save, record)
            except Exception as error:
                self._drop(error)
            finally:
                self._bytes -= weight
            written += 1
            if written % PRUNE_EVERY == 0:
                await self._prune()
        if written % PRUNE_EVERY:
            await self._prune()

    def _save(self, record: TurnRecord) -> None:
        self._store.add(replace(
            record, request=mask(record.request), response=mask(record.response),
            error=None if record.error is None else mask_text(record.error)))

    async def _prune(self) -> None:
        try:
            await asyncio.to_thread(self._prune_now)
        except Exception as error:
            log.warning("Pruning session records failed: %s", type(error).__name__)

    def _prune_now(self) -> None:
        try:
            limit_gb = float(self._settings.get("sessions.limit_gb") or DEFAULT_LIMIT_GB)
        except ValueError:
            limit_gb = DEFAULT_LIMIT_GB
        self._store.prune(int((limit_gb if limit_gb > 0 else DEFAULT_LIMIT_GB) * 1024 ** 3))

    def _drop(self, error: Exception) -> None:
        self.dropped += 1
        log.warning("A session record was dropped: %s", type(error).__name__)  # its text could quote the record
