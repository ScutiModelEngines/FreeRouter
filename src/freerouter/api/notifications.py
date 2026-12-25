"""/api/notifications: the bell's list, and what was read or cleared."""
from __future__ import annotations

import asyncio
import time

from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Route

from ..auth import Auth
from ..errors import RouterError
from ..notifications import Notifications
from ..web_request import body_fields, require_ui

_FIELDS = {"at", "clear"}


def routes(auth: Auth, notifications: Notifications) -> list[Route]:
    async def get(request: Request) -> Response:
        await auth.require_admin(request)
        return JSONResponse(await asyncio.to_thread(notifications.list, time.time()),
                            headers={"cache-control": "no-store"})

    async def put(request: Request) -> Response:
        await auth.require_admin(request)
        require_ui(request)
        body = await body_fields(request, _FIELDS, _FIELDS)
        at, clear = body["at"], body["clear"]
        if type(at) not in (int, float) or not 0 <= at <= time.time() or type(clear) is not bool:
            raise RouterError(400, "at must be a time that has passed and clear true or false.")
        await asyncio.to_thread(notifications.mark, float(at), clear)
        return Response(status_code=204)

    return [Route("/api/notifications", get), Route("/api/notifications", put, methods=["PUT"])]
