"""Slow, silent and endless routes: the second route, the stall limit, the total limit and the steady route."""
import asyncio
import time

import httpx
import pytest
from seed import give_tier
from serving_site import CATALOG, MODEL, TOOL, sse

from freerouter.choices import order_by_strategy


def silent_after(text, closed):
    async def body():
        try:
            yield sse({"content": text}).content.split(b"\n\n")[0] + b"\n\n"
            while True:
                await asyncio.sleep(0.02)
                yield b": keep-alive\n\n"
        finally:
            closed.append(True)
    return lambda _: httpx.Response(200, content=body())


@pytest.fixture
def quick_hedge(monkeypatch):
    monkeypatch.setattr("freerouter.gateway.Gateway.hedge_delay", lambda *_: 0.1)


@pytest.mark.parametrize("stream", [True, False])
@pytest.mark.parametrize("slow_wins", [True, False])
async def test_a_second_route_is_asked_next_to_a_slow_one(recorded, quick_hedge, stream, slow_wins):
    stopped = []

    def after(seconds, text):
        async def answer(_):
            try:
                await asyncio.sleep(seconds)
            except asyncio.CancelledError:
                stopped.append(text)
                raise
            return sse({"content": text})
        return answer

    first = (await recorded.registry.eligible("light"))[0].key
    before = len(await recorded.registry.records.observations(first))
    recorded.answers = {"omni.invalid": after(0.3 if slow_wins else 5, "omni"),
                        "free.invalid": after(5 if slow_wins else 0, "free")}
    answer = await asyncio.wait_for(recorded.ask(stream=stream), 3)
    winner, loser = ("omni", "free") if slow_wins else ("free", "omni")
    assert winner in answer.text and stopped == [loser]
    assert [host for host, _ in recorded.asked] == ["omni.invalid", "free.invalid"]
    names = {"omni": "omniroute", "free": "freellmapi"}
    assert [(item.router, item.outcome) for item in recorded.records[0].attempts] == [
        (names[loser], "superseded"), (names[winner], "answered")]
    assert (await recorded.route())["route"]["router"] == names[winner]
    seen = await recorded.registry.records.observations(first)
    assert len(seen) == before + slow_wins and seen[-1]["passed"]  # losing is no failure
    assert first in [item.key for item in await recorded.registry.eligible("light")]


async def test_a_failure_leaves_the_other_route_running(recorded, quick_hedge):
    async def slow(_):
        await asyncio.sleep(0.4)
        return sse({"content": "omni"})
    recorded.answers = {"omni.invalid": slow, "free.invalid": lambda _: httpx.Response(500, json={})}
    assert "omni" in (await recorded.ask(stream=False)).text
    assert [item.outcome for item in recorded.records[0].attempts] == ["error", "answered"]


async def test_tool_results_stay_with_their_route(service, quick_hedge):
    service.answers = {"omni.invalid": lambda _: sse({"tool_calls": [{
        "index": 0, "id": "up_1", "type": "function", "function": {"name": "look", "arguments": "{}"}}]},
        finish="tool_calls"), "free.invalid": lambda _: sse({"content": "free"})}
    call = (await service.ask()).json()["content"][0]

    async def slow(_):
        await asyncio.sleep(0.4)
        return sse({"content": "omni"})
    service.answers["omni.invalid"] = slow
    answer = await service.ask(messages=[
        {"role": "user", "content": "x"}, {"role": "assistant", "content": [call]},
        {"role": "user", "content": [{"type": "tool_result", "tool_use_id": call["id"], "content": "r"}]}])
    assert "omni" in answer.text and [host for host, _ in service.asked] == ["omni.invalid"] * 2


@pytest.mark.parametrize("stream", [True, False])
async def test_a_silent_answer_ends_and_rests_its_route(service, monkeypatch, stream):
    monkeypatch.setattr("freerouter.serving.hedge.STALL_LIMIT", 0.2)
    closed = []
    key = (await service.registry.eligible("light"))[0].key
    service.answers = {"omni.invalid": silent_after("half", closed)}
    answer = await asyncio.wait_for(service.ask(stream=stream), 3)
    assert "went silent" in answer.text and closed == [True]
    assert (await service.registry.records.observations(key))[-1]["kind"] == "timeout"
    assert key not in [item.key for item in await service.registry.eligible("light")]


async def test_silence_in_a_held_answer_moves_to_the_next_route(service, monkeypatch):
    monkeypatch.setattr("freerouter.serving.hedge.STALL_LIMIT", 0.2)
    service.answers = {"omni.invalid": silent_after("{", []), "free.invalid": lambda _: sse({"content": "free"})}
    assert "free" in (await asyncio.wait_for(service.ask(stream=True, tools=[TOOL]), 3)).text


async def test_the_total_limit_ends_the_search_without_blame(service, monkeypatch):
    monkeypatch.setattr("freerouter.serving.hedge.START_LIMIT", 0.4)
    monkeypatch.setattr("freerouter.serving.hedge.MIN_START", 0.1)
    key = (await service.registry.eligible("light"))[0].key
    before = len(await service.registry.records.observations(key))

    async def never(_):
        await asyncio.sleep(9)
    service.answers = {"omni.invalid": never, "free.invalid": never}
    answer = await asyncio.wait_for(service.ask(stream=False), 3)
    assert answer.status_code == 503 and "started to answer" in answer.text and "omniroute" in answer.text
    assert len(await service.registry.records.observations(key)) == before
    assert key in [item.key for item in await service.registry.eligible("light")]


async def test_the_provider_gets_an_opaque_session_id(service):
    seen = []

    def answer(request):
        seen.append(request.headers.get("x-session-id"))
        return sse({"content": "ok"})
    service.answers["omni.invalid"] = answer
    for key, session in ((0, "s1"), (0, "s1"), (1, "s1"), (0, "")):
        await service.ask(key=key, session=session)
    assert seen[0] == seen[1] != seen[2] and len(seen[0]) == 32 and seen[3] is None


@pytest.mark.parametrize("strategy", ["fastest", "reliable", "sticky", "spread"])
def test_a_session_keeps_its_route_while_that_keeps_up(strategy):
    data = {"best": (1.0, 900.0, 1.0, 9.0), "near": (0.95, 1500.0, 5.0, 5.0),
            "failing": (0.7, 1000.0, 6.0, 4.0), "slow": (1.0, 9000.0, 7.0, 3.0)}

    def first(prefer):
        return order_by_strategy(strategy, list(data), data.__getitem__, prefer=lambda item: item == prefer)[0]
    assert [first(name) for name in (None, "near", "failing", "slow")] == ["best", "near", "best", "best"]


async def split_tiers(site):
    await give_tier(site.registry, "omniroute", MODEL["omni.invalid"], tier="extreme")
    await give_tier(site.registry, "freellmapi", MODEL["free.invalid"], tier="heavy", assumed=True)


async def test_extreme_moves_down_to_heavy_only_when_its_own_routes_fail(service):
    await split_tiers(service)
    service.answers = {"omni.invalid": lambda _: sse({"content": "extreme"}),
                       "free.invalid": lambda _: sse({"content": "heavy"})}
    assert "extreme" in (await service.ask(model="freemodels-extreme")).text and len(service.asked) == 1
    service.answers["omni.invalid"] = lambda _: httpx.Response(429, headers={"retry-after": "300"}, json={})
    for _ in range(2):  # the second request meets a tier whose routes all rest
        assert "heavy" in (await service.ask(model="freemodels-extreme")).text
    assert [host for host, _ in service.asked[1:]] == ["omni.invalid", "free.invalid", "free.invalid"]


async def test_heavy_never_races_a_slow_extreme_route(service, quick_hedge):
    await split_tiers(service)

    async def slow(_):
        await asyncio.sleep(0.4)
        return sse({"content": "extreme"})
    service.answers = {"omni.invalid": slow, "free.invalid": lambda _: sse({"content": "heavy"})}
    assert "extreme" in (await service.ask(model="freemodels-extreme")).text
    assert [host for host, _ in service.asked] == ["omni.invalid"]


@pytest.mark.parametrize("fails", [True, False])
async def test_a_paid_route_answers_only_after_the_free_one_failed(recorded, quick_hedge, monkeypatch, fails):
    async def slow(_):
        await asyncio.sleep(0.3)
        return httpx.Response(500, json={}) if fails else sse({"content": "omni"})

    monkeypatch.setitem(CATALOG, "free.invalid", {"id": "beta", "owned_by": "gateway", "free": False})
    recorded.registry.catalog.invalidate()
    free, paid = await recorded.registry.eligible("light")
    assert paid.paid and paid.key.router == "freellmapi"
    client = recorded.auth.clients.list()[0]["id"]
    await recorded.pins.put(f"{client}:s1", paid, [("toolu_fm_1", "up_1")], time.time() + 60)
    recorded.answers = {"omni.invalid": slow, "free.invalid": lambda _: sse({"content": "paid"})}
    answer = await recorded.ask(messages=[
        {"role": "user", "content": "x"},
        {"role": "assistant", "content": [{"type": "tool_use", "id": "toolu_fm_1", "name": "look", "input": {}}]},
        {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "toolu_fm_1", "content": "r"}]}])
    assert ("paid" if fails else "omni") in answer.text
    assert [host for host, _ in recorded.asked] == ["omni.invalid", "free.invalid"][:1 + fails]
