"""The admin sign-in and the client keys for /v1. No message here ever holds a password, key or token."""
from __future__ import annotations

import asyncio
import secrets
from collections.abc import Callable
from pathlib import Path

from scuti_tool_common.admin_auth import AdminAuth, AttemptGate, AuthError
from starlette.requests import Request
from starlette.responses import Response

from .admin_sessions import AdminSessions
from .client_keys import ClientKeys
from .errors import RouterError
from .web_request import same_origin

COOKIE = "freerouter_session"
SESSION_TTL = 12 * 3600


def set_cookie(response: Response, request: Request, token: str) -> None:
    response.set_cookie(COOKIE, token, max_age=SESSION_TTL, path="/", httponly=True, samesite="strict",
                        secure=request.url.scheme == "https")


class Auth:
    def __init__(self, data_dir: Path | str) -> None:
        self.admin = AdminAuth(Path(data_dir))
        self.clients = ClientKeys(Path(data_dir) / "tokens.json", "fr_")
        self._gate = AttemptGate()
        self._sessions = AdminSessions(data_dir, SESSION_TTL)

    async def setup(self, code: str, password: str) -> str:
        """Set the first admin password with the code from the logs, and sign in."""
        token = await self._session_after(lambda: self.admin.setup(code, password))
        # A new password (first run or after a reset) ends every earlier session.
        await self._sessions.clear()
        await self._sessions.add(token)
        return token

    async def sign_in(self, password: str) -> str:
        """A new session token. RouterError: 401 for a wrong password, 429 after too many."""
        # setup only accepts ASCII, and anything else (a lone surrogate) could fail to encode
        return await self._session_after(lambda: self._matches(password))

    async def confirm(self, password: object) -> None:
        """Ask a signed-in admin again. RouterError: 403 for a wrong password, since 401 means signed out."""
        try:
            await self._check(lambda: self._matches(password))
        except RouterError as error:
            raise RouterError(403, "Wrong password.") if error.status == 401 else error from None

    def _matches(self, password: object) -> bool:
        return isinstance(password, str) and password.isascii() and self.admin.check_password(password)

    async def _check(self, verify: Callable[[], bool]) -> None:
        try:
            await self._gate.check(verify)
        except AuthError as error:
            raise RouterError(error.status, str(error), "60" if error.status == 429 else None) from None

    async def _session_after(self, verify: Callable[[], bool]) -> str:
        await self._check(verify)
        token = secrets.token_urlsafe(32)
        await self._sessions.add(token)
        return token

    async def sign_out(self, token: str | None) -> None:
        if token:
            await self._sessions.remove(token)

    async def require_admin(self, request: Request) -> None:
        """A live session, not called from another site. Changing routes also call `require_ui`."""
        if not same_origin(request):
            raise RouterError(403, "Requests from another site are not allowed.")
        token = request.cookies.get(COOKIE)
        if not token or not self._sessions.has(token):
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
