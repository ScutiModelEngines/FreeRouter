"""/api/updates: the versions of the providers, a new check, an update now, and the automatic updates."""
from __future__ import annotations

import asyncio

from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Route

from ..auth import Auth
from ..errors import RouterError
from ..provider_updates import ProviderUpdates
from ..providers import PROVIDERS
from ..web_request import NO_STORE, body_fields, require_ui


def _provider_id(request: Request) -> str:
    provider_id = request.path_params["provider_id"]
    if provider_id not in PROVIDERS:
        raise RouterError(404, "Unknown provider.")
    return provider_id


def routes(auth: Auth, updates: ProviderUpdates) -> list[Route]:
    async def view() -> Response:
        return JSONResponse(await asyncio.to_thread(updates.view), headers=NO_STORE)

    async def ask(*install: str) -> Response:
        if not await asyncio.to_thread(updates.ask, *install):
            raise RouterError(409, "Provider updates are not set up on the server.")
        return await view()

    async def get(request: Request) -> Response:
        await auth.require_admin(request)
        return await view()

    async def check(request: Request) -> Response:
        require_ui(request)
        await auth.require_admin(request)
        return await ask()

    async def install(request: Request) -> Response:
        require_ui(request)
        await auth.require_admin(request)
        return await ask(_provider_id(request))

    async def put(request: Request) -> Response:
        require_ui(request)
        await auth.require_admin(request)
        provider_id = _provider_id(request)
        body = await body_fields(request, {"auto"}, {"auto"})
        if type(body["auto"]) is not bool:
            raise RouterError(400, "auto must be true or false.")
        await asyncio.to_thread(updates.set_auto, provider_id, body["auto"])
        return await view()

    return [
        Route("/api/updates", get),
        Route("/api/updates/check", check, methods=["POST"]),
        Route("/api/updates/{provider_id}", put, methods=["PUT"]),
        Route("/api/updates/{provider_id}/install", install, methods=["POST"]),
    ]
