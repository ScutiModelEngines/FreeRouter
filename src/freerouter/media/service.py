"""Sends non-chat work to a free route, and to the next one when that fails. Nothing of the content is kept."""
from __future__ import annotations

import asyncio
import json
import time
from collections.abc import Awaitable, Callable
from typing import Any

import httpx
from starlette.requests import Request
from starlette.responses import Response
from starlette.routing import Route

from ..accounts import Accounts
from ..auth import Auth
from ..errors import RouterError
from ..limits import cooldown_until, is_exhaustion, rate_error
from ..registry import RouteKey
from ..registry.model import _base_url
from ..serving_record import CLIENT_LEFT, Trace, elapsed_ms, outcome_of
from ..sessionlog import SessionLog
from ..settings_db import SettingsDb
from ..sources import Source
from ..streaming import parse_json, read_limited
from . import search
from .body import Body, read
from .catalog import MediaCatalog, MediaRoute
from .kinds import AUTO, KINDS, Kind

MAX_ATTEMPTS = 4
MAX_ANSWER = 200 * 1024 * 1024
REST = 300.0  # seconds a route rests after it failed for another reason than a limit
REQUEST_FAULT = (400, 413, 415, 422)  # may be the request's own fault, so the route does not rest

Place = tuple[str, MediaRoute]


async def _read_answer(response: httpx.Response) -> bytes:
    content = bytearray()
    async for chunk in response.aiter_bytes():
        content += chunk
        if len(content) > MAX_ANSWER:
            raise RouterError(502, "The answer is too large.")
    return bytes(content)


def _with_text(content: bytes, data: dict) -> bytes:
    """LocalRouter's OCR answers in `text`; the providers answer in pages."""
    pages = data.get("pages")
    if "text" in data or not isinstance(pages, list):
        return content
    found = [page.get("markdown") for page in pages if isinstance(page, dict)]
    return json.dumps({**data, "text": "\n\n".join(text for text in found if isinstance(text, str))}).encode()


class Media:
    def __init__(self, load_sources: Callable[[], list[Source]], http: httpx.AsyncClient, settings: SettingsDb,
                 auth: Auth, log: SessionLog | None = None, accounts: Accounts | None = None) -> None:
        self._load_sources = load_sources
        self._http = http
        self._accounts = accounts or Accounts()
        self._settings = settings
        self._auth = auth
        self._log = log
        self._catalog = MediaCatalog(http)
        self._resting: dict[Place, float] = {}  # until when
        self._failed: dict[Place, float] = {}  # when it last failed
        self._answered: dict[str, MediaRoute] = {}
        self._last: dict[str, dict] = {}
        self._warming: asyncio.Future | None = None

    def start(self) -> None:
        """Loads every list now, so the first page does not wait for them."""
        self._warming = asyncio.gather(*map(self.view, KINDS.values()), return_exceptions=True)

    async def stop(self) -> None:
        if self._warming:
            self._warming.cancel()
            await asyncio.gather(self._warming, return_exceptions=True)
        await self._catalog.stop()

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

    # ----- Choosing ---------------------------------------------------

    def _saved(self, kind: Kind) -> tuple[str, str] | None:
        saved = parse_json(self._settings.get(f"media.{kind.id}") or "null")
        return tuple(saved) if isinstance(saved, list) and len(saved) == 2 else None

    async def _known(self, kind: Kind,
                     stale: bool = False) -> tuple[list[Source], list[MediaRoute], tuple[str, str] | None]:
        sources, saved = await asyncio.gather(asyncio.to_thread(self._load_sources),
                                              asyncio.to_thread(self._saved, kind))
        return sources, await self._catalog.routes(kind, sources, stale), saved

    async def options(self, kind: Kind) -> list[MediaRoute]:
        return (await self._known(kind, stale=True))[1]

    async def choose(self, kind: Kind, model: tuple[str, str] | None) -> None:
        name = f"media.{kind.id}"
        if model is None:
            await asyncio.to_thread(self._settings.delete, name)
            return
        if all((route.router, route.model_id) != model for route in await self.options(kind)):
            raise RouterError(400, "This model is not available for this kind.")
        await asyncio.to_thread(self._settings.set, name, json.dumps(model))

    def _line_up(self, kind: Kind, routes: list[MediaRoute], saved: tuple[str, str] | None) -> list[MediaRoute]:
        """The chosen model, the one that answered last, then the free ones, the latest failures last."""
        chosen = next((route for route in routes if (route.router, route.model_id) == saved), None)
        if kind.one_model:
            return [chosen] if chosen else []
        usable = [route for route in routes if route.free or route == chosen]
        return sorted(usable, key=lambda route: (route != chosen, route != self._answered.get(kind.id),
                                                 self._failed.get((kind.id, route), 0.0)))

    def _rests_until(self, kind: Kind, route: MediaRoute) -> float | None:
        until = self._resting.get((kind.id, route), 0.0)
        return until if until > time.time() else None

    async def view(self, kind: Kind) -> dict:
        _, routes, saved = await self._known(kind, stale=True)
        line = self._line_up(kind, routes, saved)
        awake = [route for route in line if self._rests_until(kind, route) is None]
        chosen_gone = saved is not None and all((route.router, route.model_id) != saved for route in routes)
        state = ("ready" if awake else "resting" if line else "missing" if chosen_gone
                 else "choose" if routes else "none")
        current = (awake or line or [None])[0]
        return {"id": kind.id, "label": kind.label, "model": kind.public_id, "path": kind.path, "state": state,
                "one_model": kind.one_model, "options": len(routes), "free": sum(route.free for route in routes),
                "chosen": saved and {"router": saved[0], "model_id": saved[1]},
                "current": current and {"router": current.router, "model_id": current.model_id},
                "resting_until": None if awake or not line else min(self._rests_until(kind, route) or 0
                                                                    for route in line),
                "last": self._last.get(kind.id)}

    async def listing(self, wanted: str) -> list[dict]:
        """Rows of /v1/models?kind=: one kind by its ID, or `all`."""
        kinds = list(KINDS.values()) if wanted == "all" else [KINDS[wanted]] if wanted in KINDS else []
        if not kinds:
            raise RouterError(400, f"kind must be all or one of {', '.join(KINDS)}.", final=True)
        views = await asyncio.gather(*map(self.view, kinds))
        return [{"type": "model", "object": "model", "created": 0, "owned_by": "freerouter", "id": view["model"],
                 "display_name": view["label"], "available": view["state"] == "ready", "kind": view["id"]}
                for view in views]

    # ----- Answering --------------------------------------------------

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
        sources, routes, saved = await self._known(kind)
        by_name = {source.name: source for source in sources}
        line = self._line_up(kind, routes, saved)
        if not line:
            raise RouterError(503, f"Choose a model for {kind.label} on FreeRouter's Media page first."
                              if routes else f"No connected provider offers {kind.label}.", final=True)
        ready = line if testing else [route for route in line if self._rests_until(kind, route) is None]
        if not ready:
            soonest = min(line, key=lambda route: self._resting[kind.id, route])
            raise rate_error(soonest.router, self._resting[kind.id, soonest])
        for route in ready[:MAX_ATTEMPTS]:
            started = time.monotonic()
            trace.attempt(RouteKey(route.router, route.model_id, route.router))
            try:
                source = by_name[route.router]
                response = await self._accounts.call(
                    source, f"{kind.id}/{route.model_id}", lambda key: self._ask(kind, source, key, route, body))
            except RouterError as error:
                late = getattr(error, "late", False)
                trace.attempt_ended(outcome_of(error, late))
                self._failure(kind, route, error, started)
                failure = error
                if late and kind.id == "video":  # another long wait would outlast the app
                    break
                continue
            trace.attempt_ended("answered")
            self._success(kind, route, started)
            return response
        raise failure

    def wake(self, provider: str) -> None:
        """A new account of the provider may answer where the others are limited."""
        self._resting = {place: until for place, until in self._resting.items() if place[1].router != provider}

    def _note(self, kind: Kind, route: MediaRoute, started: float, message: str | None) -> None:
        self._last[kind.id] = {"at": time.time(), "ok": message is None, "router": route.router,
                               "model_id": route.model_id, "ms": elapsed_ms(started), "message": message}

    def _success(self, kind: Kind, route: MediaRoute, started: float) -> None:
        self._answered[kind.id] = route
        self._resting.pop((kind.id, route), None)
        self._failed.pop((kind.id, route), None)
        self._note(kind, route, started, None)

    def _failure(self, kind: Kind, route: MediaRoute, error: RouterError, started: float) -> None:
        self._failed[kind.id, route] = time.time()
        if error.status not in REQUEST_FAULT:
            self._resting[kind.id, route] = getattr(error, "cooldown_until", time.time() + REST)
        self._note(kind, route, started, error.message)

    async def _ask(self, kind: Kind, source: Source, key: str, route: MediaRoute, body: Body) -> Response:
        if kind.id == "search":
            body = Body(search.request(body.fields, route.router))
        model = None if route.model_id == AUTO and not kind.names_auto else route.model_id
        try:
            async with asyncio.timeout(kind.timeout):
                async with self._http.stream(
                        "POST", f"{_base_url(source.url)}{kind.path}", **body.request(model),
                        headers={"authorization": f"Bearer {key}"}, timeout=kind.timeout) as response:
                    if response.status_code != 200:
                        raise self._refusal(route, response, parse_json(await read_limited(response)))
                    return self._reply(kind, route, response, await _read_answer(response))
        except (TimeoutError, httpx.TimeoutException):
            error = RouterError(504, f"The {route.router} route did not finish within {kind.timeout:.0f} seconds.")
            error.late = True  # type: ignore[attr-defined]
            raise error from None
        except httpx.HTTPError as error:
            raise RouterError(502, f"The {route.router} connection failed ({type(error).__name__}).") from None
        except (ValueError, TypeError, RecursionError):
            raise RouterError(400, "The request could not be encoded.", final=True) from None

    @staticmethod
    def _refusal(route: MediaRoute, response: httpx.Response, data: object) -> RouterError:
        status = response.status_code
        if is_exhaustion(status, data):
            return rate_error(route.router, cooldown_until(response.headers, data, time.time()))
        # The provider's own words can quote the request, and this message is logged.
        said = (f"could not serve the request (HTTP {status}). Check its keys and its request log."
                if status >= 500 else f"refused the request (HTTP {status}).")
        refusal = RouterError(status if status in REQUEST_FAULT else 502, f"The {route.router} route {said}")
        refusal.key_refused = status in (401, 403)  # type: ignore[attr-defined]
        return refusal

    @staticmethod
    def _reply(kind: Kind, route: MediaRoute, response: httpx.Response, content: bytes) -> Response:
        media_type = response.headers.get("content-type", "application/octet-stream")
        plain = media_type.split(";")[0].strip().lower()
        if plain == "application/json":
            data: Any = parse_json(content)
            if not isinstance(data, dict) or data.get("error"):
                raise RouterError(502, f"The {route.router} route sent an unusable answer.")
            if kind.id == "ocr":
                content = _with_text(content, data)
            elif kind.id == "search":
                content = search.answer(data, route.router)
        elif not content or plain == "text/html":
            raise RouterError(502, f"The {route.router} route sent an unusable answer.")
        return Response(content, headers={"content-type": media_type, "cache-control": "no-store",
                                          "x-freerouter-provider": route.router})
