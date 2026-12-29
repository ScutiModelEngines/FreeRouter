"""/api/freemodels/*: routing state, evidence and pinned models."""
from __future__ import annotations

import asyncio
import gzip
import json
import math
import sqlite3
import time

from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Route

from .. import freellmapi_admin, views
from ..auth import Auth
from ..choices import AUTO, LABELS, choice_of_public
from ..errors import RouterError
from ..pinned import PinnedModels
from ..providers import PROVIDER_IDS
from ..registry import TIERS, Registry, RouteEvidence, RouteKey
from ..registry.model import _valid_key_value
from ..settings_db import SecretKeyError
from ..sources import SourceStore
from ..web_request import NO_STORE, body_fields, require_ui



def _encoded(state: dict) -> bytes:
    """Row by row, because one json.dumps of thousands of rows stops every other thread."""
    def dumps(value: object) -> str:
        return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":"))

    lists = {name: value for name, value in state.items() if isinstance(value, list)}
    parts = [f"{dumps(name)}:[{','.join(map(dumps, value))}]" for name, value in lists.items()]
    parts += [f"{dumps(name)}:{dumps(value)}" for name, value in state.items() if name not in lists]
    return f"{{{','.join(parts)}}}".encode()


def routes(auth: Auth, registry: Registry, pinned: PinnedModels, sources: SourceStore) -> list[Route]:
    async def get_choices(request: Request) -> Response:
        await auth.require_admin(request)
        return JSONResponse(await views.choices(registry, pinned), headers=NO_STORE)

    last: dict[bool, bytes] = {}  # the newest answers, compressed: several MB of similar rows

    async def get_state(request: Request) -> Response:
        await auth.require_admin(request)
        unavailable, cached = (request.query_params.get(name) == "1" for name in ("unavailable", "cached"))
        body = last.get(unavailable) if cached else None
        if body is None:
            data = await views.state(registry, pinned, sources, unavailable, cached=cached)
            data["admin_login"] = await asyncio.to_thread(sources.login) is not None
            body = last[unavailable] = await asyncio.to_thread(lambda: gzip.compress(_encoded(data), 5))
        headers = {**NO_STORE, "vary": "accept-encoding"}
        if "gzip" in request.headers.get("accept-encoding", ""):
            headers["content-encoding"] = "gzip"
        else:
            body = await asyncio.to_thread(gzip.decompress, body)
        return Response(body, media_type="application/json", headers=headers)

    async def get_admin(request: Request) -> Response:
        await auth.require_admin(request)
        return JSONResponse({"admin_login": await asyncio.to_thread(sources.login) is not None}, headers=NO_STORE)

    async def put_admin(request: Request) -> Response:
        await auth.require_admin(request)
        require_ui(request)
        body = await body_fields(request, {"email", "password"}, {"email", "password"})
        email, password = body["email"], body["password"]
        if not all(isinstance(value, str) and value.strip() for value in (email, password)):
            raise RouterError(400, "Enter the email and password of the FreeLLMAPI dashboard.")
        try:
            await asyncio.to_thread(sources.save_login, email, password)
        except (OSError, sqlite3.Error, SecretKeyError):
            raise RouterError(500, "The login could not be saved.") from None
        except ValueError:  # text that cannot be encoded, such as a lone surrogate
            raise RouterError(400, "Enter the email and password of the FreeLLMAPI dashboard.") from None
        return JSONResponse({"admin_login": True}, headers=NO_STORE)

    async def enable_route(request: Request) -> Response:
        await auth.require_admin(request)
        require_ui(request)
        body = await body_fields(request, {"router", "model_id"}, {"router", "model_id"})
        if body["router"] != "freellmapi" or not _valid_key_value(body["model_id"]):
            raise RouterError(400, "Only FreeLLMAPI routes can be enabled here.")
        saved = await asyncio.to_thread(sources.load)
        source = next((item for item in saved if item.name == "freellmapi"), None)
        if source is None:
            raise RouterError(409, "FreeLLMAPI is not set up.")
        result = await freellmapi_admin.enable_model(source.url, body["model_id"], sources,
                                                     transport=registry.transport)
        registry.catalog.invalidate()
        return JSONResponse({"result": result}, headers=NO_STORE)

    async def put_pinned(request: Request) -> Response:
        await auth.require_admin(request)
        require_ui(request)
        body = await body_fields(request, {"id", "pinned"}, {"id", "pinned"})
        choice = choice_of_public(body["id"])
        if choice is None or choice in TIERS or choice == AUTO or not isinstance(body["pinned"], bool):
            raise RouterError(400, "Choose a named FreeModels model and true or false.")
        await pinned.set(choice, body["pinned"])
        return JSONResponse(await views.choices(registry, pinned), headers=NO_STORE)

    def named_choice(value: object) -> str:
        choice = choice_of_public(value)
        if choice is None or choice in TIERS or choice == AUTO:
            raise RouterError(400, "Choose a named FreeModels model.")
        return choice

    async def put_name(request: Request) -> Response:
        """Moves one route ({router, model_id}) or every route of a model ({id}) to `to`; null undoes the move."""
        await auth.require_admin(request)
        require_ui(request)
        body = await body_fields(request, {"id", "router", "model_id", "to"}, {"to"})
        to = None if body["to"] is None else named_choice(body["to"])
        if set(body) == {"id", "to"}:
            source = named_choice(body["id"])
            await registry.names.move_model(source, to)
            if to is not None and source in await pinned.get():  # the pin follows its routes
                await pinned.set(source, False)
                await pinned.set(registry.names.resolve(source), True)
        elif set(body) == {"router", "model_id", "to"}:
            if body["router"] not in PROVIDER_IDS or not _valid_key_value(body["model_id"]):
                raise RouterError(400, "Invalid route identity.")
            await registry.names.move_route(body["router"], body["model_id"], to)
        else:
            raise RouterError(400, "Send the id of a model, or the router and model_id of a route.")
        return JSONResponse(await views.choices(registry, pinned), headers=NO_STORE)

    async def put_tier(request: Request) -> Response:
        """Gives every route of a named model one tier; null lets the providers and tests decide again."""
        await auth.require_admin(request)
        require_ui(request)
        body = await body_fields(request, {"id", "tier"}, {"id", "tier"})
        tier = body["tier"]
        if tier is not None and (not isinstance(tier, str) or tier not in TIERS):
            raise RouterError(400, "Unknown FreeModels tier.")
        await registry.names.set_tier(registry.names.resolve(named_choice(body["id"])), tier)
        return JSONResponse(await views.choices(registry, pinned), headers=NO_STORE)

    async def put_evidence(request: Request) -> Response:
        await auth.require_admin(request)
        require_ui(request)
        fields = {"router", "model_id", "upstream_id", "tier", "free_verified_until"}
        body = await body_fields(request, fields, fields)
        router = body["router"]
        model_id = body["model_id"]
        upstream_id = body["upstream_id"]
        tier = body["tier"]
        until = body["free_verified_until"]
        if not isinstance(router, str) or router not in PROVIDER_IDS:
            raise RouterError(400, "Unknown router.")
        if not _valid_key_value(model_id) or not _valid_key_value(upstream_id):
            raise RouterError(400, "Invalid route identity.")
        if not isinstance(tier, str) or tier not in TIERS:
            raise RouterError(400, "Unknown FreeModels tier.")
        if type(until) not in (int, float) or (isinstance(until, float) and not math.isfinite(until)):
            raise RouterError(400, "free_verified_until must be a Unix timestamp.")
        now = time.time()
        if until <= now:
            raise RouterError(400, "free_verified_until must be in the future.")
        if until > now + 7 * 24 * 3600:
            raise RouterError(400, "free_verified_until must be within seven days.")
        discovery = await registry.catalog.discover()
        route = discovery.routes.get((router, model_id))
        if route is None:
            raise RouterError(400, "The route was not found in discovery or its metadata is ambiguous.")
        if route.upstream_id is None:
            raise RouterError(400, "The route's upstream connection is ambiguous.")
        if route.upstream_id != upstream_id:
            raise RouterError(400, "The upstream connection contradicts the discovered route.")
        if not route.available:
            raise RouterError(400, "The route is unavailable.")
        if route.free_state == "no":
            raise RouterError(400, "The catalog marks the route as paid.")
        chosen = registry.names.route_tier(router, model_id, route.catalog_name)
        if chosen is not None and chosen != tier:
            raise RouterError(400, f"You set this model to {LABELS[chosen]}. Choose that tier, or change it in the model's details.")
        if chosen is None and route.tier is not None and route.tier != tier:
            raise RouterError(400, "The tier contradicts the discovered route metadata.")
        fingerprint = discovery.fingerprints.get(router)
        if not fingerprint:
            raise RouterError(400, f"No saved {router} connection was found.")
        await registry.records.put_evidence(RouteEvidence(
            key=RouteKey(router, model_id, upstream_id), tier=tier,
            connection_fingerprint=fingerprint, free_verified_until=until))
        registry.catalog.invalidate()
        for row in await registry.list_candidates():
            if (row["router"] == router and row["model_id"] == model_id
                    and row["upstream_id"] == upstream_id):
                return JSONResponse(row)
        raise RouterError(409, "The route changed before the evidence could be saved.")

    async def put_stopped(request: Request) -> Response:
        """Stops one route, or lets Smart use it again."""
        await auth.require_admin(request)
        require_ui(request)
        fields = {"router", "model_id", "upstream_id"}
        body = await body_fields(request, fields | {"stopped"}, fields | {"stopped"})
        stopped = body.pop("stopped")
        if (body["router"] not in PROVIDER_IDS or not all(_valid_key_value(value) for value in body.values())
                or not isinstance(stopped, bool)):
            raise RouterError(400, "Send a route and true or false.")
        try:
            await registry.records.set_stopped(RouteKey(**body), stopped)
        except ValueError as error:
            raise RouterError(400, str(error)) from None
        registry.catalog.invalidate()
        return Response(status_code=204)

    async def renew_evidence(request: Request) -> Response:
        await auth.require_admin(request)
        require_ui(request)
        await body_fields(request, set(), set())
        renewed = await registry.renew_expired()
        registry.catalog.invalidate()
        return JSONResponse({"renewed": renewed}, headers=NO_STORE)

    return [
        Route("/api/freemodels", get_state),
        Route("/api/freemodels/choices", get_choices),
        Route("/api/freemodels/admin", get_admin),
        Route("/api/freemodels/admin", put_admin, methods=["PUT"]),
        Route("/api/freemodels/enable", enable_route, methods=["POST"]),
        Route("/api/freemodels/pinned", put_pinned, methods=["PUT"]),
        Route("/api/freemodels/name", put_name, methods=["PUT"]),
        Route("/api/freemodels/tier", put_tier, methods=["PUT"]),
        Route("/api/freemodels/evidence", put_evidence, methods=["PUT"]),
        Route("/api/freemodels/stopped", put_stopped, methods=["PUT"]),
        Route("/api/freemodels/evidence/renew", renew_evidence, methods=["POST"]),
    ]
