"""Which named model a route belongs to, and the tier the admin gave that model."""
from __future__ import annotations

import asyncio
import json
from pathlib import Path

from .atomic_file import write_atomic
from .choices import TIERS, catalog_name_choice, exact_names, row_choice
from .errors import RouterError

_FILE = "freemodels_names.json"


class RouteNames:
    """The maps are replaced, never changed, because other threads read them."""

    def __init__(self, data_dir: Path) -> None:
        self._path = Path(data_dir) / _FILE
        self._lock = asyncio.Lock()
        self._models: dict[str, str] = {}
        self._routes: dict[tuple[str, str], str] = {}
        self._tiers: dict[str, str] = {}
        self._load()

    def _load(self) -> None:
        try:
            saved = json.loads(self._path.read_text(encoding="utf-8"))
            models = {catalog_name_choice(source): catalog_name_choice(to) for source, to in saved["models"].items()}
            routes = {(item["router"], item["model_id"]): catalog_name_choice(item["to"]) for item in saved["routes"]}
            tiers = {catalog_name_choice(name): tier for name, tier in saved.get("tiers", {}).items()}
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            return
        self._models = {source: to for source, to in models.items() if source and to and source != to}
        self._routes = {route: to for route, to in routes.items() if to}
        self._tiers = {name: tier for name, tier in tiers.items() if name and tier in TIERS}

    def resolve(self, choice: str) -> str:
        """The model that answers for `choice`; tiers stay as they are."""
        return self._models.get(choice, choice)

    def shown(self, router: str, model_id: str, catalog_name: str | None) -> str | None:
        """The model that lists the route."""
        moved = self._routes.get((router, model_id))
        if moved:
            return moved
        choice = row_choice(model_id, catalog_name)
        return self.resolve(choice) if choice else None

    def exact(self, router: str, model_id: str, catalog_name: str | None, *, allow_flat: bool) -> set[str]:
        """The models the route may answer for. A route the admin moved needs no other proof."""
        moved = self._routes.get((router, model_id))
        if moved:
            return {moved}
        return {self.resolve(name) for name in exact_names(router, model_id, catalog_name, allow_flat=allow_flat)}

    def is_moved(self, router: str, model_id: str) -> bool:
        return (router, model_id) in self._routes

    def tier(self, choice: str) -> str | None:
        """The tier the admin gave the model."""
        return self._tiers.get(choice)

    def route_tier(self, router: str, model_id: str, catalog_name: str | None) -> str | None:
        """The tier the admin gave the model that lists the route."""
        return self._tiers.get(self.shown(router, model_id, catalog_name)) if self._tiers else None

    def merged(self) -> dict[str, list[str]]:
        """Every model that took in others, with their names."""
        found: dict[str, list[str]] = {}
        for source, to in sorted(self._models.items()):
            found.setdefault(to, []).append(source)
        return found

    async def move_route(self, router: str, model_id: str, to: str | None) -> None:
        """`to` None gives the route back to its own name."""
        async with self._lock:
            routes = {route: name for route, name in self._routes.items() if route != (router, model_id)}
            if to is not None:
                routes[router, model_id] = self.resolve(to)
            await self._save(self._models, routes, self._tiers)

    async def move_model(self, source: str, to: str | None) -> None:
        """Every route of `source` answers for `to`; None separates them again."""
        async with self._lock:
            models = {name: target for name, target in self._models.items() if name != source}
            routes = self._routes
            if to is not None:
                to = models.get(to, to)
                if to == source:
                    raise RouterError(400, "Choose a different model.")
                models = {name: to if target == source else target for name, target in models.items()} | {source: to}
                routes = {route: to if name == source else name for route, name in routes.items()}
            await self._save(models, routes, self._tiers)

    async def set_tier(self, choice: str, tier: str | None) -> None:
        """`tier` None lets the providers and tests decide again."""
        async with self._lock:
            tiers = {name: value for name, value in self._tiers.items() if name != choice}
            if tier is not None:
                tiers[choice] = tier
            await self._save(self._models, self._routes, tiers)

    async def _save(self, models: dict[str, str], routes: dict[tuple[str, str], str], tiers: dict[str, str]) -> None:
        data = {"models": models, "routes": [{"router": router, "model_id": model_id, "to": to}
                                             for (router, model_id), to in routes.items()], "tiers": tiers}
        await asyncio.to_thread(write_atomic, self._path, json.dumps(data, separators=(",", ":")).encode())
        self._models, self._routes, self._tiers = models, routes, tiers
