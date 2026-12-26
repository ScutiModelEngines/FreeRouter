"""What the user said about answers on the Sessions page, as results of the routes that gave them. In memory only."""
from __future__ import annotations

from collections.abc import Iterable

from .model import RouteKey

WEIGHT = 3  # results one label counts for
NEWEST = 10  # labels that count for one route


class RouteLabels:
    """The map is replaced, never changed, because other threads read it."""

    def __init__(self) -> None:
        self._items: dict[RouteKey, list[dict]] = {}

    def load(self, labels: Iterable[tuple[RouteKey, str, float]]) -> None:
        """`labels`: the route, its label and the time of the answer, newest first."""
        found: dict[RouteKey, list[dict]] = {}
        for key, label, at in labels:
            items = found.setdefault(key, [])
            if len(items) < NEWEST * WEIGHT:
                items += [{"kind": "label", "passed": label == "good", "first_ms": None, "total_ms": None, "at": at}] * WEIGHT
        self._items = found

    def added_to(self, history: list[dict], key: RouteKey | None) -> list[dict]:
        labels = self._items.get(key)
        return [*labels, *history] if labels else history
