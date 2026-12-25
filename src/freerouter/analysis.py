"""Turns the numbers of saved turns into the series and lists of the Analysis page. Unknown numbers are None, never 0."""
from __future__ import annotations

import bisect
import json
import math
import statistics
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping
from typing import Any

from .media.kinds import PUBLIC_IDS
from .serving_record import CLIENT_LEFT

HOUR, DAY = 3600, 86400
BUCKETS = (HOUR, 6 * HOUR, DAY, 7 * DAY, 30 * DAY)
MAX_BUCKETS = 62
TOP = 10
MIN_ANSWERS = 3  # answers a model needs before its speed is listed
RESULTS = ("answered", "failed", "stopped")
REASONS = ("timeout", "rate_limited", "rejected", "error")
TOKENS = ("input", "cached", "output")
# Seconds that split the answers in four groups, from quick to slow.
FIRST_STEPS, TOTAL_STEPS = (1, 3, 10), (5, 15, 60)


def _typical(values: list[float]) -> float | None:
    return statistics.median(values) if values else None


def _slow(values: list[float]) -> float | None:
    """The time that 95 of 100 answers stay below."""
    return sorted(values)[math.ceil(len(values) * .95) - 1] if values else None


def _speed(values: list[float]) -> dict:
    return {"count": len(values), "typical": _typical(values), "slow": _slow(values)}


def _spread(values: list[float], steps: tuple[int, ...]) -> list[int]:
    groups = [0] * (len(steps) + 1)
    for value in values:
        groups[bisect.bisect_right(steps, value / 1000)] += 1
    return groups


def _flat(buckets: list[list[float]]) -> list[float]:
    return [value for bucket in buckets for value in bucket]


def _ranked(counts: Mapping[Any, Counter], size) -> list[tuple[Any, Counter]]:
    return sorted(counts.items(), key=lambda item: -size(item[1]))


class Analysis:
    """`offset`: seconds the viewer's clock is ahead of UTC, so days start at their midnight."""

    def __init__(self, start: float, now: float, offset: int = 0) -> None:
        self._offset = offset
        self.size = next((size for size in BUCKETS if (now - start) / size <= MAX_BUCKETS), BUCKETS[-1])
        self.start = (start + offset) // self.size * self.size - offset
        self._buckets = max(1, int((now - self.start) // self.size) + 1)
        self._results = {name: self._zeros() for name in RESULTS}
        self._reasons = {name: self._zeros() for name in REASONS}
        self._tokens = {name: self._zeros() for name in TOKENS}
        self._hours = [[0] * 24 for _ in range(7)]
        self._first: list[list[float]] = [[] for _ in range(self._buckets)]
        self._total: list[list[float]] = [[] for _ in range(self._buckets)]
        self._models: dict[str, Counter] = defaultdict(Counter)
        self._clients: dict[str, Counter] = defaultdict(Counter)
        self._failover = Counter()
        self._reported = Counter()
        self._tries: dict[str, list[list[int]]] = {}  # provider: [answered, tried] of each bucket
        self._routes: dict[tuple[str, str], Counter] = defaultdict(Counter)
        self._route_tokens: dict[tuple[str, str], Counter] = defaultdict(Counter)
        self._provider_first: dict[str, list[float]] = defaultdict(list)
        self._route_first: dict[tuple[str, str], list[float]] = defaultdict(list)

    def _zeros(self) -> list[int]:
        return [0] * self._buckets

    def add_all(self, turns: Iterable[Mapping[str, Any]]) -> Analysis:
        for turn in turns:
            self.add(turn)
        return self

    def add(self, turn: Mapping[str, Any]) -> None:
        bucket = min(max(int((turn["at"] - self.start) // self.size), 0), self._buckets - 1)
        left = turn["status"] == CLIENT_LEFT
        result = "stopped" if left else "failed" if turn["failed"] else "answered"
        self._results[result][bucket] += 1
        self._models[turn["model"]][result] += 1
        self._clients[turn["client"]][result] += 1
        local = int(turn["at"] + self._offset)
        self._hours[(local // DAY + 3) % 7][local % DAY // HOUR] += 1  # 1970-01-01 was a Thursday; Monday is 0
        # A route that only lost to one asked at the same time did not fail.
        asked = json.loads(turn["attempts"])
        attempts = [item for item in asked if item["outcome"] != "superseded"]
        self._add_attempts(attempts[:-1] if left and attempts and attempts[-1]["outcome"] == "error" else attempts, bucket)
        if attempts and not left:
            self._failover["none" if result == "failed" else "first" if len(attempts) == 1 else "other"] += 1
        if result == "answered" and turn["model"] not in PUBLIC_IDS:  # a video's minutes say nothing about chat
            self._add_answer(turn, asked, bucket)

    def _add_attempts(self, attempts: list[dict], bucket: int) -> None:
        for attempt in attempts:
            answered = attempt["outcome"] == "answered"
            tries = self._tries.setdefault(attempt["router"], [[0, 0] for _ in range(self._buckets)])[bucket]
            tries[0] += answered
            tries[1] += 1
            self._routes[attempt["router"], attempt["model_id"]]["answered" if answered else "failed"] += 1
            if not answered:
                self._reasons[attempt["outcome"] if attempt["outcome"] in REASONS else "error"][bucket] += 1

    def _add_answer(self, turn: Mapping[str, Any], attempts: list[dict], bucket: int) -> None:
        self._total[bucket].append(turn["total_ms"])
        route = (attempts[-1]["router"], attempts[-1]["model_id"]) if attempts else None
        if turn["first_ms"] is not None:
            self._first[bucket].append(turn["first_ms"])
            # The time before this route was asked is not its own; two routes asked at once overlap.
            others = sum(item["ms"] for item in attempts[:-1])
            own = turn["first_ms"] - min(others, max(turn["total_ms"] - attempts[-1]["ms"], 0)) if attempts else 0
            if own > 0:
                self._provider_first[route[0]].append(own)
                self._route_first[route].append(own)
        known = turn["input"] is not None
        self._reported["yes" if known else "no"] += 1
        if known:
            for name in TOKENS:
                self._tokens[name][bucket] += turn[name]
                if route:
                    self._route_tokens[route][name] += turn[name]

    def totals(self) -> dict:
        firsts, answered, failed = _flat(self._first), sum(self._results["answered"]), sum(self._results["failed"])
        reported = self._reported["yes"]
        tokens = sum(map(sum, self._tokens.values())) if reported else None
        return {"requests": sum(map(sum, self._results.values())), "failed": failed,
                "success_rate": answered / (answered + failed) if answered + failed else None,
                "first_ms": _typical(firsts), "first_slow_ms": _slow(firsts),
                "tokens": tokens, "answer_tokens": tokens / reported if reported else None}

    def result(self, limit: int | None = TOP) -> dict:
        """`limit`: the rows of each list, None for all of them. `counts` tells how many there are."""
        speeds, failing = self._speeds(limit), self._failing()
        timed = speeds.pop("timed")
        return {
            "start": self.start, "bucket_s": self.size, "buckets": self._buckets,
            "totals": self.totals(),
            "counts": {"models": len(self._models), "clients": len(self._clients), "fastest": timed,
                       "slowest": timed, "failing": len(failing), "tokens": len(self._route_tokens)},
            "traffic": {**self._results, "hours": self._hours,
                        "models": self._result_list(self._models)[:limit],
                        "clients": self._result_list(self._clients)[:limit],
                        "providers": [{"name": name, "answered": sum(item[0] for item in tries)}
                                      for name, tries in self._tries.items()]},
            "speed": speeds,
            "reliability": {"reasons": self._reasons,
                            "failover": {name: self._failover[name] for name in ("first", "other", "none")},
                            "providers": [{"name": name, "answered": [item[0] for item in tries],
                                           "tried": [item[1] for item in tries]}
                                          for name, tries in self._tries.items()],
                            "models": failing[:limit]},
            "tokens": {**self._tokens, "reported": self._reported["yes"], "unreported": self._reported["no"],
                       "models": [self._route(route, {name: counts[name] for name in TOKENS}) for route, counts
                                  in _ranked(self._route_tokens, lambda counts: counts.total())[:limit]]},
        }

    @staticmethod
    def _route(route: tuple[str, str], fields: dict) -> dict:
        return {"provider": route[0], "model": route[1], **fields}

    @staticmethod
    def _result_list(counts: dict[str, Counter]) -> list[dict]:
        return [{"name": name, **{result: item[result] for result in RESULTS}}
                for name, item in _ranked(counts, lambda item: item.total())]

    def _speeds(self, limit: int | None) -> dict:
        models = sorted((self._route(route, _speed(values)) for route, values in self._route_first.items()
                         if len(values) >= MIN_ANSWERS), key=lambda item: item["typical"])
        return {"first": {"typical": list(map(_typical, self._first)), "slow": list(map(_slow, self._first)),
                          **self._whole(self._first, FIRST_STEPS)},
                "total": {"typical": list(map(_typical, self._total)), "slow": list(map(_slow, self._total)),
                          **self._whole(self._total, TOTAL_STEPS)},
                "providers": [{"name": name, **_speed(values)} for name, values in self._provider_first.items()],
                "timed": len(models), "fastest": models[:limit],
                # Beside the fastest ones only those not listed there; alone every model.
                "slowest": models[limit:][::-1][:limit] if limit else models[::-1]}

    @staticmethod
    def _whole(buckets: list[list[float]], steps: tuple[int, ...]) -> dict:
        values = _flat(buckets)
        return {"all": _speed(values), "steps": steps, "spread": _spread(values, steps)}

    def _failing(self) -> list[dict]:
        ranked = sorted(((route, counts) for route, counts in self._routes.items() if counts["failed"]),
                        key=lambda item: -item[1]["failed"])
        return [self._route(route, {"failed": counts["failed"], "tried": counts.total()})
                for route, counts in ranked]
