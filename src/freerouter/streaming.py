"""Anthropic event-stream helpers: frames, idle ticks, SSE reading."""
from __future__ import annotations

import asyncio
import json
from contextlib import aclosing
from typing import Any, AsyncIterator, Coroutine, TypeVar

import anyio
import httpx
from starlette.responses import StreamingResponse

from .errors import RouterError

MAX_ERROR_BYTES = 64 * 1024
Item = TypeVar("Item")


class Opening:
    """An upstream open call in progress, so the caller can send pings while it waits."""

    def __init__(self, call: Coroutine[Any, Any, httpx.Response]) -> None:
        self.task = asyncio.ensure_future(call)

    async def wait(self, timeout: float) -> bool:
        """Wait up to `timeout` seconds. True when the call has ended."""
        done, _ = await asyncio.wait({self.task}, timeout=timeout)
        return bool(done)

    def response(self) -> httpx.Response:
        """The open response of an ended call; raises its failure."""
        return self.task.result()

    async def close(self) -> None:
        """Stop a call that still runs, and close the response it produced."""
        self.task.cancel()  # no effect on an ended call
        await asyncio.wait({self.task})
        if not self.task.cancelled() and not self.task.exception():
            await self.task.result().aclose()


async def without_stalls(source: AsyncIterator[Item], limit: float) -> AsyncIterator[Item]:
    """Pass items through; raise ReadTimeout after `limit` seconds without one."""
    async with aclosing(source):
        while True:
            try:
                async with asyncio.timeout(limit):
                    item = await anext(source)
            except StopAsyncIteration:
                return
            except TimeoutError:
                raise httpx.ReadTimeout("The answer went silent.") from None
            yield item


async def with_idle_ticks(source: AsyncIterator[Item], interval: float) -> AsyncIterator[Item | None]:
    """Pass items through and yield None after each `interval` seconds without one."""
    pending: asyncio.Future | None = None
    try:
        while True:
            pending = pending or asyncio.ensure_future(anext(source))
            ready, _ = await asyncio.wait({pending}, timeout=interval)
            if not ready:
                yield None
                continue
            finished, pending = pending, None
            try:
                yield finished.result()
            except StopAsyncIteration:
                return
    finally:
        if pending:
            pending.cancel()
            with anyio.CancelScope(shield=True):  # the source can only be closed once this read has ended
                await asyncio.wait({pending})


def _frame(event: tuple[str, dict]) -> bytes:
    name, data = event
    return f"event: {name}\ndata: {json.dumps(data)}\n\n".encode()


def ping_frame() -> bytes:
    return _frame(("ping", {"type": "ping"}))


def error_frame(error: RouterError) -> bytes:
    return _frame(("error", error.body()))


def event_frame(event: dict[str, Any]) -> bytes:
    kind = event.get("type")
    if kind == "error":
        return _frame(("error", event))
    return _frame((kind, event))


class FrameStream(StreamingResponse):
    """An event stream that always closes the upstream response, also on client disconnect."""

    def __init__(self, frames: AsyncIterator[bytes], opening: Opening) -> None:
        super().__init__(frames, media_type="text/event-stream",
                         headers={"cache-control": "no-cache", "x-should-retry": "false"})
        self.opening = opening

    async def __call__(self, scope, receive, send) -> None:
        try:
            await super().__call__(scope, receive, send)
        finally:
            with anyio.CancelScope(shield=True):
                try:
                    await self.body_iterator.aclose()
                finally:
                    await self.opening.close()


def parse_json(data: str | bytes) -> object:
    try:
        return json.loads(data)
    except (ValueError, RecursionError):
        return None


async def chat_events(response: httpx.Response) -> AsyncIterator[dict]:
    """Read Chat Completions SSE. Stop at [DONE] even if the connection stays open."""
    buffer = b""
    data: list[bytes] = []
    async for chunk in response.aiter_bytes():
        *lines, buffer = (buffer + chunk).split(b"\n")
        for line in lines:
            line = line.rstrip(b"\r")
            if line.startswith(b"data:"):
                data.append(line[5:].lstrip())
            elif not line and data:
                payload = b"\n".join(data)
                data.clear()
                if payload.strip() == b"[DONE]":
                    return
                event = parse_json(payload)
                if isinstance(event, dict):
                    yield event
    if buffer.startswith(b"data:"):
        data.append(buffer[5:].strip())
    if data and isinstance(event := parse_json(b"\n".join(data)), dict):
        yield event


async def read_limited(response: httpx.Response, limit: int = MAX_ERROR_BYTES) -> str:
    chunks = bytearray()
    try:
        async for chunk in response.aiter_bytes():
            chunks += chunk[:limit - len(chunks)]
            if len(chunks) >= limit:
                break
    except httpx.HTTPError:
        pass
    return chunks.decode("utf-8", errors="replace")
