"""/api/autoprobe: turn the automatic probes on or off, set the budget, show today's use."""
from __future__ import annotations

import asyncio

from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Route

from ..auth import Auth
from ..autoprobe import AutoProbe
from ..errors import RouterError
from ..web_request import body_fields, require_ui

MAX_DAILY_REQUESTS = 1000
_FIELDS = {"enabled", "daily_requests"}


def routes(auth: Auth, autoprobe: AutoProbe) -> list[Route]:
    async def status() -> Response:
        return JSONResponse(await asyncio.to_thread(autoprobe.status), headers={"cache-control": "no-store"})

    async def get(request: Request) -> Response:
        await auth.require_admin(request)
        return await status()

    async def put(request: Request) -> Response:
        await auth.require_admin(request)
        require_ui(request)
        body = await body_fields(request, _FIELDS, _FIELDS)
        enabled, daily = body["enabled"], body["daily_requests"]
        if type(enabled) is not bool or type(daily) is not int or not 0 <= daily <= MAX_DAILY_REQUESTS:
            raise RouterError(400, f"enabled must be true or false and daily_requests an integer from 0 to "
                                   f"{MAX_DAILY_REQUESTS}.")
        await autoprobe.configure(enabled, daily)
        return await status()

    return [
        Route("/api/autoprobe", get),
        Route("/api/autoprobe", put, methods=["PUT"]),
    ]
