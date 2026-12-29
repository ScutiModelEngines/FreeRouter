"""Automatic probes: only due routes, inside the daily budget."""
import asyncio
import dataclasses

import httpx
from seed import give_tier

from freerouter import autoprobe
from freerouter.registry import Registry, RouteKey
from freerouter.settings_db import SettingsDb
from freerouter.sources import Source

SOURCES = [Source("omniroute", "https://omni.invalid", "mock-key"),
           Source("freellmapi", "https://free.invalid", "mock-key")]
VERIFIED, ASSUMED = "provider/org/alpha:free", "beta"


def upstream(request):
    if request.url.path == "/api/combos":
        return httpx.Response(200, json={"combos": [], "total": 0})
    row = ({"id": VERIFIED, "owned_by": "provider", "free": True} if request.url.host == "omni.invalid"
           else {"id": ASSUMED, "owned_by": "gateway", "available": True})
    return httpx.Response(200, json={"data": [row]})


async def test_only_a_failed_verified_route_is_probed_until_the_budget_ends(tmp_path, monkeypatch):
    registry = Registry(tmp_path, lambda: SOURCES, httpx.MockTransport(upstream))
    await give_tier(registry, "omniroute", VERIFIED)
    await give_tier(registry, "freellmapi", ASSUMED, assumed=True)
    probed, running = [], [False]

    async def probe(registry, gateway, run, evidence):
        probed.append(evidence.key.model_id)
        run.attempted = 2
        return {"model_id": evidence.key.model_id, "passed": True}

    monkeypatch.setattr(autoprobe, "probe_route", probe)
    settings = SettingsDb(tmp_path)
    probes = autoprobe.AutoProbe(registry, None, settings, lambda: running[0])
    assert await probes.run_once() is None  # both passed just now

    for evidence in await registry.eligible("light"):
        await registry.records.record_probe(evidence.key, passed=False, first_ms=None, total_ms=1)
    monkeypatch.setattr(autoprobe, "FAILED_AGE", -1)
    running[0] = True
    assert await probes.run_once() is None  # a manual benchmark has priority
    running[0] = False
    await probes.configure(True, 3)
    assert (await probes.run_once())["passed"] and probed == [VERIFIED]
    assert await probes.run_once() is None  # one request left is not enough
    status = autoprobe.AutoProbe(registry, None, settings, lambda: False).status()  # kept over a restart
    assert status["used_today"] == 2 and status["results"][0]["model_id"] == VERIFIED
    await probes.configure(False, 100)
    assert await probes.run_once() is None


async def test_a_route_with_an_unknown_price_is_probed_only_to_bring_it_back(tmp_path, monkeypatch):
    registry = Registry(tmp_path, lambda: SOURCES[1:], httpx.MockTransport(upstream))
    await give_tier(registry, "freellmapi", ASSUMED, assumed=True)
    probed = []

    async def probe(registry, gateway, run, evidence):
        probed.append(evidence.key.model_id)
        return {"model_id": evidence.key.model_id, "passed": True}

    monkeypatch.setattr(autoprobe, "probe_route", probe)
    for name in ("STALE_AGE", "FAILED_AGE"):
        monkeypatch.setattr(autoprobe, name, -1)
    probes = autoprobe.AutoProbe(registry, None, SettingsDb(tmp_path), lambda: False)
    assert await probes.run_once() is None  # it works, however old its pass is
    [evidence] = await registry.eligible("light")
    await registry.records.record_probe(evidence.key, passed=False, first_ms=None, total_ms=1)
    assert await probes.run_once() is None  # once a day is enough
    monkeypatch.setattr(autoprobe, "USER_FREE_AGE", -1)
    assert await probes.run_once() and probed == [ASSUMED]
    eligible = registry.eligible

    async def paid(*tiers, **options):
        return [dataclasses.replace(item, paid=True) for item in await eligible(*tiers, **options)]

    monkeypatch.setattr(registry, "eligible", paid)
    assert await probes.run_once() is None  # a paid one never


async def test_a_manual_benchmark_stops_a_running_probe(tmp_path, monkeypatch):
    registry = Registry(tmp_path, lambda: SOURCES, httpx.MockTransport(upstream))
    await give_tier(registry, "omniroute", VERIFIED)
    for evidence in await registry.eligible("light"):
        await registry.records.record_probe(evidence.key, passed=False, first_ms=None, total_ms=1)
    running, stopped = [False], []

    async def probe(registry, gateway, run, evidence):
        run.attempted = 1
        running[0] = True  # the user starts a benchmark now
        try:
            await asyncio.sleep(60)
        except asyncio.CancelledError:
            stopped.append(evidence.key.model_id)
            raise

    monkeypatch.setattr(autoprobe, "probe_route", probe)
    monkeypatch.setattr(autoprobe, "FAILED_AGE", -1)
    monkeypatch.setattr(autoprobe, "BUSY_CHECK", 0.01)
    probes = autoprobe.AutoProbe(registry, None, SettingsDb(tmp_path), lambda: running[0])
    assert await asyncio.wait_for(probes.run_once(), 5) is None
    assert stopped == [VERIFIED]
    assert probes.status()["used_today"] == 1 and not probes.status()["results"]


async def test_a_limited_route_is_not_probed_again_at_once(tmp_path, monkeypatch):
    registry = Registry(tmp_path, lambda: SOURCES, httpx.MockTransport(upstream))
    await give_tier(registry, "omniroute", VERIFIED)
    probed = []

    async def probe(registry, gateway, run, evidence):
        probed.append(evidence.key.model_id)
        run.attempted = 1
        return {"model_id": evidence.key.model_id, "passed": False, "rate_limited": True}

    monkeypatch.setattr(autoprobe, "probe_route", probe)
    monkeypatch.setattr(autoprobe, "STALE_AGE", -1)
    probes = autoprobe.AutoProbe(registry, None, SettingsDb(tmp_path), lambda: False)
    assert await probes.run_once() and await probes.run_once() is None
    monkeypatch.setattr(autoprobe, "FAILED_AGE", -1)  # an hour later
    assert await probes.run_once() and probed == [VERIFIED] * 2


async def test_a_failed_route_is_probed_before_one_that_was_never_tested(tmp_path, monkeypatch):
    names = ["provider/org/new:free", VERIFIED]
    registry = Registry(tmp_path, lambda: SOURCES[:1], httpx.MockTransport(lambda request: httpx.Response(200, json=(
        {"combos": [], "total": 0} if request.url.path == "/api/combos"
        else {"data": [{"id": name, "owned_by": "provider", "free": True} for name in names]}))))
    await registry.records.record_probe(RouteKey("omniroute", VERIFIED, "provider"), passed=False, first_ms=None, total_ms=1)
    monkeypatch.setattr(autoprobe, "FAILED_AGE", -1)
    probes = autoprobe.AutoProbe(registry, None, SettingsDb(tmp_path), lambda: False)
    assert (await probes._next_route()).key.model_id == VERIFIED
