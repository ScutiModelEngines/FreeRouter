"""Which model of a kind is asked, in what order: the user's choice, what answered and what rests."""
from __future__ import annotations

import asyncio
import json
import time
from collections.abc import Callable

import httpx

from ..errors import RouterError
from ..serving.record import elapsed_ms
from ..settings_db import SettingsDb
from ..sources import Source
from ..streaming import parse_json
from .catalog import MediaCatalog, MediaRoute
from .kinds import Kind
from .upstream import REQUEST_FAULT

REST = 300.0  # seconds a route rests after it failed for another reason than a limit

Place = tuple[str, MediaRoute]


class MediaLineUp:
    def __init__(self, load_sources: Callable[[], list[Source]], http: httpx.AsyncClient,
                 settings: SettingsDb) -> None:
        self._load_sources = load_sources
        self._settings = settings
        self._catalog = MediaCatalog(http)
        self._resting: dict[Place, float] = {}  # until when
        self._failed: dict[Place, float] = {}  # when it last failed
        self._answered: dict[str, MediaRoute] = {}
        self._last: dict[str, dict] = {}

    async def stop(self) -> None:
        await self._catalog.stop()

    def _saved(self, kind: Kind) -> tuple[str, str] | None:
        saved = parse_json(self._settings.get(f"media.{kind.id}") or "null")
        return tuple(saved) if isinstance(saved, list) and len(saved) == 2 else None

    async def known(self, kind: Kind,
                     stale: bool = False) -> tuple[list[Source], list[MediaRoute], tuple[str, str] | None]:
        sources, saved = await asyncio.gather(asyncio.to_thread(self._load_sources),
                                              asyncio.to_thread(self._saved, kind))
        return sources, await self._catalog.routes(kind, sources, stale), saved

    async def options(self, kind: Kind) -> list[MediaRoute]:
        return (await self.known(kind, stale=True))[1]

    async def choose(self, kind: Kind, model: tuple[str, str] | None) -> None:
        name = f"media.{kind.id}"
        if model is None:
            await asyncio.to_thread(self._settings.delete, name)
            return
        if all((route.router, route.model_id) != model for route in await self.options(kind)):
            raise RouterError(400, "This model is not available for this kind.")
        await asyncio.to_thread(self._settings.set, name, json.dumps(model))

    def order(self, kind: Kind, routes: list[MediaRoute], saved: tuple[str, str] | None) -> list[MediaRoute]:
        """The chosen model, the one that answered last, then the free ones, the latest failures last."""
        chosen = next((route for route in routes if (route.router, route.model_id) == saved), None)
        if kind.one_model:
            return [chosen] if chosen else []
        usable = [route for route in routes if route.free or route == chosen]
        return sorted(usable, key=lambda route: (route != chosen, route != self._answered.get(kind.id),
                                                 self._failed.get((kind.id, route), 0.0)))

    def rests_until(self, kind: Kind, route: MediaRoute) -> float | None:
        until = self._resting.get((kind.id, route), 0.0)
        return until if until > time.time() else None

    async def view(self, kind: Kind) -> dict:
        _, routes, saved = await self.known(kind, stale=True)
        line = self.order(kind, routes, saved)
        awake = [route for route in line if self.rests_until(kind, route) is None]
        chosen_gone = saved is not None and all((route.router, route.model_id) != saved for route in routes)
        state = ("ready" if awake else "resting" if line else "missing" if chosen_gone
                 else "choose" if routes else "none")
        current = (awake or line or [None])[0]
        return {"id": kind.id, "label": kind.label, "model": kind.public_id, "path": kind.path, "state": state,
                "one_model": kind.one_model, "options": len(routes), "free": sum(route.free for route in routes),
                "chosen": saved and {"router": saved[0], "model_id": saved[1]},
                "current": current and {"router": current.router, "model_id": current.model_id},
                "resting_until": None if awake or not line else min(self.rests_until(kind, route) or 0
                                                                    for route in line),
                "last": self._last.get(kind.id)}

    def wake(self, provider: str) -> None:
        """A new account of the provider may answer where the others are limited."""
        self._resting = {place: until for place, until in self._resting.items() if place[1].router != provider}

    def _note(self, kind: Kind, route: MediaRoute, started: float, message: str | None) -> None:
        self._last[kind.id] = {"at": time.time(), "ok": message is None, "router": route.router,
                               "model_id": route.model_id, "ms": elapsed_ms(started), "message": message}

    def succeeded(self, kind: Kind, route: MediaRoute, started: float) -> None:
        self._answered[kind.id] = route
        self._resting.pop((kind.id, route), None)
        self._failed.pop((kind.id, route), None)
        self._note(kind, route, started, None)

    def failed(self, kind: Kind, route: MediaRoute, error: RouterError, started: float) -> None:
        self._failed[kind.id, route] = time.time()
        if error.status not in REQUEST_FAULT:
            self._resting[kind.id, route] = getattr(error, "cooldown_until", time.time() + REST)
        self._note(kind, route, started, error.message)
