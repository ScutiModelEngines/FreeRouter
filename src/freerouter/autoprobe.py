"""Probes stale or failing free routes by itself, within a daily request budget."""
from __future__ import annotations

import asyncio
import json
import logging
import secrets
import time
from collections.abc import Callable

from .gateway import Gateway
from .benchmark.probe import probe_route
from .benchmark.run import ROUTE_REQUESTS, BenchmarkRun
from .registry import TIERS, Registry, RouteEvidence, RouteKey
from .settings_db import SettingsDb

INTERVAL = 900.0  # seconds between probes: one route each
FAILED_AGE = 3600.0
USER_FREE_AGE = 24 * 3600.0  # a failing route with an unknown price
STALE_AGE = 6 * 24 * 3600.0
TIMEOUT = 120
BUSY_CHECK = 1.0  # seconds between looks for a manual benchmark during a probe
DEFAULT_DAILY_REQUESTS = 100
MAX_RESULTS = 20

_ENABLED = "autoprobe.enabled"
_DAILY = "autoprobe.daily_requests"
_RESULTS = "autoprobe.results"  # JSON, newest first
_USED = "autoprobe.used"  # YYYY-MM-DD:count, the day in UTC

log = logging.getLogger("uvicorn.error")


class AutoProbe:
    def __init__(self, registry: Registry, gateway: Gateway, settings: SettingsDb,
                 busy: Callable[[], bool]) -> None:
        self._registry = registry
        self._gateway = gateway
        self._settings = settings
        self._busy = busy  # a manual benchmark is running
        self._limited: dict[RouteKey, float] = {}  # when a probe last met a limit, which saves no observation
        self._task: asyncio.Task | None = None

    async def start(self) -> None:
        if self._task is None or self._task.done():
            self._task = asyncio.create_task(self._loop())

    async def stop(self) -> None:
        task, self._task = self._task, None
        if task is not None:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    def status(self) -> dict:
        """Blocking (reads the settings): call off the event loop."""
        return {"enabled": self._enabled(), "daily_requests": self._daily_requests(),
                "used_today": self._used(_today()), "results": self._results()}

    async def configure(self, enabled: bool, daily_requests: int) -> None:
        await asyncio.to_thread(self._settings.update,
                                {_ENABLED: "1" if enabled else "0", _DAILY: str(daily_requests)})

    async def run_once(self) -> dict | None:
        """One cycle: probes the oldest due route. None when nothing may or needs to be probed."""
        day = _today()
        if self._busy() or not await asyncio.to_thread(self._allowed, day):
            return None
        evidence = await self._next_route()
        if evidence is None or self._busy():
            return None
        # Counted before sending, so a restart in the middle of a probe cannot exceed the budget.
        used = await asyncio.to_thread(self._used, day)
        await self._save_used(day, used + ROUTE_REQUESTS)
        run = BenchmarkRun(id="auto_" + secrets.token_hex(8), routes=[evidence],
                           max_requests=ROUTE_REQUESTS, timeout_seconds=TIMEOUT, parallel=1)
        result = await self._probe(run, evidence)
        await self._save_used(day, used + run.attempted)  # a failed first request leaves the second unused
        if result is not None:
            if result.get("rate_limited"):
                self._limited[evidence.key] = time.time()
            result = {**result, "at": time.time()}
            await asyncio.to_thread(self._save_result, result)
        return result

    async def _probe(self, run: BenchmarkRun, evidence: RouteEvidence) -> dict | None:
        """The result of the probe; None when a manual benchmark stopped it."""
        probe = asyncio.create_task(probe_route(self._registry, self._gateway, run, evidence))
        try:
            while not (await asyncio.wait({probe}, timeout=BUSY_CHECK))[0]:
                if self._busy():
                    return None
            return probe.result()
        finally:
            probe.cancel()
            await asyncio.gather(probe, return_exceptions=True)

    async def _loop(self) -> None:
        while True:
            await asyncio.sleep(INTERVAL)
            try:
                await self.run_once()
            except Exception as error:  # the text may quote a header or an answer: log the type only
                log.error("Automatic probe failed: %s", type(error).__name__)

    async def _next_route(self) -> RouteEvidence | None:
        routes: dict = {}
        for evidence in await self._registry.eligible(*TIERS, for_probe=True):
            if not evidence.benchmark_only and not evidence.paid:
                routes[evidence.key] = evidence
        now = time.time()
        due: list[tuple[bool, float, RouteEvidence]] = []
        for key, evidence in routes.items():
            history = await self._registry.records.observations(key)
            last = history[-1] if history else None
            at = last["at"] if last else 0.0
            limited = self._limited.get(key, 0.0)
            if now - limited <= FAILED_AGE:
                continue
            failing = last is not None and not last["passed"]
            # A route with an unknown price could cost money: tested only to bring it back.
            if (failing and now - at > USER_FREE_AGE if evidence.assumed
                    else now - at > STALE_AGE or (failing and now - at > FAILED_AGE)):
                due.append((last is None, max(at, limited), evidence))  # thousands were never tested: they wait
        return min(due, key=lambda item: item[:2])[2] if due else None

    def _enabled(self) -> bool:
        return self._settings.get(_ENABLED) != "0"

    def _results(self) -> list[dict]:
        return json.loads(self._settings.get(_RESULTS) or "[]")

    def _save_result(self, result: dict) -> None:
        self._settings.set(_RESULTS, json.dumps([result, *self._results()][:MAX_RESULTS]))

    def _daily_requests(self) -> int:
        value = self._settings.get(_DAILY)
        return int(value) if value and value.isdecimal() else DEFAULT_DAILY_REQUESTS

    def _used(self, day: str) -> int:
        saved, _, count = (self._settings.get(_USED) or "").partition(":")
        return int(count) if saved == day and count.isdecimal() else 0

    def _allowed(self, day: str) -> bool:
        return self._enabled() and self._used(day) + ROUTE_REQUESTS <= self._daily_requests()

    async def _save_used(self, day: str, count: int) -> None:
        await asyncio.to_thread(self._settings.set, _USED, f"{day}:{count}")


def _today() -> str:
    return time.strftime("%Y-%m-%d", time.gmtime())
