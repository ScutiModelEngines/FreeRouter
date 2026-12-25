"""One tool call of a chat stream, put together from its deltas."""
from __future__ import annotations

import json
from typing import Any

from ..errors import RouterError
from .tool_arguments import ArgumentCleaner, NewlineCleaner

INVALID_ARGUMENTS = "The model stream returned invalid tool arguments."


class ToolCall:
    def __init__(self, index: int) -> None:
        self.index = index
        self.upstream_id: str | None = None
        self.public_id: str | None = None
        self.name = ""
        self.block_index: int | None = None
        self.started_seq = -1
        self.closed = False
        self._arguments: list[str] = []
        self._cleaner = ArgumentCleaner()
        self._newlines = NewlineCleaner()

    def merge(self, item: dict[str, Any]) -> str:
        """Take in one delta and return the argument text it adds."""
        upstream_id = item.get("id")
        if upstream_id is not None:
            if not isinstance(upstream_id, str) or not upstream_id:
                raise RouterError(502, "The model stream sent a malformed tool call id.")
            if self.upstream_id is None:
                self.upstream_id = upstream_id
            elif self.upstream_id != upstream_id:
                raise RouterError(502, "The model stream changed a tool call id.")
        kind = item.get("type")
        if kind is not None and kind != "function":
            raise RouterError(502, "Unsupported tool call type in stream.")
        function = item.get("function")
        if function is not None:
            if not isinstance(function, dict):
                raise RouterError(502, "The model stream sent malformed tool calls.")
            name = function.get("name")
            if name is not None:
                if not isinstance(name, str):
                    raise RouterError(502, "The model stream sent a malformed tool name.")
                if name:
                    if not self.name:
                        self.name = name
                    elif self.name != name:
                        raise RouterError(502, "The model stream changed a tool name.")
            arguments = function.get("arguments")
            if arguments is not None:
                if not isinstance(arguments, str):
                    raise RouterError(502, "The model stream sent malformed tool arguments.")
                return self._add(self._newlines.feed(self._cleaner.feed(arguments)))
        return ""

    def flush(self) -> str:
        """The argument text that was held back until the end."""
        return self._add(self._newlines.feed(self._cleaner.flush()) + self._newlines.flush())

    def arguments(self) -> str:
        return "".join(self._arguments)

    def input(self) -> dict[str, Any]:
        raw = self.arguments()
        if not raw.strip():
            return {}
        try:
            value = json.loads(raw)
        except ValueError as error:
            raise RouterError(502, INVALID_ARGUMENTS) from error
        if not isinstance(value, dict):
            raise RouterError(502, INVALID_ARGUMENTS)
        return value

    def _add(self, text: str) -> str:
        if text:
            self._arguments.append(text)
        return text
