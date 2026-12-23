"""A Responses request in the Anthropic format, and the names its tools had."""
from __future__ import annotations

import hashlib
from typing import Any, NamedTuple

from .common import Conversation, content_blocks, function_tool, refuse, tool_choice, tool_use

CUSTOM_INPUT = "input"  # the one field that carries a custom tool's free text
MAX_NAME = 64  # the longest tool name Chat Completions takes
# OpenAI runs these itself. Codex always offers some, so they are left out instead of refused.
HOSTED = ("web_search", "file_search", "code_interpreter", "image_generation", "tool_search", "mcp", "computer")
STATEFUL = ("previous_response_id", "conversation", "background", "prompt")


class Tool(NamedTuple):
    name: str
    namespace: str | None
    custom: bool


class Tools:
    """Chat models know only flat function tools: maps namespaced and custom tools to those and back."""

    def __init__(self) -> None:
        self.offered: list[dict[str, Any]] = []
        self._original: dict[str, Tool] = {}

    @staticmethod
    def flat(name: Any, namespace: Any = None) -> str:
        if not isinstance(name, str) or not name:
            raise TypeError
        full = f"{namespace}__{name}" if namespace else name
        if len(full) <= MAX_NAME:
            return full
        return full[:MAX_NAME - 9] + "_" + hashlib.sha256(full.encode()).hexdigest()[:8]

    def original(self, flat: str) -> Tool:
        return self._original.get(flat) or Tool(flat, None, False)

    def add(self, tool: dict[str, Any], namespace: str | None = None) -> None:
        kind = tool["type"]
        if kind == "namespace" and namespace is None:
            for inner in tool["tools"]:
                self.add(inner, tool["name"])
            return
        if kind.startswith(HOSTED):
            return
        if kind not in ("function", "custom"):
            raise refuse(f"Unsupported tool type: {kind!r}.")
        flat = self.flat(tool["name"], namespace)
        self._original[flat] = Tool(tool["name"], namespace, kind == "custom")
        self.offered.append(function_tool(tool if kind == "function" else _as_function(tool), flat))


def _as_function(tool: dict[str, Any]) -> dict[str, Any]:
    form = tool.get("format") or {}
    description = tool.get("description") or ""
    if form.get("type") == "grammar":
        description += f"\n\nThe input must follow this {form.get('syntax')} grammar:\n{form.get('definition')}"
    return {"description": description, "parameters": {
        "type": "object", "properties": {CUSTOM_INPUT: {"type": "string", "description": "The tool's whole input."}},
        "required": [CUSTOM_INPUT]}}


def translate(body: dict[str, Any], tools: Tools) -> dict[str, Any]:
    for field in STATEFUL:
        if body.get(field):
            raise refuse(f"FreeRouter keeps no responses, so {field} is not supported; send the whole input.")
    for tool in body.get("tools") or []:
        tools.add(tool)
    talk = Conversation()
    items = body["input"]
    for item in [{"role": "user", "content": items}] if isinstance(items, str) else items:
        _add(talk, item)
    choice = body.get("tool_choice")
    name = None
    if isinstance(choice, dict) and choice.get("type") in ("function", "custom"):
        name = tools.flat(choice["name"], choice.get("namespace"))
    return {"model": body.get("model"), "stream": body.get("stream"), **talk.fields(body.get("instructions")),
            "tools": tools.offered or None,
            "tool_choice": tool_choice(choice, name, tools.offered, body.get("parallel_tool_calls")),
            "max_tokens": body.get("max_output_tokens"), "temperature": body.get("temperature"),
            "top_p": body.get("top_p"), "response_format": _format((body.get("text") or {}).get("format"))}


def _add(talk: Conversation, item: dict[str, Any]) -> None:
    kind = item.get("type", "message")
    if kind == "message":
        talk.add(item["role"], content_blocks(item["content"]))
    elif kind == "function_call":
        talk.add("assistant", [tool_use(item["call_id"], Tools.flat(item["name"], item.get("namespace")),
                                        item["arguments"])])
    elif kind == "custom_tool_call":
        talk.add("assistant", [{"type": "tool_use", "id": item["call_id"], "input": {CUSTOM_INPUT: item["input"]},
                                "name": Tools.flat(item["name"], item.get("namespace"))}])
    elif kind in ("function_call_output", "custom_tool_call_output"):
        talk.add("user", [{"type": "tool_result", "tool_use_id": item["call_id"],
                           "content": content_blocks(item["output"])}])
    elif kind not in ("reasoning", "web_search_call"):  # these two say nothing to another model
        raise refuse(f"Unsupported input item: {kind!r}.")


def _format(form: dict[str, Any] | None) -> dict[str, Any] | None:
    """The text format, in the shape Chat Completions uses."""
    if not form or form["type"] == "text":
        return None
    if form["type"] != "json_schema":
        return form
    return {"type": "json_schema", "json_schema": {name: value for name, value in form.items() if name != "type"}}
