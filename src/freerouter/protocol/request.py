"""Anthropic Messages request to OpenAI Chat Completions translation for FreeModels."""
from __future__ import annotations

from typing import Any, Mapping

from ..errors import RouterError
from .messages import chat_messages, role_text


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


def to_chat(body: dict, *, model_id: str, upstream_tool_ids: Mapping[str, str],
            images: bool = True) -> dict[str, Any]:
    """``images=False`` puts a note in place of each image."""
    try:
        return _to_chat(body, model_id, upstream_tool_ids, images)
    except RouterError:
        raise
    except (AttributeError, KeyError, TypeError, ValueError) as error:
        raise RouterError(400, "Malformed request body.") from error


def _to_chat(body: dict, model_id: str, upstream_tool_ids: Mapping[str, str],
             images: bool) -> dict[str, Any]:
    if not isinstance(body, dict):
        raise TypeError
    if not isinstance(model_id, str) or not model_id:
        raise RouterError(400, "Malformed request body.")
    tools, tool_names = _tools(body.get("tools"))
    choice, parallel = _tool_choice(body.get("tool_choice"), tool_names, bool(tools))
    messages: list[dict[str, Any]] = []
    system = "" if body.get("system") is None else role_text(body["system"])
    if system:
        messages.append({"role": "system", "content": system})
    messages += chat_messages(body["messages"], upstream_tool_ids, images)
    payload: dict[str, Any] = {"model": model_id, "messages": messages, "stream": True,
                               "stream_options": {"include_usage": True}}
    if body.get("max_tokens") is not None:
        payload["max_tokens"] = body["max_tokens"]
    for key in ("temperature", "top_p", "response_format"):  # the last only from OpenAI apps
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
