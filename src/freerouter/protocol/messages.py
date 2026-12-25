"""The messages of an Anthropic request as OpenAI chat messages."""
from __future__ import annotations

import json
from typing import Any, Mapping

from ..errors import RouterError

_IMAGE_NOTE = "[image not supported by this route]"
_DOCUMENT_NOTE = "[document not supported by this route]"
_THINKING = ("thinking", "redacted_thinking")


def chat_messages(messages: Any, upstream_tool_ids: Mapping[str, str], images: bool) -> list[dict[str, Any]]:
    if not isinstance(messages, list):
        raise TypeError
    out: list[dict[str, Any]] = []
    for message in messages:
        if not isinstance(message, dict):
            raise TypeError
        role = message["role"]
        content = message["content"]
        if role == "assistant":
            if _only_thinking(content):
                continue
            out.append(_assistant(content, upstream_tool_ids))
        elif role == "user":
            out += _user(content, upstream_tool_ids, images)
        elif role == "system":
            out.append({"role": "system", "content": role_text(content)})
        else:
            raise RouterError(400, f"Unsupported message role: {role!r}.")
    return out


def role_text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if not isinstance(content, list):
        raise TypeError
    parts: list[str] = []
    for block in content:
        if not isinstance(block, dict):
            raise TypeError
        if block["type"] != "text":
            raise RouterError(400, f"Unsupported content block type: {block['type']!r}.")
        text = block["text"]
        if not isinstance(text, str):
            raise TypeError
        parts.append(text)
    return "\n\n".join(parts)


def _upstream_id(public_id: Any, mapping: Mapping[str, str]) -> str:
    if not isinstance(public_id, str) or not public_id:
        raise RouterError(400, "Malformed request body.")
    value = mapping.get(public_id)
    # An ID without a pin (old or foreign history) goes upstream unchanged.
    return value if isinstance(value, str) and value else public_id


def _part(block: Any, images: bool) -> str | dict[str, Any]:
    """Return the text, or the ``image_url`` part, of a user or tool-result block."""
    if not isinstance(block, dict):
        raise TypeError
    kind = block["type"]
    if kind == "text":
        text = block["text"]
        if not isinstance(text, str):
            raise TypeError
        return text
    if kind == "image":
        url = _image_url(block["source"]) if images else None
        return {"type": "image_url", "image_url": {"url": url}} if url else _IMAGE_NOTE
    if kind == "document":
        return _document_text(block["source"])
    raise RouterError(400, f"Unsupported content block type: {kind!r}.")


def _image_url(source: Any) -> str | None:
    kind = source["type"]
    if kind == "base64":
        media_type, data = source["media_type"], source["data"]
        if not isinstance(media_type, str) or not isinstance(data, str):
            raise TypeError
        return f"data:{media_type};base64,{data}"
    if kind == "url":
        url = source["url"]
        if not isinstance(url, str):
            raise TypeError
        return url
    return None


def _document_text(source: Any) -> str:
    kind = source["type"]
    if kind == "text":
        data = source["data"]
        if not isinstance(data, str):
            raise TypeError
        return data
    if kind == "content":
        content = source["content"]
        if isinstance(content, str):
            return content
        if all(block["type"] == "text" for block in content):
            return role_text(content)
    return _DOCUMENT_NOTE


def _user(content: Any, upstream_tool_ids: Mapping[str, str], images: bool) -> list[dict[str, Any]]:
    if isinstance(content, str):
        return [{"role": "user", "content": content}]
    if not isinstance(content, list):
        raise TypeError
    out: list[dict[str, Any]] = []
    pending: list[str | dict[str, Any]] = []
    tool_images: list[dict[str, Any]] = []

    def flush() -> None:
        if pending:
            out.append({"role": "user", "content": _content(pending)})
            pending.clear()

    for block in content:
        if not isinstance(block, dict):
            raise TypeError
        kind = block["type"]
        if kind == "tool_result":
            flush()
            message, found = _tool_result(block, upstream_tool_ids, images)
            out.append(message)
            tool_images += found
        elif kind not in _THINKING:
            pending.append(_part(block, images))
    flush()
    if tool_images:
        _add_tool_images(out, tool_images)
    return out


def _content(parts: list[str | dict[str, Any]]) -> str | list[dict[str, Any]]:
    if all(isinstance(part, str) for part in parts):
        return "\n".join(parts)
    return [{"type": "text", "text": part} if isinstance(part, str) else part for part in parts]


def _add_tool_images(out: list[dict[str, Any]], images: list[dict[str, Any]]) -> None:
    """Put tool-result images in a user message right after the last tool message.

    A chat tool message holds text only.
    """
    index = max(i for i, message in enumerate(out) if message["role"] == "tool") + 1
    if index == len(out):
        out.append({"role": "user", "content": images})
        return
    content = out[index]["content"]
    if isinstance(content, str):
        content = [{"type": "text", "text": content}]
    out[index]["content"] = images + content


def _tool_result(block: dict[str, Any], upstream_tool_ids: Mapping[str, str],
                 images: bool) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    tool_call_id = _upstream_id(block["tool_use_id"], upstream_tool_ids)
    content = block.get("content")
    parts: list[str | dict[str, Any]] = []
    if isinstance(content, str):
        parts = [content]
    elif isinstance(content, list):
        parts = [_part(inner, images) for inner in content]
    elif content is not None:
        raise TypeError
    text = "\n".join(part for part in parts if isinstance(part, str))
    if block.get("is_error"):
        text = f"Error: {text}"
    message = {"role": "tool", "tool_call_id": tool_call_id, "content": text}
    return message, [part for part in parts if not isinstance(part, str)]


def _only_thinking(content: Any) -> bool:
    """True for a turn that has nothing left after thinking blocks are dropped."""
    return isinstance(content, list) and bool(content) and all(
        isinstance(block, dict) and block.get("type") in _THINKING for block in content)


def _assistant(content: Any, upstream_tool_ids: Mapping[str, str]) -> dict[str, Any]:
    if isinstance(content, str):
        return {"role": "assistant", "content": content}
    if not isinstance(content, list):
        raise TypeError
    texts: list[str] = []
    calls: list[dict[str, Any]] = []
    for block in content:
        if not isinstance(block, dict):
            raise TypeError
        kind = block["type"]
        if kind in _THINKING:
            continue
        if kind == "text":
            text = block["text"]
            if not isinstance(text, str):
                raise TypeError
            texts.append(text)
        elif kind == "tool_use":
            call_id = _upstream_id(block["id"], upstream_tool_ids)
            name = block["name"]
            if not isinstance(name, str) or not name:
                raise TypeError
            calls.append({"id": call_id, "type": "function",
                          "function": {"name": name, "arguments": json.dumps(block["input"])}})
        else:
            raise RouterError(400, f"Unsupported content block type: {kind!r}.")
    text = "\n".join(texts)
    if calls:
        return {"role": "assistant", "content": text or None, "tool_calls": calls}
    return {"role": "assistant", "content": text}
