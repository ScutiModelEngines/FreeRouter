"""Finds what makes FreeRouter slow: requests that start late, and freezes of the event loop with their place."""
from __future__ import annotations

import asyncio
import logging
import sys
import threading
import time
from collections import deque
from types import FrameType

SLOW = 2.0  # seconds until an answer starts
FREEZE = 1.0
TICK = 0.25

log = logging.getLogger("uvicorn.error")


def _waits_for_a_model(path: str) -> bool:
    return path.startswith("/v1/") or path.endswith("/test")


def _place(frame: FrameType | None) -> str:
    """Where the code is: the innermost line, and the innermost one of FreeRouter itself. Never any value."""
    places: list[str] = []
    while frame:
        file = frame.f_code.co_filename.replace("\\", "/")
        own = "/freerouter/" in file
        if own or not places:
            places.append(f"{'/'.join(file.split('/')[-2:])}:{frame.f_lineno} {frame.f_code.co_name}")
        if own:
            break
        frame = frame.f_back
    return " in ".join(places)


class Stalls:
    """The last ones, also written to the log."""

    def __init__(self) -> None:
        self._items: deque[dict] = deque(maxlen=100)

    def add(self, kind: str, seconds: float, place: str) -> None:
        self._items.appendleft({"at": time.time(), "kind": kind, "seconds": round(seconds, 1), "place": place})
        log.warning("Slow %s: %.1f s, %s", kind, seconds, place)

    def items(self) -> list[dict]:
        return list(self._items)


class SlowRequests:
    def __init__(self, app, stalls: Stalls) -> None:
        self.app = app
        self._stalls = stalls

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http" or _waits_for_a_model(scope["path"]):
            return await self.app(scope, receive, send)
        began = time.monotonic()
        answered: float | None = None

        async def timed(message) -> None:
            nonlocal answered
            answered = answered or time.monotonic()
            await send(message)

        try:
            await self.app(scope, receive, timed)
        finally:  # also when the browser gave up waiting
            seconds = (answered or time.monotonic()) - began
            if seconds >= SLOW:
                # repr: a path can hold a line break. No query: it can hold anything.
                self._stalls.add("request", seconds, f"{scope['method']} {scope['path'][:200]!r}")


class FreezeWatch:
    """A thread, because a frozen event loop cannot watch itself."""

    def __init__(self, stalls: Stalls) -> None:
        self._stalls = stalls
        self._beat = 0.0
        self._task: asyncio.Task | None = None
        self._stopped = threading.Event()

    async def start(self) -> None:
        self._beat = time.monotonic()
        self._task = asyncio.create_task(self._pulse())
        threading.Thread(target=self._watch, args=(threading.get_ident(),), name="freeze-watch", daemon=True).start()

    async def stop(self) -> None:
        self._stopped.set()
        if self._task:
            self._task.cancel()
            await asyncio.gather(self._task, return_exceptions=True)

    async def _pulse(self) -> None:
        while True:
            self._beat = time.monotonic()
            await asyncio.sleep(TICK)

    def _watch(self, loop_thread: int) -> None:
        frozen_at, place = 0.0, ""
        woke = time.monotonic()
        while not self._stopped.wait(TICK):
            now, before = time.monotonic(), woke
            woke = now
            if now - before >= FREEZE:
                self._stalls.add("process", now - before, "every thread waited: a busy server or one long C call")
            if frozen_at and self._beat != frozen_at:
                self._stalls.add("event loop", self._beat - frozen_at, place)
                frozen_at = 0.0
            elif not frozen_at and now - self._beat >= FREEZE:
                frozen_at, place = self._beat, _place(sys._current_frames().get(loop_thread))
