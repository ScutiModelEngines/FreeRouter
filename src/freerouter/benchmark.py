"""/api/freemodels/benchmark: the custom benchmark, started only by the admin."""
from __future__ import annotations

import asyncio
import dataclasses
import logging
import secrets
import time
from collections import deque

from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Route

from .auth import Auth
from .benchmark_log import BenchmarkLog
from .benchmark_plan import routing_plan, validate_routes
from .errors import RouterError
from .gateway import Gateway
from .previews import Previews
from .probe import BENCHMARK_PARALLEL, BenchmarkRun, probe_route, probe_status
from .providers import PROVIDER_IDS
from .registry import NO_EXPIRY, Registry, RouteEvidence, RouteKey
from .registry.model import PRICING_TTL
from .web_request import body_fields, require_ui

MAX_BENCH_ROUTES = 200
MAX_MAX_REQUESTS = 200
MAX_TIMEOUT = 600
MAX_PARALLEL = 16
BENCHMARK_ROUTE_RETRIES = 1
MAX_RUNS = 32
_ROUTE_FIELDS = ("router", "model_id", "upstream_id")
_NO_STORE = {"cache-control": "no-store"}

log = logging.getLogger("uvicorn.error")


class Benchmarks:
    def __init__(self, registry: Registry, gateway: Gateway, previews: Previews,
                 history: BenchmarkLog) -> None:
        self._registry = registry
        self._gateway = gateway
        self._previews = previews
        self._history = history
        self._runs: dict[str, BenchmarkRun] = {}

    def routes(self, auth: Auth) -> list[Route]:
        async def preview(request: Request) -> Response:
            await auth.require_admin(request)
            require_ui(request)
            return await self._preview(request)

        async def start(request: Request) -> Response:
            await auth.require_admin(request)
            require_ui(request)
            return await self._start(request)

        async def get(request: Request) -> Response:
            await auth.require_admin(request)
            run_id = request.path_params["id"]
            run = self._runs.get(run_id)
            snapshot = run.snapshot() if run else await asyncio.to_thread(self._history.get, run_id)
            if snapshot is None:
                raise RouterError(404, "Unknown benchmark.")
            snapshot.pop("plan", None)
            return JSONResponse(snapshot, headers=_NO_STORE)

        async def active(request: Request) -> Response:
            await auth.require_admin(request)
            run = self._active_run()
            return JSONResponse(run.snapshot() if run else None, headers=_NO_STORE)

        async def history(request: Request) -> Response:
            await auth.require_admin(request)
            return JSONResponse({"runs": await asyncio.to_thread(self._history.list)}, headers=_NO_STORE)

        async def delete(request: Request) -> Response:
            await auth.require_admin(request)
            require_ui(request)
            run = self._run(request)
            run.request_cancel()
            return JSONResponse(run.snapshot(), headers=_NO_STORE)

        async def resume(request: Request) -> Response:
            await auth.require_admin(request)
            require_ui(request)
            return await self._continue(request.path_params["id"])

        return [
            Route("/api/freemodels/benchmark/preview", preview, methods=["POST"]),
            Route("/api/freemodels/benchmark", start, methods=["POST"]),
            Route("/api/freemodels/benchmark", history),
            Route("/api/freemodels/benchmark/active", active),
            Route("/api/freemodels/benchmark/{id}/continue", resume, methods=["POST"]),
            Route("/api/freemodels/benchmark/{id}", get),
            Route("/api/freemodels/benchmark/{id}", delete, methods=["DELETE"]),
        ]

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

    def _run(self, request: Request) -> BenchmarkRun:
        run = self._runs.get(request.path_params["id"])
        if run is None:
            raise RouterError(404, "Unknown benchmark.")
        return run

    async def _preview(self, request: Request) -> Response:
        body = await body_fields(request, {"routes", "routers", "max_requests", "timeout_seconds", "include_assumed",
                                           "allow_assumed_smart", "include_disabled", "parallel"}, {"timeout_seconds"})
        parallel = body.get("parallel", BENCHMARK_PARALLEL)
        if type(parallel) is not int or not 1 <= parallel <= MAX_PARALLEL:
            raise RouterError(400, f"parallel must be an integer from 1 to {MAX_PARALLEL}.")
        include_assumed = body.get("include_assumed", False)
        allow_assumed_smart = body.get("allow_assumed_smart", False)
        if (type(include_assumed) is not bool or type(allow_assumed_smart) is not bool
                or (allow_assumed_smart and not include_assumed)):
            raise RouterError(400, "Smart opt-in requires benchmark opt-in for assumed-free routes.")
        include_disabled = body.get("include_disabled", False)
        if type(include_disabled) is not bool:
            raise RouterError(400, "include_disabled must be true or false.")
        routes = body.get("routes", [])
        max_requests = body.get("max_requests")
        full_sweep = max_requests is None
        timeout_seconds = body["timeout_seconds"]
        if not isinstance(routes, list) or len(routes) > MAX_BENCH_ROUTES:
            raise RouterError(400, f"routes must be a list of at most {MAX_BENCH_ROUTES} routes.")
        parsed_routes: list[dict] = []
        for item in routes:
            if (not isinstance(item, dict)
                    or set(item) != set(_ROUTE_FIELDS)
                    or not all(isinstance(item[field], str) for field in _ROUTE_FIELDS)):
                raise RouterError(400, "Each route needs router, model_id and upstream_id strings.")
            if item not in parsed_routes:
                parsed_routes.append(item)
        if not full_sweep and (type(max_requests) is not int or not 2 <= max_requests <= MAX_MAX_REQUESTS):
            raise RouterError(400, f"max_requests must be null or an integer from 2 to {MAX_MAX_REQUESTS}.")
        if type(timeout_seconds) is not int or not 1 <= timeout_seconds <= MAX_TIMEOUT:
            raise RouterError(400, f"timeout_seconds must be an integer from 1 to {MAX_TIMEOUT}.")
        only_routers = body.get("routers")
        if only_routers is not None:  # the providers to sweep when no routes are picked by hand
            if (not isinstance(only_routers, list) or not only_routers
                    or not all(isinstance(name, str) and name in PROVIDER_IDS for name in only_routers)):
                raise RouterError(400, "routers must be a non-empty list of known sources.")
            only_routers = set(only_routers)
        automatic = not parsed_routes
        eligible, excluded, selected, rows = await validate_routes(
            self._registry, parsed_routes or None, include_assumed=include_assumed, automatic_catalog=automatic,
            include_ready=full_sweep, include_unavailable=True, include_disabled=include_disabled,
            only_routers=only_routers)
        eligible_count = len(eligible)
        limit = eligible_count if full_sweep else max_requests // 2
        eligible, coverage = routing_plan(rows, eligible, excluded, limit=limit,
                                          automatic=automatic, allow_assumed_smart=allow_assumed_smart)
        request_ceiling = len(eligible) * (4 if full_sweep else 2)
        deferred = eligible_count - len(eligible)
        identities = [{key: row[key] for key in _ROUTE_FIELDS} for row in eligible]
        keys = [RouteKey(**row) for row in identities]
        selected = {key: selected[key] for key in keys}
        preview_id = self._previews.store("benchmark", {
            "routes": identities, "evidence": selected, "max_requests": request_ceiling,
            "timeout_seconds": timeout_seconds, "parallel": parallel, "automatic": automatic,
            "include_assumed": include_assumed, "include_disabled": include_disabled, "full_sweep": full_sweep,
            "allow_assumed_smart": allow_assumed_smart})
        return JSONResponse({"preview_id": preview_id, "eligible": eligible, "excluded": excluded, "deferred": deferred,
                             "coverage": coverage, "full_sweep": full_sweep, "parallel": parallel,
                             "max_generation_requests": request_ceiling})

    async def _start(self, request: Request) -> Response:
        body = await body_fields(request, {"preview_id"}, {"preview_id"})
        preview = self._previews.take(body["preview_id"], "benchmark")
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
        self._runs[run_id] = run
        self._prune_runs()
        run.task = asyncio.create_task(self._execute(run))
        return JSONResponse({"id": run_id})

    async def _continue(self, run_id: str) -> Response:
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
            run.max_requests = run.attempted + 4 * len(remaining)
        run.reopen()
        self._runs[run_id] = run
        self._prune_runs()
        run.task = asyncio.create_task(self._execute(run))
        return JSONResponse(run.snapshot(), headers=_NO_STORE)

    def _prune_runs(self) -> None:
        if len(self._runs) <= MAX_RUNS:
            return
        for run_id in list(self._runs):
            if len(self._runs) <= MAX_RUNS:
                break
            task = self._runs[run_id].task
            if task is not None and task.done():
                del self._runs[run_id]

    async def _execute(self, run: BenchmarkRun) -> None:
        active: dict[asyncio.Task, tuple[RouteEvidence, int, tuple[str, str]]] = {}
        try:
            pending = deque((evidence, 0) for evidence in run.remaining())
            cooling: list[tuple[RouteEvidence, int, float]] = []
            busy: set[tuple[str, str]] = set()
            while not run.cancelled:
                while len(active) < run.parallel and pending and not run.cancelled:
                    # Reserve two requests for every active worker so a capped run never overshoots.
                    if run.max_requests - run.attempted - 2 * len(active) < 2:
                        break
                    index = next((i for i, (evidence, _) in enumerate(pending)
                                  if (evidence.key.router, evidence.key.upstream_id) not in busy), None)
                    if index is None:
                        break
                    evidence, executions = pending[index]
                    eligible, retry_at = await probe_status(self._registry, evidence, run.include_disabled)
                    if run.cancelled:
                        break
                    if not eligible:
                        del pending[index]
                        if retry_at > time.time():
                            cooling.append((evidence, executions, retry_at))
                        continue
                    del pending[index]
                    connection = (evidence.key.router, evidence.key.upstream_id)
                    busy.add(connection)
                    task = asyncio.create_task(probe_route(self._registry, self._gateway, run, evidence))
                    active[task] = (evidence, executions, connection)
                if active:
                    finished, _ = await asyncio.wait(tuple(active), return_when=asyncio.FIRST_COMPLETED)
                    for task in finished:
                        evidence, executions, connection = active.pop(task)
                        busy.discard(connection)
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
                        result = dict(result)
                        requeue = (not run.cancelled and executions < BENCHMARK_ROUTE_RETRIES
                                   and (result["rate_limited"] or result["timed_out"]))
                        if requeue:
                            result["requeued"] = True
                        run.results.append(result)
                        if (result["passed"] and evidence.assumed and run.allow_assumed_smart
                                and not evidence.benchmark_only):
                            await self._registry.put_evidence(
                                dataclasses.replace(evidence, free_verified_until=NO_EXPIRY))
                            self._registry.invalidate_discovery()
                        if requeue:
                            pending.append((evidence, executions + 1))
                    continue
                if pending:
                    break  # request budget cannot start another route
                now = time.time()
                ready = [item for item in cooling if item[2] <= now]
                if ready:
                    cooling = [item for item in cooling if item[2] > now]
                    pending.extend((evidence, executions) for evidence, executions, _ in ready)
                    continue
                if cooling:
                    reset = min(item[2] for item in cooling)
                    run.resume_at = reset
                    await asyncio.sleep(max(0, reset - time.time()))
                    run.resume_at = None
                    continue
                break
            if not run.cancelled and run.state == "running":
                run.state = "completed"
        except asyncio.CancelledError:
            run.state = "cancelled"
            raise
        except Exception:
            if run.state == "running":
                run.state = "failed"
        finally:
            for task in list(active):
                task.cancel()
            if active:
                await asyncio.gather(*active, return_exceptions=True)
            run.resume_at = None
            run.finished_at = time.time()
            try:
                await asyncio.to_thread(self._history.save, run.saved())
            except Exception as error:
                log.error("Benchmark history was not saved: %s", type(error).__name__)
