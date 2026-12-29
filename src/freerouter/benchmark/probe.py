"""One benchmark probe: a synthetic streaming tool call, the answer to its result, and a few small tasks."""
from __future__ import annotations

import asyncio
import secrets
import time
from contextlib import aclosing
from typing import Any

import anyio

from .. import protocol
from ..answer_start import says_nothing
from ..choices import LABELS
from ..errors import RouterError
from ..gateway import Gateway
from ..limits import cooldown_until, is_exhaustion, rate_error
from ..registry import Registry, RouteEvidence
from ..streaming import chat_events
from .run import BenchmarkRun
from .tasks import NEEDED, TASKS, question, right_answers

PROBE_TOOL = "freemodels_probe"
QUICK_START = 20  # seconds a route gets for its first token when a later try with the full timeout follows


class _Silent(TimeoutError):
    """No first token within QUICK_START."""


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
                      evidence: RouteEvidence, *, quick: bool = False) -> dict | None:
    """The result row of one route; None when the run has no request left for it. `quick` gives up on a silent route
    without a verdict: the caller must test it again."""
    route = evidence.key
    timeout = run.timeout_seconds
    started = time.monotonic()
    result: dict[str, Any] = {
        "router": route.router, "model_id": route.model_id, "upstream_id": route.upstream_id,
        "passed": False, "tool_call": False, "tool_result": False, "tasks": None, "attempts": 0,
        "benchmark_only": evidence.benchmark_only,
        "first_ms": None, "total_ms": None, "rate_limited": False, "timed_out": False,
        "requeued": False, "cooldown_until": None, "error": None,
    }
    first_ms: float | None = None
    tested_ms: float | None = None  # without the tasks, whose length says nothing about the speed of the route

    def finish() -> dict:
        result["first_ms"] = first_ms
        result["total_ms"] = tested_ms or _elapsed_ms(started)
        return result

    async def record(passed: bool) -> None:
        try:
            await registry.records.record_probe(route, passed=passed, first_ms=first_ms,
                                        total_ms=tested_ms or _elapsed_ms(started),
                                        benchmark_only=evidence.benchmark_only)
        except Exception:
            pass

    async def fail(error: TimeoutError | RouterError) -> dict:
        if isinstance(error, _Silent):
            result["timed_out"] = result["requeued"] = True
            result["error"] = f"No answer within {QUICK_START} seconds. It is tested again with the full timeout."
            return finish()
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
                timeout, public_id, quick)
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
        eligible, retry_at = await probe_status(registry, evidence, run.include_disabled)
        if retry_at > time.time():  # another test of the same upstream hit a limit
            result["rate_limited"] = True
            result["cooldown_until"] = retry_at
            result["error"] = "Its provider reached a limit during the test."
            return finish()
        if not eligible:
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
        tested_ms = _elapsed_ms(started)
        if evidence.tier and not run.cancelled and run.attempted < run.max_requests:
            run.attempted += 1
            result["attempts"] = 3
            right = result["tasks"] = await _right_answers(gateway, evidence, timeout)
            # The tier the admin chose stays: the tasks are then only shown.
            if right is not None and right < NEEDED and await registry.chosen_tier(route) is None:
                result["error"] = (f"Solved {right} of {len(TASKS[evidence.tier])} small tasks for "
                                   f"{LABELS[evidence.tier]}; {NEEDED} are needed.")
                await record(False)
                return finish()
        result["passed"] = True
        await record(True)
        return finish()
    except asyncio.CancelledError:
        raise
    except Exception:
        result["error"] = "The probe failed."
        await record(False)
        return finish()


async def _right_answers(gateway: Gateway, evidence: RouteEvidence, timeout: int) -> int | None:
    """None when the route gave no complete answer: it did pass the tool test, so that alone does not fail it."""
    body = {"max_tokens": 4096, "messages": [{"role": "user", "content": question(evidence.tier)}]}
    try:
        reply, _ = await _turn(gateway, evidence, protocol.to_chat(
            body, model_id=evidence.key.model_id, upstream_tool_ids={}), timeout, "toolu_probe_tasks")
    except TimeoutError:
        return None
    except RouterError as error:
        if error.status == 429:
            await gateway.record_failure(evidence.key, error, None)
        return None
    if reply["stop_reason"] != "end_turn":
        return None
    return right_answers(evidence.tier, "".join(block["text"] for block in reply["content"] if block["type"] == "text"))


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
                timeout: int, public_id: str, quick: bool = False) -> tuple[dict, dict]:
    captured: dict[str, Any] = {}
    started = time.monotonic()

    def new_tool_id(upstream_id: str) -> str:
        captured["upstream_id"] = upstream_id
        return public_id

    translator = protocol.ChatStream("freemodels-probe", new_tool_id=new_tool_id)

    deadline = asyncio.get_running_loop().time() + timeout
    quick = quick and QUICK_START < timeout

    async def run(limit: asyncio.Timeout) -> dict:
        response = await gateway.open_chat(evidence, payload, timeout=timeout)
        try:
            async with aclosing(chat_events(response)) as events:
                async for chunk in events:
                    if "first_ms" not in captured and not says_nothing(chunk):
                        captured["first_ms"] = _elapsed_ms(started)
                        limit.reschedule(deadline)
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

    try:
        async with asyncio.timeout_at(deadline - timeout + QUICK_START if quick else deadline) as limit:
            return await run(limit), captured
    except TimeoutError:
        if quick and "first_ms" not in captured:
            raise _Silent from None
        raise
