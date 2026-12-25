"""How one API format reads a request and writes the answer. The router itself works in the Anthropic format."""
from __future__ import annotations

from typing import Any, Protocol

from ..errors import RouterError
from ..streaming import error_frame, event_frame, ping_frame


class Wire(Protocol):
    openai: bool  # errors go back in the OpenAI shape
    request: Any  # the request in the Anthropic format

    def event(self, event: dict[str, Any]) -> bytes:
        """The frames for one Anthropic stream event; may be empty."""

    def ping(self) -> bytes: ...

    def error(self, error: RouterError) -> bytes: ...

    def whole(self, message: dict[str, Any]) -> dict[str, Any]:
        """The body of an answer that is not streamed."""


class AnthropicWire:
    openai = False

    def __init__(self, body: object) -> None:
        self.request = body

    def event(self, event: dict[str, Any]) -> bytes:
        return event_frame(event)

    def ping(self) -> bytes:
        return ping_frame()

    def error(self, error: RouterError) -> bytes:
        return error_frame(error)

    def whole(self, message: dict[str, Any]) -> dict[str, Any]:
        return message
