"""FreeRouter's /v1 routes in front of two fake providers."""
import asyncio
import json

import httpx
import pytest
from seed import give_tier
from starlette.applications import Starlette
from starlette.responses import JSONResponse

from freerouter.auth import Auth
from freerouter.errors import RouterError
from freerouter.gateway import Gateway
from freerouter.serving.live import LiveRoutes
from freerouter.pinned import PinnedModels
from freerouter.serving.pins import PinStore
from freerouter.registry import Registry
from freerouter.serving.service import Serving
from freerouter.sources import Source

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
