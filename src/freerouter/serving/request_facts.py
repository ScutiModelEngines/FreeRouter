"""What the router needs to know of a request in the Anthropic format before it picks a route."""
from __future__ import annotations

from typing import Any


def estimate_tokens(body: dict) -> int:
    """A rough prompt size: four characters a token, plus a flat amount for each image or document."""
    chars = 0
    media = 0

    def visit(value: Any) -> None:
        nonlocal chars, media
        if isinstance(value, str):
            chars += len(value)
        elif isinstance(value, list):
            for item in value:
                visit(item)
        elif isinstance(value, dict):
            kind = value.get("type")
            if kind == "image":
                media += 1000
            elif kind == "document":
                media += 2000
            else:
                for item in value.values():
                    visit(item)

    visit(body.get("system"))
    visit(body.get("messages"))
    visit(body.get("tools"))
    return max(1, chars // 4 + media)


def tool_ids(body: dict) -> list[str]:
    ids: list[str] = []
    seen: set[str] = set()
    messages = body.get("messages")
    if not isinstance(messages, list):
        return ids
    for message in messages:
        if not isinstance(message, dict):
            continue
        content = message.get("content")
        if not isinstance(content, list):
            continue
        for block in content:
            if not isinstance(block, dict):
                continue
            kind = block.get("type")
            value = block.get("id") if kind == "tool_use" else block.get("tool_use_id") if kind == "tool_result" else None
            if isinstance(value, str) and value and value not in seen:
                seen.add(value)
                ids.append(value)
    return ids


def has_images(body: dict) -> bool:
    """An image in a user message or in one of its tool results."""
    def found(content: Any) -> bool:
        return isinstance(content, list) and any(
            isinstance(block, dict) and (block.get("type") == "image"
                                         or block.get("type") == "tool_result" and found(block.get("content")))
            for block in content)

    messages = body.get("messages")
    return isinstance(messages, list) and any(
        isinstance(message, dict) and message.get("role") == "user" and found(message.get("content"))
        for message in messages)
