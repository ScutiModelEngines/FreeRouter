"""Finds the route that answers a turn: failover, a second route next to a slow one, and the total time limit."""
from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import TYPE_CHECKING

import anyio
import httpx

from ..errors import RouterError
from ..gateway import Gateway, timed_out
from .live import LiveRoutes
from .lost_call import refuse_lost_call, tool_schemas
from ..registry import TIERS, Registry, RouteEvidence
from .record import SUPERSEDED, elapsed_ms, outcome_of
from ..streaming import without_stalls

if TYPE_CHECKING:
    from .relay import Turn

START_LIMIT = 120.0  # seconds all attempts together may take to start an answer
MIN_START = 5.0  # no new attempt with less than this left
STALL_LIMIT = 60.0  # seconds a started answer may stay silent

log = logging.getLogger("uvicorn.error")
Started = tuple[httpx.Response, AsyncIterator[dict], float]  # with the ms to its first chunk


def log_failure(error: RouterError) -> None:
    log.warning("%s %s", error.status, " ".join(error.message.split())[:300])


@dataclass
class Run:
    evidence: RouteEvidence
    started: float
    task: asyncio.Task[Started]

    @property
    def answered(self) -> bool:
        return self.task.done() and not self.task.cancelled() and self.task.exception() is None

    async def stop(self) -> None:
        self.task.cancel()  # no effect on an ended call
        await asyncio.wait({self.task})
        if self.answered:
            response, chunks, _ = self.task.result()
            await chunks.aclose()
            await response.aclose()


class RouteRace:
    def __init__(self, registry: Registry, gateway: Gateway, live: LiveRoutes) -> None:
        self._registry = registry
        self._gateway = gateway
        self._live = live

    async def open(self, turn: Turn) -> httpx.Response:
        """Open the first route that answers; a limit or connection failure moves on to the next live route.
        So does a tool call that arrives as text, unless it comes from the last route.
        When none is left, the best route that was only too slow is asked once more, with all the time left.
        When every route rejected a request with images, the routes are tried once more without them."""
        deadline = time.monotonic() + START_LIMIT
        remaining = list(turn.candidates)
        running: list[Run] = []
        slow: RouteEvidence | None = None
        waited = False
        images = True
        only_rejections = True
        images_rejected = False
        failure: RouterError | None = None
        won = False
        try:
            while True:
                if not running:
                    if deadline - time.monotonic() < MIN_START:
                        reason = f" Last failure: {failure.message}" if failure else ""
                        raise RouterError(503, f"No FreeModels route started to answer in {START_LIMIT:.0f} s.{reason}")
                    running.append(self._begin(turn, remaining, images, deadline))
                run = await self._first_ended(running, self._hedge_wait(turn, running, remaining, deadline))
                if run is None:
                    running.append(self._begin(turn, remaining, images, deadline))
                    continue
                running.remove(run)
                evidence = run.evidence
                try:
                    response, turn.chunks, turn.first_ms = run.task.result()
                except RouterError as error:
                    failure = error
                else:
                    won = True
                    turn.evidence, turn.started = evidence, run.started
                    self._live.note(turn.scope, evidence.key)  # a second route may have been noted after it
                    return await self._gateway.learn_window(evidence, turn.window, response)
                rejected = getattr(failure, "route_rejected", False)
                context = getattr(failure, "context_limit", False)
                image_rejection = turn.images and images and rejected and not context
                only_rejections = only_rejections and rejected
                images_rejected = images_rejected or image_rejection
                if getattr(failure, "too_slow", False):
                    slow = slow or evidence
                turn.trace.attempt_ended(outcome_of(failure, timed_out(failure)), evidence.key)
                if not getattr(failure, "cut_short", False):
                    await self._gateway.record_failure(evidence.key, failure, run.started,
                                                       rest_rejected=not image_rejection)
                if context and turn.window:
                    await self._gateway.note_window(evidence.key, turn.window, fits=False)
                if not turn.tiers or (failure.status in (400, 404, 413) and not rejected):
                    raise failure
                if remaining:
                    # The failure may have cooled routes that share its upstream: drop them.
                    live = {item.key for item in await self._registry.eligible(*turn.tiers)}
                    remaining = [item for item in remaining if item.key in live]
                if not remaining and not running:
                    if slow and not waited:
                        waited = True
                        remaining = [slow]
                    elif images and images_rejected and only_rejections:
                        images = False
                        remaining = list(turn.candidates)
                    elif not getattr(failure, "cut_short", False):
                        raise failure
                log_failure(failure)
        finally:
            with anyio.CancelScope(shield=True):
                for run in running[0 if won else 1:]:  # without a winner the first one is what the app gave up on
                    turn.trace.attempt_ended(SUPERSEDED, run.evidence.key)
                for run in running:
                    await run.stop()

    def _begin(self, turn: Turn, remaining: list[RouteEvidence], images: bool, deadline: float) -> Run:
        evidence = remaining.pop(0)
        turn.trace.attempt(evidence.key)
        self._registry.use.note_pick(evidence.key)
        self._live.note(turn.scope, evidence.key)
        payload = turn.payload(evidence, images)
        task = asyncio.create_task(self._ask(turn, evidence, payload, deadline, last=not remaining))
        return Run(evidence, time.monotonic(), task)

    async def _ask(self, turn: Turn, evidence: RouteEvidence, payload: dict, deadline: float, last: bool) -> Started:
        router = evidence.key.router
        started = time.monotonic()
        own = self._gateway.attempt_limit(evidence.key)
        left = deadline - started
        limit = left if last else min(own, left)
        try:
            async with asyncio.timeout(limit):
                response, chunks = await self._gateway.open_answer(evidence, payload, turn.scope)
        except TimeoutError:
            error = RouterError(502, f"The {router} route did not answer in {int(limit)} s.")
            error.too_slow = True  # type: ignore[attr-defined]
            error.cut_short = limit < own  # type: ignore[attr-defined]  # the total limit ended it, not the route's
            raise error from None
        first_ms = elapsed_ms(started)
        chunks = without_stalls(chunks, STALL_LIMIT)
        if not last and (schemas := tool_schemas(payload)):  # outside the limit: the answer has started
            chunks = await refuse_lost_call(router, response, chunks, schemas)
        return response, chunks, first_ms

    def _hedge_wait(self, turn: Turn, running: list[Run], remaining: list[RouteEvidence],
                    deadline: float) -> float | None:
        """Seconds until a second route is asked too; None when it is not."""
        run = running[0]
        if len(running) > 1 or not remaining or run.evidence.key == turn.pinned:
            return None
        if turn.tiers[:1] == TIERS[-1:] and remaining[0].tier != run.evidence.tier:
            return None  # the lower tier only follows a failure, it never races the top one
        if remaining[0].paid:
            return None  # it only follows a failure: a race would cost money
        at = run.started + self._gateway.hedge_delay(run.evidence.key)
        return max(0.0, at - time.monotonic()) if deadline - at >= MIN_START else None

    @staticmethod
    async def _first_ended(running: list[Run], wait: float | None) -> Run | None:
        """An ended run, one with an answer first; None when `wait` is over."""
        await asyncio.wait({run.task for run in running}, timeout=wait, return_when=asyncio.FIRST_COMPLETED)
        ended = [run for run in running if run.task.done()]
        return next((run for run in ended if run.answered), ended[0] if ended else None)
