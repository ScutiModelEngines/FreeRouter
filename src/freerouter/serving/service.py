"""The /v1 routes apps call: answers in three API formats, token counts, the model list and the live route."""
from __future__ import annotations

import asyncio
from collections.abc import Callable

import anyio
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Route

from ..auth import Auth
from ..choices import AUTO, choice_of_public, public_id
from ..errors import RouterError
from ..gateway import Gateway
from .auto import AutoTier
from .live import LiveRoutes
from ..media import Media
from ..openai import ChatWire, ResponsesWire
from ..pinned import PinnedModels
from .pins import PinStore
from ..registry import Registry
from .record import RecordedStream, Trace
from ..sessionlog import SessionLog
from .planner import TurnPlanner
from .relay import Relay, Turn
from .request_facts import estimate_tokens
from ..streaming import Opening
from ..views import choices
from ..web_request import NO_STORE, SESSION_ID, read_json, session_id
from .wire import AnthropicWire, Wire


def _scope(client: dict, session: str) -> str:
    """Pins and live routes are kept per client key; without a session ID they are in the empty scope."""
    return f"{client['id']}:{session}" if session else ""


class Serving:
    def __init__(self, registry: Registry, gateway: Gateway, pins: PinStore, live: LiveRoutes,
                 pinned: PinnedModels, auth: Auth, ping_interval: float = 15,
                 log: SessionLog | None = None, media: Media | None = None) -> None:
        self._log = log
        self._media = media
        self._registry = registry
        self._live = live
        self._pinned = pinned
        self._auth = auth
        self._planner = TurnPlanner(registry, pins, live)
        self._relay = Relay(registry, gateway, pins, live, max(float(ping_interval), 0.01))
        self._auto = AutoTier(self._planner, self._relay)

    def routes(self) -> list[Route]:
        return [Route("/v1/messages", self.messages, methods=["POST"]),
                Route("/v1/messages/count_tokens", self.count_tokens, methods=["POST"]),
                Route("/v1/chat/completions", self.chat, methods=["POST"]),
                Route("/v1/responses", self.responses, methods=["POST"]),
                Route("/v1/models", self.models),
                Route("/v1/route", self.route_of)]

    async def count_tokens(self, request: Request) -> Response:
        await self._auth.require_client(request)
        body = await read_json(request)
        if not isinstance(body, dict) or choice_of_public(body.get("model")) is None:
            raise RouterError(400, "Unknown FreeModels selection.", final=True)
        return JSONResponse({"input_tokens": estimate_tokens(body)})

    async def models(self, request: Request) -> Response:
        await self._auth.require_client(request)
        # Only on request: apps offer every row of the plain list as a chat model.
        if self._media and (kind := request.query_params.get("kind", "chat")) != "chat":
            return JSONResponse({"object": "list", "data": await self._media.listing(kind)})
        rows = (await choices(self._registry, self._pinned))["models"]
        return JSONResponse({"object": "list", "data": [{"type": "model", "object": "model", "created": 0, "owned_by": "freerouter", "id": row["id"], "display_name": row["label"], "available": row["available"],
                                       "tier": row["tier"], "group": row["group"], "pinned": row["pinned"]}
                                      for row in rows]})

    async def route_of(self, request: Request) -> Response:
        """The source and model last used by one Claude Code session (`?session=`), for the CLI band."""
        client = await self._auth.require_client(request)
        session = request.query_params.get("session", "")
        scope = _scope(client, session if SESSION_ID.fullmatch(session) else "")
        return JSONResponse(self._live.view(scope), headers=NO_STORE)

    async def messages(self, request: Request) -> Response:
        return await self._answer(request, AnthropicWire)

    async def chat(self, request: Request) -> Response:
        return await self._answer(request, ChatWire)

    async def responses(self, request: Request) -> Response:
        return await self._answer(request, ResponsesWire)

    async def _answer(self, request: Request, wire_type: Callable[[object], Wire]) -> Response:
        try:
            client = await self._auth.require_client(request)
            session = session_id(request)
            trace = Trace(self._log, str(client["id"]), session)
            return await self.routed(request, wire_type, trace, _scope(client, session))
        except RouterError as error:
            error.openai = wire_type is not AnthropicWire
            raise

    async def routed(self, request: Request, wire_type: Callable[[object], Wire], trace: Trace,
                     scope: str) -> Response:
        """Answer a request whose sender is already checked."""
        streaming = False
        try:
            try:
                body = await read_json(request)
            except RouterError as error:
                error.final = True
                raise
            if wire_type is not AnthropicWire and isinstance(body, dict):
                trace.body({"model": body.get("model")})  # all that is recorded of a request that cannot be translated
            wire = wire_type(body)
            body = wire.request
            if isinstance(body, dict) and choice_of_public(body.get("model")) == AUTO:
                body = {**body, "model": public_id(await self._auto.choice(body, scope))}
            trace.body(body)
            turn = await self._planner.turn(body, scope, trace, wire)
            if body.get("stream") is True:
                response = await self._stream(turn)
                streaming = True  # the stream records the turn when it ends
                return response
            response = await self._whole(request, turn)
            trace.status = response.status_code
            return response
        except BaseException as error:
            trace.failed(error)
            raise
        finally:
            if not streaming:
                trace.finish()

    async def _stream(self, turn: Turn) -> Response:
        translator = turn.translator()
        opening = Opening(self._relay.open_message(turn))
        try:
            if await opening.wait(self._relay.ping_interval):
                opening.response()  # raises a failure that arrived before streaming started
            return RecordedStream(self._relay.frames(turn, translator, opening), opening, turn.trace)
        except BaseException:
            with anyio.CancelScope(shield=True):
                await opening.close()
            raise

    async def _whole(self, request: Request, turn: Turn) -> Response:
        work = asyncio.create_task(self._relay.collect(turn))
        # The request body is consumed, so the next ASGI receive is a disconnect.
        disconnect = asyncio.create_task(request.receive())
        try:
            done, _ = await asyncio.wait((work, disconnect), return_when=asyncio.FIRST_COMPLETED)
            return work.result() if work in done else Response(status_code=499)
        finally:
            with anyio.CancelScope(shield=True):
                work.cancel()
                disconnect.cancel()
                await asyncio.gather(work, disconnect, return_exceptions=True)
