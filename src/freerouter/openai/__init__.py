"""The OpenAI formats apps can speak to FreeRouter: Chat Completions and Responses."""
from .chat import ChatWire
from .responses import ResponsesWire

__all__ = ["ChatWire", "ResponsesWire"]
