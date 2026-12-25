"""Which key of a provider answers. Each key is an account with its own limits, kept in memory only."""
from __future__ import annotations

import time
from collections.abc import Awaitable, Callable
from typing import TypeVar

from .errors import RouterError
from .sources import Source

REFUSED_REST = 3600.0  # seconds an account rests for a model that refused its key
MIN_REST = 5.0  # a limit without a real wait must not make two accounts take turns at once

T = TypeVar("T")


class Accounts:
    def __init__(self) -> None:
        self._resting: dict[tuple[str, str, str], float] = {}  # provider, key, model: until when

    @staticmethod
    def _place(source: Source, key: str, model: str) -> tuple[str, str, str]:
        return source.name, key, "" if source.name == "openllm" else model  # OpenLLM limits the whole account

    def _until(self, source: Source, key: str, model: str) -> float:
        return self._resting.get(self._place(source, key, model), 0.0)

    def _line_up(self, source: Source, model: str) -> tuple[str, ...]:
        """The saved order without the resting ones; the one that is free soonest when all rest."""
        now = time.time()
        awake = tuple(key for key in source.keys if self._until(source, key, model) <= now)
        return awake or (min(source.keys, key=lambda key: self._until(source, key, model)),)

    def rest(self, source: Source, key: str, model: str, until: float) -> float | None:
        """Rest one account. None while another one can answer, else when the first is free again."""
        now = time.time()
        self._resting = {place: value for place, value in self._resting.items() if value > now}
        if len(source.keys) > 1:
            until = max(until, now + MIN_REST)
        self._resting[self._place(source, key, model)] = until
        soonest = min(self._until(source, item, model) for item in source.keys)
        return soonest if soonest > now or len(source.keys) == 1 else None

    def resting(self, provider: str, key: str) -> int:
        """For how many models this account rests now; the whole account counts as one."""
        now = time.time()
        return sum(name == provider and item == key and until > now
                   for (name, item, _), until in self._resting.items())

    async def call(self, source: Source, model: str, send: Callable[[str], Awaitable[T]]) -> T:
        """Send with each account in turn until one is neither limited nor refused.

        A limit is raised only when every account rests, and then says when the first is free again."""
        limited: RouterError | None = None
        for key in self._line_up(source, model):
            try:
                return await send(key)
            except RouterError as error:
                until = getattr(error, "cooldown_until", None)
                if until is not None:
                    limited = error
                elif getattr(error, "key_refused", False) and len(source.keys) > 1:
                    until = time.time() + REFUSED_REST
                else:
                    raise
                soonest = self.rest(source, key, model, until)
                last = error
        if limited is None:
            raise last
        limited.cooldown_until = soonest or limited.cooldown_until  # type: ignore[attr-defined]
        raise limited
