"""/api/freemodels/benchmark: the custom benchmark, started only by the admin."""
from __future__ import annotations

from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Route

from ..auth import Auth
from ..benchmark.run import BENCHMARK_PARALLEL, ROUTE_REQUESTS
from ..benchmark.service import ROUTE_FIELDS, Benchmarks, PlanRequest
from ..errors import RouterError
from ..providers import PROVIDER_IDS
from ..web_request import NO_STORE, body_fields, require_ui

MAX_BENCH_ROUTES = 200
MAX_MAX_REQUESTS = 201
MAX_TIMEOUT = 600
MAX_PARALLEL = 16


async def _plan(request: Request) -> PlanRequest:
    body = await body_fields(request, {"routes", "routers", "max_requests", "timeout_seconds", "include_assumed",
                                       "include_disabled", "parallel"}, {"timeout_seconds"})
    parallel = body.get("parallel", BENCHMARK_PARALLEL)
    if type(parallel) is not int or not 1 <= parallel <= MAX_PARALLEL:
        raise RouterError(400, f"parallel must be an integer from 1 to {MAX_PARALLEL}.")
    include_assumed = body.get("include_assumed", False)
    if type(include_assumed) is not bool:
        raise RouterError(400, "include_assumed must be true or false.")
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
                or set(item) != set(ROUTE_FIELDS)
                or not all(isinstance(item[field], str) for field in ROUTE_FIELDS)):
            raise RouterError(400, "Each route needs router, model_id and upstream_id strings.")
        if item not in parsed_routes:
            parsed_routes.append(item)
    if not full_sweep and (type(max_requests) is not int or not ROUTE_REQUESTS <= max_requests <= MAX_MAX_REQUESTS):
        raise RouterError(400, f"max_requests must be null or an integer from {ROUTE_REQUESTS} to {MAX_MAX_REQUESTS}.")
    if type(timeout_seconds) is not int or not 1 <= timeout_seconds <= MAX_TIMEOUT:
        raise RouterError(400, f"timeout_seconds must be an integer from 1 to {MAX_TIMEOUT}.")
    only_routers = body.get("routers")
    if only_routers is not None:  # the providers to sweep when no routes are picked by hand
        if (not isinstance(only_routers, list) or not only_routers
                or not all(isinstance(name, str) and name in PROVIDER_IDS for name in only_routers)):
            raise RouterError(400, "routers must be a non-empty list of known sources.")
        only_routers = set(only_routers)
    return PlanRequest(parsed_routes, only_routers, max_requests, timeout_seconds, parallel, include_assumed,
                       include_disabled)


def _since(request: Request) -> int:
    raw = request.query_params.get("since")
    if raw is None:
        return 0
    try:
        value = int(raw)
    except ValueError:
        raise RouterError(400, "since must be a non-negative integer.") from None
    if value < 0:
        raise RouterError(400, "since must be a non-negative integer.")
    return value


def routes(auth: Auth, benchmarks: Benchmarks) -> list[Route]:
    async def preview(request: Request) -> Response:
        await auth.require_admin(request)
        require_ui(request)
        return JSONResponse(await benchmarks.preview(await _plan(request)))

    async def start(request: Request) -> Response:
        await auth.require_admin(request)
        require_ui(request)
        body = await body_fields(request, {"preview_id"}, {"preview_id"})
        return JSONResponse({"id": await benchmarks.start(body["preview_id"])})

    async def get(request: Request) -> Response:
        await auth.require_admin(request)
        return JSONResponse(await benchmarks.get(request.path_params["id"], _since(request)), headers=NO_STORE)

    async def active(request: Request) -> Response:
        await auth.require_admin(request)
        return JSONResponse(benchmarks.active(_since(request)), headers=NO_STORE)

    async def history(request: Request) -> Response:
        await auth.require_admin(request)
        return JSONResponse({"runs": await benchmarks.past()}, headers=NO_STORE)

    async def delete(request: Request) -> Response:
        await auth.require_admin(request)
        require_ui(request)
        return JSONResponse(benchmarks.cancel(request.path_params["id"]), headers=NO_STORE)

    async def resume(request: Request) -> Response:
        await auth.require_admin(request)
        require_ui(request)
        return JSONResponse(await benchmarks.resume(request.path_params["id"]), headers=NO_STORE)

    return [
        Route("/api/freemodels/benchmark/preview", preview, methods=["POST"]),
        Route("/api/freemodels/benchmark", start, methods=["POST"]),
        Route("/api/freemodels/benchmark", history),
        Route("/api/freemodels/benchmark/active", active),
        Route("/api/freemodels/benchmark/{id}/continue", resume, methods=["POST"]),
        Route("/api/freemodels/benchmark/{id}", get),
        Route("/api/freemodels/benchmark/{id}", delete, methods=["DELETE"]),
    ]
