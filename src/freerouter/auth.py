"""The admin sign-in and the client keys for /v1. No message here ever holds a password, key or token."""
from __future__ import annotations

import asyncio
import hashlib
import secrets
import time
from collections.abc import Callable
from pathlib import Path

from scuti_tool_common.admin_auth import AdminAuth, AttemptGate, AuthError
from scuti_tool_common.tokens import TokenStore
from starlette.requests import Request
from starlette.responses import Response

from .errors import RouterError
from .web_request import same_origin

COOKIE = "freerouter_session"
SESSION_TTL = 12 * 3600


def _digest(token: str) -> bytes:
    return hashlib.sha256(token.encode()).digest()


def set_cookie(response: Response, request: Request, token: str) -> None:
    response.set_cookie(COOKIE, token, max_age=SESSION_TTL, path="/", httponly=True, samesite="strict",
                        secure=request.url.scheme == "https")


class Auth:
    def __init__(self, data_dir: Path | str) -> None:
        self.admin = AdminAuth(Path(data_dir))
        self.clients = TokenStore(Path(data_dir) / "tokens.json", "fr_")
        self._gate = AttemptGate()
        # shortcut: sessions live in memory, so a restart signs the admin out; store the digests if that hurts.
        self._sessions: dict[bytes, float] = {}  # token digest -> expiry

    def _drop_expired(self) -> None:
        now = time.monotonic()
        self._sessions = {digest: expires for digest, expires in self._sessions.items() if expires > now}

    async def setup(self, code: str, password: str) -> str:
        """Set the first admin password with the code from the logs, and sign in."""
        return await self._session_after(lambda: self.admin.setup(code, password))

    async def sign_in(self, password: str) -> str:
        """A new session token. RouterError: 401 for a wrong password, 429 after too many."""
        # setup only accepts ASCII, and anything else (a lone surrogate) could fail to encode
        return await self._session_after(lambda: isinstance(password, str) and password.isascii()
                                         and self.admin.check_password(password))

    async def _session_after(self, verify: Callable[[], bool]) -> str:
        try:
            await self._gate.check(verify)
        except AuthError as error:
            raise RouterError(error.status, str(error), "60" if error.status == 429 else None) from None
        self._drop_expired()
        token = secrets.token_urlsafe(32)
        self._sessions[_digest(token)] = time.monotonic() + SESSION_TTL
        return token

    def sign_out(self, token: str | None) -> None:
        if token:
            self._sessions.pop(_digest(token), None)

    async def require_admin(self, request: Request) -> None:
        """A live session, not called from another site. Changing routes also call `require_ui`."""
        if not same_origin(request):
            raise RouterError(403, "Requests from another site are not allowed.")
        self._drop_expired()
        token = request.cookies.get(COOKIE)
        if not token or _digest(token) not in self._sessions:
            raise RouterError(401, "Sign in first.")

    async def require_client(self, request: Request) -> dict:
        """The client key's row, without its hash."""
        scheme, _, value = request.headers.get("authorization", "").partition(" ")
        token = value.strip() if scheme.lower() == "bearer" else ""
        token = token or request.headers.get("x-api-key", "")
        row = await asyncio.to_thread(self.clients.lookup, token) if token else None
        if row is None:
            raise RouterError(401, "A valid client key is required.")
        if wait := self.clients.throttle(row):
            raise RouterError(429, "This client key is over its rate limit.", str(wait))
        return {name: value for name, value in row.items() if name != "hash"}
