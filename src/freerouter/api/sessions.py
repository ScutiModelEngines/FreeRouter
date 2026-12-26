"""/api/sessions/*: saved session records, their labels, the download and the size limit."""
from __future__ import annotations

import asyncio
import json
import math
from collections.abc import Callable
from typing import Any

from starlette.requests import Request
from starlette.responses import JSONResponse, Response, StreamingResponse
from starlette.routing import Route

from ..auth import Auth
from ..errors import RouterError
from ..registry.labels import RouteLabels
from ..sessionlog import SessionLog, SessionStore
from ..sessionlog.query import LABELS
from ..sessionlog.writer import DEFAULT_LIMIT_GB
from ..settings_db import SettingsDb
from ..web_request import NO_STORE, SIGN_IN_BODY, body_fields, require_ui

LIMIT_SETTING = "sessions.limit_gb"
MIN_LIMIT_GB = 1
MAX_LIMIT_GB = 1000
MAX_NOTE = 2000


def _limit_gb(saved: str | None) -> float:
    """The limit the writer prunes to: the default for a missing or unusable value."""
    try:
        value = float(saved or DEFAULT_LIMIT_GB)
    except ValueError:
        return DEFAULT_LIMIT_GB
    if not math.isfinite(value) or value <= 0:
        return DEFAULT_LIMIT_GB
    return int(value) if value.is_integer() else value


def routes(auth: Auth, store: SessionStore, log: SessionLog, settings: SettingsDb,
           labels: RouteLabels) -> list[Route]:
    async def admin(request: Request, *, changing: bool = False) -> None:
        await auth.require_admin(request)
        if changing:
            require_ui(request)

    async def call(function: Callable[..., Any], *args: Any) -> Any:
        """A blocking store call, off the event loop."""
        return await asyncio.to_thread(function, *args)

    async def list_sessions(request: Request) -> Response:
        await admin(request)
        query = request.query_params
        result = await call(store.list, query.get("cursor"), query.get("label"), query.get("provider"))
        return JSONResponse(result, headers=NO_STORE)

    async def get_session(request: Request) -> Response:
        await admin(request)
        # A long session is many MiB, so it is encoded off the event loop too.
        response = await call(_session_response, request.path_params["session_id"])
        if response is None:
            raise RouterError(404, "Unknown session.")
        return response

    def _session_response(session_id: str) -> Response | None:
        session = store.get(session_id)
        if session is None:
            return None
        # ASCII escapes: a saved lone surrogate (a cut emoji) would break JSONResponse's UTF-8 encoding.
        return Response(json.dumps(session), media_type="application/json", headers=NO_STORE)

    async def delete_session(request: Request) -> Response:
        await admin(request, changing=True)
        if not await call(store.delete, request.path_params["session_id"]):
            raise RouterError(404, "Unknown session.")
        labels.load(await call(store.route_labels))
        return Response(status_code=204)

    async def put_label(request: Request) -> Response:
        await admin(request, changing=True)
        body = await body_fields(request, {"label", "note"}, {"label"}, SIGN_IN_BODY)
        label, note = body["label"], body.get("note")
        if label is not None and label not in LABELS:
            raise RouterError(400, f"The label must be {', '.join(LABELS)} or null.")
        if note is not None and (not isinstance(note, str) or len(note) > MAX_NOTE):
            raise RouterError(400, f"The note must be text of at most {MAX_NOTE} characters.")
        try:
            found = await call(store.label, request.path_params["turn_id"], label, note or None)
        except ValueError:  # text that cannot be encoded, such as a lone surrogate
            raise RouterError(400, "The note holds characters that cannot be saved.") from None
        if not found:
            raise RouterError(404, "Unknown turn.")
        labels.load(await call(store.route_labels))
        return Response(status_code=204)

    async def export(request: Request) -> Response:
        await admin(request)
        labelled = request.query_params.get("labelled") == "1"
        name = "freerouter-sessions-labelled.jsonl" if labelled else "freerouter-sessions.jsonl"
        # Starlette pulls a plain iterator in a worker thread, one line at a time.
        return StreamingResponse(store.export(labelled), media_type="application/x-ndjson",
                                 headers={**NO_STORE, "content-disposition": f'attachment; filename="{name}"'})

    async def settings_view() -> Response:
        saved, used = await asyncio.gather(call(settings.get, LIMIT_SETTING), call(store.size_bytes))
        return JSONResponse({"limit_gb": _limit_gb(saved), "used_bytes": used, "dropped": log.dropped},
                            headers=NO_STORE)

    async def get_settings(request: Request) -> Response:
        await admin(request)
        return await settings_view()

    async def put_settings(request: Request) -> Response:
        await admin(request, changing=True)
        limit = (await body_fields(request, {"limit_gb"}, {"limit_gb"}, SIGN_IN_BODY))["limit_gb"]
        if type(limit) not in (int, float) or not MIN_LIMIT_GB <= limit <= MAX_LIMIT_GB:
            raise RouterError(400, f"limit_gb must be a number from {MIN_LIMIT_GB} to {MAX_LIMIT_GB}.")
        await call(settings.set, LIMIT_SETTING, str(limit))
        return await settings_view()

    # The fixed paths come before {session_id}, which would take them as an ID.
    return [
        Route("/api/sessions", list_sessions),
        Route("/api/sessions/settings", get_settings),
        Route("/api/sessions/settings", put_settings, methods=["PUT"]),
        Route("/api/sessions/export", export),
        Route("/api/sessions/turns/{turn_id}/label", put_label, methods=["PUT"]),
        Route("/api/sessions/{session_id}", get_session),
        Route("/api/sessions/{session_id}", delete_session, methods=["DELETE"]),
    ]
