"""Pure translation between Anthropic Messages and OpenAI Chat Completions."""
from __future__ import annotations

from .request import to_chat, trailing_tool_results
from .stream import ChatStream

__all__ = ["ChatStream", "to_chat", "trailing_tool_results"]
