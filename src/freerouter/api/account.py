"""Admin sign-in (/api/auth) and client keys (/api/clients)."""
from __future__ import annotations

import asyncio
import time

from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Route

from ..auth import COOKIE, Auth, set_cookie
from ..errors import RouterError
from ..web_request import SIGN_IN_BODY, body_fields, require_ui

MAX_NAME = 100
MAX_RATE = 100_000  # calls per minute
MAX_EXPIRES_DAYS = 3650


def _number(body: dict, name: str, limit: int) -> int | None:
    value = body.get(name)
    if value is None:
        return None
    if type(value) is not int or not 1 <= value <= limit:
        raise RouterError(400, f"{name} must be a whole number from 1 to {limit}.")
    return value


def _name(body: dict) -> str:
    name = body["name"].strip() if isinstance(body["name"], str) else ""
    if not (name and len(name) <= MAX_NAME and name.isprintable()):
        raise RouterError(400, f"Enter a name of 1 to {MAX_NAME} characters.")
    return name


def routes(auth: Auth) -> list[Route]:
    async def state(request: Request) -> Response:
        try:
            await auth.require_admin(request)
            signed_in = True
        except RouterError:
            signed_in = False
        setup = await asyncio.to_thread(auth.admin.needs_setup)
        return JSONResponse({"setup": setup, "signed_in": signed_in})

    def signed_in_response(request: Request, token: str) -> Response:
        response = Response(status_code=204)
        set_cookie(response, request, token)
        return response

    async def setup(request: Request) -> Response:
        require_ui(request)
        body = await body_fields(request, {"code", "password"}, {"code", "password"}, limit=SIGN_IN_BODY)
        return signed_in_response(request, await auth.setup(body["code"], body["password"]))

    async def login(request: Request) -> Response:
        require_ui(request)
        body = await body_fields(request, {"password"}, {"password"}, limit=SIGN_IN_BODY)
        return signed_in_response(request, await auth.sign_in(body["password"]))

    async def logout(request: Request) -> Response:
        require_ui(request)
        await auth.require_admin(request)
        await auth.sign_out(request.cookies.get(COOKIE))
        response = Response(status_code=204)
        response.delete_cookie(COOKIE, path="/")
        return response

    async def list_clients(request: Request) -> Response:
        await auth.require_admin(request)
        return JSONResponse(await asyncio.to_thread(auth.clients.list))

    async def create_client(request: Request) -> Response:
        require_ui(request)
        await auth.require_admin(request)
        body = await body_fields(request, {"name", "rate", "expires_days"}, {"name"})
        name = _name(body)
        rate = _number(body, "rate", MAX_RATE)
        expires_days = _number(body, "expires_days", MAX_EXPIRES_DAYS)
        row = await asyncio.to_thread(auth.clients.create, name, rate, expires_days)
        return JSONResponse(row, headers={"cache-control": "no-store"})

    async def edit_client(request: Request) -> Response:
        """Changes only the fields that are sent; null removes the limit or the expiry."""
        require_ui(request)
        await auth.require_admin(request)
        body = await body_fields(request, {"name", "rate", "expires_days"})
        changes: dict = {}
        if "name" in body:
            changes["name"] = _name(body)
        if "rate" in body:
            changes["rate"] = _number(body, "rate", MAX_RATE)
        if "expires_days" in body:
            days = _number(body, "expires_days", MAX_EXPIRES_DAYS)
            changes["expires"] = days and int(time.time()) + days * 86400
        row = await asyncio.to_thread(auth.clients.edit, request.path_params["client_id"], changes)
        if row is None:
            raise RouterError(404, "Unknown client key.")
        return JSONResponse(row)

    async def rotate_client(request: Request) -> Response:
        require_ui(request)
        await auth.require_admin(request)
        row = await asyncio.to_thread(auth.clients.rotate, request.path_params["client_id"])
        if row is None:
            raise RouterError(404, "Unknown client key.")
        return JSONResponse(row, headers={"cache-control": "no-store"})

    async def delete_client(request: Request) -> Response:
        require_ui(request)
        await auth.require_admin(request)
        if not await asyncio.to_thread(auth.clients.revoke, request.path_params["client_id"]):
            raise RouterError(404, "Unknown client key.")
        return Response(status_code=204)

    return [
        Route("/api/auth", state, methods=["GET"]),
        Route("/api/auth/setup", setup, methods=["POST"]),
        Route("/api/auth/login", login, methods=["POST"]),
        Route("/api/auth/logout", logout, methods=["POST"]),
        Route("/api/clients", list_clients, methods=["GET"]),
        Route("/api/clients", create_client, methods=["POST"]),
        Route("/api/clients/{client_id}", edit_client, methods=["PUT"]),
        Route("/api/clients/{client_id}/rotate", rotate_client, methods=["POST"]),
        Route("/api/clients/{client_id}", delete_client, methods=["DELETE"]),
    ]
