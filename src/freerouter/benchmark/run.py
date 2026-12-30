"""One benchmark run: its plan, its results and whether it can go on."""
from __future__ import annotations

import asyncio
import time
from dataclasses import asdict, dataclass, field

from ..registry import RouteEvidence, RouteKey

BENCHMARK_PARALLEL = 16
ROUTE_REQUESTS = 3  # the most one test of a route sends: tool call, tool result, tasks
_PLAN_FIELDS = ("timeout_seconds", "full_sweep", "include_disabled")
_SAVED_FIELDS = ("id", "state", "attempted", "max_requests", "parallel", "started_at", "finished_at", "paused_s",
                 "results")


@dataclass
class BenchmarkRun:
    id: str
    routes: list[RouteEvidence]
    max_requests: int
    timeout_seconds: int
    parallel: int = BENCHMARK_PARALLEL
    full_sweep: bool = False
    include_disabled: bool = False
    started_at: float = field(default_factory=time.time)
    finished_at: float | None = None
    resume_at: float | None = None
    paused_s: float = 0.0  # time between a cancel and its continue
    state: str = "running"
    attempted: int = 0
    results: list[dict] = field(default_factory=list)
    task: asyncio.Task | None = None
    cancelled: bool = False

    def snapshot(self, since: int = 0) -> dict:
        """With `since`, only the results appended after that index, and where they start."""
        start = min(since, len(self.results)) if since > 0 else 0
        snapshot = {"id": self.id, "state": self.state, "attempted": self.attempted,
                    "max_requests": self.max_requests, "planned_routes": len(self.routes),
                    "parallel": self.parallel, "started_at": self.started_at, "finished_at": self.finished_at,
                    "paused_s": self.paused_s, "can_continue": self.can_continue(),
                    "resume_at": self.resume_at, "results": [dict(item) for item in self.results[start:]]}
        if since > 0:
            snapshot["results_from"] = start
        return snapshot

    def remaining(self) -> list[RouteEvidence]:
        """Routes without a final result: never tested, stopped halfway or only rate limited."""
        settled = {(row["router"], row["model_id"], row["upstream_id"]) for row in self.results
                   if not row["rate_limited"] and not row["requeued"]}
        return [item for item in self.routes
                if (item.key.router, item.key.model_id, item.key.upstream_id) not in settled]

    def can_continue(self) -> bool:
        return (self.state != "running" and (self.full_sweep or self.max_requests - self.attempted >= ROUTE_REQUESTS)
                and bool(self.remaining()))

    def saved(self) -> dict:
        """The snapshot for the history, with the plan while the run can still be continued."""
        snapshot = self.snapshot()
        if snapshot["can_continue"]:
            snapshot["plan"] = {**{name: getattr(self, name) for name in _PLAN_FIELDS},
                                "routes": [asdict(item) for item in self.routes]}
        return snapshot

    @classmethod
    def restore(cls, saved: dict) -> BenchmarkRun:
        plan = saved["plan"]
        return cls(routes=[RouteEvidence(**{**item, "key": RouteKey(**item["key"])}) for item in plan["routes"]],
                   **{name: plan[name] for name in _PLAN_FIELDS}, **{name: saved[name] for name in _SAVED_FIELDS})

    def reopen(self) -> None:
        now = time.time()
        self.paused_s += now - (self.finished_at or now)
        self.finished_at = None
        self.cancelled = False
        self.state = "running"

    def request_cancel(self) -> None:
        if self.state != "running":
            return
        self.cancelled = True
        self.state = "cancelled"
        if self.task is not None:
            self.task.cancel()
