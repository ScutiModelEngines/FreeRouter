"""/api/analysis: the numbers behind the charts of the Analysis page. No conversation text."""
from __future__ import annotations

import asyncio
import time

from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Route

from ..analysis import DAY, Analysis
from ..auth import Auth
from ..errors import RouterError
from ..sessionlog import SessionStore

RANGES = {"24h": DAY, "7d": 7 * DAY, "30d": 30 * DAY, "all": None}
MAX_OFFSET = 14 * 60  # minutes


def _analyse(store: SessionStore, length: int | None, offset_s: int) -> dict:
    now = time.time()
    start = now - length if length else store.first_turn_at() or now
    analysis = Analysis(start, now, offset_s)
    return {**analysis.add_all(store.turn_stats(analysis.start)).result(), "complete": store.stats_filled()}


def routes(auth: Auth, store: SessionStore) -> list[Route]:
    async def get_analysis(request: Request) -> Response:
        await auth.require_admin(request)
        name = request.query_params.get("range", "7d")
        if name not in RANGES:
            raise RouterError(400, f"The range must be {', '.join(RANGES)}.")
        # shortcut: one clock offset for the whole range, so older bars shift an hour across a clock change; send the
        # zone name when that matters.
        try:
            offset = int(request.query_params.get("offset", "0"))
        except ValueError:
            offset = MAX_OFFSET + 1
        if abs(offset) > MAX_OFFSET:
            raise RouterError(400, "The offset must be the minutes ahead of UTC.")
        result = await asyncio.to_thread(_analyse, store, RANGES[name], offset * 60)
        return JSONResponse(result, headers={"cache-control": "no-store"})

    return [Route("/api/analysis", get_analysis)]
