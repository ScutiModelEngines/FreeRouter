"""The benchmark runs: planned, started, continued, cancelled and looked up."""
from __future__ import annotations

import asyncio
import dataclasses
import secrets
import time

from ..errors import RouterError
from ..gateway import Gateway
from ..previews import Previews
from ..registry import Registry, RouteKey
from ..registry.model import PRICING_TTL
from .log import BenchmarkLog
from .plan import routing_plan, validate_routes
from .run import ROUTE_REQUESTS, BenchmarkRun
from .runner import BenchmarkRunner

MAX_RUNS = 32
SWEEP_REQUESTS = 2 * ROUTE_REQUESTS  # a limited route is tried once more
ROUTE_FIELDS = ("router", "model_id", "upstream_id")


@dataclasses.dataclass(frozen=True)
class PlanRequest:
    routes: list[dict]
    only_routers: set[str] | None  # the providers to sweep when no routes are picked by hand
    max_requests: int | None
    timeout_seconds: int
    parallel: int
    include_assumed: bool
    allow_assumed_smart: bool
    include_disabled: bool


class Benchmarks:
    def __init__(self, registry: Registry, gateway: Gateway, previews: Previews,
                 history: BenchmarkLog) -> None:
        self._registry = registry
        self._runner = BenchmarkRunner(registry, gateway, history)
        self._previews = previews
        self._history = history
        self._runs: dict[str, BenchmarkRun] = {}

    async def get(self, run_id: str) -> dict:
        run = self._runs.get(run_id)
        snapshot = run.snapshot() if run else await asyncio.to_thread(self._history.get, run_id)
        if snapshot is None:
            raise RouterError(404, "Unknown benchmark.")
        snapshot.pop("plan", None)
        return snapshot

    def active(self) -> dict | None:
        run = self._active_run()
        return run.snapshot() if run else None

    async def past(self) -> list[dict]:
        return await asyncio.to_thread(self._history.list)

    def cancel(self, run_id: str) -> dict:
        run = self._runs.get(run_id)
        if run is None:
            raise RouterError(404, "Unknown benchmark.")
        run.request_cancel()
        return run.snapshot()

    def _active_run(self) -> BenchmarkRun | None:
        return next((run for run in self._runs.values() if run.state == "running"), None)

    def running(self) -> bool:
        return self._active_run() is not None

    async def shutdown(self) -> None:
        tasks: list[asyncio.Task] = []
        for run in self._runs.values():
            if run.task is not None and not run.task.done():
                run.request_cancel()
                tasks.append(run.task)
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)

    async def preview(self, plan: PlanRequest) -> dict:
        full_sweep = plan.max_requests is None
        automatic = not plan.routes
        eligible, excluded, selected, rows = await validate_routes(
            self._registry, plan.routes or None, include_assumed=plan.include_assumed, automatic_catalog=automatic,
            include_ready=full_sweep, include_unavailable=True, include_disabled=plan.include_disabled,
            only_routers=plan.only_routers)
        eligible_count = len(eligible)
        limit = eligible_count if full_sweep else plan.max_requests // ROUTE_REQUESTS
        eligible, coverage = routing_plan(rows, eligible, excluded, limit=limit,
                                          automatic=automatic, allow_assumed_smart=plan.allow_assumed_smart)
        request_ceiling = len(eligible) * (SWEEP_REQUESTS if full_sweep else ROUTE_REQUESTS)
        deferred = eligible_count - len(eligible)
        identities = [{key: row[key] for key in ROUTE_FIELDS} for row in eligible]
        keys = [RouteKey(**row) for row in identities]
        selected = {key: selected[key] for key in keys}
        preview_id = self._previews.store("benchmark", {
            "routes": identities, "evidence": selected, "max_requests": request_ceiling,
            "timeout_seconds": plan.timeout_seconds, "parallel": plan.parallel, "automatic": automatic,
            "include_assumed": plan.include_assumed, "include_disabled": plan.include_disabled, "full_sweep": full_sweep,
            "allow_assumed_smart": plan.allow_assumed_smart})
        return {"preview_id": preview_id, "eligible": eligible, "excluded": excluded, "deferred": deferred,
                "coverage": coverage, "full_sweep": full_sweep, "parallel": plan.parallel,
                "max_generation_requests": request_ceiling}

    async def start(self, preview_id: object) -> str:
        preview = self._previews.take(preview_id, "benchmark")
        routes = preview["routes"]
        if not routes:
            raise RouterError(400, "The benchmark preview has no eligible routes.")
        eligible, excluded, selected, _ = await validate_routes(
            self._registry, routes, include_assumed=preview["include_assumed"],
            automatic_catalog=preview["automatic"], include_disabled=preview["include_disabled"])
        if excluded or len(eligible) != len(routes) or any(
                selected[key].connection_fingerprint != original.connection_fingerprint
                or selected[key].tier != original.tier or selected[key].assumed != original.assumed
                or selected[key].benchmark_only != original.benchmark_only
                for key, original in preview["evidence"].items()):
            raise RouterError(400, "The benchmark preview is no longer valid; preview again.")
        if self.running():
            raise RouterError(409, "A FreeModels benchmark is already running.")
        run_id = "bench_" + secrets.token_hex(8)
        run = BenchmarkRun(
            id=run_id, routes=list(selected.values()), allow_assumed_smart=preview["allow_assumed_smart"],
            max_requests=preview["max_requests"], timeout_seconds=preview["timeout_seconds"],
            parallel=preview["parallel"], full_sweep=preview["full_sweep"],
            include_disabled=preview["include_disabled"])
        self._launch(run)
        return run_id

    async def resume(self, run_id: str) -> dict:
        """Test the routes a stopped run still misses, in the same run, also after a restart."""
        run = self._runs.get(run_id)
        if run is None:
            saved = await asyncio.to_thread(self._history.get, run_id)
            if saved is None:
                raise RouterError(404, "Unknown benchmark.")
            run = BenchmarkRun.restore(saved) if "plan" in saved else None
        elif run.task is not None and run.state != "running":
            await asyncio.wait({run.task})  # a cancel may still be closing its last calls
        if run is None or not run.can_continue():
            raise RouterError(409, "This benchmark cannot be continued.")
        remaining = {item.key for item in run.remaining()}
        rows, approvals = await self._registry.benchmark_candidates(
            include_assumed=any(item.assumed for item in run.routes), include_disabled=run.include_disabled)
        cooled = {(row["router"], row["model_id"], row["upstream_id"]) for row in rows if row["cooled"]}
        # Approvals last hours: take today's. A cooled route has none; probe_status checks it again after its cooldown.
        until = time.time() + PRICING_TTL
        fresh = {item.key: dataclasses.replace(item, free_verified_until=until) for item in run.routes
                 if (item.key.router, item.key.model_id, item.key.upstream_id) in cooled}
        fresh |= approvals
        if not remaining & fresh.keys():
            raise RouterError(409, "None of the remaining routes can be tested now. Check their providers.")
        if self.running():
            raise RouterError(409, "A FreeModels benchmark is already running.")
        run.routes = [fresh.get(item.key, item) for item in run.routes]
        if run.full_sweep:
            run.max_requests = run.attempted + SWEEP_REQUESTS * len(remaining)
        run.reopen()
        self._launch(run)
        return run.snapshot()

    def _launch(self, run: BenchmarkRun) -> None:
        self._runs[run.id] = run
        self._prune_runs()
        run.task = asyncio.create_task(self._runner.execute(run))

    def _prune_runs(self) -> None:
        if len(self._runs) <= MAX_RUNS:
            return
        for run_id in list(self._runs):
            if len(self._runs) <= MAX_RUNS:
                break
            task = self._runs[run_id].task
            if task is not None and task.done():
                del self._runs[run_id]
