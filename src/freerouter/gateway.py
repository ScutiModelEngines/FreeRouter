"""One upstream chat call, and what its outcome teaches the registry."""
from __future__ import annotations

import asyncio
import hashlib
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from importlib.metadata import version
from typing import Any, TypeVar

import anyio
import httpx

from .accounts import Accounts
from .answer_start import started_answer
from .errors import RouterError
from .limits import ALLOWANCE_CODES, cooldown_until, error_code_strings, error_message, is_exhaustion, rate_error
from .registry import Registry, RouteEvidence, RouteKey, connection_fingerprint
from .registry.model import _base_url
from .sources import Source
from .streaming import parse_json, read_limited

TRANSIENT_COOLDOWN = 60.0  # seconds a route rests after a dropped connection
ATTEMPT_TIMEOUT = 30.0  # seconds a route may take to start its answer while other routes are left
MIN_ATTEMPT_TIMEOUT = 10.0  # floor of the timeout learned from a route's own first-token time
HEDGE_DELAY = 10.0  # seconds before a second route is asked next to one with no known first-token time
MIN_HEDGE_DELAY = 5.0
_USER_AGENT = f"freerouter/{version('freerouter')}"

T = TypeVar("T")


def _session_header(scope: str) -> dict[str, str]:
    """An opaque ID, so a provider that keeps a session on one model or account can do so."""
    return {"x-session-id": hashlib.sha256(scope.encode()).hexdigest()[:32]} if scope else {}


def timed_out(error: BaseException) -> bool:
    """True when a timeout raised the error; Python keeps the cause in __context__, also after `from None`."""
    return isinstance(error.__context__, (TimeoutError, httpx.TimeoutException))


class Gateway:
    def __init__(self, registry: Registry, load_sources: Callable[[], list[Source]],
                 http: httpx.AsyncClient, accounts: Accounts | None = None) -> None:
        self._registry = registry
        self._load_sources = load_sources  # blocking: always called through asyncio.to_thread
        self._http = http
        self._accounts = accounts or Accounts()

    def _find_source(self, name: str) -> Source | None:
        try:
            sources = self._load_sources()
        except Exception:
            return None
        return next((source for source in sources if source.name == name), None)

    async def open_chat(self, evidence: RouteEvidence, payload: dict[str, Any],
                        timeout: float | None = None) -> httpx.Response:
        async def opened(response: httpx.Response) -> httpx.Response:
            return response

        return await self._open(evidence, payload, timeout, opened)

    async def open_answer(self, evidence: RouteEvidence,
                          payload: dict[str, Any], scope: str = "") -> tuple[httpx.Response, AsyncIterator[dict]]:
        """Like open_chat, but a limit inside a 200 answer also moves on to the next account."""
        async def started(response: httpx.Response) -> tuple[httpx.Response, AsyncIterator[dict]]:
            return response, await started_answer(evidence.key.router, response)

        return await self._open(evidence, payload, None, started, scope)

    async def _open(self, evidence: RouteEvidence, payload: dict[str, Any], timeout: float | None,
                    check: Callable[[httpx.Response], Awaitable[T]], scope: str = "") -> T:
        route = evidence.key
        label = route.router
        source = await asyncio.to_thread(self._find_source, route.router)
        if source is None:
            raise RouterError(503, f"The {label} connection is not saved.", final=True)
        if (connection_fingerprint(source) != evidence.connection_fingerprint
                or evidence.free_verified_until <= time.time()):
            self._registry.catalog.invalidate()  # the cached catalog saw an older connection
            raise RouterError(409, f"The {label} connection no longer has current free-route verification.",
                              final=True)

        extra = _session_header(scope)

        async def send(key: str) -> T:
            response = await self._post(source, key, payload, timeout, extra)
            response.extensions["account"] = (source, key, route.model_id)  # for a limit in the middle of the answer
            return await check(response)

        return await self._accounts.call(source, route.model_id, send, scope=scope)

    async def _post(self, source: Source, key: str, payload: dict[str, Any],
                    timeout: float | None, extra: dict[str, str]) -> httpx.Response:
        label = source.name
        url = f"{_base_url(source.url)}/v1/chat/completions"
        headers = {"authorization": f"Bearer {key}", "accept": "text/event-stream",
                   "user-agent": _USER_AGENT, **extra}
        kwargs: dict[str, Any] = {"json": payload, "headers": headers}
        if timeout is not None:
            kwargs["timeout"] = httpx.Timeout(timeout)
        try:
            request = self._http.build_request("POST", url, **kwargs)
        except (ValueError, TypeError, RecursionError, httpx.InvalidURL):
            raise RouterError(400, "The FreeModels request could not be encoded.", final=True) from None
        try:
            response = await self._http.send(request, stream=True)
        except httpx.HTTPError as error:
            raise RouterError(502, f"The {label} connection did not answer ({type(error).__name__}).") from None
        if response.status_code == 200:
            return response
        try:
            if response.is_redirect or 300 <= response.status_code < 400:
                raise RouterError(502, f"The {label} connection redirects. Set the final URL.", final=True)
            data = parse_json(await read_limited(response))
            codes = error_code_strings(data)
            if response.status_code in (401, 403) and ALLOWANCE_CODES & set(codes):
                declined = RouterError(response.status_code,
                                       error_message(data) or f"The {label} free usage is used up.", final=True)
                declined.request_over_allowance = True  # type: ignore[attr-defined]
                declined.route_rejected = True  # type: ignore[attr-defined]
                raise declined
            if is_exhaustion(response.status_code, data):
                raise rate_error(label, cooldown_until(response.headers, data, time.time()))
            if response.status_code in (401, 403):
                refused = RouterError(response.status_code, f"The {label} connection refused the request.", final=True)
                refused.key_refused = True  # type: ignore[attr-defined]
                raise refused
            if 400 <= response.status_code < 500:
                if "context_length_exceeded" in error_code_strings(data):
                    too_long = RouterError(400, "prompt is too long: The selected FreeModels route rejected the context.",
                                           final=True)
                    # Another route may have a bigger window; only when none has does Claude Code see this and compact.
                    too_long.route_rejected = True  # type: ignore[attr-defined]
                    too_long.context_limit = True  # type: ignore[attr-defined]
                    raise too_long
                status = response.status_code if response.status_code in (400, 404, 413) else 400
                rejected = RouterError(status, f"The {label} route rejected the request (HTTP {response.status_code}).",
                                       final=True)
                rejected.route_rejected = True  # type: ignore[attr-defined]  # another route may accept it
                raise rejected
            raise RouterError(502, f"The {label} connection failed (HTTP {response.status_code}).")
        finally:
            with anyio.CancelScope(shield=True):
                await response.aclose()

    def attempt_limit(self, route: RouteKey) -> float:
        """Seconds a route may take to start while others wait: three times its usual first-token or answer time."""
        hint = self._registry.use.first_token_hint(route)
        if hint is None:
            return ATTEMPT_TIMEOUT
        return min(ATTEMPT_TIMEOUT, max(MIN_ATTEMPT_TIMEOUT, 3 * hint / 1000))

    def hedge_delay(self, route: RouteKey) -> float:
        """Seconds without an answer after which a second route is asked too: twice its usual first-token time."""
        hint = self._registry.use.first_token_hint(route)
        return HEDGE_DELAY if hint is None else max(MIN_HEDGE_DELAY, 2 * hint / 1000)

    async def record_failure(self, route: RouteKey, error: RouterError, started: float | None,
                             *, rest_rejected: bool = True) -> None:
        """A timeout is counted against the route. A limit or a dropped connection only rests the route for a while;
        failing the evidence would keep it out of every tier until a later probe passes. Refused credentials do fail it.
        `rest_rejected` is false for a request with images: rejecting those says nothing about the route."""
        elapsed = None if started is None else max(0.0, (time.monotonic() - started) * 1000.0)
        if elapsed is not None and timed_out(error):
            await self.record_timeout(route, elapsed)
        until = getattr(error, "cooldown_until", None)
        answered = getattr(error, "answered", None)
        if until is not None and answered is not None:  # it broke off, so only its account is known to be limited
            until = self._accounts.rest(*answered.extensions["account"], until)
            if until is None:
                return
        if until is not None:
            await self._apply_cooldown(route, until)
        elif error.status == 502 or (rest_rejected and getattr(error, "route_rejected", False)
                                     and not getattr(error, "context_limit", False)):
            await self._apply_cooldown(route, time.time() + TRANSIENT_COOLDOWN)
        elif error.status in (401, 403):
            await self.record_chat(route, False, None, elapsed)

    async def _apply_cooldown(self, route: RouteKey, until: float) -> None:
        try:
            await self._registry.records.cooldown(route, until=until)
        except (OSError, ValueError):
            pass

    async def record_chat(self, route: RouteKey, passed: bool, first_ms: float | None,
                          total_ms: float | None, speed: float | None = None) -> None:
        """Never fails the request it describes."""
        try:
            await self._registry.records.record_chat(route, passed=passed, first_ms=first_ms, total_ms=total_ms,
                                             speed=speed)
        except Exception:
            pass

    async def record_timeout(self, route: RouteKey, total_ms: float) -> None:
        try:
            await self._registry.records.record_timeout(route, total_ms)
        except Exception:
            pass

    async def record_stall(self, route: RouteKey, total_ms: float) -> None:
        """A started answer that went silent: a timeout, and a short rest."""
        await self.record_timeout(route, total_ms)
        await self._apply_cooldown(route, time.time() + TRANSIENT_COOLDOWN)

    async def note_window(self, route: RouteKey, tokens: int, *, fits: bool) -> None:
        try:
            await self._registry.records.note_window(route, tokens, fits=fits)
        except (OSError, ValueError):
            pass

    async def learn_window(self, evidence: RouteEvidence, window: int,
                           response: httpx.Response) -> httpx.Response:
        """A prompt of `window` estimated tokens fit this route; 0 teaches nothing."""
        if window:
            await self.note_window(evidence.key, window, fits=True)
        return response
