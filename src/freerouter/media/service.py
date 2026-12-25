"""Sends non-chat work to a free route, and to the next one when that fails. Nothing of the content is kept."""
from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable

import httpx
from starlette.requests import Request
from starlette.responses import Response
from starlette.routing import Route

from ..accounts import Accounts
from ..auth import Auth
from ..errors import RouterError
from ..limits import rate_error
from ..registry import RouteKey
from ..serving.record import CLIENT_LEFT, Trace, outcome_of
from ..sessionlog import SessionLog
from ..settings_db import SettingsDb
from ..sources import Source
from .body import Body, read
from .kinds import KINDS, Kind
from .line_up import MediaLineUp
from .upstream import MediaUpstream

MAX_ATTEMPTS = 4


class Media:
    def __init__(self, load_sources: Callable[[], list[Source]], http: httpx.AsyncClient, settings: SettingsDb,
                 auth: Auth, log: SessionLog | None = None, accounts: Accounts | None = None) -> None:
        self.line_up = MediaLineUp(load_sources, http, settings)
        self._upstream = MediaUpstream(http)
        self._accounts = accounts or Accounts()
        self._auth = auth
        self._log = log
        self._warming: asyncio.Future | None = None

    def start(self) -> None:
        """Loads every list now, so the first page does not wait for them."""
        self._warming = asyncio.gather(*map(self.line_up.view, KINDS.values()), return_exceptions=True)

    async def stop(self) -> None:
        if self._warming:
            self._warming.cancel()
            await asyncio.gather(self._warming, return_exceptions=True)
        await self.line_up.stop()

    def routes(self) -> list[Route]:
        return [Route(kind.path, self._endpoint(kind), methods=["POST"]) for kind in KINDS.values()]

    def _endpoint(self, kind: Kind) -> Callable[[Request], Awaitable[Response]]:
        async def serve(request: Request) -> Response:
            try:
                client = await self._auth.require_client(request)
                trace = Trace(self._log, str(client["id"]), "", kept=False)
                trace.public_model = kind.public_id
                try:
                    response = await self.answer(request, kind, trace)
                    trace.status = response.status_code
                    return response
                except BaseException as error:
                    trace.failed(error)
                    raise
                finally:
                    trace.finish()
            except RouterError as error:
                error.openai = True
                raise

        return serve

    async def listing(self, wanted: str) -> list[dict]:
        """Rows of /v1/models?kind=: one kind by its ID, or `all`."""
        kinds = list(KINDS.values()) if wanted == "all" else [KINDS[wanted]] if wanted in KINDS else []
        if not kinds:
            raise RouterError(400, f"kind must be all or one of {', '.join(KINDS)}.", final=True)
        views = await asyncio.gather(*map(self.line_up.view, kinds))
        return [{"type": "model", "object": "model", "created": 0, "owned_by": "freerouter", "id": view["model"],
                 "display_name": view["label"], "available": view["state"] == "ready", "kind": view["id"]}
                for view in views]

    async def answer(self, request: Request, kind: Kind, trace: Trace | None = None) -> Response:
        """Without a trace it is a test from the UI, which also tries a resting route."""
        body = await read(request, kind)
        work = asyncio.create_task(self._routed(kind, body, trace or Trace(None, "", ""), testing=trace is None))
        # The request body is consumed, so the next ASGI receive is a disconnect.
        left = asyncio.create_task(request.receive())
        try:
            await asyncio.wait((work, left), return_when=asyncio.FIRST_COMPLETED)
            return work.result() if work.done() else Response(status_code=CLIENT_LEFT)
        finally:
            work.cancel()
            left.cancel()
            await asyncio.gather(work, left, return_exceptions=True)

    async def _routed(self, kind: Kind, body: Body, trace: Trace, testing: bool) -> Response:
        sources, routes, saved = await self.line_up.known(kind)
        by_name = {source.name: source for source in sources}
        line = self.line_up.order(kind, routes, saved)
        if not line:
            raise RouterError(503, f"Choose a model for {kind.label} on FreeRouter's Media page first."
                              if routes else f"No connected provider offers {kind.label}.", final=True)
        ready = line if testing else [route for route in line if self.line_up.rests_until(kind, route) is None]
        if not ready:
            soonest = min(line, key=lambda route: self.line_up.rests_until(kind, route) or 0)
            raise rate_error(soonest.router, self.line_up.rests_until(kind, soonest) or time.time())
        for route in ready[:MAX_ATTEMPTS]:
            started = time.monotonic()
            trace.attempt(RouteKey(route.router, route.model_id, route.router))
            try:
                source = by_name[route.router]
                response = await self._accounts.call(
                    source, f"{kind.id}/{route.model_id}", lambda key: self._upstream.ask(kind, source, key, route, body))
            except RouterError as error:
                late = getattr(error, "late", False)
                trace.attempt_ended(outcome_of(error, late))
                self.line_up.failed(kind, route, error, started)
                failure = error
                if late and kind.id == "video":  # another long wait would outlast the app
                    break
                continue
            trace.attempt_ended("answered")
            self.line_up.succeeded(kind, route, started)
            return response
        raise failure
