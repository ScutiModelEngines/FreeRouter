"""/api/analysis: the numbers behind the charts of the Analysis page. No conversation text."""
from __future__ import annotations

import asyncio
import time

from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Route

from ..analysis import DAY, TOP, Analysis
from ..auth import Auth
from ..errors import RouterError
from ..web_request import NO_STORE
from ..provider_checks.history import ProviderHistory
from ..sessionlog import SessionStore

RANGES = {"24h": DAY, "7d": 7 * DAY, "30d": 30 * DAY, "all": None}
MAX_OFFSET = 14 * 60  # minutes


def _analyse(store: SessionStore, history: ProviderHistory, length: int | None, offset_s: int, full: bool) -> dict:
    now = time.time()
    first = store.first_turn_at() or now
    analysis = Analysis(now - length if length else first, now, offset_s)
    # The same length of time just before, only when it was recorded in full.
    before_start = 2 * analysis.start - now
    before = Analysis(before_start, analysis.start) if first <= before_start else None
    for turn in store.turn_stats(before_start if before else analysis.start):
        (before if before and turn["at"] < analysis.start else analysis).add(turn)
    result = analysis.result(None if full else TOP)
    return {**result, "previous": before.totals() if before else None, "complete": store.stats_filled(),
            "health": history.series(result["start"], result["bucket_s"], result["buckets"])}


def routes(auth: Auth, store: SessionStore, history: ProviderHistory) -> list[Route]:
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
        result = await asyncio.to_thread(_analyse, store, history, RANGES[name], offset * 60,
                                         request.query_params.get("full") == "1")
        return JSONResponse(result, headers=NO_STORE)

    return [Route("/api/analysis", get_analysis)]
