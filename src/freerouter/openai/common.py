"""What both OpenAI formats share: request checks, message blocks and tool choices."""
from __future__ import annotations

import json
from typing import Any

from ..errors import RouterError

EMPTY_SCHEMA = {"type": "object", "properties": {}}


def refuse(message: str) -> RouterError:
    return RouterError(400, message, final=True)


def data_frame(data: str) -> bytes:
    return f"data: {data}\n\n".encode()


class OpenAIWire:
    openai = True

    def __init__(self, body: object) -> None:
        if not isinstance(body, dict):
            raise refuse("The request body must be a JSON object.")
        self.body = body
        try:
            self.request = {name: value for name, value in self._request(body).items() if value is not None}
        except (AttributeError, KeyError, TypeError, ValueError):
            raise refuse("Malformed request body.") from None

    def _request(self, body: dict) -> dict[str, Any]:
        raise NotImplementedError

    def ping(self) -> bytes:
        return b": ping\n\n"  # a comment, which every SSE reader skips


class Conversation:
    """Collects Anthropic messages. Leading system messages become the system prompt."""

    def __init__(self) -> None:
        self.system: list[str] = []
        self.messages: list[dict[str, Any]] = []

    def add(self, role: str, blocks: list[dict[str, Any]]) -> None:
        if role in ("system", "developer"):
            if not self.messages:
                self.system += [block["text"] for block in blocks]
                return
            role = "system"
        elif role not in ("user", "assistant"):
            raise refuse(f"Unsupported message role: {role!r}.")
        last = self.messages[-1] if self.messages else None
        # Parallel tool calls, and their results, each belong in one message.
        if last and last["role"] == role and (role == "assistant" or role == "user" and all(
                block["type"] == "tool_result" for block in last["content"] + blocks)):
            last["content"] += blocks
        else:
            self.messages.append({"role": role, "content": blocks})

    def fields(self, instructions: str | None = None) -> dict[str, Any]:
        system = [text for text in (instructions, *self.system) if text]
        return {"system": "\n\n".join(system) or None, "messages": self.messages}


def content_blocks(content: Any) -> list[dict[str, Any]]:
    """The Anthropic blocks for a text, or a part list of either OpenAI format."""
    if content is None:
        content = ""
    if isinstance(content, str):
        return [{"type": "text", "text": content}]
    if not isinstance(content, list):
        raise TypeError
    return [_block(part) for part in content]


def _block(part: dict[str, Any]) -> dict[str, Any]:
    kind = part["type"]
    if kind in ("text", "input_text", "output_text"):
        text = part["text"]
    elif kind == "refusal":
        text = part["refusal"]
    elif kind in ("image_url", "input_image"):
        image = part.get("image_url")
        return {"type": "image", "source": _source(image["url"] if isinstance(image, dict) else image)}
    elif kind in ("file", "input_file"):
        file = part["file"] if kind == "file" else part
        return {"type": "document", "source": _source(file.get("file_data") or file.get("file_url"))}
    else:
        raise refuse(f"Unsupported content part: {kind!r}.")
    if not isinstance(text, str):
        raise TypeError
    return {"type": "text", "text": text}


def _source(url: Any) -> dict[str, Any]:
    if not isinstance(url, str) or not url:
        raise refuse("Send images and files as a data URL or a web address; FreeRouter keeps no uploaded files.")
    if not url.startswith("data:"):
        return {"type": "url", "url": url}
    head, _, data = url[5:].partition(",")
    return {"type": "base64", "media_type": head.partition(";")[0], "data": data}


def tool_use(call_id: str, name: str, arguments: Any) -> dict[str, Any]:
    if not isinstance(arguments, str):
        raise TypeError
    try:
        value = json.loads(arguments) if arguments.strip() else {}
    except ValueError:
        value = arguments
    # Old history can hold broken arguments; they still go to the model as an object.
    return {"type": "tool_use", "id": call_id, "name": name,
            "input": value if isinstance(value, dict) else {"input": value}}


def function_tool(function: dict[str, Any], name: str | None = None) -> dict[str, Any]:
    return {"name": name or function["name"], "description": function.get("description") or "",
            "input_schema": function.get("parameters") or EMPTY_SCHEMA}


def tool_choice(value: Any, name: str | None, tools: list, parallel: Any) -> dict[str, Any] | None:
    """`name` is the one tool the request asks for, when `value` is an object."""
    if name is not None:
        choice = {"type": "tool", "name": name}
    elif value in (None, "auto", "none", "required"):
        choice = {"type": {"required": "any", None: "auto"}.get(value, value)}
    else:
        raise refuse("Unsupported tool_choice.")
    if not tools:
        if choice["type"] in ("any", "tool"):
            raise refuse("tool_choice requires tools.")
        return None  # apps send "auto" without tools too
    if parallel is False:
        choice["disable_parallel_tool_use"] = True
    return choice


def prompt_tokens(usage: dict[str, Any]) -> tuple[int, int]:
    """All prompt tokens, and how many of them were cached."""
    cached = usage.get("cache_read_input_tokens", 0)
    return usage.get("input_tokens", 0) + cached, cached
