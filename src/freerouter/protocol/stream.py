"""OpenAI Chat Completions stream chunks to Anthropic stream events for FreeModels."""
from __future__ import annotations

import uuid
from typing import Any, Callable

from ..errors import RouterError
from .chunk import FINISH_REASONS, MALFORMED_CHUNK, Usage, read_chunk
from .tool_call import ToolCall

class ChatStream:
    def __init__(self, public_model: str, *, new_tool_id: Callable[[str], str]) -> None:
        self.public_model = public_model
        self._new_tool_id = new_tool_id
        self.done = False
        self.error: RouterError | None = None
        self.message: dict[str, Any] = {
            "id": f"msg_{uuid.uuid4().hex}", "type": "message", "role": "assistant", "model": public_model,
            "content": [], "stop_reason": None, "stop_sequence": None,
            "usage": {"input_tokens": 0, "output_tokens": 0},
        }
        self._started = False
        self._seq = 0
        self._text: list[str] | None = None
        self._text_index: int | None = None
        self._calls: dict[int, ToolCall] = {}
        self._active: list[ToolCall] = []
        self._usage = Usage()
        self._finish_reason: str | None = None

    def feed(self, chunk: dict) -> list[dict[str, Any]]:
        if self.error is not None:
            raise self.error
        if self.done:
            return []
        seq = self._seq
        self._seq += 1
        events = self._start_events()
        try:
            events += self._feed(chunk, seq)
        except RouterError as error:
            self.error, self.done = error, True
            raise
        except (AttributeError, KeyError, TypeError, ValueError) as error:
            bridge = RouterError(502, MALFORMED_CHUNK)
            self.error, self.done = bridge, True
            raise bridge from error
        return events

    def finish(self) -> list[dict[str, Any]]:
        """Finish the message after the upstream [DONE] marker."""
        if self.error is not None:
            raise self.error
        if self.done:
            return []
        events = self._start_events()
        try:
            if self._finish_reason is None:
                raise RouterError(502, "The model stream ended without a finish reason.")
            events += self._close_text()
            for call in list(self._active):
                events += self._close_call(call)
            for call in self._calls.values():
                if call.block_index is None or not call.closed:
                    raise RouterError(502, "The model stream sent an incomplete tool call.")
            has_tool = any(block["type"] == "tool_use" for block in self.message["content"])
            stop = FINISH_REASONS[self._finish_reason]
            if stop == "tool_use" and not has_tool:
                raise RouterError(502, "The model stream finished without a tool call.")
            if stop == "end_turn" and has_tool:
                stop = "tool_use"
            prompt, completion, cached = self._usage
            usage = {"input_tokens": max(prompt - cached, 0), "output_tokens": completion,
                     "cache_read_input_tokens": cached, "cache_creation_input_tokens": 0}
            self.message.update(stop_reason=stop, usage=usage)
            self.done = True
            return events + [
                {"type": "message_delta", "delta": {"stop_reason": stop, "stop_sequence": None}, "usage": usage},
                {"type": "message_stop"},
            ]
        except RouterError as error:
            self.error, self.done = error, True
            raise
        except (AttributeError, KeyError, TypeError, ValueError) as error:
            bridge = RouterError(502, "The model stream sent an incomplete tool call.")
            self.error, self.done = bridge, True
            raise bridge from error

    def result(self) -> dict[str, Any]:
        if self.error is not None:
            raise self.error
        if not self.done:
            error = RouterError(502, "The model stream ended early.")
            self.error, self.done = error, True
            raise error
        return self.message

    def skip_start(self) -> None:
        """The caller has already sent the message_start event."""
        self._started = True

    def partial(self) -> dict[str, Any]:
        """The message so far, also of a broken answer, whose open text block is not joined yet."""
        if self._text is not None:
            self.message["content"][self._text_index]["text"] = "".join(self._text)
        return self.message

    def _start_events(self) -> list[dict[str, Any]]:
        if self._started:
            return []
        self._started = True
        return [{"type": "message_start", "message": {**self.message, "content": []}}]

    def _feed(self, chunk: Any, seq: int) -> list[dict[str, Any]]:
        usage, delta, finish_reason = read_chunk(chunk)
        if usage is not None:
            self._usage = usage
        if delta is None:
            return []
        if None not in (finish_reason, self._finish_reason) and self._finish_reason != finish_reason:
            raise RouterError(502, "The model stream sent conflicting finish reasons.")
        if self._finish_reason is not None and (delta.get("content") or delta.get("tool_calls")):
            raise RouterError(502, "The model stream sent content after finishing.")
        events = self._delta(delta, seq)
        if finish_reason is not None:
            self._finish_reason = finish_reason
        return events

    def _delta(self, delta: dict[str, Any], seq: int) -> list[dict[str, Any]]:
        role = delta.get("role")
        if role is not None and role != "assistant":
            raise RouterError(502, "Unsupported message role in stream.")
        events: list[dict[str, Any]] = []
        content = delta.get("content")
        if content is not None:
            if not isinstance(content, str):
                raise RouterError(502, "The model stream sent malformed text.")
            events += self._text_delta(content)
        tool_calls = delta.get("tool_calls")
        if tool_calls is not None:
            if not isinstance(tool_calls, list):
                raise RouterError(502, "The model stream sent malformed tool calls.")
            indices = {item["index"] for item in tool_calls
                       if isinstance(item, dict) and isinstance(item.get("index"), int)
                       and not isinstance(item.get("index"), bool)}
            for item in tool_calls:
                events += self._tool_delta(item, seq, indices)
        return events

    def _text_delta(self, text: str) -> list[dict[str, Any]]:
        if not text:
            return []
        events: list[dict[str, Any]] = []
        if self._text is None:
            events += self._close_active()
            block_index = len(self.message["content"])
            self.message["content"].append({"type": "text", "text": ""})
            self._text = []
            self._text_index = block_index
            events.append({"type": "content_block_start", "index": block_index,
                           "content_block": {"type": "text", "text": ""}})
        self._text.append(text)
        events.append({"type": "content_block_delta", "index": self._text_index,
                       "delta": {"type": "text_delta", "text": text}})
        return events

    def _close_text(self) -> list[dict[str, Any]]:
        if self._text is None:
            return []
        index = self._text_index
        self.message["content"][index]["text"] = "".join(self._text)
        self._text = None
        self._text_index = None
        return [{"type": "content_block_stop", "index": index}]

    def _close_active(self) -> list[dict[str, Any]]:
        events: list[dict[str, Any]] = []
        for call in list(self._active):
            events += self._close_call(call)
        return events

    def _close_call(self, call: ToolCall) -> list[dict[str, Any]]:
        if call.closed:
            return []
        if call.block_index is None or call.public_id is None or not call.name:
            raise RouterError(502, "The model stream sent an incomplete tool call.")
        events = self._argument_delta(call, call.flush())
        self.message["content"][call.block_index]["input"] = call.input()
        call.closed = True
        if call in self._active:
            self._active.remove(call)
        return events + [{"type": "content_block_stop", "index": call.block_index}]

    @staticmethod
    def _argument_delta(call: ToolCall, text: str) -> list[dict[str, Any]]:
        if not text or call.block_index is None:  # sent when the call starts
            return []
        return [{"type": "content_block_delta", "index": call.block_index,
                 "delta": {"type": "input_json_delta", "partial_json": text}}]

    def _tool_delta(self, item: Any, seq: int, chunk_indices: set[int]) -> list[dict[str, Any]]:
        if not isinstance(item, dict):
            raise RouterError(502, "The model stream sent malformed tool calls.")
        index = item.get("index")
        if not isinstance(index, int) or isinstance(index, bool) or index < 0:
            raise RouterError(502, "The model stream sent a tool call without a valid index.")
        call = self._calls.get(index)
        if call is None:
            call = ToolCall(index)
            self._calls[index] = call
        if call.closed:
            raise RouterError(502, "The model stream sent a tool call delta after it ended.")
        events = self._argument_delta(call, call.merge(item))
        if call.block_index is None and call.upstream_id is not None and call.name:
            events += self._start_call(call, seq, chunk_indices)
        return events

    def _start_call(self, call: ToolCall, seq: int, chunk_indices: set[int]) -> list[dict[str, Any]]:
        events = self._close_text()
        for active in list(self._active):
            if active.started_seq < seq and active.index not in chunk_indices:
                events += self._close_call(active)
        public_id = self._new_tool_id(call.upstream_id or "")
        if not isinstance(public_id, str) or not public_id:
            raise RouterError(502, "FreeRouter could not assign a tool call id.")
        call.public_id = public_id
        block_index = len(self.message["content"])
        call.block_index = block_index
        call.started_seq = seq
        self.message["content"].append({"type": "tool_use", "id": public_id, "name": call.name, "input": {}})
        self._active.append(call)
        events.append({"type": "content_block_start", "index": block_index,
                       "content_block": {"type": "tool_use", "id": public_id, "name": call.name, "input": {}}})
        buffered = call.arguments()
        if buffered:
            events.append({"type": "content_block_delta", "index": block_index,
                           "delta": {"type": "input_json_delta", "partial_json": buffered}})
        return events
