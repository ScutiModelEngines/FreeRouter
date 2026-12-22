"""Anthropic Messages request to OpenAI Chat Completions translation for FreeModels."""
from __future__ import annotations

import json
from typing import Any, Mapping

from .errors import RouterError


def trailing_tool_results(body: dict) -> tuple[str, ...]:
    """Return the tool-use ids answered by the trailing user message only."""
    if not isinstance(body, dict):
        return ()
    messages = body.get("messages")
    if not isinstance(messages, list) or not messages:
        return ()
    message = messages[-1]
    if not isinstance(message, dict) or message.get("role") != "user":
        return ()
    content = message.get("content")
    if not isinstance(content, list):
        return ()
    ids: list[str] = []
    for block in content:
        if not isinstance(block, dict):
            continue
        if block.get("type") != "tool_result":
            continue
        value = block.get("tool_use_id")
        if not isinstance(value, str) or not value:
            raise RouterError(400, "Malformed request body.")
        ids.append(value)
    return tuple(ids)


def to_chat(body: dict, *, model_id: str, upstream_tool_ids: Mapping[str, str]) -> dict[str, Any]:
    """Return an OpenAI Chat Completions request for an Anthropic Messages request."""
    try:
        return _to_chat(body, model_id, upstream_tool_ids)
    except RouterError:
        raise
    except (AttributeError, KeyError, TypeError, ValueError) as error:
        raise RouterError(400, "Malformed request body.") from error


def _to_chat(body: dict, model_id: str, upstream_tool_ids: Mapping[str, str]) -> dict[str, Any]:
    if not isinstance(body, dict):
        raise TypeError
    if not isinstance(model_id, str) or not model_id:
        raise RouterError(400, "Malformed request body.")
    tools, tool_names = _tools(body.get("tools"))
    choice, parallel = _tool_choice(body.get("tool_choice"), tool_names, bool(tools))
    messages: list[dict[str, Any]] = []
    system = _system_text(body.get("system"))
    if system:
        messages.append({"role": "system", "content": system})
    messages += _messages(body["messages"], upstream_tool_ids)
    payload: dict[str, Any] = {"model": model_id, "messages": messages, "stream": True,
                               "stream_options": {"include_usage": True}}
    if body.get("max_tokens") is not None:
        payload["max_tokens"] = body["max_tokens"]
    for key in ("temperature", "top_p"):
        if body.get(key) is not None:
            payload[key] = body[key]
    if body.get("stop_sequences"):
        payload["stop"] = body["stop_sequences"]
    if tools:
        payload["tools"] = tools
        payload["parallel_tool_calls"] = parallel
        if choice is not None:
            payload["tool_choice"] = choice
    return payload


def _system_text(system: Any) -> str:
    if system is None:
        return ""
    if isinstance(system, str):
        return system
    if not isinstance(system, list):
        raise TypeError
    parts: list[str] = []
    for block in system:
        if not isinstance(block, dict):
            raise TypeError
        if block["type"] != "text":
            raise RouterError(400, f"Unsupported content block type: {block['type']!r}.")
        if not isinstance(block["text"], str):
            raise TypeError
        parts.append(block["text"])
    return "\n\n".join(parts)


def _tools(value: Any) -> tuple[list[dict[str, Any]], set[str]]:
    if value is None:
        return [], set()
    if not isinstance(value, list):
        raise TypeError
    tools: list[dict[str, Any]] = []
    names: set[str] = set()
    for tool in value:
        if not isinstance(tool, dict):
            raise TypeError
        if "input_schema" not in tool:
            label = tool.get("type") or tool.get("name") or "unknown"
            raise RouterError(400, f"Unsupported tool type: {label}.")
        name = tool["name"]
        schema = tool["input_schema"]
        description = tool.get("description") or ""
        if not isinstance(name, str) or not isinstance(description, str) or not isinstance(schema, dict):
            raise TypeError
        names.add(name)
        tools.append({"type": "function", "function": {"name": name, "description": description,
                                                      "parameters": schema}})
    return tools, names


def _tool_choice(value: Any, tool_names: set[str], has_tools: bool) -> tuple[Any, bool]:
    if value is None:
        return None, True
    if not isinstance(value, dict):
        raise TypeError
    if not has_tools:
        raise RouterError(400, "tool_choice requires tools.")
    kind = value["type"]
    disable_parallel = value.get("disable_parallel_tool_use", False)
    if not isinstance(disable_parallel, bool):
        raise TypeError
    if kind == "auto":
        choice: Any = "auto"
    elif kind == "any":
        choice = "required"
    elif kind == "none":
        choice = "none"
    elif kind == "tool":
        name = value["name"]
        if not isinstance(name, str) or name not in tool_names:
            raise RouterError(400, f"Tool choice names an unknown tool: {name!r}.")
        choice = {"type": "function", "function": {"name": name}}
    else:
        raise RouterError(400, f"Unsupported tool choice type: {kind!r}.")
    return choice, not disable_parallel


def _messages(messages: Any, upstream_tool_ids: Mapping[str, str]) -> list[dict[str, Any]]:
    if not isinstance(messages, list):
        raise TypeError
    out: list[dict[str, Any]] = []
    for message in messages:
        if not isinstance(message, dict):
            raise TypeError
        role = message["role"]
        content = message["content"]
        if role == "assistant":
            out.append(_assistant(content, upstream_tool_ids))
        elif role == "user":
            out += _user(content, upstream_tool_ids)
        elif role == "system":
            out.append({"role": "system", "content": _role_text(content)})
        else:
            raise RouterError(400, f"Unsupported message role: {role!r}.")
    return out


def _role_text(content: Any) -> str:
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
    if isinstance(value, str) and value:
        return value
    raise RouterError(400, "Unresolved tool id.")


def _user(content: Any, upstream_tool_ids: Mapping[str, str]) -> list[dict[str, Any]]:
    if isinstance(content, str):
        return [{"role": "user", "content": content}]
    if not isinstance(content, list):
        raise TypeError
    out: list[dict[str, Any]] = []
    pending: list[str] = []

    def flush() -> None:
        if pending:
            out.append({"role": "user", "content": "\n".join(pending)})
            pending.clear()

    for block in content:
        if not isinstance(block, dict):
            raise TypeError
        kind = block["type"]
        if kind == "text":
            text = block["text"]
            if not isinstance(text, str):
                raise TypeError
            pending.append(text)
        elif kind == "tool_result":
            flush()
            out.append(_tool_result(block, upstream_tool_ids))
        else:
            raise RouterError(400, f"Unsupported content block type: {kind!r}.")
    flush()
    return out


def _tool_result(block: dict[str, Any], upstream_tool_ids: Mapping[str, str]) -> dict[str, Any]:
    tool_call_id = _upstream_id(block["tool_use_id"], upstream_tool_ids)
    content = block.get("content")
    if content is None:
        text = ""
    elif isinstance(content, str):
        text = content
    elif isinstance(content, list):
        parts: list[str] = []
        for inner in content:
            if not isinstance(inner, dict):
                raise TypeError
            if inner["type"] != "text":
                raise RouterError(400, f"Unsupported content block type: {inner['type']!r}.")
            value = inner["text"]
            if not isinstance(value, str):
                raise TypeError
            parts.append(value)
        text = "\n".join(parts)
    else:
        raise TypeError
    if block.get("is_error"):
        text = f"Error: {text}"
    return {"role": "tool", "tool_call_id": tool_call_id, "content": text}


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
