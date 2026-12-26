"""Builds the service: the stores, one upstream client, every route, errors, startup and shutdown."""
from __future__ import annotations

import asyncio
import logging
import os
from collections.abc import Callable
from contextlib import asynccontextmanager
from pathlib import Path

import httpx
from starlette.applications import Starlette
from starlette.exceptions import HTTPException
from starlette.middleware import Middleware
from starlette.requests import ClientDisconnect, Request
from starlette.responses import JSONResponse, RedirectResponse, Response
from starlette.routing import Route, request_response

from .api import account, analysis, connections, freemodels, overview
from .api import autoprobe as autoprobe_api
from .api import backups as backups_api
from .api import benchmark as benchmark_api
from .api import media as media_api
from .api import notifications as notifications_api
from .api import playground
from .api import provider_updates as updates_api
from .api import sessions as sessions_api
from . import fcc_admin
from .accounts import Accounts
from .auth import Auth
from .autoprobe import AutoProbe
from .backup import Backups
from .benchmark.log import BenchmarkLog
from .benchmark.service import Benchmarks
from .errors import RouterError
from .events import Events
from .gateway import Gateway
from .media import Media
from .notifications import Notifications
from .pages import Pages
from .pinned import PinnedModels
from .previews import Previews
from .provider_checks.history import ProviderHistory
from .provider_checks.watch import ProviderWatch
from .provider_updates import ProviderUpdates
from .registry import Registry
from .restore import Restores, apply_ready
from .serving.hedge import log_failure
from .serving.live import LiveRoutes
from .serving.pins import PinStore
from .serving.service import Serving
from .sessionlog import SessionLog, SessionStore
from .settings_db import SecretKeyError, SettingsDb
from .sources import SourceStore
from .stalls import FreezeWatch, SlowRequests, Stalls
from .tier_watch import TierWatch
from .web_request import NO_STORE

FCC_ADMIN = "http://fcc:8081"  # inside the stack only, never published
FRAME_ANCESTORS = "http://scutiserver1.local:29659 http://scutiserver1.local:29880"

log = logging.getLogger("uvicorn.error")


def _error(error: RouterError, headers: dict | None = None) -> JSONResponse:
    headers = dict(headers or {})
    if error.retry_after:
        headers["retry-after"] = error.retry_after
    if error.final:
        headers["x-should-retry"] = "false"
    return JSONResponse(error.body(), error.status, headers=headers)


async def _router_error(request: Request, error: RouterError) -> Response:
    log_failure(error)
    return _error(error)


async def _http_error(request: Request, error: HTTPException) -> Response:
    return _error(RouterError(error.status_code, error.detail), error.headers)


async def _secret_key_error(request: Request, error: SecretKeyError) -> Response:
    failure = RouterError(500, str(error))
    log_failure(failure)
    return _error(failure)


class _Unexpected:
    """Any other failure: only its type and place are logged, since its text can quote a header or an answer."""

    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        started = False

        async def tracked(message) -> None:
            nonlocal started
            started = started or message["type"] == "http.response.start"
            await send(message)

        try:
            await self.app(scope, receive, tracked)
        except ClientDisconnect:
            pass
        except Exception as error:
            frame = error.__traceback__
            while frame.tb_next:
                frame = frame.tb_next
            log.error("Unexpected %s at %s:%s", type(error).__name__, frame.tb_frame.f_code.co_filename,
                      frame.tb_lineno)
            # Once the answer has started it stays unfinished, so the server drops the connection.
            if not started:
                await _error(RouterError(500, "FreeRouter failed to handle the request."))(scope, receive, send)


async def _health(request: Request) -> Response:
    return JSONResponse({"status": "ok"})


async def _root(request: Request) -> Response:
    return RedirectResponse("dashboard")  # relative, so it also works below a path prefix


def build_app(data_dir: Path | str, transport: httpx.AsyncBaseTransport | None = None,
              ping_interval: float = 15, web_dir: Path | str | None = None,
              restart: Callable[[], None] = lambda: None) -> Starlette:
    """`transport` fakes every upstream in tests. `web_dir` defaults to ./web, the built UI. `restart` ends the server
    and builds the app again."""
    data_dir = Path(data_dir)
    apply_ready(data_dir)
    settings = SettingsDb(data_dir)  # before the other stores: it creates the data folder; shared by every store
    sources = SourceStore(settings)
    auth = Auth(data_dir)
    http = httpx.AsyncClient(transport=transport, timeout=httpx.Timeout(30, read=600, write=60),
                             follow_redirects=False, trust_env=False)
    registry = Registry(data_dir, sources.load, transport)
    accounts = Accounts()
    gateway = Gateway(registry, sources.load, http, accounts)
    pins = PinStore(data_dir)
    pinned = PinnedModels(data_dir)
    previews = Previews()
    runs = BenchmarkLog(data_dir)
    benchmarks = Benchmarks(registry, gateway, previews, runs)
    records = SessionStore(data_dir, settings)
    session_log = SessionLog(records, settings)
    autoprobe = AutoProbe(registry, gateway, settings, benchmarks.running)
    history = ProviderHistory(data_dir)
    events = Events(settings)
    watch = ProviderWatch(registry, sources.load, http, history, TierWatch(settings, events))
    backups = Backups(data_dir, events)
    updates = ProviderUpdates(data_dir)
    stalls = Stalls()
    freezes = FreezeWatch(stalls)
    media = Media(sources.load, http, settings, auth, session_log, accounts)
    serving = Serving(registry, gateway, pins, LiveRoutes(), pinned, auth, ping_interval, log=session_log, media=media)
    trial = Serving(registry, gateway, pins, LiveRoutes(), pinned, auth, ping_interval=1)  # its pings show the progress

    async def stall_list(request: Request) -> Response:
        await auth.require_admin(request)
        return JSONResponse({"stalls": stalls.items()}, headers=NO_STORE)

    @asynccontextmanager
    async def lifespan(app: Starlette):
        await auth.admin.log_setup_code(log)  # logs a code only while no password is set
        registry.labels.load(await asyncio.to_thread(records.route_labels))
        await session_log.start()
        warming = None
        if transport is None:  # a test transport never starts the loops
            warming = asyncio.create_task(registry.warm_up())
            await freezes.start()
            await autoprobe.start()
            await watch.start()
            await backups.start()
            media.start()
        try:
            yield
        finally:
            if warming:
                warming.cancel()
            try:
                await freezes.stop()
                await media.stop()
                await watch.stop()
                await backups.stop()
                await autoprobe.stop()  # probes use the client and the log
                await benchmarks.shutdown()  # its runs still use the client
            finally:
                try:
                    await session_log.stop()  # drains the records written above
                finally:
                    await http.aclose()

    app = Starlette(
        routes=[
            Route("/health", _health),
            Route("/", _root),
            Route("/api/stalls", stall_list),
            *serving.routes(),
            *media.routes(),
            *media_api.routes(auth, media),
            *playground.routes(auth, trial),
            *account.routes(auth),
            *connections.routes(auth, sources, registry, http, accounts, media.line_up.wake),
            *overview.routes(auth, registry, sources, http, history),
            *freemodels.routes(auth, registry, pinned, sources),
            *benchmark_api.routes(auth, benchmarks),
            *fcc_admin.routes(auth, http, FCC_ADMIN),
            *autoprobe_api.routes(auth, autoprobe),
            *sessions_api.routes(auth, records, session_log, settings, registry.labels),
            *analysis.routes(auth, records, history),
            *backups_api.routes(auth, backups, Restores(settings, backups), restart),
            *notifications_api.routes(auth, Notifications(history, runs, settings, events, updates)),
            *updates_api.routes(auth, updates),
        ],
        middleware=[Middleware(SlowRequests, stalls=stalls), Middleware(_Unexpected)],
        exception_handlers={RouterError: _router_error, HTTPException: _http_error,
                            SecretKeyError: _secret_key_error},
        lifespan=lifespan,
    )
    pages = request_response(Pages(Path("web" if web_dir is None else web_dir),
                                   os.environ.get("SERVICE_FRAME_ANCESTORS", FRAME_ANCESTORS)).__call__)
    not_found = app.router.default

    async def fallback(scope, receive, send) -> None:
        await (pages if scope["type"] == "http" else not_found)(scope, receive, send)

    app.router.default = fallback
    app.router.redirect_slashes = False  # its redirects are absolute, which breaks behind a proxy
    return app
