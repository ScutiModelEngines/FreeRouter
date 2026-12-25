"""Checks one OpenAI chat stream chunk and takes out what matters."""
from __future__ import annotations

from typing import Any, NamedTuple

from ..errors import RouterError, upstream_error

FINISH_REASONS = {"stop": "end_turn", "length": "max_tokens", "tool_calls": "tool_use",
                  "function_call": "tool_use", "content_filter": "refusal"}
MALFORMED_CHUNK = "The model stream sent a malformed chunk."


class Usage(NamedTuple):
    prompt: int = 0
    completion: int = 0
    cached: int = 0


class Chunk(NamedTuple):
    usage: Usage | None
    delta: dict[str, Any] | None  # None for a chunk without a choice
    finish_reason: str | None


def read_chunk(chunk: Any) -> Chunk:
    if not isinstance(chunk, dict):
        raise RouterError(502, MALFORMED_CHUNK)
    if chunk.get("error") is not None:
        raise _reported_error(chunk["error"])
    choices = chunk.get("choices")
    usage = chunk.get("usage")
    if choices is None and usage is None:
        raise RouterError(502, MALFORMED_CHUNK)
    if choices is None:
        choices = []
    if not isinstance(choices, list):
        raise RouterError(502, MALFORMED_CHUNK)
    counted = None if usage is None else _usage(usage)
    if not choices:
        return Chunk(counted, None, None)
    if len(choices) != 1:
        raise RouterError(502, "The model stream returned more than one choice.")
    return Chunk(counted, *_choice(choices[0]))


def _reported_error(detail: Any) -> RouterError:
    code = ""
    resets_at = None
    if isinstance(detail, dict):
        value = detail.get("code") or detail.get("type")
        if isinstance(value, str):
            code = value
        resets_at = detail.get("resets_at")
    return upstream_error(502, code, "The model service failed.", resets_at=resets_at)


def _choice(choice: Any) -> tuple[dict[str, Any], str | None]:
    if not isinstance(choice, dict):
        raise RouterError(502, MALFORMED_CHUNK)
    index = choice.get("index")
    if index is not None and (not isinstance(index, int) or isinstance(index, bool) or index != 0):
        raise RouterError(502, MALFORMED_CHUNK)
    delta = choice.get("delta")
    finish_reason = choice.get("finish_reason")
    if delta is None:
        if finish_reason is None:
            raise RouterError(502, MALFORMED_CHUNK)
        delta = {}
    if not isinstance(delta, dict):
        raise RouterError(502, MALFORMED_CHUNK)
    if finish_reason is not None and (not isinstance(finish_reason, str) or finish_reason not in FINISH_REASONS):
        raise RouterError(502, "The model stream stopped with an unknown reason.")
    return delta, finish_reason


def _usage(usage: Any) -> Usage:
    if not isinstance(usage, dict):
        raise RouterError(502, "The model stream sent malformed usage.")
    prompt = _count(usage.get("prompt_tokens"))
    completion = _count(usage.get("completion_tokens"))
    details = usage.get("prompt_tokens_details")
    if details is None:
        cached = 0
    elif isinstance(details, dict):
        cached = _count(details.get("cached_tokens"))
    else:
        raise RouterError(502, "The model stream sent malformed usage.")
    return Usage(prompt, completion, cached)


def _count(value: Any) -> int:
    if value is None:
        return 0
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        raise RouterError(502, "The model stream sent malformed usage.")
    return value
