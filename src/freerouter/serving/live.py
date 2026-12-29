"""Which source and model answers each session right now; `/v1/route` shows it. In memory only."""
from __future__ import annotations

import time
from collections import deque

from ..providers import PROVIDERS
from ..registry import RouteKey

MAX_ROUTE_SESSIONS = 256  # sessions whose current route is remembered in memory
MAX_ANSWERED = 200  # answered requests remembered per session, for the list at the end of a turn


class LiveRoutes:
    def __init__(self) -> None:
        self._routes: dict[str, dict] = {}
        self._answered: dict[str, deque] = {}  # per session: the routes whose answers arrived, newest last
        self._last: dict[tuple[str, str], RouteKey] = {}  # (session, public model): the route that last answered

    def note(self, scope: str, route: RouteKey, answered: bool = False, speed: float | None = None,
             public_model: str | None = None, usage: dict | None = None) -> None:
        """Remember the route a session's request is trying now, or that just answered it."""
        if not scope:
            return
        provider = PROVIDERS.get(route.router)
        info = {"source": provider.label if provider else route.router, "router": route.router,
                "model": route.model_id, "at": time.time(), "answered": answered, "tokens_per_s": speed}
        if usage:
            info["input_tokens"] = usage.get("input_tokens", 0) + usage.get("cache_read_input_tokens", 0)
            info["output_tokens"] = usage.get("output_tokens", 0)
        if answered:
            # Re-inserted so the most recently active session is the last one evicted.
            history = self._answered.pop(scope, None) or deque(maxlen=MAX_ANSWERED)
            history.append(info)
            self._answered[scope] = history
        else:
            self._routes.pop(scope, None)
            self._routes[scope] = info
        if answered and public_model:
            self._last.pop((scope, public_model), None)
            self._last[scope, public_model] = route
        for table in (self._routes, self._answered, self._last):
            while len(table) > MAX_ROUTE_SESSIONS:
                table.pop(next(iter(table)))

    def answered_route(self, scope: str, public_model: str) -> RouteKey | None:
        return self._last.get((scope, public_model))

    def view(self, scope: str) -> dict:
        return {"route": self._routes.get(scope), "answered": list(self._answered.get(scope, ()))}
