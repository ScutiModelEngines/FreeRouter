"""Responses: answer back in OpenAI's output items and typed stream events."""
from __future__ import annotations

import json
import time
import uuid
from typing import Any

from ..errors import RouterError
from .common import OpenAIWire, prompt_tokens
from .responses_request import CUSTOM_INPUT, Tools, translate

INCOMPLETE = {"max_tokens": "max_output_tokens", "refusal": "content_filter"}
ECHOED = {"instructions": None, "max_output_tokens": None, "metadata": {}, "parallel_tool_calls": True,
          "reasoning": None, "temperature": None, "text": {"format": {"type": "text"}}, "tool_choice": "auto",
          "tools": [], "top_p": None}


class ResponsesWire(OpenAIWire):
    def __init__(self, body: object) -> None:
        self._tools = Tools()
        super().__init__(body)
        self._head = {"id": f"resp_{uuid.uuid4().hex}", "object": "response", "created_at": int(time.time()),
                      "model": self.body.get("model"), "previous_response_id": None, "store": False,
                      "truncation": "disabled",
                      **{name: default if self.body.get(name) is None else self.body[name]
                         for name, default in ECHOED.items()}}
        self._sequence = 0
        self._items: dict[int, dict[str, Any]] = {}  # content block index -> output item
        self._texts: dict[int, str] = {}  # what each open block has sent so far
        self._end: dict[str, Any] = {}

    def _request(self, body: dict) -> dict[str, Any]:
        return translate(body, self._tools)

    def _response(self, status: str, output: list, usage: dict | None = None, error: dict | None = None,
                  reason: str | None = None) -> dict[str, Any]:
        return {**self._head, "status": status, "output": output, "usage": _usage(usage) if usage else None,
                "error": error, "incomplete_details": {"reason": reason} if reason else None}

    def _finished(self, output: list, stop: str, usage: dict) -> dict[str, Any]:
        reason = INCOMPLETE.get(stop)
        return self._response("incomplete" if reason else "completed", output, usage, reason=reason)

    def _send(self, kind: str, **fields: Any) -> bytes:
        data = json.dumps({"type": kind, "sequence_number": self._sequence, **fields})
        self._sequence += 1
        return f"event: {kind}\ndata: {data}\n\n".encode()

    def _item(self, block: dict[str, Any]) -> dict[str, Any]:
        """The empty output item of a content block."""
        if block["type"] == "text":
            return {"type": "message", "id": f"msg_{uuid.uuid4().hex}", "status": "in_progress",
                    "role": "assistant", "content": []}
        tool = self._tools.original(block["name"])
        prefix, field = ("ctc", "input") if tool.custom else ("fc", "arguments")
        item = {"type": "custom_tool_call" if tool.custom else "function_call", "id": f"{prefix}_{uuid.uuid4().hex}",
                "status": "in_progress", "call_id": block["id"], "name": tool.name, field: ""}
        if tool.namespace:
            item["namespace"] = tool.namespace
        return item

    def event(self, event: dict[str, Any]) -> bytes:
        kind, index = event["type"], event.get("index")
        if kind == "message_start":
            started = self._response("in_progress", [])
            return self._send("response.created", response=started) + self._send("response.in_progress", response=started)
        if kind == "content_block_start":
            item = self._items[index] = self._item(event["content_block"])
            self._texts[index] = ""
            out = self._send("response.output_item.added", output_index=index, item=item)
            if item["type"] == "message":
                out += self._send("response.content_part.added", item_id=item["id"], output_index=index,
                                  content_index=0, part=_text_part(""))
            return out
        if kind == "content_block_delta":
            return self._delta(index, event["delta"])
        if kind == "content_block_stop":
            return self._stop(index)
        if kind == "message_delta":
            self._end = {"stop": event["delta"]["stop_reason"], "usage": event["usage"]}
        if kind == "message_stop":
            response = self._finished([self._items[key] for key in sorted(self._items)], **self._end)
            return self._send(f"response.{response['status']}", response=response)
        return b""

    def _delta(self, index: int, delta: dict[str, Any]) -> bytes:
        item = self._items[index]
        text = delta["text"] if delta["type"] == "text_delta" else delta["partial_json"]
        self._texts[index] += text
        where = {"item_id": item["id"], "output_index": index, "delta": text}
        if item["type"] == "message":
            return self._send("response.output_text.delta", **where, content_index=0, logprobs=[])
        if item["type"] == "function_call":
            return self._send("response.function_call_arguments.delta", **where)
        return b""  # a custom tool's text is only known once its JSON wrapper is whole

    def _stop(self, index: int) -> bytes:
        item, text = self._items[index], self._texts.pop(index)
        where = {"item_id": item["id"], "output_index": index}
        if item["type"] == "message":
            out = self._send("response.output_text.done", **where, content_index=0, text=text, logprobs=[])
            out += self._send("response.content_part.done", **where, content_index=0, part=_text_part(text))
            _fill(item, text)
        elif item["type"] == "function_call":
            _fill(item, text or "{}")
            out = self._send("response.function_call_arguments.done", **where, name=item["name"],
                             arguments=item["arguments"])
        else:
            _fill(item, _custom_text(json.loads(text or "{}")))
            out = self._send("response.custom_tool_call_input.delta", **where, delta=item["input"])
            out += self._send("response.custom_tool_call_input.done", **where, input=item["input"])
        return out + self._send("response.output_item.done", output_index=index, item=item)

    def error(self, error: RouterError) -> bytes:
        detail = {"code": error.openai_code() or "server_error", "message": error.message}
        done = [item for _, item in sorted(self._items.items()) if item["status"] == "completed"]
        return self._send("response.failed", response=self._response("failed", done, error=detail))

    def whole(self, message: dict[str, Any]) -> dict[str, Any]:
        output = []
        for block in message["content"]:
            item = self._item(block)
            if block["type"] == "text":
                _fill(item, block["text"])
            elif item["type"] == "custom_tool_call":
                _fill(item, _custom_text(block["input"]))
            else:
                _fill(item, json.dumps(block["input"], ensure_ascii=False))
            output.append(item)
        return self._finished(output, message["stop_reason"], message["usage"])


def _text_part(text: str) -> dict[str, Any]:
    return {"type": "output_text", "text": text, "annotations": [], "logprobs": []}


def _fill(item: dict[str, Any], text: str) -> None:
    item["status"] = "completed"
    if item["type"] == "message":
        item["content"] = [_text_part(text)]
    else:
        item["arguments" if item["type"] == "function_call" else "input"] = text


def _custom_text(value: dict[str, Any]) -> str:
    text = value.get(CUSTOM_INPUT)
    return text if isinstance(text, str) else json.dumps(value, ensure_ascii=False)


def _usage(usage: dict[str, Any]) -> dict[str, Any]:
    prompt, cached = prompt_tokens(usage)
    output = usage.get("output_tokens", 0)
    return {"input_tokens": prompt, "input_tokens_details": {"cached_tokens": cached}, "output_tokens": output,
            "output_tokens_details": {"reasoning_tokens": 0}, "total_tokens": prompt + output}
