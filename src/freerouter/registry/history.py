"""What the saved observations of one route say about it."""
from __future__ import annotations

import math
import statistics

from .model import OBSERVATION_TTL, RouteKey


def recent(history: list[dict], now: float) -> list[dict]:
    return [item for item in history
            if item["kind"] != "learning" and now - OBSERVATION_TTL <= item.get("at", 0.0) <= now]


def recent_success(history: list[dict], now: float) -> bool:
    # A timeout says the route was slow once, not that it stopped working.
    seen = [item for item in recent(history, now) if item["kind"] != "timeout"]
    return bool(seen and seen[-1]["passed"])


def recent_stats(history: list[dict], now: float) -> tuple[bool, float, float]:
    seen = recent(history, now)
    if not seen:
        return False, 0.0, math.inf
    passed = [item for item in seen if item["passed"]]
    latencies = [item["total_ms"] if item["total_ms"] is not None else item["first_ms"]
                 for item in passed]
    latencies = [float(value) for value in latencies if value is not None]
    return bool(seen[-1]["passed"]), len(passed) / len(seen), (
        statistics.median(latencies) if latencies else math.inf)


def score(history: list[dict], now: float) -> float:
    """Smoothed success rate, so 99 of 100 ranks above 1 of 1."""
    seen = recent(history, now)
    return (sum(item["passed"] for item in seen) + 1) / (len(seen) + 2)


def rank_key(key: RouteKey, history: list[dict], now: float) -> tuple:
    last_passed, _, latency = recent_stats(history, now)
    return (0 if last_passed else 1, -score(history, now), latency,
            key.router, key.model_id, key.upstream_id)


def first_token_median(history: list[dict], now: float) -> float:
    values = [float(item["first_ms"]) for item in recent(history, now)
              if item["passed"] and item.get("first_ms") is not None]
    return statistics.median(values) if values else math.inf


def speed_median(history: list[dict], now: float) -> float:
    """Median output tok/s of recent answers; 0 when never measured."""
    values = [item["tps"] for item in recent(history, now) if item.get("tps")]
    return statistics.median(values) if values else 0.0
