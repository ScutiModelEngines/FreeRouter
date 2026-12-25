"""Collects what one answer request did and hands the record store exactly one TurnRecord."""
from __future__ import annotations

import time

from starlette.requests import ClientDisconnect

from .errors import RouterError
from .protocol import ChatStream
from .registry import RouteKey
from .sessionlog import Attempt, SessionLog, TurnRecord
from .streaming import FrameStream, Opening

CLIENT_LEFT = 499
SUPERSEDED = "superseded"  # another route asked at the same time answered first; not a failure


def elapsed_ms(started: float) -> float:
    return max(0.0, (time.monotonic() - started) * 1000.0)


def _storable(text: str) -> str:
    """A lone surrogate cannot go into the database and would drop the whole record."""
    return text.encode("utf-8", "replace").decode("utf-8")


def outcome_of(error: Exception, timed_out: bool) -> str:
    if timed_out:
        return "timeout"
    if getattr(error, "cooldown_until", None) is not None:
        return "rate_limited"
    if getattr(error, "route_rejected", False) or getattr(error, "status", None) in (400, 401, 403, 404, 413):
        return "rejected"
    return "error"


class Trace:
    def __init__(self, log: SessionLog | None, client_id: str, session_id: str, kept: bool = True) -> None:
        self._log = log
        self._kept = kept
        self._client_id = client_id
        self._session_id = session_id
        self._at = time.time()
        self._started = time.monotonic()
        self._attempts: list[Attempt] = []
        self._open: dict[RouteKey, float] = {}  # two while a second route is asked next to a slow one
        self._done = False
        self.public_model = ""
        self.request: dict | None = None
        self.translator: ChatStream | None = None
        self.reported_model: str | None = None
        self.first_ms: float | None = None
        self.status = CLIENT_LEFT  # what an unfinished request is recorded as
        self.error: str | None = None

    def body(self, body: object) -> None:
        if isinstance(body, dict):
            self.request = body
            model = body.get("model")
            self.public_model = _storable(model) if isinstance(model, str) else ""

    @property
    def route(self) -> RouteKey | None:
        """The route being tried or answering now."""
        return next(iter(self._open), None)

    @property
    def ended(self) -> tuple[Attempt, ...]:
        """The routes that failed before `route`."""
        return tuple(item for item in self._attempts if item.outcome != SUPERSEDED)

    def attempt(self, route: RouteKey) -> None:
        self._open[route] = time.monotonic()
        self.reported_model = None

    def attempt_ended(self, outcome: str, route: RouteKey | None = None) -> None:
        """`route` is needed only while two are open."""
        route = route or self.route
        if route not in self._open:
            return
        started = self._open.pop(route)
        self._attempts.append(Attempt(route.router, route.model_id, route.upstream_id, outcome, elapsed_ms(started)))

    def chunk(self, chunk: dict) -> None:
        if self.first_ms is None:
            self.first_ms = elapsed_ms(self._started)
        model = chunk.get("model")
        if isinstance(model, str) and model:
            self.reported_model = _storable(model)

    def failed(self, error: BaseException) -> None:
        """The request ends with `error`."""
        if isinstance(error, RouterError):
            self.status, self.error = error.status, error.message
        elif isinstance(error, Exception) and not isinstance(error, ClientDisconnect):
            self.status, self.error = 500, type(error).__name__
        else:  # cancelled or disconnected
            self.status = CLIENT_LEFT

    def finish(self) -> None:
        """Record once; later calls do nothing. Nothing handed over is changed afterwards."""
        if self._done:
            return
        self._done = True
        # Still open: the request was abandoned, or the client left right after a whole answer.
        self.attempt_ended("answered" if self.status == 200 else "error")
        if self._log is None:
            return
        self._log.record(TurnRecord(
            self._client_id, self._session_id, self._at, self.public_model, self.request, self._answer(),
            self.status, self.error, self._attempts, self.reported_model, self.first_ms, elapsed_ms(self._started),
            self._kept))

    def _answer(self) -> dict | None:
        translator = self.translator
        if translator is None or not translator.message["content"]:
            return translator.message if translator and translator.message["stop_reason"] else None
        if translator._text is not None:  # a broken answer: its open text block is not joined yet
            translator.message["content"][translator._text_index]["text"] = "".join(translator._text)
        return translator.message


class RecordedStream(FrameStream):
    """Records the turn when the stream ends, however it ends, also when its frames never ran."""

    def __init__(self, frames, opening: Opening, trace: Trace) -> None:
        super().__init__(frames, opening)
        self._trace = trace

    async def __call__(self, scope, receive, send) -> None:
        try:
            await super().__call__(scope, receive, send)
        except BaseException as error:
            if self._trace.status != 200 and self._trace.error is None:  # a sent error outlives a disconnect
                self._trace.failed(error)
            raise
        finally:
            self._trace.finish()
