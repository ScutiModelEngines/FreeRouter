"""Chat Completions: request to the Anthropic format, answer back."""
from __future__ import annotations

import json
import time
import uuid
from typing import Any

from ..errors import RouterError
from .common import (Conversation, OpenAIWire, content_blocks, data_frame, function_tool, prompt_tokens, refuse,
                     tool_choice, tool_use)

FINISH = {"end_turn": "stop", "max_tokens": "length", "tool_use": "tool_calls", "refusal": "content_filter"}


class ChatWire(OpenAIWire):
    def __init__(self, body: object) -> None:
        super().__init__(body)
        self._head = {"id": f"chatcmpl-{uuid.uuid4().hex}", "created": int(time.time()), "model": self.body.get("model")}
        self._usage = bool((self.body.get("stream_options") or {}).get("include_usage"))
        self._calls: dict[int, int] = {}  # content block index -> tool call index
        self._bare: set[int] = set()  # blocks of calls that sent no arguments yet
        self._end: dict[str, Any] = {}

    def _request(self, body: dict) -> dict[str, Any]:
        if body.get("n") not in (None, 1):
            raise refuse("FreeRouter gives one answer per request; n must be 1.")
        if body.get("logprobs") or body.get("top_logprobs"):
            raise refuse("FreeRouter does not support logprobs.")
        if "audio" in (body.get("modalities") or ()):
            raise refuse("FreeRouter does not support audio output.")
        if body.get("functions") or body.get("function_call"):
            raise refuse("functions and function_call are not supported; use tools and tool_choice.")
        if not isinstance(body.get("stream_options") or {}, dict):
            raise TypeError
        tools = [_tool(tool) for tool in body.get("tools") or []]
        talk = Conversation()
        for message in body["messages"]:
            _add(talk, message)
        choice = body.get("tool_choice")
        name = choice["function"]["name"] if isinstance(choice, dict) and choice.get("type") == "function" else None
        stop = body.get("stop")
        return {"model": body.get("model"), "stream": body.get("stream"), **talk.fields(), "tools": tools or None,
                "tool_choice": tool_choice(choice, name, tools, body.get("parallel_tool_calls")),
                "max_tokens": body.get("max_completion_tokens") or body.get("max_tokens"),
                "temperature": body.get("temperature"), "top_p": body.get("top_p"),
                "stop_sequences": [stop] if isinstance(stop, str) else stop,
                "response_format": body.get("response_format")}

    def _chunk(self, delta: dict[str, Any] | None, finish: str | None = None, usage: dict | None = None) -> bytes:
        choices = [] if delta is None else [{"index": 0, "delta": delta, "logprobs": None, "finish_reason": finish}]
        chunk = {**self._head, "object": "chat.completion.chunk", "choices": choices}
        if self._usage:
            chunk["usage"] = usage
        return data_frame(json.dumps(chunk))

    def _arguments(self, index: int, text: str) -> bytes:
        return self._chunk({"tool_calls": [{"index": self._calls[index], "function": {"arguments": text}}]})

    def event(self, event: dict[str, Any]) -> bytes:
        kind, index = event["type"], event.get("index")
        if kind == "message_start":
            return self._chunk({"role": "assistant", "content": ""})
        if kind == "content_block_start" and event["content_block"]["type"] == "tool_use":
            block = event["content_block"]
            self._calls[index] = len(self._calls)
            self._bare.add(index)
            return self._chunk({"tool_calls": [{"index": self._calls[index], "id": block["id"], "type": "function",
                                                "function": {"name": block["name"], "arguments": ""}}]})
        if kind == "content_block_delta":
            delta = event["delta"]
            if delta["type"] == "text_delta":
                return self._chunk({"content": delta["text"]})
            self._bare.discard(index)
            return self._arguments(index, delta["partial_json"])
        if kind == "content_block_stop" and index in self._bare:
            return self._arguments(index, "{}")
        if kind == "message_delta":
            self._end = event["usage"]
            return self._chunk({}, FINISH[event["delta"]["stop_reason"]])
        if kind == "message_stop":
            return (self._chunk(None, usage=_usage(self._end)) if self._usage else b"") + data_frame("[DONE]")
        return b""

    def error(self, error: RouterError) -> bytes:
        return data_frame(json.dumps(error.openai_body()))

    def whole(self, message: dict[str, Any]) -> dict[str, Any]:
        text = "".join(block["text"] for block in message["content"] if block["type"] == "text")
        calls = [{"id": block["id"], "type": "function",
                  "function": {"name": block["name"], "arguments": json.dumps(block["input"], ensure_ascii=False)}}
                 for block in message["content"] if block["type"] == "tool_use"]
        answer: dict[str, Any] = {"role": "assistant", "content": text or (None if calls else ""), "refusal": None}
        if calls:
            answer["tool_calls"] = calls
        return {**self._head, "object": "chat.completion",
                "choices": [{"index": 0, "message": answer, "logprobs": None,
                             "finish_reason": FINISH[message["stop_reason"]]}],
                "usage": _usage(message["usage"])}


def _usage(usage: dict[str, Any]) -> dict[str, Any]:
    prompt, cached = prompt_tokens(usage)
    output = usage.get("output_tokens", 0)
    return {"prompt_tokens": prompt, "completion_tokens": output, "total_tokens": prompt + output,
            "prompt_tokens_details": {"cached_tokens": cached}}


def _tool(tool: dict[str, Any]) -> dict[str, Any]:
    if tool.get("type") != "function":
        raise refuse(f"Unsupported tool type: {tool.get('type')!r}.")
    return function_tool(tool["function"])


def _add(talk: Conversation, message: dict[str, Any]) -> None:
    role = message["role"]
    if role == "tool":
        talk.add("user", [{"type": "tool_result", "tool_use_id": message["tool_call_id"],
                           "content": content_blocks(message.get("content"))}])
        return
    calls = message.get("tool_calls") or [] if role == "assistant" else []
    content = message.get("content")
    blocks = [] if calls and not content else content_blocks(content)
    for call in calls:
        if call.get("type", "function") != "function":
            raise refuse(f"Unsupported tool call type: {call['type']!r}.")
        blocks.append(tool_use(call["id"], call["function"]["name"], call["function"]["arguments"]))
    talk.add(role, blocks)
