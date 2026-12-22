"""Pure translation between Anthropic Messages and OpenAI Chat Completions for FreeModels."""
from __future__ import annotations

from .protocol_request import to_chat, trailing_tool_results
from .protocol_stream import FINISH_REASONS, INVALID_ARGUMENTS, MALFORMED_CHUNK, ChatStream

__all__ = ["ChatStream", "FINISH_REASONS", "INVALID_ARGUMENTS", "MALFORMED_CHUNK", "to_chat", "trailing_tool_results"]
