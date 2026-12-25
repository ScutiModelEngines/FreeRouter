"""/api/playground/chat: who may use it, what it streams and that nothing is kept."""
import asyncio
import json

import httpx
import pytest
from starlette.applications import Starlette
from starlette.responses import JSONResponse
from serving_site import MODEL, Service, sse

from freerouter.api import playground
from freerouter.errors import RouterError
from freerouter.gateway import Gateway
from freerouter.serving.live import LiveRoutes
from freerouter.pinned import PinnedModels
from freerouter.serving.service import Serving

BODY = {"model": "freemodels-light", "messages": [{"role": "user", "content": "hi"}]}
UI = {"x-freerouter-ui": "1"}


class Log:
    def __init__(self):
        self.records = []

    def record(self, record):
        self.records.append(record)


@pytest.fixture
async def site(tmp_path):
    made = Service(tmp_path)
    await made.qualify()
    made.log, made.signed_in = Log(), True

    async def require_admin(request):
        if not made.signed_in:
            raise RouterError(401, "Sign in first.")

    made.auth.require_admin = require_admin
    serving = Serving(made.registry, Gateway(made.registry, made.registry.catalog._load_sources, made.http), made.pins,
                      LiveRoutes(), PinnedModels(tmp_path), made.auth, ping_interval=0.05, log=made.log)
    app = Starlette(routes=playground.routes(made.auth, serving), exception_handlers={
        RouterError: lambda _, error: JSONResponse(error.body(), error.status)})
    made.ui = httpx.AsyncClient(transport=httpx.ASGITransport(app), base_url="http://box")
    yield made
    for client in (made.ui, made.client, made.http):
        await client.aclose()


async def ask(site, body=BODY, headers=UI):
    return await site.ui.post("/api/playground/chat", json=body, headers=headers)


def sent(answer):
    return [json.loads(line[6:]) for line in answer.text.splitlines() if line.startswith("data: ")]


async def test_the_answer_streams_and_ends_with_the_route_that_gave_it(site):
    site.answers = {"omni.invalid": lambda _: httpx.Response(429, json={"error": {"message": "rate limit"}}),
                    "free.invalid": lambda _: sse({"content": "Hel"}, {"content": "lo"})}
    events = sent(await ask(site))
    assert "".join(event["delta"].get("text", "") for event in events if event["type"] == "content_block_delta") == "Hello"
    last = [event for event in events if event["type"] == "route"][-1]
    assert last["route"] == {"router": "freellmapi", "model_id": MODEL["free.invalid"]}
    assert [(item["router"], item["model_id"], item["outcome"]) for item in last["failed"]] == [
        ("omniroute", MODEL["omni.invalid"], "rate_limited")]
    assert events[-1]["type"] == "message_stop"
    assert not site.log.records


async def test_the_wait_shows_the_route_being_asked_and_an_error_every_route_that_failed(site):
    async def slow(_):
        await asyncio.sleep(0.2)
        return httpx.Response(429, json={"error": {"message": "rate limit"}})

    site.answers = {"omni.invalid": slow, "free.invalid": slow}
    events = sent(await ask(site))
    routes = [event for event in events if event["type"] == "route"]
    assert routes[0]["route"]["router"] == "omniroute" and routes[0]["failed"] == []
    assert routes[-1]["route"] is None and [item["router"] for item in routes[-1]["failed"]] == ["omniroute", "freellmapi"]
    assert events[-1]["type"] == "error"


async def test_it_needs_the_admin_the_ui_and_a_plain_chat(site):
    assert (await ask(site, headers={})).status_code == 403
    assert (await ask(site, {**BODY, "tools": []})).status_code == 400
    site.signed_in = False
    assert (await ask(site)).status_code == 401
    assert not site.asked
