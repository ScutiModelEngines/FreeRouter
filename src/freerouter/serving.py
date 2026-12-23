"""The /v1 routes apps call: answers in three API formats, token counts, the model list and the live route."""
from __future__ import annotations

import asyncio
from collections.abc import Callable
from typing import Any

import anyio
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Route

from .auth import Auth
from .choices import choice_label, choice_of_public
from .errors import RouterError
from .gateway import Gateway
from .live import LiveRoutes
from .media import Media
from .openai import ChatWire, ResponsesWire
from .pinned import PinnedModels
from .pins import PinStore
from .protocol import to_chat, trailing_tool_results
from .registry import TIERS, Registry, RouteEvidence, RouteKey
from .serving_record import RecordedStream, Trace
from .sessionlog import SessionLog
from .serving_stream import Relay, Turn
from .streaming import Opening
from .views import choices
from .web_request import SESSION_ID, read_json, session_id
from .wire import AnthropicWire, Wire

FAILOVER_ROUTES = 16  # routes tried per request before the error reaches the client; limits fail fast, timeouts take 10-30 s
# Verified-free assignments moved from ClaudeBridge renew themselves; assumed-free ones (and ones whose price is no longer verified) do not.
EXPIRED_HINT = (" Some tier assignments have expired;"
                " give those routes a tier again on FreeRouter's Models page.")


def _scope(client: dict, session: str) -> str:
    """Pins and live routes are kept per client key; without a session ID they are in the empty scope."""
    return f"{client['id']}:{session}" if session else ""


def _estimate_tokens(body: dict) -> int:
    """A rough prompt size: four characters a token, plus a flat amount for each image or document."""
    chars = 0
    media = 0

    def visit(value: Any) -> None:
        nonlocal chars, media
        if isinstance(value, str):
            chars += len(value)
        elif isinstance(value, list):
            for item in value:
                visit(item)
        elif isinstance(value, dict):
            kind = value.get("type")
            if kind == "image":
                media += 1000
            elif kind == "document":
                media += 2000
            else:
                for item in value.values():
                    visit(item)

    visit(body.get("system"))
    visit(body.get("messages"))
    visit(body.get("tools"))
    return max(1, chars // 4 + media)


def _tool_ids(body: dict) -> list[str]:
    ids: list[str] = []
    seen: set[str] = set()
    messages = body.get("messages")
    if not isinstance(messages, list):
        return ids
    for message in messages:
        if not isinstance(message, dict):
            continue
        content = message.get("content")
        if not isinstance(content, list):
            continue
        for block in content:
            if not isinstance(block, dict):
                continue
            kind = block.get("type")
            value = block.get("id") if kind == "tool_use" else block.get("tool_use_id") if kind == "tool_result" else None
            if isinstance(value, str) and value and value not in seen:
                seen.add(value)
                ids.append(value)
    return ids


def _has_images(body: dict) -> bool:
    """An image in a user message or in one of its tool results."""
    def found(content: Any) -> bool:
        return isinstance(content, list) and any(
            isinstance(block, dict) and (block.get("type") == "image"
                                         or block.get("type") == "tool_result" and found(block.get("content")))
            for block in content)

    messages = body.get("messages")
    return isinstance(messages, list) and any(
        isinstance(message, dict) and message.get("role") == "user" and found(message.get("content"))
        for message in messages)


def _builder(body: dict, mapping: dict[str, str]) -> Callable[..., dict]:
    def build(item: RouteEvidence, images: bool = True) -> dict:
        try:
            return to_chat(body, model_id=item.key.model_id, upstream_tool_ids=mapping, images=images)
        except RouterError:
            raise RouterError(400, "The FreeModels request contains unsupported or malformed messages or tools.",
                              final=True) from None

    return build


class Serving:
    def __init__(self, registry: Registry, gateway: Gateway, pins: PinStore, live: LiveRoutes,
                 pinned: PinnedModels, auth: Auth, ping_interval: float = 15,
                 log: SessionLog | None = None, media: Media | None = None) -> None:
        self._log = log
        self._media = media
        self._registry = registry
        self._pins = pins
        self._live = live
        self._pinned = pinned
        self._auth = auth
        self._relay = Relay(registry, gateway, pins, live, max(float(ping_interval), 0.01))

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
        return JSONResponse({"input_tokens": _estimate_tokens(body)})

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
        return JSONResponse(self._live.view(scope), headers={"cache-control": "no-store"})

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
            trace.body(body)
            turn = await self._turn(body, scope, trace, wire)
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

    async def _turn(self, body: object, scope: str, trace: Trace, wire: Wire) -> Turn:
        """Check the request and line up the routes to try."""
        if not isinstance(body, dict):
            raise RouterError(400, "The request body must be a JSON object.", final=True)
        tier = choice_of_public(body.get("model"))
        if tier is None:
            raise RouterError(400, "Unknown FreeModels selection.", final=True)
        trailing: list[str] = []
        messages = body.get("messages")
        try:
            if isinstance(messages, list):
                for message in reversed(messages):
                    if not isinstance(message, dict) or message.get("role") != "user":
                        break
                    trailing.extend(trailing_tool_results({"messages": [message]}))
        except RouterError:
            raise RouterError(400, "Malformed tool result.", final=True) from None
        needed = _tool_ids(body)
        records = await self._pins.get_many(scope, needed)  # an ID without a pin goes upstream unchanged
        pinned_to = None
        pinned = [item_id for item_id in trailing if item_id in records]
        if pinned:
            pin = records[pinned[0]]
            route = RouteKey(**pin["route"])
            fingerprint = pin["connection_fingerprint"]
            if any(records[item_id]["route"] != pin["route"]
                   or records[item_id]["connection_fingerprint"] != fingerprint for item_id in pinned[1:]):
                raise RouterError(400, "The tool results belong to different pinned routes.", final=True)
            pinned_to = (route, fingerprint)
        prefer = self._live.answered_route(scope, body["model"])  # one steady route per session and tier
        eligible = await self._registry.eligible(tier, prefer=prefer)
        # A smart tier with nothing left to try moves up: the routes of the tiers above it follow its own.
        tiers = (tier,)
        if tier in TIERS:
            tiers = TIERS[TIERS.index(tier):]
            for higher in tiers[1:]:
                eligible.extend(await self._registry.eligible(higher, prefer=prefer))
        # Routes known to have rejected a prompt this size go last, so a big request meets a larger window first.
        size = _estimate_tokens(body)
        try:
            limits = await self._registry.window_limits()
        except Exception:
            limits = {}
        eligible.sort(key=lambda item: limits.get(self._registry._window_name(item.key), size + 1) <= size)
        # The pinned route goes first; when it is cooled or no longer eligible the turn moves to the next route.
        if pinned_to is not None:
            eligible.sort(key=lambda item: not (item.key == pinned_to[0]
                                                and item.connection_fingerprint == pinned_to[1]))
        if not eligible:
            message = f"The {choice_label(tier)} FreeModels tier is unavailable; no eligible route was found."
            if any(row["assignment_expired"] for row in await self._registry.list_candidates(cached=True)):
                message += EXPIRED_HINT
            raise RouterError(503, message, final=True)
        candidates = eligible[:FAILOVER_ROUTES]
        build = _builder(body, {item_id: record["upstream_tool_id"] for item_id, record in records.items()})
        first_payload = build(candidates[0])
        return Turn(body["model"], scope, candidates, build, first_payload, tiers, size, _has_images(body), trace,
                    wire)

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
