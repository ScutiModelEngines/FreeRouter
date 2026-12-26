"""Upstream calls, tool pins and live routes."""
import time

import httpx
import pytest

from freerouter.errors import RouterError
from freerouter.gateway import ATTEMPT_TIMEOUT, MIN_ATTEMPT_TIMEOUT, MIN_HEDGE_DELAY, Gateway
from freerouter.limits import rate_error
from freerouter.serving.live import MAX_ROUTE_SESSIONS, LiveRoutes
from freerouter.serving.pins import PinStore
from freerouter.registry import RouteEvidence, RouteKey, connection_fingerprint
from freerouter.sources import Source

OMNI = Source("omniroute", "https://omni.invalid", "mock-key")
KEY = RouteKey("omniroute", "provider/model:free", "provider")


class FakeRegistry:
    def __init__(self):
        self.cooled, self.chats, self.windows, self.dropped, self.hint = [], [], [], 0, None
        self.catalog = self.records = self.use = self

    def invalidate(self):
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
    assert gateway.hedge_delay(KEY) == MIN_HEDGE_DELAY


async def test_pins_stay_apart_and_expire(tmp_path):
    pins = PinStore(tmp_path)
    await pins.put("a:s1", evidence(), [("tool_1", "up_1")], time.time() + 60)
    await pins.put("b:s1", evidence(), [("tool_2", "up_2")], time.time() - 1)
    assert (await pins.get_many("a:s1", ["tool_1", "other"]))["tool_1"]["upstream_tool_id"] == "up_1"
    assert await pins.get_many("b:s1", ["tool_1", "tool_2"]) == {}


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


def by_key(answers, seen):
    def answer(request):
        key = request.headers["authorization"].removeprefix("Bearer ")
        seen.append(key)
        return answers[key]()
    return answer


async def test_a_limited_or_refused_account_hands_over_to_the_next():
    seen, registry = [], FakeRegistry()
    source = Source("omniroute", OMNI.url, OMNI.key, ("second", "third"))
    answers = {"mock-key": lambda: httpx.Response(429, headers={"retry-after": "600"}, json={}),
               "second": lambda: httpx.Response(401, json={}),
               "third": lambda: httpx.Response(200, text='data: {"choices": [{"delta": {"content": "hi"}}]}\n\n')}
    async with httpx.AsyncClient(transport=httpx.MockTransport(by_key(answers, seen))) as http:
        gateway = Gateway(registry, lambda: [source], http)
        for _ in range(2):
            response, chunks = await gateway.open_answer(evidence(), {"model": "m"})
            assert (await anext(chunks))["choices"]
            await chunks.aclose()
            await response.aclose()
        assert seen == ["mock-key", "second", "third", "third"] and not registry.cooled

        # A limit in the middle of an answer rests its account; with none left the route rests too.
        broken = rate_error("omniroute", time.time() + 900)
        broken.answered = response
        await gateway.record_failure(KEY, broken, None)
        assert registry.cooled == [pytest.approx(600, abs=5)]

        # The limit says when the first account is free again.
        answers["mock-key"] = lambda: httpx.Response(429, headers={"retry-after": "1200"}, json={})
        with pytest.raises(RouterError) as caught:
            await gateway.open_answer(evidence(), {"model": "m"})
    assert seen[4:] == ["mock-key"] and caught.value.cooldown_until - time.time() == pytest.approx(900, abs=5)


async def test_an_openllm_allowance_refusal_tries_the_next_account_without_resting_it():
    seen, registry = [], FakeRegistry()
    source = Source("openllm", "https://openllm.invalid", "mock-key", ("second",))
    route = RouteKey("openllm", "openllm/deepseek-v4.1-flash", "openllm")
    used = RouteEvidence(key=route, tier="light", connection_fingerprint=connection_fingerprint(source),
                         free_verified_until=time.time() + 3600)
    body = {"error": {"type": "included_starter_used",
                      "message": "This request is larger than the free DeepSeek left on your API key."}}
    answers = {"mock-key": lambda: httpx.Response(403, json=body),
               "second": lambda: httpx.Response(200, text='data: {"choices": [{"delta": {"content": "hi"}}]}\n\n')}
    async with httpx.AsyncClient(transport=httpx.MockTransport(by_key(answers, seen))) as http:
        gateway = Gateway(registry, lambda: [source], http)
        for _ in range(2):
            response, chunks = await gateway.open_answer(used, {"model": "m"})
            assert (await anext(chunks))["choices"]
            await chunks.aclose()
            await response.aclose()
    assert seen == ["mock-key", "second", "mock-key", "second"]


async def test_an_openllm_allowance_refusal_keeps_its_message_and_cools_the_route_briefly():
    seen, registry = [], FakeRegistry()
    source = Source("openllm", "https://openllm.invalid", "mock-key", ("second",))
    route = RouteKey("openllm", "openllm/deepseek-v4.1-flash", "openllm")
    used = RouteEvidence(key=route, tier="light", connection_fingerprint=connection_fingerprint(source),
                         free_verified_until=time.time() + 3600)
    body = {"error": {"type": "included_starter_used",
                      "message": "This request is larger than the free DeepSeek left on your API key."}}
    answers = {key: (lambda: httpx.Response(403, json=body)) for key in ("mock-key", "second")}
    async with httpx.AsyncClient(transport=httpx.MockTransport(by_key(answers, seen))) as http:
        gateway = Gateway(registry, lambda: [source], http)
        with pytest.raises(RouterError) as caught:
            await gateway.open_chat(used, {"model": "m"})
        await gateway.record_failure(route, caught.value, time.monotonic())
    assert seen == ["mock-key", "second"]
    assert caught.value.status == 403 and "larger than the free DeepSeek" in caught.value.message
    assert registry.cooled == [pytest.approx(60, abs=5)] and not registry.chats


async def test_new_conversations_rotate_without_moving_existing_conversations():
    seen = []
    source = Source("omniroute", OMNI.url, OMNI.key, ("second", "third"))

    def answer(request):
        seen.append(request.headers["authorization"].removeprefix("Bearer "))
        return httpx.Response(200, text='data: {"choices": [{"delta": {"content": "hi"}}]}\n\n')

    async with httpx.AsyncClient(transport=httpx.MockTransport(answer)) as http:
        gateway = Gateway(FakeRegistry(), lambda: [source], http)
        for scope in ("a:s1", "", "b:s1", "a:s1", "a:s2", "b:s1", "a:s3"):
            response, chunks = await gateway.open_answer(evidence(), {"model": "m"}, scope)
            await chunks.aclose()
            await response.aclose()
    assert seen == ["mock-key", "mock-key", "second", "mock-key", "third", "second", "mock-key"]


async def test_conversation_stays_with_the_replacement_after_cooldown(monkeypatch):
    seen = []
    source = Source("omniroute", OMNI.url, OMNI.key, ("second",))
    limited = False

    def answer(request):
        key = request.headers["authorization"].removeprefix("Bearer ")
        seen.append(key)
        if limited and key == "mock-key":
            return httpx.Response(429, headers={"retry-after": "60"}, json={})
        return httpx.Response(200, text='data: {"choices": [{"delta": {"content": "hi"}}]}\n\n')

    async with httpx.AsyncClient(transport=httpx.MockTransport(answer)) as http:
        gateway = Gateway(FakeRegistry(), lambda: [source], http)

        async def turn(scope):
            response, chunks = await gateway.open_answer(evidence(), {"model": "m"}, scope)
            await chunks.aclose()
            await response.aclose()

        await turn("a:s1")
        limited = True
        await turn("a:s1")
        limited = False
        now = time.time() + 61
        monkeypatch.setattr(time, "time", lambda: now)
        await turn("a:s1")
        await turn("")
    assert seen == ["mock-key", "mock-key", "second", "second", "mock-key"]


async def test_a_limit_inside_a_200_answer_moves_to_the_next_account():
    seen = []
    source = Source("omniroute", OMNI.url, OMNI.key, ("second",))
    answers = {"mock-key": lambda: httpx.Response(
                   200, text='data: {"error": {"code": "rate_limit_exceeded", "message": "x"}}\n\n'),
               "second": lambda: httpx.Response(200, text='data: {"choices": [{"delta": {"content": "hi"}}]}\n\n')}
    async with httpx.AsyncClient(transport=httpx.MockTransport(by_key(answers, seen))) as http:
        response, chunks = await Gateway(FakeRegistry(), lambda: [source], http).open_answer(evidence(), {"model": "m"})
        await chunks.aclose()
        await response.aclose()
    assert seen == ["mock-key", "second"]
