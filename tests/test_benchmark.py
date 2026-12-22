"""The custom benchmark: plan, run, cancel. Every provider here is fake."""
import asyncio
import json

import httpx
import pytest
from starlette.applications import Starlette
from starlette.responses import JSONResponse
from test_serving import MODEL, SOURCES, Service, sse

from freerouter.auth import COOKIE
from freerouter.benchmark import Benchmarks
from freerouter.errors import RouterError
from freerouter.gateway import Gateway
from freerouter.previews import Previews

BASE = "/api/freemodels/benchmark"


def passes(request):
    """A model that calls the probe tool, then repeats the tool result."""
    messages = json.loads(request.content)["messages"]
    if messages[-1]["role"] == "tool":
        return sse({"content": messages[-1]["content"]})
    return sse({"tool_calls": [{"index": 0, "id": "up_1", "type": "function",
                                "function": {"name": "freemodels_probe", "arguments": '{"value":"x"}'}}]},
               finish="tool_calls")


@pytest.fixture
async def bench(tmp_path):
    service = Service(tmp_path)
    benchmarks = Benchmarks(service.registry, Gateway(service.registry, lambda: SOURCES, service.http), Previews())
    app = Starlette(routes=benchmarks.routes(service.auth), exception_handlers={
        RouterError: lambda _, error: JSONResponse(error.body(), error.status)})
    token = await service.auth.setup(service.auth.admin._issue_code(), "correct horse battery")
    service.api = httpx.AsyncClient(transport=httpx.ASGITransport(app), base_url="http://box",
                                    headers={"X-FreeRouter-UI": "1"}, cookies={COOKIE: token})
    service.benchmarks = benchmarks
    yield service
    await benchmarks.shutdown()
    for client in (service.api, service.client, service.http):
        await client.aclose()


async def preview(bench, **fields):
    body = {"routes": [], "max_requests": None, "timeout_seconds": 5, "include_assumed": True, **fields}
    return await bench.api.post(f"{BASE}/preview", json=body)


async def start(bench, **fields):
    made = (await preview(bench, **fields)).json()
    return (await bench.api.post(BASE, json={"preview_id": made["preview_id"]})).json()["id"]


async def finished(bench, run_id):
    async with asyncio.timeout(10):
        while (state := (await bench.api.get(f"{BASE}/{run_id}")).json())["state"] == "running":
            await asyncio.sleep(0.02)
    return state


async def test_preview_calls_no_model_and_checks_its_limits(bench):
    made = (await preview(bench)).json()
    assert {row["model_id"] for row in made["eligible"]} == set(MODEL.values())
    assert made["max_generation_requests"] == 8 and not bench.asked
    for bad in ({"parallel": 17}, {"parallel": True}, {"max_requests": 1}, {"timeout_seconds": 0},
                {"routers": ["nobody"]}, {"include_assumed": False, "allow_assumed_smart": True}):
        assert (await preview(bench, **bad)).status_code == 400, bad


async def test_run_passes_one_route_and_fails_the_other(bench):
    bench.answers = {"omni.invalid": passes, "free.invalid": lambda _: sse({"content": "no tool"})}
    state = await finished(bench, await start(bench))
    assert state["state"] == "completed" and state["attempted"] == 3
    result = {row["router"]: row for row in state["results"]}
    assert result["omniroute"]["passed"] and result["omniroute"]["tool_result"]
    assert not result["freellmapi"]["passed"] and "tool call" in result["freellmapi"]["error"]


async def test_request_cap_is_never_passed(bench):
    bench.answers = {"omni.invalid": passes, "free.invalid": passes}
    state = await finished(bench, await start(bench, max_requests=2))
    assert state["attempted"] == len(bench.asked) == 2 and len(state["results"]) == 1


async def test_one_run_at_a_time_and_cancel_stops_the_call(bench):
    stopped = asyncio.Event()

    async def hang(_):
        try:
            await asyncio.sleep(30)
        finally:
            stopped.set()
    bench.answers = {"omni.invalid": hang, "free.invalid": hang}
    run_id = await start(bench)
    async with asyncio.timeout(5):
        while not bench.asked:
            await asyncio.sleep(0.01)
    second = (await preview(bench)).json()["preview_id"]
    assert (await bench.api.post(BASE, json={"preview_id": second})).status_code == 409
    assert (await bench.api.delete(f"{BASE}/{run_id}")).json()["state"] == "cancelled"
    await asyncio.wait_for(stopped.wait(), 5)
    assert (await bench.api.get(f"{BASE}/nope")).status_code == 404
    bench.api.cookies.clear()
    assert (await bench.api.get(f"{BASE}/{run_id}")).status_code == 401
