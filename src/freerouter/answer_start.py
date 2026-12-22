"""Reads an answer up to its first real chunk, so a provider that fails inside a 200 answer can still be replaced."""
from __future__ import annotations

import time
from collections.abc import AsyncIterator
from contextlib import aclosing

import anyio
import httpx

from .errors import RouterError
from .limits import cooldown_until, error_code_strings, is_exhaustion, rate_error
from .streaming import chat_events


def _says_nothing(chunk: dict) -> bool:
    """A chunk that only opens the message, such as {"delta": {"role": "assistant", "content": ""}}."""
    choices = chunk.get("choices")
    if chunk.get("error") is not None or not isinstance(choices, list):
        return False
    return all(isinstance(choice, dict) and not choice.get("finish_reason")
               and isinstance(delta := choice.get("delta") or {}, dict)
               and not any(value for name, value in delta.items() if name != "role") for choice in choices)


def _failure(router: str, chunk: dict, headers: httpx.Headers) -> RouterError:
    if is_exhaustion(502, chunk):
        return rate_error(router, cooldown_until(headers, chunk, time.time()))
    if "context_length_exceeded" in error_code_strings(chunk):
        error = RouterError(400, "prompt is too long: The selected FreeModels route rejected the context.", final=True)
        error.route_rejected = error.context_limit = True  # type: ignore[attr-defined]
        return error
    return RouterError(502, f"The {router} connection answered with an error instead of a message.")


async def _replay(head: list[dict], rest: AsyncIterator[dict]) -> AsyncIterator[dict]:
    async with aclosing(rest):
        for chunk in head:
            yield chunk
        async for chunk in rest:
            yield chunk


async def started_answer(router: str, response: httpx.Response) -> AsyncIterator[dict]:
    """All chunks of an answer that really started. Otherwise closes the response and raises RouterError."""
    rest = chat_events(response)
    head: list[dict] = []
    try:
        async for chunk in rest:
            head.append(chunk)
            if not _says_nothing(chunk):
                break
        if not head or _says_nothing(head[-1]):
            raise RouterError(502, f"The {router} connection sent an empty answer.")
        if head[-1].get("error") is not None:
            raise _failure(router, head[-1], response.headers)
        return _replay(head, rest)
    except BaseException as error:
        with anyio.CancelScope(shield=True):
            await rest.aclose()
            await response.aclose()
        if isinstance(error, httpx.HTTPError):
            raise RouterError(502, f"The {router} stream ended early.") from None
        raise
