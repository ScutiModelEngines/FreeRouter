"""/api/backups/*: list, make, delete, download and restore. A download opens every saved key, so it asks for the password."""
from __future__ import annotations

import asyncio
import logging
import secrets
import sqlite3
from collections.abc import Callable
from typing import Any

from starlette.background import BackgroundTask
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Route

from ..auth import Auth
from ..backup import Backups
from ..errors import RouterError
from ..restore import Restores, pack, unpack
from ..web_request import NO_STORE, SIGN_IN_BODY, body_fields, read_body, require_ui

MAX_DELETE = 100

log = logging.getLogger("uvicorn.error")


def routes(auth: Auth, backups: Backups, restores: Restores, restart: Callable[[], None]) -> list[Route]:
    boot = secrets.token_hex(8)  # tells the page that the service has started again

    async def changing(request: Request) -> None:
        require_ui(request)
        await auth.require_admin(request)

    async def write(function: Callable[..., None], *args: Any) -> None:
        try:
            await asyncio.to_thread(function, *args)
        except (OSError, sqlite3.Error) as error:
            log.error("Writing a backup failed: %s", type(error).__name__)
            raise RouterError(500, "The backup could not be written. Check the free disk space of the server.") from None

    async def saved_files(request: Request) -> dict[str, bytes]:
        files = await asyncio.to_thread(backups.files, request.path_params["name"])
        if files is None:
            raise RouterError(404, "This backup no longer exists.")
        return files

    async def list_backups(request: Request) -> Response:
        await auth.require_admin(request)
        return JSONResponse({"boot": boot, "backups": await asyncio.to_thread(backups.list)}, headers=NO_STORE)

    async def make(request: Request) -> Response:
        await changing(request)
        await write(backups.save, "manual")
        return Response(status_code=204)

    async def delete(request: Request) -> Response:
        await changing(request)
        names = (await body_fields(request, {"names"}, {"names"}, SIGN_IN_BODY))["names"]
        if not isinstance(names, list) or not 0 < len(names) <= MAX_DELETE or not all(isinstance(name, str) for name in names):
            raise RouterError(400, f"names must be a list of 1 to {MAX_DELETE} backups.")
        try:
            await asyncio.to_thread(backups.delete, names)
        except OSError as error:
            log.error("Deleting a backup failed: %s", type(error).__name__)
            raise RouterError(500, "The backups could not all be deleted.") from None
        return Response(status_code=204)

    async def download(request: Request) -> Response:
        await changing(request)
        body = await body_fields(request, {"password"}, {"password"}, SIGN_IN_BODY)
        await auth.confirm(body["password"])
        packed = await asyncio.to_thread(pack, await saved_files(request))
        return Response(packed, media_type="application/zip", headers=NO_STORE)

    async def restore(files: dict[str, bytes]) -> Response:
        await write(restores.prepare, files)
        return Response(status_code=204, background=BackgroundTask(restart))

    async def restore_saved(request: Request) -> Response:
        await changing(request)
        return await restore(await saved_files(request))

    async def restore_file(request: Request) -> Response:
        await changing(request)
        return await restore(await asyncio.to_thread(unpack, bytes(await read_body(request))))

    return [
        Route("/api/backups", list_backups, methods=["GET"]),
        Route("/api/backups", make, methods=["POST"]),
        Route("/api/backups/delete", delete, methods=["POST"]),
        Route("/api/backups/restore", restore_file, methods=["POST"]),
        Route("/api/backups/{name}/download", download, methods=["POST"]),
        Route("/api/backups/{name}/restore", restore_saved, methods=["POST"]),
    ]
