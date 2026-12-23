"""/api/playground/chat: who may use it, what it streams and that nothing is kept."""
import json

import httpx
import pytest
from starlette.applications import Starlette
from starlette.responses import JSONResponse
from test_serving import MODEL, Service, sse

from freerouter.api import playground
from freerouter.errors import RouterError
from freerouter.gateway import Gateway
from freerouter.live import LiveRoutes
from freerouter.pinned import PinnedModels
from freerouter.serving import Serving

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
    serving = Serving(made.registry, Gateway(made.registry, made.registry._load_sources, made.http), made.pins,
                      LiveRoutes(), PinnedModels(tmp_path), made.auth, log=made.log)
    app = Starlette(routes=playground.routes(made.auth, serving), exception_handlers={
        RouterError: lambda _, error: JSONResponse(error.body(), error.status)})
    made.ui = httpx.AsyncClient(transport=httpx.ASGITransport(app), base_url="http://box")
    yield made
    for client in (made.ui, made.client, made.http):
        await client.aclose()


async def ask(site, body=BODY, headers=UI):
    return await site.ui.post("/api/playground/chat", json=body, headers=headers)


async def test_the_answer_streams_and_ends_with_the_route_that_gave_it(site):
    site.answers = {"omni.invalid": lambda _: httpx.Response(429, json={"error": {"message": "rate limit"}}),
                    "free.invalid": lambda _: sse({"content": "Hel"}, {"content": "lo"})}
    answer = await ask(site)
    events = [json.loads(line[6:]) for line in answer.text.splitlines() if line.startswith("data: ")]
    assert "".join(event["delta"].get("text", "") for event in events if event["type"] == "content_block_delta") == "Hello"
    assert [event for event in events if event["type"] == "route"] == [
        {"type": "route", "router": "freellmapi", "model_id": MODEL["free.invalid"]}]
    assert events[-1]["type"] == "message_stop"
    assert not site.log.records


async def test_it_needs_the_admin_the_ui_and_a_plain_chat(site):
    assert (await ask(site, headers={})).status_code == 403
    assert (await ask(site, {**BODY, "tools": []})).status_code == 400
    site.signed_in = False
    assert (await ask(site)).status_code == 401
    assert not site.asked
