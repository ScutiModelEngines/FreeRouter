"""/api/media: the non-chat kinds, the model of each one, and a test of it."""
from __future__ import annotations

import asyncio
from dataclasses import asdict

from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Route

from ..auth import Auth
from ..errors import RouterError
from ..media import KINDS, Kind, Media
from ..web_request import NO_STORE, body_fields, require_ui



def _kind(request: Request) -> Kind:
    kind = KINDS.get(request.path_params["kind"])
    if kind is None:
        raise RouterError(404, "Unknown kind.")
    return kind


def _model(value: object) -> tuple[str, str] | None:
    if value is None:
        return None
    if not isinstance(value, dict) or not all(isinstance(value.get(name), str) for name in ("router", "model_id")):
        raise RouterError(400, "model must be null or an object with router and model_id.")
    return value["router"], value["model_id"]


def routes(auth: Auth, media: Media) -> list[Route]:
    async def overview(request: Request) -> Response:
        await auth.require_admin(request)
        return JSONResponse({"kinds": await asyncio.gather(*map(media.line_up.view, KINDS.values()))}, headers=NO_STORE)

    async def models(request: Request) -> Response:
        await auth.require_admin(request)
        return JSONResponse({"models": [asdict(route) for route in await media.line_up.options(_kind(request))]},
                            headers=NO_STORE)

    async def choose(request: Request) -> Response:
        await auth.require_admin(request)
        require_ui(request)
        kind = _kind(request)
        await media.line_up.choose(kind, _model((await body_fields(request, {"model"}, {"model"}))["model"]))
        return JSONResponse(await media.line_up.view(kind), headers=NO_STORE)

    async def test(request: Request) -> Response:
        await auth.require_admin(request)
        require_ui(request)
        return await media.answer(request, _kind(request))

    return [
        Route("/api/media", overview),
        Route("/api/media/{kind}", choose, methods=["PUT"]),
        Route("/api/media/{kind}/models", models),
        Route("/api/media/{kind}/test", test, methods=["POST"]),
    ]
