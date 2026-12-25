"""One benchmark probe: a synthetic streaming tool call and the answer to its result."""
from __future__ import annotations

import asyncio
import secrets
import time
from contextlib import aclosing
from dataclasses import asdict, dataclass, field
from typing import Any

import anyio

from . import protocol
from .answer_start import says_nothing
from .errors import RouterError
from .gateway import Gateway
from .limits import cooldown_until, is_exhaustion, rate_error
from .registry import Registry, RouteEvidence, RouteKey
from .streaming import chat_events

BENCHMARK_PARALLEL = 4
PROBE_TOOL = "freemodels_probe"
_PLAN_FIELDS = ("timeout_seconds", "allow_assumed_smart", "full_sweep", "include_disabled")
_SAVED_FIELDS = ("id", "state", "attempted", "max_requests", "parallel", "started_at", "finished_at", "paused_s",
                 "results")


@dataclass
class BenchmarkRun:
    id: str
    routes: list[RouteEvidence]
    max_requests: int
    timeout_seconds: int
    parallel: int = BENCHMARK_PARALLEL
    allow_assumed_smart: bool = False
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

    def snapshot(self) -> dict:
        return {"id": self.id, "state": self.state, "attempted": self.attempted,
                "max_requests": self.max_requests, "planned_routes": len(self.routes),
                "parallel": self.parallel, "started_at": self.started_at, "finished_at": self.finished_at,
                "paused_s": self.paused_s, "can_continue": self.can_continue(),
                "resume_at": self.resume_at, "results": [dict(item) for item in self.results]}

    def remaining(self) -> list[RouteEvidence]:
        """Routes without a final result: never tested, stopped halfway or only rate limited."""
        settled = {(row["router"], row["model_id"], row["upstream_id"]) for row in self.results
                   if not row["rate_limited"] and not row["requeued"]}
        return [item for item in self.routes
                if (item.key.router, item.key.model_id, item.key.upstream_id) not in settled]

    def can_continue(self) -> bool:
        return (self.state != "running" and (self.full_sweep or self.max_requests - self.attempted >= 2)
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


async def probe_status(registry: Registry, evidence: RouteEvidence, include_disabled: bool = False) -> tuple[bool, float]:
    """(still eligible, when a cooled route may be tried again or 0)."""
    try:
        # cached: a fresh catalog fetch of every router (~3 s) before each of the run's thousands of probes made it crawl
        rows, approvals = await registry.benchmark_candidates(
            include_assumed=evidence.assumed, include_disabled=include_disabled, cached=True)
    except Exception:
        return False, 0.0
    item = approvals.get(evidence.key)
    if (item and item.tier == evidence.tier and item.assumed == evidence.assumed
            and item.benchmark_only == evidence.benchmark_only
            and item.connection_fingerprint == evidence.connection_fingerprint):
        return True, 0.0
    for row in rows:
        if (row["router"] == evidence.key.router and row["model_id"] == evidence.key.model_id
                and row["upstream_id"] == evidence.key.upstream_id and row["cooled"]):
            return False, float(row.get("cooldown_until") or 0.0)
    return False, 0.0


async def probe_route(registry: Registry, gateway: Gateway, run: BenchmarkRun,
                      evidence: RouteEvidence) -> dict | None:
    """The result row of one route; None when the run has no request left for it."""
    route = evidence.key
    timeout = run.timeout_seconds
    started = time.monotonic()
    result: dict[str, Any] = {
        "router": route.router, "model_id": route.model_id, "upstream_id": route.upstream_id,
        "passed": False, "tool_call": False, "tool_result": False, "attempts": 0,
        "benchmark_only": evidence.benchmark_only,
        "first_ms": None, "total_ms": None, "rate_limited": False, "timed_out": False,
        "requeued": False, "cooldown_until": None, "error": None,
    }
    first_ms: float | None = None

    def finish() -> dict:
        result["first_ms"] = first_ms
        result["total_ms"] = _elapsed_ms(started)
        return result

    async def record(passed: bool) -> None:
        try:
            await registry.record_probe(route, passed=passed, first_ms=first_ms, total_ms=_elapsed_ms(started),
                                        benchmark_only=evidence.benchmark_only)
        except Exception:
            pass
        finally:
            registry.invalidate_discovery()

    async def fail(error: TimeoutError | RouterError) -> dict:
        if isinstance(error, TimeoutError):
            result["timed_out"] = True
            result["error"] = "The request timed out."
        else:
            result["error"] = error.message
            if error.status == 429:
                result["rate_limited"] = True
                result["cooldown_until"] = getattr(error, "cooldown_until", None)
                await gateway.record_failure(route, error, None)  # only rests the route: a limit says nothing about it
                return finish()
        await record(False)
        return finish()

    try:
        if run.cancelled or run.attempted >= run.max_requests:
            return None
        run.attempted += 1
        result["attempts"] = 1
        public_id = "toolu_probe_" + secrets.token_hex(6)
        try:
            message, captured = await _turn(
                gateway, evidence, protocol.to_chat(_body_one(), model_id=route.model_id, upstream_tool_ids={}),
                timeout, public_id)
        except (TimeoutError, RouterError) as error:
            return await fail(error)
        first_ms = result["first_ms"] = captured.get("first_ms")
        tool_blocks = [block for block in message["content"] if block["type"] == "tool_use"]
        if (len(tool_blocks) != 1 or tool_blocks[0]["name"] != PROBE_TOOL
                or message["stop_reason"] != "tool_use" or not captured.get("upstream_id")):
            result["error"] = "The model did not return the requested streaming tool call."
            await record(False)
            return finish()
        result["tool_call"] = True
        if not (await probe_status(registry, evidence, run.include_disabled))[0]:
            result["error"] = "The route is no longer eligible for the tool result."
            return finish()
        marker = "probe_" + secrets.token_hex(6)
        payload_two = protocol.to_chat(
            _body_two(public_id, tool_blocks[0]["input"], marker),
            model_id=route.model_id, upstream_tool_ids={public_id: captured["upstream_id"]})
        if run.cancelled or run.attempted >= run.max_requests:
            result["error"] = "The request cap was reached before the tool result."
            await record(False)
            return finish()
        run.attempted += 1
        result["attempts"] = 2
        try:
            reply, _ = await _turn(gateway, evidence, payload_two, timeout, "toolu_probe_result")
            text = "".join(block["text"] for block in reply["content"] if block["type"] == "text")
            if reply["stop_reason"] != "end_turn" or text.strip() != marker:
                raise RouterError(502, "The model did not echo the synthetic tool result.")
            result["tool_result"] = True
        except (TimeoutError, RouterError) as error:
            return await fail(error)
        result["passed"] = True
        await record(True)
        return finish()
    except asyncio.CancelledError:
        raise
    except Exception:
        result["error"] = "The probe failed."
        await record(False)
        return finish()


def _elapsed_ms(started: float) -> float:
    return max(0.0, (time.monotonic() - started) * 1000.0)


def _body_one() -> dict:
    return {
        "max_tokens": 512,
        "system": "You are running a synthetic tool test. Call the freemodels_probe tool once with a short "
                  "value. Do not write an answer.",
        "messages": [{"role": "user", "content": "Call the freemodels_probe tool now."}],
        "tools": [{
            "name": PROBE_TOOL,
            "description": "Harmless synthetic test tool used only to check streaming tool calls.",
            "input_schema": {"type": "object", "properties": {"value": {"type": "string"}},
                             "required": ["value"], "additionalProperties": False},
        }],
        "tool_choice": {"type": "tool", "name": PROBE_TOOL, "disable_parallel_tool_use": True},
    }


def _body_two(public_id: str, tool_input: dict, marker: str) -> dict:
    return {
        "max_tokens": 512,
        "system": "You are running a synthetic tool test. Reply with exactly the text of the tool result.",
        "messages": [
            {"role": "user", "content": "Call the freemodels_probe tool now."},
            {"role": "assistant", "content": [
                {"type": "tool_use", "id": public_id, "name": PROBE_TOOL, "input": tool_input},
            ]},
            {"role": "user", "content": [
                {"type": "tool_result", "tool_use_id": public_id, "content": marker},
            ]},
        ],
    }


async def _turn(gateway: Gateway, evidence: RouteEvidence, payload: dict[str, Any],
                timeout: int, public_id: str) -> tuple[dict, dict]:
    captured: dict[str, Any] = {}
    started = time.monotonic()

    def new_tool_id(upstream_id: str) -> str:
        captured["upstream_id"] = upstream_id
        return public_id

    translator = protocol.ChatStream("freemodels-probe", new_tool_id=new_tool_id)

    async def run() -> dict:
        response = await gateway.open_chat(evidence, payload, timeout=timeout)
        try:
            async with aclosing(chat_events(response)) as events:
                async for chunk in events:
                    if "first_ms" not in captured and not says_nothing(chunk):
                        captured["first_ms"] = _elapsed_ms(started)
                    try:
                        translator.feed(chunk)
                    except RouterError as error:
                        if is_exhaustion(error.status, chunk):
                            limit = rate_error(evidence.key.router,
                                               cooldown_until(response.headers, chunk, time.time()))
                            limit.answered = response  # type: ignore[attr-defined]
                            raise limit from None
                        raise error from None
            translator.finish()
            return translator.result()
        finally:
            with anyio.CancelScope(shield=True):
                await response.aclose()

    message = await asyncio.wait_for(run(), timeout=timeout)
    return message, captured
