"""Turns the numbers of saved turns into the series and lists of the Analysis page. Unknown numbers are None, never 0."""
from __future__ import annotations

import json
import math
import statistics
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping
from typing import Any

from .serving_record import CLIENT_LEFT

HOUR, DAY = 3600, 86400
BUCKETS = (HOUR, 6 * HOUR, DAY, 7 * DAY, 30 * DAY)
MAX_BUCKETS = 62
TOP = 10
MIN_ANSWERS = 3  # answers a model needs before its speed is listed
RESULTS = ("answered", "failed", "stopped")
REASONS = ("timeout", "rate_limited", "rejected", "error")
TOKENS = ("input", "cached", "output")
OTHER = None  # the name of what is below the top of a list


def _typical(values: list[float]) -> float | None:
    return statistics.median(values) if values else None


def _slow(values: list[float]) -> float | None:
    """The time that 95 of 100 answers stay below."""
    return sorted(values)[math.ceil(len(values) * .95) - 1] if values else None


def _speed(values: list[float]) -> dict:
    return {"count": len(values), "typical": _typical(values), "slow": _slow(values)}


def _top(counts: Mapping[Any, Counter], size) -> list[tuple[Any, Counter]]:
    ranked = sorted(counts.items(), key=lambda item: -size(item[1]))
    if len(ranked) <= TOP:
        return ranked
    return [*ranked[:TOP - 1], (OTHER, sum((item[1] for item in ranked[TOP - 1:]), Counter()))]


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
            self._add(turn)
        return self

    def _add(self, turn: Mapping[str, Any]) -> None:
        bucket = min(max(int((turn["at"] - self.start) // self.size), 0), self._buckets - 1)
        left = turn["status"] == CLIENT_LEFT
        result = "stopped" if left else "failed" if turn["failed"] else "answered"
        self._results[result][bucket] += 1
        self._models[turn["model"]][result] += 1
        self._clients[turn["client"]][result] += 1
        local = int(turn["at"] + self._offset)
        self._hours[(local // DAY + 3) % 7][local % DAY // HOUR] += 1  # 1970-01-01 was a Thursday; Monday is 0
        attempts = json.loads(turn["attempts"])
        self._add_attempts(attempts[:-1] if left and attempts and attempts[-1]["outcome"] == "error" else attempts, bucket)
        if attempts and not left:
            self._failover["none" if result == "failed" else "first" if len(attempts) == 1 else "other"] += 1
        if result == "answered":
            self._add_answer(turn, attempts, bucket)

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
            # The routes that failed first are not this route's time.
            own = turn["first_ms"] - sum(item["ms"] for item in attempts[:-1])
            if route and own > 0:
                self._provider_first[route[0]].append(own)
                self._route_first[route].append(own)
        known = turn["input"] is not None
        self._reported["yes" if known else "no"] += 1
        if known:
            for name in TOKENS:
                self._tokens[name][bucket] += turn[name]
                if route:
                    self._route_tokens[route][name] += turn[name]

    def result(self) -> dict:
        firsts = [value for bucket in self._first for value in bucket]
        answered, failed = sum(self._results["answered"]), sum(self._results["failed"])
        return {
            "start": self.start, "bucket_s": self.size, "buckets": self._buckets,
            "totals": {"requests": sum(map(sum, self._results.values())),
                       "success_rate": answered / (answered + failed) if answered + failed else None,
                       "first_ms": _typical(firsts),
                       "tokens": sum(map(sum, self._tokens.values())) if self._reported["yes"] else None},
            "traffic": {**self._results, "hours": self._hours,
                        "models": self._result_list(self._models), "clients": self._result_list(self._clients),
                        "providers": [{"name": name, "answered": sum(item[0] for item in tries)}
                                      for name, tries in self._tries.items()]},
            "speed": self._speeds(),
            "reliability": {"reasons": self._reasons,
                            "failover": {name: self._failover[name] for name in ("first", "other", "none")},
                            "providers": [{"name": name, "answered": [item[0] for item in tries],
                                           "tried": [item[1] for item in tries]}
                                          for name, tries in self._tries.items()],
                            "models": self._failing()},
            "tokens": {**self._tokens, "reported": self._reported["yes"], "unreported": self._reported["no"],
                       "models": [self._route(route, {name: counts[name] for name in TOKENS}) for route, counts
                                  in _top(self._route_tokens, lambda counts: counts.total())]},
        }

    @staticmethod
    def _route(route: tuple[str, str] | None, fields: dict) -> dict:
        provider, model = route or (None, None)
        return {"provider": provider, "model": model, **fields}

    @staticmethod
    def _result_list(counts: dict[str, Counter]) -> list[dict]:
        return [{"name": name, **{result: item[result] for result in RESULTS}}
                for name, item in _top(counts, lambda item: item.total())]

    def _speeds(self) -> dict:
        models = sorted((self._route(route, _speed(values)) for route, values in self._route_first.items()
                         if len(values) >= MIN_ANSWERS), key=lambda item: item["typical"])
        return {"first": {"typical": list(map(_typical, self._first)), "slow": list(map(_slow, self._first))},
                "total": {"typical": list(map(_typical, self._total)), "slow": list(map(_slow, self._total))},
                "providers": [{"name": name, **_speed(values)} for name, values in self._provider_first.items()],
                "fastest": models[:TOP], "slowest": models[TOP:][-TOP:][::-1]}

    def _failing(self) -> list[dict]:
        ranked = sorted(((route, counts) for route, counts in self._routes.items() if counts["failed"]),
                        key=lambda item: -item[1]["failed"])
        return [self._route(route, {"failed": counts["failed"], "tried": counts.total()})
                for route, counts in ranked[:TOP]]
