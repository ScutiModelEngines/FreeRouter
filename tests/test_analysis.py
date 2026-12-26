"""The Analysis page's numbers: how turns are counted, older turns filled in, and the address that serves them."""
import json
import sqlite3
import time

import httpx
from starlette.applications import Starlette
from starlette.responses import JSONResponse

from freerouter.analysis import DAY, HOUR, Analysis
from freerouter.api import analysis
from freerouter.auth import Auth
from freerouter.errors import RouterError
from freerouter.provider_checks.history import KEEP, MAX_GAP, ProviderHistory
from freerouter.sessionlog import Attempt, SessionLog, SessionStore, TurnRecord
from freerouter.settings_db import SettingsDb

MONDAY = 1_767_571_200  # 2026-01-05 00:00 UTC


def tried(router, outcome, ms=100.0, model="m"):
    return Attempt(router, model, "p", outcome, ms)


def turn(at, attempts, status=200, first=None, usage=None, client="c1", model="freemodels-light"):
    return TurnRecord(client, f"s{at}", at, model, None, {"content": [], "usage": usage} if usage else None, status,
                      None if status == 200 else "failed", attempts, None, first, 900.0)


def counted(numbers, turns):
    for item in turns:
        numbers.add(item)
    return numbers.result()


def test_turns_become_series_and_lists(tmp_path):
    store = SessionStore(tmp_path, SettingsDb(tmp_path))
    store.add(turn(MONDAY + 1, [tried("a", "answered")], first=50.0,
                   usage={"input_tokens": 10, "output_tokens": 5, "cache_read_input_tokens": 2}))
    store.add(turn(MONDAY + HOUR, [tried("a", "timeout", 300.0), tried("b", "answered")], first=340.0,
                   usage={"input_tokens": 0, "output_tokens": 0}))
    store.add(turn(MONDAY + HOUR + 1, [tried("a", "rate_limited")], status=502, client="c2"))
    store.add(turn(MONDAY + 2 * HOUR, [tried("a", "error")], status=499))  # the client left: not a's fault
    result = counted(Analysis(MONDAY, MONDAY + 3 * HOUR - 1), store.turn_stats(MONDAY))

    assert (result["bucket_s"], result["buckets"]) == (HOUR, 3)
    traffic, reliability = result["traffic"], result["reliability"]
    assert (traffic["answered"], traffic["failed"], traffic["stopped"]) == ([1, 1, 0], [0, 1, 0], [0, 0, 1])
    assert traffic["hours"][0][:3] == [1, 2, 1] and sum(map(sum, traffic["hours"])) == 4
    assert [item["name"] for item in traffic["clients"]] == ["c1", "c2"]
    assert result["totals"]["success_rate"] == 2 / 3 and result["totals"]["tokens"] == 17
    assert reliability["reasons"] == {"timeout": [0, 1, 0], "rate_limited": [0, 1, 0], "rejected": [0, 0, 0],
                                      "error": [0, 0, 0]}
    assert reliability["failover"] == {"first": 1, "other": 1, "none": 1}
    assert reliability["providers"][0] == {"name": "a", "answered": [1, 0, 0], "tried": [1, 2, 0]}
    assert reliability["models"] == [{"provider": "a", "model": "m", "failed": 2, "tried": 3}]
    # b's time leaves out the 300 ms that a took first.
    assert [(item["name"], item["typical"]) for item in result["speed"]["providers"]] == [("a", 50.0), ("b", 40.0)]
    assert result["speed"]["first"]["typical"] == [50.0, 340.0, None] and not result["speed"]["fastest"]
    assert result["speed"]["first"]["spread"] == [2, 0, 0, 0] and result["speed"]["total"]["all"]["count"] == 2
    assert result["totals"]["failed"] == 1 and result["totals"]["answer_tokens"] == 17
    assert (result["tokens"]["reported"], result["tokens"]["unreported"]) == (1, 1)


def test_a_route_that_lost_to_a_faster_one_did_not_fail(tmp_path):
    store = SessionStore(tmp_path, SettingsDb(tmp_path))
    # b was asked 500 ms after a, which ran on beside it for 200 ms.
    store.add(turn(MONDAY + 1, [tried("a", "superseded", 700.0), tried("b", "answered", 400.0)], first=700.0))
    result = counted(Analysis(MONDAY, MONDAY + HOUR - 1), store.turn_stats(MONDAY))
    assert [item["name"] for item in result["reliability"]["providers"]] == ["b"]
    assert result["reliability"]["failover"] == {"first": 1, "other": 0, "none": 0}
    assert [(item["name"], item["typical"]) for item in result["speed"]["providers"]] == [("b", 200.0)]


def test_buckets_follow_the_viewers_midnight_and_long_lists_are_cut():
    offset = 8 * HOUR
    wide = Analysis(MONDAY, MONDAY + 30 * DAY, offset)
    assert wide.size == DAY and (wide.start + offset) % DAY == 0 and wide.start <= MONDAY
    turns = [{"at": MONDAY, "client": "c", "model": f"model-{index}", "status": 200, "failed": 0, "attempts": "[]",
              "first_ms": None, "total_ms": 1.0, "input": None, "output": None, "cached": None} for index in range(12)]
    result = counted(wide, turns)
    models = result["traffic"]["models"]
    assert len(models) == 10 and result["counts"]["models"] == 12
    assert len(wide.result(None)["traffic"]["models"]) == 12
    assert result["traffic"]["hours"][0][8] == 12 and result["totals"]["tokens"] is None


def test_provider_checks_become_series_and_old_ones_go(tmp_path):
    history = ProviderHistory(tmp_path)
    assert history.series(MONDAY, HOUR, 3) == {"since": None, "providers": []}
    history.add(MONDAY - 1, [("a", True, 9)])  # before the time asked for
    history.add(MONDAY, [("a", True, 1), ("b", False, None)])
    history.add(MONDAY + 300, [("a", False, 4)])
    history.add(MONDAY + 3 * HOUR, [("a", True, 0)])  # past the last bucket: counted in it
    assert history.series(MONDAY, HOUR, 3) == {"since": MONDAY - 1, "providers": [
        {"name": "a", "checked": [2, 0, 1], "healthy": [1, 0, 1], "cooled": [2.5, None, 0]},
        {"name": "b", "checked": [1, 0, 0], "healthy": [0, 0, 0], "cooled": [None, None, None]}]}
    history.add(MONDAY + KEEP + 1, [])
    assert history.series(MONDAY, HOUR, 3)["since"] == MONDAY + 300


def test_down_since_stops_at_a_good_check_and_at_a_long_gap(tmp_path):
    history = ProviderHistory(tmp_path)
    assert history.down_since("a", 0) is None
    for at, healthy in ((0, False), (300, True), (600, False), (900, False)):
        history.add(at, [("a", healthy, 0), ("b", True, 0)])
    assert history.down_since("a", 1000) == 600 and history.down_since("b", 1000) is None
    assert history.down_since("a", 901 + MAX_GAP) is None
    history.add(1000 + MAX_GAP, [("a", False, 0)])
    assert history.down_since("a", 1001 + MAX_GAP) == 1000 + MAX_GAP


async def test_older_turns_are_counted_at_the_start_and_go_with_their_session(tmp_path):
    store = SessionStore(tmp_path, SettingsDb(tmp_path))
    for index in range(130):  # more than one batch
        store.add(turn(float(index + 1), [tried("a", "answered")], usage={"input_tokens": 3, "output_tokens": 1}))
    with sqlite3.connect(tmp_path / "sessions.db") as db:
        db.execute("DELETE FROM turn_stats")
    log = SessionLog(store, SettingsDb(tmp_path))
    assert not store.stats_filled()
    await log.start()
    await log._filling
    await log.stop()
    rows = list(store.turn_stats(0))
    assert store.stats_filled() and len(rows) == 130 and (rows[0]["input"], rows[0]["client"]) == (3, "c1")
    store.delete(store.list(limit=1)["sessions"][0]["id"])
    assert len(list(store.turn_stats(0))) == 129


async def test_the_address_needs_a_sign_in_and_checks_its_range(tmp_path):
    store, auth, history = SessionStore(tmp_path, SettingsDb(tmp_path)), Auth(tmp_path), ProviderHistory(tmp_path)
    history.add(time.time() - 60, [("a", True, 2)])
    store.add(turn(time.time() - 60, [tried("a", "answered")]))
    app = Starlette(routes=analysis.routes(auth, store, history),
                    exception_handlers={RouterError: lambda _, error: JSONResponse(error.body(), error.status)})
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app), base_url="http://box") as client:
        assert (await client.get("/api/analysis")).status_code == 401

        async def allowed(request):
            return None
        auth.require_admin = allowed
        for name in ("24h", "7d", "30d", "all"):
            answer = await client.get("/api/analysis", params={"range": name, "offset": 480})
            assert answer.status_code == 200 and answer.json()["totals"]["requests"] == 1, name
            assert answer.json()["previous"] is None, name  # nothing was recorded before
            assert sum(answer.json()["health"]["providers"][0]["healthy"]) == 1, name
        for days in (1.5, 1.6, 4):
            store.add(turn(time.time() - days * DAY, [tried("a", "answered")]))
        answer = await client.get("/api/analysis", params={"range": "24h"})
        assert (answer.json()["totals"]["requests"], answer.json()["previous"]["requests"]) == (1, 2)
        assert (await client.get("/api/analysis", params={"full": "1"})).json()["counts"]["models"] == 1
        for bad in ({"range": "1y"}, {"offset": "x"}, {"offset": "9999"}):
            assert (await client.get("/api/analysis", params=bad)).status_code == 400
        assert "messages" not in json.dumps(answer.json())
