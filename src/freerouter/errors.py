"""Errors in the shape the Anthropic and OpenAI APIs return them."""
from __future__ import annotations

import time
from datetime import datetime

TYPES = {400: "invalid_request_error", 401: "authentication_error", 403: "permission_error", 404: "not_found_error",
         413: "request_too_large", 429: "rate_limit_error", 503: "overloaded_error", 529: "overloaded_error"}
RATE_CODES = {"rate_limit_exceeded", "slow_down"}  # worth a retry
# What OpenAI apps look for in "code".
OPENAI_CODES = {401: "invalid_api_key", 413: "request_too_large", 429: "rate_limit_exceeded",
                503: "server_is_overloaded", 529: "server_is_overloaded"}
QUOTA_CODES = {"usage_limit_reached", "usage_not_included", "insufficient_quota"}  # a retry cannot help


class RouterError(Exception):
    """A failure that goes back to the app. `final` tells it not to retry."""

    openai = False  # set for a request in an OpenAI format
    account_quota = False

    def __init__(self, status: int, message: str, retry_after: str | None = None, final: bool = False) -> None:
        super().__init__(message)
        self.status = status
        self.message = message
        self.retry_after = retry_after
        self.final = final

    def openai_code(self) -> str | None:
        # upstream_error and the gateway word every context limit this way
        if self.message.startswith("prompt is too long"):
            return "context_length_exceeded"
        return OPENAI_CODES.get(self.status)

    def openai_body(self) -> dict:
        return {"error": {"message": self.message, "type": TYPES.get(self.status, "server_error"), "param": None,
                          "code": self.openai_code()}}

    def body(self) -> dict:
        if self.openai:
            return self.openai_body()
        return {"type": "error", "error": {"type": TYPES.get(self.status, "api_error"), "message": self.message}}


def upstream_error(status: int, code: str, message: str, retry_after: str | None = None,
                   resets_at: object = None) -> RouterError:
    """Translate an upstream failure. Claude Code compacts the chat only on the words "prompt is too long"."""
    if code == "context_length_exceeded" or "context window" in message.lower():
        return RouterError(400, f"prompt is too long: {message}")
    if code in QUOTA_CODES:
        return RouterError(429, message.rstrip(".") + _reset_note(resets_at), final=True)
    if code in RATE_CODES:
        status = 429
    return RouterError(status, message, retry_after if retry_after and retry_after.isdigit() else None)


def _reset_note(resets_at: object) -> str:
    """When the plan limit resets, in local time; empty when the backend gave no usable Unix time."""
    try:
        minutes = max(int(resets_at - time.time()) // 60, 0)
        moment = datetime.fromtimestamp(resets_at).strftime("%Y-%m-%d %H:%M")
    except (TypeError, ValueError, OverflowError, OSError):
        return ""
    return f". The limit resets {moment} (in {minutes // 60} h {minutes % 60} min)."
