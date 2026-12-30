"""Tests the routes of one benchmark run side by side, at most two at a time for each upstream."""
from __future__ import annotations

import asyncio
import logging
import time
from collections import Counter, deque

from ..gateway import Gateway
from ..registry import Registry, RouteEvidence
from .log import BenchmarkLog
from .probe import probe_route, probe_status
from .run import ROUTE_REQUESTS, BenchmarkRun

BENCHMARK_ROUTE_RETRIES = 1
UPSTREAM_PARALLEL = 2  # one after its first limit in the run
MAX_REST = 120  # seconds; a route that rests longer stays untested, for "Continue run"

log = logging.getLogger("uvicorn.error")


def _connection(evidence: RouteEvidence) -> tuple[str, str]:
    return evidence.key.router, evidence.key.upstream_id


class _RouteQueue:
    """The routes one run still has to test: waiting, resting after a limit, or being tested."""

    def __init__(self, registry: Registry, gateway: Gateway, run: BenchmarkRun) -> None:
        self._registry = registry
        self._gateway = gateway
        self._run = run
        self._pending = deque((evidence, 0) for evidence in run.remaining())
        self._cooling: list[tuple[RouteEvidence, int, float]] = []
        self._busy: Counter[tuple[str, str]] = Counter()
        self._limited: set[tuple[str, str]] = set()
        self._active: dict[asyncio.Task, tuple[RouteEvidence, int, tuple[str, str]]] = {}

    async def work_off(self) -> None:
        while not self._run.cancelled:
            await self._start_probes()
            if self._active:
                await self._collect()
            elif self._pending:
                break  # request budget cannot start another route
            elif not await self._wait_for_cooldown():
                break

    async def stop(self) -> None:
        for task in list(self._active):
            task.cancel()
        if self._active:
            await asyncio.gather(*self._active, return_exceptions=True)

    async def _start_probes(self) -> None:
        run, pending = self._run, self._pending
        while len(self._active) < run.parallel and pending and not run.cancelled:
            # Reserve the requests of every active worker so a capped run never overshoots.
            if run.max_requests - run.attempted - ROUTE_REQUESTS * len(self._active) < ROUTE_REQUESTS:
                return
            index = self._next_index()
            if index is None:
                return
            evidence, executions = pending[index]
            eligible, retry_at = await probe_status(self._registry, evidence, run.include_disabled)
            if run.cancelled:
                return
            del pending[index]
            if not eligible:
                if retry_at > time.time():
                    self._cooling.append((evidence, executions, retry_at))
                continue
            connection = _connection(evidence)
            self._busy[connection] += 1
            # Only a full sweep has the requests for a second try.
            task = asyncio.create_task(probe_route(self._registry, self._gateway, run, evidence,
                                                   quick=run.full_sweep and executions < BENCHMARK_ROUTE_RETRIES))
            self._active[task] = (evidence, executions, connection)

    def _next_index(self) -> int | None:
        """First tries before second ones, then the upstream with the most routes left: it takes the longest."""
        left = Counter(_connection(evidence) for evidence, _ in self._pending)
        free = [(executions, -left[connection], index) for index, (evidence, executions) in enumerate(self._pending)
                if self._busy[connection := _connection(evidence)] < (1 if connection in self._limited
                                                                      else UPSTREAM_PARALLEL)]
        return min(free)[2] if free else None

    async def _collect(self) -> None:
        run = self._run
        finished, _ = await asyncio.wait(tuple(self._active), return_when=asyncio.FIRST_COMPLETED)
        for task in finished:
            evidence, executions, connection = self._active.pop(task)
            self._busy[connection] -= 1
            try:
                result = task.result()
            except asyncio.CancelledError:
                if run.cancelled:
                    raise
                result = None
            except Exception:
                result = None
            if result is None:
                continue
            if result.get("account_quota"):
                run.results.append(result)
                continue
            if result["rate_limited"]:
                self._limited.add(connection)
            requeue = (not run.cancelled and executions < BENCHMARK_ROUTE_RETRIES
                       and (result["rate_limited"] or result["timed_out"]))
            run.results.append({**result, "requeued": result["requeued"] or requeue})
            if requeue:
                self._pending.append((evidence, executions + 1))

    async def _wait_for_cooldown(self) -> bool:
        """False when no route is resting, or only for longer than MAX_REST."""
        now = time.time()
        ready = [item for item in self._cooling if item[2] <= now]
        if ready:
            self._cooling = [item for item in self._cooling if item[2] > now]
            self._pending.extend((evidence, executions) for evidence, executions, _ in ready)
        elif self._cooling:
            resume_at = min(item[2] for item in self._cooling)
            if resume_at - now > MAX_REST:
                return False
            self._run.resume_at = resume_at
            await asyncio.sleep(max(0, self._run.resume_at - time.time()))
            self._run.resume_at = None
        else:
            return False
        return True


class BenchmarkRunner:
    def __init__(self, registry: Registry, gateway: Gateway, history: BenchmarkLog) -> None:
        self._registry = registry
        self._gateway = gateway
        self._history = history

    async def execute(self, run: BenchmarkRun) -> None:
        queue = _RouteQueue(self._registry, self._gateway, run)
        try:
            await queue.work_off()
            if not run.cancelled and run.state == "running":
                run.state = "completed"
        except asyncio.CancelledError:
            run.state = "cancelled"
            raise
        except Exception:
            if run.state == "running":
                run.state = "failed"
        finally:
            await queue.stop()
            run.resume_at = None
            run.finished_at = time.time()
            try:
                await asyncio.to_thread(self._history.save, run.saved())
            except Exception as error:
                log.error("Benchmark history was not saved: %s", type(error).__name__)
