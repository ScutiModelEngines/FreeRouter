"""Helpers for reading and checking incoming requests."""
from __future__ import annotations

import json
import re

from starlette.requests import Request

from .errors import RouterError

MAX_BODY = 64 * 1024 * 1024
SIGN_IN_BODY = 16 * 1024  # calls anyone can make before signing in
SESSION_HEADERS = ("x-claude-code-session-id", "session-id", "x-session-id")  # Claude Code, Codex, any other app
NO_STORE = {"cache-control": "no-store"}
SESSION_ID = re.compile(r"[A-Za-z0-9._-]{1,128}")


async def read_body(request: Request, limit: int = MAX_BODY) -> bytearray:
    body = bytearray()
    async for chunk in request.stream():
        body += chunk
        if len(body) > limit:
            raise RouterError(413, f"The request body is larger than {limit // 1024} KiB.")
    return body


async def read_json(request: Request, limit: int = MAX_BODY) -> object:
    body = await read_body(request, limit)
    try:
        return json.loads(body)
    except RecursionError:
        raise RouterError(400, "The request body is nested too deeply.") from None
    except ValueError as error:
        raise RouterError(400, "The request body is not valid JSON.") from error


async def body_fields(request: Request, allowed: set[str], required: set[str] | None = None,
                      limit: int = MAX_BODY) -> dict:
    data = await read_json(request, limit)
    if not isinstance(data, dict):
        raise RouterError(400, "The request body must be a JSON object.")
    if set(data) - allowed:
        raise RouterError(400, "The request body has unsupported fields.")
    if required and required - set(data):
        raise RouterError(400, f"Missing required fields: {', '.join(sorted(required - set(data)))}.")
    return data


def same_origin(request: Request) -> bool:
    """No Origin (same-origin GET, or ServiceHub's proxy, which drops it), or one that matches Host."""
    origin = request.headers.get("origin")
    host = request.headers.get("host", "")
    return origin is None or origin in (f"http://{host}", f"https://{host}")


def require_ui(request: Request) -> None:
    """For every changing admin call. The custom header forces a preflight on other sites."""
    if request.headers.get("x-freerouter-ui") != "1":
        raise RouterError(403, "The X-FreeRouter-UI header is required.")
    if not same_origin(request):
        raise RouterError(403, "Requests from another site are not allowed.")


def session_id(request: Request) -> str:
    session = next(filter(None, map(request.headers.get, SESSION_HEADERS)), "")
    return session if SESSION_ID.fullmatch(session) else ""
