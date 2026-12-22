"""Upstream calls, tool pins and live routes."""
import json
import time

import httpx
import pytest

from freerouter.errors import RouterError
from freerouter.gateway import ATTEMPT_TIMEOUT, MIN_ATTEMPT_TIMEOUT, Gateway
from freerouter.live import MAX_ROUTE_SESSIONS, LiveRoutes
from freerouter.pins import PinStore
from freerouter.registry import RouteEvidence, RouteKey, connection_fingerprint
from freerouter.sources import Source

OMNI = Source("omniroute", "https://omni.invalid", "mock-key")
KEY = RouteKey("omniroute", "provider/model:free", "provider")


class FakeRegistry:
    def __init__(self):
        self.cooled, self.chats, self.windows, self.dropped, self.hint = [], [], [], 0, None

    def invalidate_discovery(self):
        self.dropped += 1

    def first_token_hint(self, route):
        return self.hint

    async def cooldown(self, route, *, until):
        self.cooled.append(until - time.time())

    async def record_chat(self, route, **numbers):
        self.chats.append(numbers)

    async def note_window(self, route, tokens, *, fits):
        self.windows.append((tokens, fits))


def evidence(source=OMNI, until=3600):
    return RouteEvidence(key=KEY, tier="light", connection_fingerprint=connection_fingerprint(source),
                         free_verified_until=time.time() + until)


async def failure(answer, sources=(OMNI,), used=None):
    """The error of one call, after it was recorded."""
    registry = FakeRegistry()
    async with httpx.AsyncClient(transport=httpx.MockTransport(answer)) as http:
        gateway = Gateway(registry, lambda: list(sources), http)
        with pytest.raises(RouterError) as caught:
            await gateway.open_chat(used or evidence(), {"model": "m"})
        await gateway.record_failure(KEY, caught.value, time.monotonic())
    return caught.value, registry


async def test_chat_goes_to_the_saved_source():
    seen = []

    def answer(request):
        seen.append(request)
        return httpx.Response(200, text="data: [DONE]\n\n")
    async with httpx.AsyncClient(transport=httpx.MockTransport(answer)) as http:
        response = await Gateway(FakeRegistry(), lambda: [OMNI], http).open_chat(evidence(), {"model": "m"})
        await response.aclose()
    assert str(seen[0].url) == "https://omni.invalid/v1/chat/completions"
    assert seen[0].headers["authorization"] == "Bearer mock-key"
    assert seen[0].headers["user-agent"].startswith("freerouter/")


async def test_limits_and_dropped_connections_rest_a_route_without_failing_it():
    error, registry = await failure(lambda _: httpx.Response(429, headers={"retry-after": "120"}, json={}))
    assert error.status == 429 and registry.cooled == [pytest.approx(120, abs=5)] and not registry.chats

    def down(_):
        raise httpx.ConnectError("secret detail")
    error, registry = await failure(down)
    assert error.status == 502 and "secret" not in error.message
    assert registry.cooled == [pytest.approx(60, abs=5)] and not registry.chats


async def test_refused_key_fails_the_route_and_long_prompt_does_nothing():
    error, registry = await failure(lambda _: httpx.Response(401, json={"error": {"message": "mock-key"}}))
    assert "mock-key" not in error.message and registry.chats[0]["passed"] is False and not registry.cooled

    error, registry = await failure(
        lambda _: httpx.Response(400, json={"error": {"code": "context_length_exceeded"}}))
    assert error.status == 400 and error.context_limit and not registry.cooled and not registry.chats


async def test_changed_connection_or_ended_evidence_is_never_called():
    def answer(_):
        raise AssertionError("called")
    moved = Source("omniroute", "https://other.invalid", "mock-key")
    for sources, used, status in (((moved,), None, 409), ((OMNI,), evidence(until=-1), 409), ((), None, 503)):
        error, registry = await failure(answer, sources, used)
        assert error.status == status and registry.dropped == (status == 409)


def test_attempt_limit_follows_the_usual_first_token_time():
    registry = FakeRegistry()
    gateway = Gateway(registry, list, None)
    assert gateway.attempt_limit(KEY) == ATTEMPT_TIMEOUT
    registry.hint = 5000
    assert gateway.attempt_limit(KEY) == 15
    registry.hint = 100
    assert gateway.attempt_limit(KEY) == MIN_ATTEMPT_TIMEOUT


async def test_pins_stay_apart_and_expire(tmp_path):
    pins = PinStore(tmp_path)
    await pins.put("a:s1", evidence(), [("tool_1", "up_1")], time.time() + 60)
    await pins.put("b:s1", evidence(), [("tool_2", "up_2")], time.time() - 1)
    assert (await pins.get_many("a:s1", ["tool_1", "other"]))["tool_1"]["upstream_tool_id"] == "up_1"
    assert await pins.get_many("b:s1", ["tool_1", "tool_2"]) == {}


async def test_imported_pins_move_to_the_client_and_the_new_connection(tmp_path):
    old = PinStore(tmp_path / "old")
    expires = time.time() + 60
    await old.put("s1", evidence(), [("tool_1", "up_1")], expires)
    await old.put("", evidence(), [("tool_2", "up_2")], expires)
    await old.put("s2", evidence(Source("omniroute", "https://gone.invalid", "k")), [("tool_3", "up_3")], expires)
    bindings = json.loads((tmp_path / "old" / "freemodels_pins.json").read_text())["bindings"]

    pins = PinStore(tmp_path / "new")
    await pins.import_bindings(bindings, "a:", {connection_fingerprint(OMNI): "new"})
    moved = (await pins.get_many("a:s1", ["tool_1"]))["tool_1"]
    assert moved["connection_fingerprint"] == "new" and moved["expires"] == expires
    assert await pins.get_many("", ["tool_2"])
    assert await pins.get_many("a:s2", ["tool_3"]) == {} == await pins.get_many("s1", ["tool_1"])


def test_live_routes_are_per_scope_and_bounded():
    live = LiveRoutes()
    live.note("a:s", KEY)
    live.note("a:s", KEY, answered=True, speed=12.5)
    live.note("", KEY)
    assert live.view("a:s")["route"]["source"] == "OmniRoute"
    assert live.view("a:s")["answered"][0]["tokens_per_s"] == 12.5
    assert live.view("b:s") == live.view("") == {"route": None, "answered": []}
    for number in range(MAX_ROUTE_SESSIONS):
        live.note(f"b:{number}", KEY)
    assert live.view("a:s")["route"] is None
