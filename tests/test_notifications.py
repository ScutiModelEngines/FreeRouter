"""The bell's list: outages from the provider checks, finished benchmarks, and what was read or cleared."""
import time

import httpx
from starlette.applications import Starlette
from starlette.responses import JSONResponse

from freerouter.api import account
from freerouter.api import notifications as api
from freerouter.auth import Auth
from freerouter.benchmark.log import BenchmarkLog
from freerouter.errors import RouterError
from freerouter.notifications import Notifications, outages
from freerouter.provider_checks.history import ProviderHistory
from freerouter.settings_db import SettingsDb

START = 100_000.0


def checks(first, marks):
    """One check each 5 minutes: `x` failed, `.` answered."""
    return [(first + 300 * n, mark == ".") for n, mark in enumerate(marks)]


def kinds(found):
    return [(item["kind"], item["at"], item["since"]) for item in found]


def test_an_outage_counts_after_15_minutes_and_ends_with_the_first_answer():
    at = START + 9000
    assert outages(checks(at, ".xx."), START) == []
    assert kinds(outages(checks(at, ".xxxxxx.."), START)) == [
        ("provider_down", at + 1200, at + 300), ("provider_up", at + 2100, at + 300)]


def test_an_outage_that_began_before_the_window_is_not_reported_again():
    assert outages(checks(START + 100, "xxxxxxxx."), START) == []
    assert len(outages(checks(START + 100, "xxxxx.xxxxx"), START)) == 1


def test_a_long_time_without_checks_ends_the_outage_silently():
    at = START + 9000
    assert kinds(outages(checks(at, "xxxx") + checks(at + 9000, "x."), START)) == [("provider_down", at + 900, at)]


async def test_the_list_is_read_and_cleared_up_to_a_time(tmp_path):
    auth, history, runs = Auth(tmp_path), ProviderHistory(tmp_path), BenchmarkLog(tmp_path)
    now = time.time()
    for at, healthy in checks(now - 7200, ".xxxx."):
        history.add(at, [("omniroute", healthy, 0)])
    for name, state in (("done", "completed"), ("stopped", "cancelled")):
        runs.save({"id": name, "state": state, "started_at": now - 100, "finished_at": now - 50, "attempted": 0,
                   "planned_routes": 0, "results": []})
    app = Starlette(routes=[*account.routes(auth), *api.routes(auth, Notifications(history, runs, SettingsDb(tmp_path)))],
                    exception_handlers={RouterError: lambda _, error: JSONResponse(error.body(), error.status)})
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app), base_url="http://box:29659") as client:
        assert (await client.get("/api/notifications")).status_code == 401
        client.cookies.set("freerouter_session", await _session(auth))

        async def listed():
            return [(item["kind"], item["unread"]) for item in
                    (await client.get("/api/notifications")).json()["notifications"]]

        async def mark(at, clear, headers={"X-FreeRouter-UI": "1"}):
            return (await client.put("/api/notifications", json={"at": at, "clear": clear}, headers=headers)).status_code

        assert await listed() == [("benchmark_completed", True), ("provider_up", True), ("provider_down", True)]
        assert await mark(now - 60, False, {}) == 403
        assert await mark(now + 9999, False) == 400
        assert await mark(now - 60, False) == 204
        assert await mark(now - 9000, False) == 204  # an older page never makes them new again
        assert await listed() == [("benchmark_completed", True), ("provider_up", False), ("provider_down", False)]
        assert await mark(now - 60, True) == 204
        assert await listed() == [("benchmark_completed", True)]


async def _session(auth):
    token = "test-session"
    await auth._sessions.add(token)
    return token
