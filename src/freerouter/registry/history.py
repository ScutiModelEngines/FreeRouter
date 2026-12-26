"""What the saved observations of one route say about it."""
from __future__ import annotations

import math
import statistics

from .model import OBSERVATION_TTL, RouteKey


FAILED_TESTS = 3  # failures in a row that make a route useless
FAILED_TRIES = 10  # the same with timeouts, which may only mean a slow hour
OLD_RESULTS = 5  # results that rank a route nobody used lately


def recent(history: list[dict], now: float) -> list[dict]:
    """The results that rank a route: those of the last days, else its latest ones. Labels of the user always count."""
    results = [item for item in history if item["kind"] not in ("learning", "label") and item["at"] <= now]
    fresh = [item for item in results if item["at"] >= now - OBSERVATION_TTL]
    return [item for item in history if item["kind"] == "label"] + (fresh or results[-OLD_RESULTS:])


def still_works(history: list[dict]) -> bool:
    """Only results take a route out, never the age of its last pass."""
    tries = [item for item in history if item["kind"] not in ("learning", "label")]
    tests = [item for item in tries if item["kind"] != "timeout"]
    if len(tries) >= FAILED_TRIES and not any(item["passed"] for item in tries[-FAILED_TRIES:]):
        return False
    return any(item["passed"] for item in tests[-FAILED_TESTS:])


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
