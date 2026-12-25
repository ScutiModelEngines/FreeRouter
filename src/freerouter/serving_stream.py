"""One accepted turn: find a route that answers, then translate its stream or collect its message."""
from __future__ import annotations

import asyncio
import logging
import secrets
import time
from collections.abc import AsyncIterator, Callable
from contextlib import aclosing
from dataclasses import dataclass

import anyio
import httpx
from starlette.responses import JSONResponse, Response

from .errors import RouterError
from .gateway import Gateway, timed_out
from .limits import cooldown_until, is_exhaustion, rate_error
from .live import LiveRoutes
from .lost_call import refuse_lost_call, tool_schemas
from .pins import PinStore
from .protocol import ChatStream
from .registry import Registry, RouteEvidence, RouteKey
from .serving_record import Trace, elapsed_ms, outcome_of
from .streaming import Opening, with_idle_ticks
from .wire import Wire

PIN_TTL = 24 * 3600.0
MIN_SPEED_SPAN_MS = 500  # shorter streams (an answer sent in whole parts) give no honest rate
MIN_RANKED_TOKENS = 100  # shorter answers are too noisy to rank a route by

log = logging.getLogger("uvicorn.error")


def tokens_per_second(message: dict, first_ms: float | None, total_ms: float) -> float | None:
    """Output tokens over the time from first to last chunk; None without usage or a long enough stream."""
    tokens = (message.get("usage") or {}).get("output_tokens") or 0
    if first_ms is None or tokens <= 0 or total_ms - first_ms < MIN_SPEED_SPAN_MS:
        return None
    return round(tokens * 1000 / (total_ms - first_ms), 1)


def log_failure(error: RouterError) -> None:
    log.warning("%s %s", error.status, " ".join(error.message.split())[:300])


def _log_success(message: dict) -> None:
    usage = message.get("usage") or {}
    log.info("%s in %s out %s", message.get("model"),
             usage.get("input_tokens", 0) + usage.get("cache_read_input_tokens", 0),
             usage.get("output_tokens", 0))


@dataclass
class Turn:
    """One request's routing state; `evidence` is the route being tried, then the one that answers."""

    public_model: str
    scope: str
    candidates: list[RouteEvidence]
    build: Callable[..., dict]  # the upstream payload for a route; images=False replaces them with a note
    first_payload: dict  # already built for candidates[0]
    tiers: tuple[str, ...]  # asked again which routes are still live after a failure
    window: int  # estimated prompt tokens
    images: bool  # the request holds images
    trace: Trace
    wire: Wire

    def __post_init__(self) -> None:
        self.started = 0.0  # when the current attempt began
        self.first_ms: float | None = None  # from there to the first chunk of its answer
        self.evidence = self.candidates[0]
        self.chunks: AsyncIterator[dict]  # the answer of `evidence`, set by Relay.open_message
        self.pending: list[tuple[str, str]] = []  # (public, upstream) tool ids not yet saved

    def translator(self) -> ChatStream:
        def new_tool_id(upstream_id: str) -> str:
            public_id = "toolu_fm_" + secrets.token_hex(12)
            self.pending.append((public_id, upstream_id))
            return public_id

        self.trace.translator = ChatStream(self.public_model, new_tool_id=new_tool_id)
        return self.trace.translator


class Relay:
    def __init__(self, registry: Registry, gateway: Gateway, pins: PinStore, live: LiveRoutes,
                 ping_interval: float) -> None:
        self._registry = registry
        self._gateway = gateway
        self._pins = pins
        self._live = live
        self.ping_interval = ping_interval

    async def open_message(self, turn: Turn) -> httpx.Response:
        """Open the first route that answers; a limit or connection failure moves on to the next live route.
        So does a tool call that arrives as text, unless it comes from the last route.
        When none is left, the best route that was only too slow is asked once more, without a limit.
        When every route rejected a request with images, the routes are tried once more without them."""
        remaining = list(turn.candidates)
        slow: RouteEvidence | None = None
        waited = False
        first = True
        images = True
        only_rejections = True
        images_rejected = False
        while remaining:
            evidence = remaining.pop(0)
            turn.evidence = evidence
            turn.started = time.monotonic()
            turn.first_ms = None
            turn.trace.attempt(evidence.key)
            self._registry.note_pick(evidence.key)
            self._live.note(turn.scope, evidence.key)
            try:
                payload = turn.first_payload if first else turn.build(evidence, images=images)
                work = self._gateway.open_answer(evidence, payload)
                if not remaining:  # the last route gets all the time it needs
                    response, turn.chunks = await work
                    turn.first_ms = elapsed_ms(turn.started)
                else:
                    limit = self._gateway.attempt_limit(evidence.key)
                    try:
                        response, turn.chunks = await asyncio.wait_for(work, limit)
                    except asyncio.TimeoutError:
                        slow = slow or evidence
                        raise RouterError(
                            502, f"The {evidence.key.router} route did not answer in {int(limit)} s.") from None
                    turn.first_ms = elapsed_ms(turn.started)
                    if schemas := tool_schemas(payload):  # outside the limit: the answer has started
                        turn.chunks = await refuse_lost_call(evidence.key.router, response, turn.chunks, schemas)
                return await self._gateway.learn_window(evidence, turn.window, response)
            except RouterError as error:
                rejected = getattr(error, "route_rejected", False)
                context = getattr(error, "context_limit", False)
                image_rejection = turn.images and images and rejected and not context
                only_rejections = only_rejections and rejected
                images_rejected = images_rejected or image_rejection
                turn.trace.attempt_ended(outcome_of(error, timed_out(error)))
                await self._gateway.record_failure(evidence.key, error, turn.started,
                                                   rest_rejected=not image_rejection)
                if context and turn.window:
                    await self._gateway.note_window(evidence.key, turn.window, fits=False)
                if not turn.tiers or (error.status in (400, 404, 413) and not rejected):
                    raise
                if remaining:
                    # The failure may have cooled routes that share its upstream: drop them.
                    live = {item.key for item in await self._registry.eligible(*turn.tiers)}
                    remaining = [item for item in remaining if item.key in live]
                if not remaining and slow and not waited:
                    waited = True
                    remaining = [slow]
                if not remaining:
                    if not (images and images_rejected and only_rejections):
                        raise
                    images = False
                    remaining = list(turn.candidates)
                log_failure(error)
                first = False
        raise RouterError(503, "No FreeModels route answered.")

    async def frames(self, turn: Turn, translator: ChatStream, opening: Opening) -> AsyncIterator[bytes]:
        message = {**translator.message, "content": []}
        translator._started = True  # ChatStream has no public start; avoids a duplicate message_start
        yield turn.wire.event({"type": "message_start", "message": message})
        while not await opening.wait(self.ping_interval):
            yield turn.wire.ping()
        try:
            upstream = opening.response()
        except RouterError as error:
            turn.trace.failed(error)
            log_failure(error)
            yield turn.wire.error(error)
            return
        evidence = turn.evidence
        route = evidence.key
        try:
            async with (aclosing(upstream), aclosing(turn.chunks) as chunks,
                        aclosing(with_idle_ticks(chunks, self.ping_interval)) as events):
                async for chunk in events:
                    if chunk is None:
                        yield turn.wire.ping()
                        continue
                    turn.trace.chunk(chunk)
                    try:
                        out = translator.feed(chunk)
                    except RouterError as error:
                        raise self._stream_error(route, error, chunk, upstream) from None
                    if turn.pending:
                        await self._save_pins(turn, evidence)
                    for event in out:
                        yield turn.wire.event(event)
            ending = translator.finish()
            turn.trace.status = 200  # the answer is whole, even if the client leaves before reading its end
            for event in ending:
                yield turn.wire.event(event)
        except (RouterError, httpx.HTTPError) as error:
            failure = await self._record_broken(turn, route, error)
            turn.trace.failed(failure)
            log_failure(failure)
            yield turn.wire.error(failure)
            return
        await self._record_answer(turn, route, translator.message)

    async def collect(self, turn: Turn) -> Response:
        translator = turn.translator()
        response = await self.open_message(turn)
        evidence = turn.evidence
        route = evidence.key
        try:
            try:
                async with aclosing(turn.chunks) as events:
                    async for chunk in events:
                        turn.trace.chunk(chunk)
                        try:
                            translator.feed(chunk)
                        except RouterError as error:
                            raise self._stream_error(route, error, chunk, response) from None
                translator.finish()
                result = translator.result()
            finally:
                with anyio.CancelScope(shield=True):
                    await response.aclose()
        except (RouterError, httpx.HTTPError) as error:
            raise await self._record_broken(turn, route, error) from None
        await self._save_pins(turn, evidence)
        await self._record_answer(turn, route, result)
        return JSONResponse(turn.wire.whole(result))

    async def _save_pins(self, turn: Turn, evidence: RouteEvidence) -> None:
        try:
            await self._pins.put(turn.scope, evidence, turn.pending, time.time() + PIN_TTL)
        except Exception:
            raise RouterError(503, "The tool call binding could not be saved.", final=True) from None
        turn.pending.clear()

    @staticmethod
    def _stream_error(route: RouteKey, error: RouterError, chunk: dict, response: httpx.Response) -> RouterError:
        if is_exhaustion(error.status, chunk):
            limit = rate_error(route.router, cooldown_until(response.headers, chunk, time.time()))
            limit.answered = response  # type: ignore[attr-defined]
            return limit
        return error

    async def _record_broken(self, turn: Turn, route: RouteKey, error: Exception) -> RouterError:
        """An answer that broke off: a limit rests the route, anything else counts against it."""
        failure = error if isinstance(error, RouterError) else RouterError(
            502, f"The {route.router} stream ended early.")
        slow = isinstance(error, httpx.TimeoutException)
        turn.trace.attempt_ended(outcome_of(failure, slow))
        if slow:
            await self._gateway.record_timeout(route, elapsed_ms(turn.started))
        elif getattr(failure, "cooldown_until", None) is not None:
            await self._gateway.record_failure(route, failure, None)
        else:
            await self._gateway.record_chat(route, False, turn.first_ms, elapsed_ms(turn.started))
        return failure

    async def _record_answer(self, turn: Turn, route: RouteKey, message: dict) -> None:
        total_ms = elapsed_ms(turn.started)
        turn.trace.attempt_ended("answered")
        turn.trace.status = 200
        speed = tokens_per_second(message, turn.first_ms, total_ms)
        tokens = (message.get("usage") or {}).get("output_tokens") or 0
        await self._gateway.record_chat(route, True, turn.first_ms, total_ms,
                                        speed if tokens >= MIN_RANKED_TOKENS else None)
        self._live.note(turn.scope, route, answered=True, speed=speed,
                        public_model=turn.public_model)
        _log_success(message)
