"""Finds an answer that is only a lost tool call: its input as text, or the provider's note that it refused the call."""
from __future__ import annotations

import json
import re
from collections.abc import AsyncIterator

import anyio
import httpx

from ..answer_start import replay
from ..errors import RouterError

# shortcut: a longer lost call (a whole file to write) passes as text; raise this if such answers show up.
MAX_HELD_TEXT = 4000
# A provider sends this as the answer when it read the model's tool call wrongly.
REFUSED_CALL = "\u26a0 Could not execute tool(s):"
_FIRST_KEY = re.compile(r'\{\s*"([^"]*)"')
_BEFORE_FIRST_KEY = re.compile(r'\{\s*(?:"[^"]*)?\Z')


def tool_schemas(payload: dict) -> list[dict]:
    """The input schemas of the tools a Chat Completions request lets the model call."""
    if payload.get("tool_choice") == "none" or payload.get("response_format"):
        return []
    schemas = [tool["function"].get("parameters") or {} for tool in payload.get("tools") or []]
    return [schema for schema in schemas if isinstance(schema.get("properties"), dict)]


def may_be_lost(text: str, schemas: list[dict]) -> bool:
    start = text.lstrip()[:len(REFUSED_CALL)]
    return REFUSED_CALL.startswith(start) or may_be_input(text, schemas)


def may_be_input(text: str, schemas: list[dict]) -> bool:
    """True while the start of an answer can still become the input of one of the tools."""
    text = text.lstrip()
    if not text:
        return True
    if len(text) > MAX_HELD_TEXT:
        return False
    key = _FIRST_KEY.match(text)
    if key:
        return any(key[1] in schema["properties"] for schema in schemas)
    return bool(_BEFORE_FIRST_KEY.match(text))


def is_input(text: str, schemas: list[dict]) -> bool:
    try:
        value = json.loads(text)
    except (ValueError, RecursionError):
        return False
    return isinstance(value, dict) and bool(value) and any(
        value.keys() <= schema["properties"].keys() and value.keys() >= set(schema.get("required") or ())
        for schema in schemas)


def _text_of(chunk: dict) -> str | None:
    """The text a chunk adds; None when it holds anything that settles the answer, such as a real tool call."""
    choices = chunk.get("choices") or []
    if chunk.get("error") is not None or not isinstance(choices, list):
        return None
    text = ""
    for choice in choices:
        delta = (choice.get("delta") or {}) if isinstance(choice, dict) else None
        if not isinstance(delta, dict) or delta.get("tool_calls"):
            return None
        content = delta.get("content") or ""
        if not isinstance(content, str):
            return None
        text += content
    return text


async def refuse_lost_call(router: str, response: httpx.Response, chunks: AsyncIterator[dict],
                           schemas: list[dict]) -> AsyncIterator[dict]:
    """All chunks of an answer that is not a lost call. Otherwise closes the response and raises RouterError."""
    head: list[dict] = []
    text = ""
    try:
        async for chunk in chunks:
            head.append(chunk)
            added = _text_of(chunk)
            if added is None or not may_be_lost(text := text + added, schemas):
                return replay(head, chunks)
        if is_input(text, schemas) or text.lstrip().startswith(REFUSED_CALL):
            raise RouterError(502, f"The {router} route sent a tool call as text.")
        return replay(head, chunks)
    except BaseException as error:
        with anyio.CancelScope(shield=True):
            await chunks.aclose()
            await response.aclose()
        if isinstance(error, httpx.HTTPError):
            raise RouterError(502, f"The {router} stream ended early.") from None
        raise
