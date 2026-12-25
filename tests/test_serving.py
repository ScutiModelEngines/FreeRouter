"""/v1: failover, streaming, tool pins and what one client key can see of another."""
import asyncio
import json
import time
from contextlib import aclosing

import anyio
import httpx
import pytest
from seed import give_tier
from starlette.applications import Starlette
from starlette.responses import JSONResponse

from freerouter.auth import Auth
from freerouter.errors import RouterError
from freerouter.gateway import Gateway
from freerouter.live import LiveRoutes
from freerouter.pinned import PinnedModels
from freerouter.pins import PinStore
from freerouter.registry import Registry
from freerouter.serving import Serving
from freerouter.sources import Source
from freerouter.streaming import with_idle_ticks

SOURCES = [Source("omniroute", "https://omni.invalid", "mock-key"),
           Source("freellmapi", "https://free.invalid", "mock-key")]
MODEL = {"omni.invalid": "provider/org/alpha:free", "free.invalid": "beta"}
CATALOG = {"omni.invalid": {"id": MODEL["omni.invalid"], "owned_by": "provider", "free": True},
           "free.invalid": {"id": "beta", "owned_by": "gateway", "available": True}}
TOOL = {"name": "look", "description": "d", "input_schema": {"type": "object", "properties": {}}}


def sse(*deltas, finish="stop"):
    chunks = [{"choices": [{"index": 0, "delta": delta, "finish_reason": None}]} for delta in deltas]
    chunks.append({"choices": [{"index": 0, "delta": {}, "finish_reason": finish}],
                   "usage": {"prompt_tokens": 3, "completion_tokens": 2}})
    return httpx.Response(200, headers={"content-type": "text/event-stream"},
                          text="".join(f"data: {json.dumps(chunk)}\n\n" for chunk in chunks) + "data: [DONE]\n\n")


def tool_call():
    return sse({"tool_calls": [{"index": 0, "id": "up_1", "type": "function",
                                "function": {"name": "look", "arguments": "{}"}}]}, finish="tool_calls")


class Service:
    def __init__(self, folder):
        self.answers = {}  # host -> callable
        self.asked = []
        transport = httpx.MockTransport(self.upstream)
        self.registry = Registry(folder, lambda: SOURCES, transport)
        self.http = httpx.AsyncClient(transport=transport)
        self.auth = Auth(folder)
        self.keys = [self.auth.clients.create(name)["token"] for name in ("a", "b")]
        self.pins = PinStore(folder)
        serving = Serving(self.registry, Gateway(self.registry, lambda: SOURCES, self.http), self.pins,
                          LiveRoutes(), PinnedModels(folder), self.auth, ping_interval=0.05)
        app = Starlette(routes=serving.routes(), exception_handlers={
            RouterError: lambda _, error: JSONResponse(error.body(), error.status)})
        self.app = app
        self.client = httpx.AsyncClient(transport=httpx.ASGITransport(app), base_url="http://box")

    async def upstream(self, request):
        host, path = request.url.host, request.url.path
        if path == "/v1/models" and host in CATALOG:
            return httpx.Response(200, json={"data": [CATALOG[host]]})
        if path == "/api/combos":
            return httpx.Response(200, json={"combos": [], "total": 0})
        if path == "/v1/chat/completions":
            self.asked.append((host, json.loads(request.content)))
            answer = self.answers[host](request)
            return await answer if asyncio.iscoroutine(answer) else answer
        return httpx.Response(404)

    async def qualify(self):
        """OmniRoute is verified free, so it goes before the assumed-free FreeLLMAPI route."""
        for source in SOURCES:
            await give_tier(self.registry, source.name, MODEL[httpx.URL(source.url).host],
                            assumed=source.name != "omniroute")

    def headers(self, key=0, session="s1"):
        return {"authorization": f"Bearer {self.keys[key]}", "x-claude-code-session-id": session}

    async def ask(self, key=0, session="s1", messages=None, **fields):
        body = {"model": "freemodels-light", "max_tokens": 50, "tools": [TOOL],
                "messages": messages or [{"role": "user", "content": "SECRET-PROMPT"}], **fields}
        return await self.client.post("/v1/messages", json=body, headers=self.headers(key, session))

    async def route(self, key=0, session="s1"):
        return (await self.client.get("/v1/route", params={"session": session}, headers=self.headers(key))).json()


@pytest.fixture
async def service(tmp_path):
    made = Service(tmp_path)
    await made.qualify()
    yield made
    await made.client.aclose()
    await made.http.aclose()


def events(response):
    return [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]


async def test_every_route_needs_a_client_key(service):
    for method, path in (("POST", "/v1/messages"), ("POST", "/v1/messages/count_tokens"),
                         ("GET", "/v1/models"), ("GET", "/v1/route")):
        assert (await service.client.request(method, path)).status_code == 401
        assert (await service.client.request(method, path, headers={"x-api-key": "fr_wrong"})).status_code == 401
    assert not service.asked


async def test_answer_and_live_route_belong_to_the_client(service, caplog):
    caplog.set_level("DEBUG")
    service.answers["omni.invalid"] = lambda _: sse({"content": "SECRET-ANSWER"})
    answer = (await service.ask()).json()
    assert answer["content"][0]["text"] == "SECRET-ANSWER" and answer["model"] == "freemodels-light"
    live = await service.route()
    assert live["route"]["model"] == MODEL["omni.invalid"] and len(live["answered"]) == 1
    assert await service.route(key=1) == {"route": None, "answered": []}
    assert "SECRET" not in caplog.text and "mock-key" not in caplog.text and service.keys[0] not in caplog.text


async def test_a_limit_moves_to_the_next_route_and_rests_the_first(service):
    service.answers = {"omni.invalid": lambda _: httpx.Response(429, headers={"retry-after": "300"}, json={}),
                       "free.invalid": lambda _: sse({"content": "ok"})}
    assert (await service.ask()).status_code == 200
    assert (await service.ask()).status_code == 200
    assert [host for host, _ in service.asked] == ["omni.invalid", "free.invalid", "free.invalid"]


@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize("text", [
    'data: {"error":{"code":"server_error","message":"secret detail"}}\n\n',
    'data: {"choices":[{"index":0,"delta":{"role":"assistant","content":""}}]}\n\ndata: {"error":{"message":"x"}}\n\n',
    'data: {"error":{"code":429,"message":"x"}}\n\n',
    "data: [DONE]\n\n"])
async def test_an_error_inside_a_200_answer_moves_to_the_next_route(service, stream, text):
    failed = lambda _: httpx.Response(200, text=text)  # noqa: E731
    service.answers = {"omni.invalid": failed, "free.invalid": lambda _: sse({"content": "ok"})}
    for _ in range(2):
        answer = await service.ask(stream=stream)
        assert answer.status_code == 200 and '"ok"' in answer.text and "secret" not in answer.text
        assert not stream or events(answer)[-1]["type"] == "message_stop"
    assert [host for host, _ in service.asked] == ["omni.invalid", "free.invalid", "free.invalid"]
    service.answers["free.invalid"] = failed
    answer = await service.ask(stream=stream)  # nothing left to try
    assert events(answer)[-1]["type"] == "error" if stream and answer.status_code == 200 else answer.status_code >= 429


@pytest.mark.parametrize("stream", [True, False])
async def test_a_route_that_connects_but_stays_silent_is_replaced(service, monkeypatch, stream):
    monkeypatch.setattr("freerouter.gateway.ATTEMPT_TIMEOUT", 0.2)
    monkeypatch.setattr("freerouter.gateway.MIN_ATTEMPT_TIMEOUT", 0.2)
    key = (await service.registry.eligible("light"))[0].key
    closed = []

    async def silent():
        try:
            yield b'data: {"choices":[{"index":0,"delta":{"role":"assistant","content":""}}]}\n\n'
            while True:
                await asyncio.sleep(0.02)
                yield b": keep-alive\n\n"
        finally:
            closed.append(True)

    service.answers = {"omni.invalid": lambda _: httpx.Response(200, content=silent()),
                       "free.invalid": lambda _: sse({"content": "from free"})}
    answer = await asyncio.wait_for(service.ask(stream=stream), 5)
    assert "from free" in answer.text and closed == [True]
    assert [host for host, _ in service.asked] == ["omni.invalid", "free.invalid"]
    assert (await service.registry.observations(key))[-1]["kind"] == "timeout"


@pytest.mark.parametrize("wakes", [True, False])
async def test_a_slow_route_is_asked_once_more_when_the_others_are_limited(service, monkeypatch, wakes):
    monkeypatch.setattr("freerouter.gateway.ATTEMPT_TIMEOUT", 0.2)
    monkeypatch.setattr("freerouter.gateway.MIN_ATTEMPT_TIMEOUT", 0.2)
    calls = []

    async def slow(_):
        calls.append(True)
        await asyncio.sleep(0.4)  # over the limit that holds while other routes are left
        return sse({"content": "slow but here"}) if wakes or len(calls) == 1 else httpx.Response(500, json={})

    service.answers = {"omni.invalid": slow, "free.invalid": lambda _: httpx.Response(429, json={})}
    answer = await asyncio.wait_for(service.ask(stream=False), 5)
    assert [host for host, _ in service.asked] == ["omni.invalid", "free.invalid", "omni.invalid"]
    assert ("slow but here" in answer.text) if wakes else answer.status_code == 502


READ = {"name": "read", "description": "d", "input_schema": {
    "type": "object", "properties": {"path": {"type": "string"}, "all": {"type": "boolean"}}, "required": ["path"]}}


@pytest.mark.parametrize("stream", [True, False])
@pytest.mark.parametrize("parts, moves", [
    (('{"pa', 'th": "a.txt",', ' "all": false}'), True),
    (('{"path": "a.txt", "other": 1}',), False),  # not an input of the tool
    (('{"all": false}',), False),  # a required field is missing
    (('{"path": "a.txt"} is the input',), False),
    (("plain ", "answer"), False)])
async def test_a_tool_call_sent_as_text_moves_to_the_next_route(service, stream, parts, moves):
    thinking = {"reasoning_content": "I should read it."}
    service.answers = {"omni.invalid": lambda _: sse(thinking, *({"content": part} for part in parts)),
                       "free.invalid": lambda _: sse({"content": "from free"})}
    answer = await service.ask(stream=stream, tools=[READ])
    if stream:
        text = "".join(event["delta"].get("text", "") for event in events(answer)
                       if event["type"] == "content_block_delta")
    else:
        text = answer.json()["content"][0]["text"]
    assert text == ("from free" if moves else "".join(parts))
    assert len(service.asked) == (2 if moves else 1)


async def test_a_tool_call_sent_as_text_by_the_last_route_is_passed_on(service):
    lost = '{"path": "a.txt"}'
    service.answers = {host: lambda _: sse({"content": lost}) for host in MODEL}
    answer = await service.ask(tools=[READ])
    assert answer.json()["content"][0]["text"] == lost and len(service.asked) == 2


async def test_all_routes_limited_gives_the_error_with_its_wait(service):
    limited = lambda _: httpx.Response(429, headers={"retry-after": "300"}, json={})  # noqa: E731
    service.answers = {"omni.invalid": limited, "free.invalid": limited}
    answer = await service.ask()
    assert answer.status_code == 429 and answer.json()["error"]["type"] == "rate_limit_error"
    answer = await service.ask()
    assert answer.status_code == 503 and len(service.asked) == 2


async def test_stream_pings_while_waiting_and_ends_whole(service):
    async def slow(_):
        await asyncio.sleep(0.2)
        return sse({"content": "he"}, {"content": "llo"})
    service.answers["omni.invalid"] = slow
    kinds = [event["type"] for event in events(await service.ask(stream=True))]
    assert kinds[0] == "message_start" and kinds.count("message_start") == 1
    assert "ping" in kinds and kinds[-1] == "message_stop"


async def test_a_stream_that_breaks_off_ends_in_an_error_event(service):
    class Broken(httpx.AsyncByteStream):
        async def __aiter__(self):
            yield b'data: {"choices":[{"index":0,"delta":{"content":"a"}}]}\n\n'
            raise httpx.ReadError("secret detail")
    service.answers["omni.invalid"] = lambda _: httpx.Response(200, stream=Broken())
    answer = await service.ask(stream=True)
    assert events(answer)[-1]["type"] == "error" and "secret detail" not in answer.text


async def test_tool_result_goes_back_to_its_route_only_for_the_same_client(service):
    first, second = await service.registry.eligible("light")
    assert (first.key.router, second.key.router) == ("omniroute", "freellmapi")
    client = service.auth.clients.list()[0]["id"]
    await service.pins.put(f"{client}:s1", second, [("toolu_fm_1", "up_1")], time.time() + 60)
    turn = [{"role": "user", "content": "x"},
            {"role": "assistant", "content": [{"type": "tool_use", "id": "toolu_fm_1", "name": "look", "input": {}}]},
            {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "toolu_fm_1", "content": "r"}]}]
    service.answers["free.invalid"] = lambda _: sse({"content": "yes"})
    assert (await service.ask(messages=turn)).json()["content"][0]["text"] == "yes"
    host, payload = service.asked[0]
    assert host == "free.invalid" and "up_1" in json.dumps(payload) and "toolu_fm_1" not in json.dumps(payload)
    service.answers["omni.invalid"] = lambda _: sse({"content": "other"})
    for key, session in ((1, "s1"), (0, "s2")):  # no pin of theirs: the ID goes as it is, to any route
        assert (await service.ask(key=key, session=session, messages=turn)).status_code == 200
    for host, payload in service.asked[1:]:
        assert host == "omni.invalid" and "toolu_fm_1" in json.dumps(payload) and "up_1" not in json.dumps(payload)


async def test_a_new_tool_call_is_pinned(service):
    service.answers["omni.invalid"] = lambda _: tool_call()
    for stream in (False, True):
        answer = await service.ask(stream=stream)
        call = (next(event["content_block"] for event in events(answer) if event["type"] == "content_block_start")
                if stream else answer.json()["content"][0])
        client = service.auth.clients.list()[0]["id"]
        pin = (await service.pins.get_many(f"{client}:s1", [call["id"]]))[call["id"]]
        assert pin["upstream_tool_id"] == "up_1" and pin["route"]["router"] == "omniroute"


async def test_a_caller_that_leaves_stops_the_upstream_call(service):
    started, stopped = asyncio.Event(), asyncio.Event()

    async def hang(_):
        started.set()
        try:
            await asyncio.sleep(30)
        finally:
            stopped.set()
    service.answers["omni.invalid"] = hang
    for stream in (True, False):
        started.clear(), stopped.clear()
        call = asyncio.create_task(service.ask(stream=stream))
        await asyncio.wait_for(started.wait(), 5)
        call.cancel()
        await asyncio.wait_for(stopped.wait(), 5)
        await asyncio.gather(call, return_exceptions=True)


async def test_a_disconnect_waits_until_the_provider_stream_is_closed():
    closed = []

    async def provider():
        try:
            yield 1
            await asyncio.sleep(30)
        finally:
            with anyio.CancelScope(shield=True):
                await asyncio.sleep(0.02)  # closing a real connection takes a moment
            closed.append(True)

    with anyio.move_on_after(0.05) as left:  # a cancel scope cancels every await again, as when an app disconnects
        async with aclosing(provider()) as chunks, aclosing(with_idle_ticks(chunks, 15)) as events:
            async for _ in events:
                pass
    assert left.cancelled_caught and closed == [True]


async def test_models_and_token_count(service):
    rows = (await service.client.get("/v1/models", headers=service.headers())).json()["data"]
    light = next(row for row in rows if row["id"] == "freemodels-light")
    assert light["available"] is True and light["type"] == "model" and set(light) == {"type", "object", "created", "owned_by", "id", "display_name", "available", "tier", "group", "pinned"}
    body = {"model": "freemodels-light", "messages": [{"role": "user", "content": "x" * 400}]}
    count = await service.client.post("/v1/messages/count_tokens", json=body, headers=service.headers())
    assert count.json()["input_tokens"] >= 100
    assert (await service.ask(model="gpt-x")).status_code == 400


class Records:
    def __init__(self):
        self.saved = []

    def record(self, record):
        self.saved.append(record)


@pytest.fixture
async def recorded(tmp_path):
    made = Service(tmp_path)
    await made.qualify()
    records = Records()
    made.client = httpx.AsyncClient(transport=httpx.ASGITransport(Starlette(
        routes=Serving(made.registry, Gateway(made.registry, lambda: SOURCES, made.http), made.pins, LiveRoutes(),
                       PinnedModels(tmp_path), made.auth, ping_interval=0.05, log=records).routes(),
        exception_handlers={RouterError: lambda _, error: JSONResponse(error.body(), error.status)})),
        base_url="http://box")
    made.records = records.saved
    yield made
    await made.client.aclose()
    await made.http.aclose()


@pytest.mark.parametrize("stream", [False, True])
async def test_each_request_is_recorded_once_with_its_attempts(recorded, stream):
    async def late(_):
        await asyncio.sleep(0.3)
        return httpx.Response(500)
    recorded.answers = {"omni.invalid": late, "free.invalid": lambda _: sse({"content": "ok"})}
    assert (await recorded.ask(stream=stream)).status_code == 200
    record, = recorded.records
    assert record.status == 200 and record.session_id == "s1" and record.response["content"][0]["text"] == "ok"
    assert [(item.router, item.outcome) for item in record.attempts] == [("omniroute", "error"),
                                                                        ("freellmapi", "answered")]
    answered = (await recorded.registry.eligible("light"))[-1].key
    seen = (await recorded.registry.observations(answered))[-1]
    assert seen["total_ms"] < 250  # the failed route's time is not charged to this one
    assert (await recorded.ask(model="nope")).status_code == 400
    assert len(recorded.records) == 2 and recorded.records[-1].status == 400


async def test_images_are_dropped_only_after_every_route_refused_them(recorded):
    def text_only(request):
        if "image_url" in request.content.decode():
            return httpx.Response(400, json={})
        return sse({"content": "seen"})
    recorded.answers = {"omni.invalid": text_only, "free.invalid": text_only}
    image = {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": "QUJD"}}
    answer = await recorded.ask(messages=[{"role": "user", "content": [{"type": "text", "text": "look"}, image]}])
    assert answer.status_code == 200 and answer.json()["content"][0]["text"] == "seen"
    assert [host for host, _ in recorded.asked] == ["omni.invalid", "free.invalid", "omni.invalid"]
    assert "image not supported" in json.dumps(recorded.asked[-1][1])
    assert len(await recorded.registry.eligible("light")) == 2  # refusing an image rests no route
