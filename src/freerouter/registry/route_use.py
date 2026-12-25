"""When routes were last picked and how fast they start, kept in memory only."""
from __future__ import annotations

import math
import time

from .history import first_token_median, recent, recent_stats, score, speed_median
from .model import RouteKey, _key_id


class RouteUse:
    def __init__(self) -> None:
        self._picked: dict[str, float] = {}  # so concurrent requests spread before their results are saved
        self._first_token_ms: dict[RouteKey, float] = {}

    def usage(self, key_id: str, history: list[dict], now: float) -> tuple[float, float]:
        """(last used, last answered) Unix times from chat history and in-memory picks; 0 when never."""
        chats = [item for item in recent(history, now) if item["kind"] == "chat"]
        used = max((item["at"] for item in chats), default=0.0)
        ok = max((item["at"] for item in chats if item["passed"]), default=0.0)
        return max(used, self._picked.get(key_id, 0.0)), ok

    def stats(self, key: RouteKey, history: list[dict],
                    now: float) -> tuple[float, float, float, float, float, float]:
        """(score, first-token median ms, last used, last answered, plain success rate,
        output tok/s) for order_by_strategy."""
        _, rate, latency = recent_stats(history, now)
        first = first_token_median(history, now)
        return (score(history, now), first if math.isfinite(first) else latency,
                *self.usage(_key_id(key), history, now), rate, speed_median(history, now))

    def note_pick(self, key: RouteKey) -> None:
        self._picked[_key_id(key)] = time.time()

    def first_token_hint(self, key: RouteKey) -> float | None:
        """Median first-token time (ms), or whole-answer time without one, when this route was last ranked."""
        return self._first_token_ms.get(key)

    def note_first_token(self, key: RouteKey, first_ms: float) -> None:
        self._first_token_ms[key] = first_ms
