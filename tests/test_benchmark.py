"""The custom benchmark: plan, run, cancel. Every provider here is fake."""
import asyncio
import json

import httpx
import pytest
from starlette.applications import Starlette
from starlette.responses import JSONResponse
from seed import give_tier
from serving_site import CATALOG, MODEL, SOURCES, Service, sse

from freerouter.benchmark import log as benchmark_log
from freerouter.benchmark import probe as benchmark_probe
from freerouter.benchmark import runner as benchmark_runner
from freerouter.api import benchmark as benchmark_api
from freerouter.auth import COOKIE
from freerouter.benchmark.service import Benchmarks
from freerouter.benchmark.log import BenchmarkLog
from freerouter.errors import RouterError
from freerouter.gateway import Gateway
from freerouter.previews import Previews
from freerouter.benchmark.run import BenchmarkRun
from freerouter.benchmark.tasks import TASKS, question, right_answers
from freerouter.registry import RouteEvidence, RouteKey
from freerouter.route_names import RouteNames

BASE = "/api/freemodels/benchmark"


def solutions(messages, wrong=0):
    """The answers to the tasks of whichever tier is asked; empty for any other request."""
    tier = next((tier for tier in TASKS if messages[-1]["content"] == question(tier)), None)
    return tier and "I count first.\n" + "\n".join(
        f"{number}: {'no idea' if number <= wrong else answer}" for number, (_, answer) in enumerate(TASKS[tier], 1))


def passes(request):
    """A model that calls the probe tool, repeats the tool result, and solves the tasks."""
    messages = json.loads(request.content)["messages"]
    if solved := solutions(messages):
        return sse({"content": solved})
    if messages[-1]["role"] == "tool":
        return sse({"content": messages[-1]["content"]})
    return sse({"tool_calls": [{"index": 0, "id": "up_1", "type": "function",
                                "function": {"name": "freemodels_probe", "arguments": '{"value":"x"}'}}]},
               finish="tool_calls")


@pytest.fixture
async def bench(tmp_path):
    service = Service(tmp_path)
    benchmarks = Benchmarks(service.registry, Gateway(service.registry, lambda: SOURCES, service.http), Previews(),
                            BenchmarkLog(tmp_path))
    app = Starlette(routes=benchmark_api.routes(service.auth, benchmarks), exception_handlers={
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
    assert made["max_generation_requests"] == 12 and not bench.asked
    assert made["parallel"] == 16
    for bad in ({"parallel": 17}, {"parallel": True}, {"max_requests": 2}, {"timeout_seconds": 0},
                {"routers": ["nobody"]}, {"include_assumed": 1}):
        assert (await preview(bench, **bad)).status_code == 400, bad


async def test_active_benchmark_is_discoverable_without_its_id(bench):
    async def hang(_):
        await asyncio.sleep(30)

    active = f"{BASE}/active"
    assert (await bench.api.get(active, headers={"Cookie": ""})).status_code == 401
    assert (await bench.api.get(active)).json() is None
    bench.answers = {"omni.invalid": hang, "free.invalid": hang}
    run_id = await start(bench)
    second = (await preview(bench)).json()
    assert (await bench.api.post(BASE, json={"preview_id": second["preview_id"]})).status_code == 409
    response = await bench.api.get(active)
    live = response.json()
    assert response.headers["cache-control"] == "no-store"
    assert (live["id"], live["state"], live["planned_routes"]) == (run_id, "running", 2)
    assert (await bench.api.get(active, params={"since": "0"})).json()["results"] == []
    assert (await bench.api.get(active, params={"since": "not-a-number"})).status_code == 400
    assert (await bench.api.get(active, params={"since": "-1"})).status_code == 400
    await bench.api.delete(f"{BASE}/{run_id}")
    assert (await bench.api.get(active)).json() is None


async def test_run_passes_one_route_and_fails_the_other(bench):
    bench.answers = {"omni.invalid": passes, "free.invalid": lambda _: sse({"content": "no tool"})}
    state = await finished(bench, await start(bench))
    assert state["state"] == "completed" and state["attempted"] == 4
    result = {row["router"]: row for row in state["results"]}
    assert result["omniroute"]["passed"] and result["omniroute"]["tool_result"]
    assert not result["freellmapi"]["passed"] and "tool call" in result["freellmapi"]["error"]


async def test_a_finished_run_stays_in_the_history_after_a_restart(bench, tmp_path):
    bench.answers = {"omni.invalid": passes, "free.invalid": lambda _: sse({"content": "no tool"})}
    run_id = await start(bench)
    await finished(bench, run_id)
    await bench.benchmarks._runs[run_id].task
    bench.benchmarks._runs.clear()  # what a restart forgets
    [row] = (await bench.api.get(BASE)).json()["runs"]
    assert (row["id"], row["state"], row["tested"], row["passed"], row["failed"]) == (run_id, "completed", 2, 1, 1)
    assert row["finished_at"] >= row["started_at"]
    assert len((await bench.api.get(f"{BASE}/{run_id}")).json()["results"]) == 2


def test_the_history_keeps_only_the_newest_runs(tmp_path, monkeypatch):
    monkeypatch.setattr(benchmark_log, "MAX_SAVED_RUNS", 2)
    log = BenchmarkLog(tmp_path)
    for at in (1, 3, 2):
        log.save({"id": f"bench_{at}", "state": "completed", "started_at": at, "finished_at": at, "attempted": 0,
                  "planned_routes": 0, "results": []})
    assert [row["id"] for row in log.list()] == ["bench_3", "bench_2"] and log.get("bench_1") is None


async def test_a_disabled_route_is_tested_only_when_asked_and_never_joins_smart(bench, monkeypatch):
    monkeypatch.setitem(CATALOG, "free.invalid", {"id": "beta", "owned_by": "gateway", "available": False})
    bench.registry.catalog.invalidate()
    bench.answers = {"omni.invalid": passes, "free.invalid": passes}
    left_out = (await preview(bench)).json()
    assert [row["router"] for row in left_out["eligible"]] == ["omniroute"]
    assert left_out["excluded"][0]["reason"] == "Disabled in its service."
    state = await finished(bench, await start(bench, include_disabled=True))
    assert {row["router"]: row["passed"] for row in state["results"]} == {"omniroute": True, "freellmapi": True}
    row = next(row for row in await bench.registry.list_candidates() if row["router"] == "freellmapi")
    assert not row["smart_eligible"] and not row["qualified"]
    assert (await preview(bench, include_disabled=1)).status_code == 400


async def test_request_cap_is_never_passed(bench):
    bench.answers = {"omni.invalid": passes, "free.invalid": passes}
    state = await finished(bench, await start(bench, max_requests=3))
    assert state["attempted"] <= 3 and len(bench.asked) == state["attempted"] and len(state["results"]) == 1


@pytest.mark.parametrize("restart", [False, True])
async def test_a_cancelled_run_continues_with_the_routes_it_still_misses(bench, restart):
    async def hang(_):
        await asyncio.sleep(30)
    bench.answers = {"omni.invalid": passes, "free.invalid": hang}
    run_id = await start(bench)
    async with asyncio.timeout(5):
        while not (live := (await bench.api.get(f"{BASE}/{run_id}")).json())["results"]:
            await asyncio.sleep(0.01)
    assert not live["can_continue"]
    assert (await bench.api.post(f"{BASE}/{run_id}/continue")).status_code == 409
    assert (await bench.api.delete(f"{BASE}/{run_id}")).json()["can_continue"]
    if restart:
        await asyncio.wait({bench.benchmarks._runs[run_id].task})
        bench.benchmarks._runs.clear()
        stored = (await bench.api.get(f"{BASE}/{run_id}")).json()
        assert stored["can_continue"] and "plan" not in stored
        assert [row["can_continue"] for row in (await bench.api.get(BASE)).json()["runs"]] == [True]
    bench.answers = {"omni.invalid": passes, "free.invalid": passes}
    asked = len(bench.asked)
    assert (await bench.api.post(f"{BASE}/{run_id}/continue")).json()["state"] == "running"
    state = await finished(bench, run_id)
    assert state["state"] == "completed" and not state["can_continue"]
    assert [row["router"] for row in state["results"]] == ["omniroute", "freellmapi"]
    assert all(row["passed"] for row in state["results"]) and len(bench.asked) - asked == 3
    assert (await bench.api.post(f"{BASE}/{run_id}/continue")).status_code == 409
    assert (await bench.api.post(f"{BASE}/nope/continue")).status_code == 404


def test_a_finished_run_continues_only_with_routes_that_stayed_untested():
    routes = [RouteEvidence(RouteKey("omniroute", name, "up"), "light", "fp", 0) for name in ("a", "b")]
    row = {"router": "omniroute", "model_id": "a", "upstream_id": "up", "rate_limited": False, "requeued": False}
    run = BenchmarkRun("bench_1", routes, 8, 5, full_sweep=True, state="completed", results=[row])
    assert run.can_continue() and "plan" in run.saved()
    run.results.append({**row, "model_id": "b"})
    assert not run.can_continue()


def test_a_snapshot_from_an_index_holds_only_newer_results():
    routes = [RouteEvidence(RouteKey("omniroute", name, "up"), "light", "fp", 0) for name in ("a", "b")]
    rows = [{"router": "omniroute", "model_id": name, "passed": True} for name in ("a", "b")]
    run = BenchmarkRun("bench_1", routes, 8, 5, results=[dict(row) for row in rows])
    assert run.snapshot()["results"] == rows and "results_from" not in run.snapshot()
    tail = run.snapshot(1)
    assert tail["results_from"] == 1 and tail["results"] == rows[1:]
    beyond = run.snapshot(5)
    assert beyond["results_from"] == 2 and beyond["results"] == []


def test_the_history_offers_continue_for_runs_saved_before_the_list_knew_it(tmp_path):
    log = BenchmarkLog(tmp_path)
    log.save({"id": "bench_1", "state": "cancelled", "started_at": 1, "finished_at": 1, "attempted": 0,
              "planned_routes": 1, "results": [], "can_continue": True})
    with log._connect() as db:
        db.execute("UPDATE runs SET summary = json_remove(summary, '$.can_continue')")
    assert [row["can_continue"] for row in log.list()] == [True]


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
    assert (await bench.api.get(BASE)).status_code == 401
    assert (await bench.api.get(f"{BASE}/{run_id}")).status_code == 401


async def test_the_first_token_time_skips_the_empty_opening_chunk(bench):
    async def slow(request):
        async def body():
            yield b'data: {"choices":[{"index":0,"delta":{"role":"assistant","content":""}}]}\n\n'
            await asyncio.sleep(0.2)
            yield passes(request).content

        return httpx.Response(200, content=body())

    bench.answers = dict.fromkeys(MODEL, slow)
    await bench.qualify()
    results = (await finished(bench, await start(bench)))["results"]
    assert results and all(row["passed"] and row["first_ms"] >= 150 for row in results)


@pytest.mark.parametrize("message, reset", [
    ("Monthly quota reached (100%)", 20 * 86400),
    ("Insufficient wallet balance", None),
    ("This account does not have enough credit for this model", None),
])
async def test_account_exhaustion_is_not_retried_or_scored(bench, message, reset):
    def exhausted(request):
        return httpx.Response(503, json={"error": {"message": message, "retry_after": reset}})

    bench.answers = {"free.invalid": exhausted, "omni.invalid": passes}
    await bench.qualify()
    state = await finished(bench, await start(bench))
    row, = [item for item in state["results"] if item["router"] == "freellmapi"]
    assert row["rate_limited"] and not row["requeued"] and row["attempts"] == 1
    assert row["cooldown_until"] - state["started_at"] == pytest.approx(reset or 86400, abs=10)
    key = RouteKey(row["router"], row["model_id"], row["upstream_id"])
    assert [item["passed"] for item in await bench.registry.records.observations(key)] == [True]


async def test_a_rate_limit_rests_a_route_without_failing_it(bench):
    limited = lambda _: httpx.Response(429, headers={"retry-after": "3000"}, json={})  # noqa: E731
    bench.answers = dict.fromkeys(MODEL, limited)
    await bench.qualify()
    keys = [item.key for item in await bench.registry.eligible("light")]
    state = await finished(bench, await start(bench))  # a long limit does not keep the run open
    assert state["state"] == "completed" and state["can_continue"] and len(state["results"]) == len(keys)
    assert keys and not await bench.registry.eligible("light")  # they rest
    for key in keys:
        assert [item["passed"] for item in await bench.registry.records.observations(key)] == [True]


async def test_a_silent_route_is_tested_again_with_the_full_timeout(bench, monkeypatch):
    monkeypatch.setattr(benchmark_probe, "QUICK_START", 0.1)
    slow = []

    async def slow_first_token(request):
        slow.append(request)
        await asyncio.sleep(0.4)
        return passes(request)

    bench.answers = {"omni.invalid": slow_first_token}
    route = await omni_route(bench)
    state = await finished(bench, await start(bench, routes=[route]))
    assert [(row["requeued"], row["timed_out"], row["passed"]) for row in state["results"]] == [
        (True, True, False), (False, False, True)] and len(slow) == 4
    assert [item["passed"] for item in await bench.registry.records.observations(RouteKey(**route))] == [True]
    capped = await finished(bench, await start(bench, routes=[route], max_requests=3))
    assert [row["passed"] for row in capped["results"]] == [True]  # no requests for a second try: no early end


async def test_a_run_fetches_the_model_lists_once(bench, monkeypatch):
    bench.answers = dict.fromkeys(MODEL, passes)
    made = (await preview(bench)).json()
    fetches, fetch = [], bench.registry.catalog._fetch

    async def counted(**options):
        fetches.append(options)
        return await fetch(**options)
    monkeypatch.setattr(bench.registry.catalog, "_fetch", counted)
    run_id = (await bench.api.post(BASE, json={"preview_id": made["preview_id"]})).json()["id"]
    assert len((await finished(bench, run_id))["results"]) == 2
    assert len(fetches) <= 2  # the check at the start, and the first cached read


async def test_the_biggest_upstream_goes_first_two_at_a_time_and_one_after_a_limit(monkeypatch):
    routes = [RouteEvidence(RouteKey("omniroute", name, name[0]), "light", "fp", 0)
              for name in ("a1", "b1", "b2", "b3", "b4")]
    run = BenchmarkRun("bench_1", routes, 100, 5, parallel=4, full_sweep=True)
    begun, active, most = [], [], []

    async def eligible(*_):
        return True, 0.0

    async def probe(registry, gateway, run, evidence, *, quick):
        name = evidence.key.model_id
        begun.append((name, quick))
        active.append(name)
        most.append((len(begun), sum(item[0] == "b" for item in active)))
        await asyncio.sleep(0.01)
        active.remove(name)
        return {"router": "omniroute", "model_id": name, "upstream_id": name[0], "requeued": False, "timed_out": False,
                "rate_limited": name == "b1" and quick}
    monkeypatch.setattr(benchmark_runner, "probe_status", eligible)
    monkeypatch.setattr(benchmark_runner, "probe_route", probe)
    await benchmark_runner._RouteQueue(None, None, run).work_off()
    assert begun == [("b1", True), ("b2", True), ("a1", True), ("b3", True), ("b4", True), ("b1", False)]
    assert most[1][1] == 2 and all(count == 1 for order, count in most if order > 3)


async def test_a_run_leaves_moved_routes_where_the_admin_put_them(bench, tmp_path):
    for source in SOURCES:
        await give_tier(bench.registry, source.name, MODEL[httpx.URL(source.url).host], assumed=True)
    names = bench.registry.names
    await names.move_route("freellmapi", MODEL["free.invalid"], "qwen4")
    await names.move_model("alpha", "gemini-4-neon")
    saved = (tmp_path / "freemodels_names.json").read_bytes()

    async def places():
        return {row["model_id"]: (row["choice"], row["names"], row["tier"]) for row in await bench.registry.list_candidates()}

    before = await places()
    assert [before[MODEL[host]][0] for host in ("omni.invalid", "free.invalid")] == ["gemini-4-neon", "qwen4"]
    # One model passes and its Smart evidence is saved again, the other fails.
    bench.answers = {"omni.invalid": passes, "free.invalid": lambda _: httpx.Response(500, json={})}
    done = await finished(bench, await start(bench))
    assert sorted(row["passed"] for row in done["results"]) == [False, True]
    assert await places() == before
    assert (tmp_path / "freemodels_names.json").read_bytes() == saved
    assert RouteNames(tmp_path).merged() == {"gemini-4-neon": ["alpha"]}


async def omni_route(bench):
    model = MODEL["omni.invalid"]
    upstream = (await bench.registry.catalog.discover()).routes["omniroute", model].upstream_id
    return {"router": "omniroute", "model_id": model, "upstream_id": upstream}


async def test_a_pass_without_a_tier_counts_as_light_and_in_a_tier_chosen_later(bench):
    registry, names = bench.registry, bench.registry.names
    own = names.shown("omniroute", MODEL["omni.invalid"], None)
    bench.answers = {"omni.invalid": passes}
    await finished(bench, await start(bench, routes=[await omni_route(bench)]))
    assert [item.key.model_id for item in await registry.eligible("light")] == [MODEL["omni.invalid"]]  # the default
    await names.set_tier(own, "heavy")
    assert [item.key.model_id for item in await registry.eligible("heavy")] == [MODEL["omni.invalid"]]
    await names.set_tier(own, None)
    assert not await registry.eligible("heavy")


@pytest.mark.parametrize("free, reason", [(None, "Pricing unverified."), (False, "Route is paid.")])
async def test_a_route_that_may_cost_money_needs_only_a_pass_and_can_be_stopped(bench, monkeypatch, free, reason):
    monkeypatch.setitem(CATALOG["omni.invalid"], "free", free)
    registry, route = bench.registry, await omni_route(bench)
    await registry.names.set_tier(registry.names.shown("omniroute", route["model_id"], None), "heavy")
    bench.answers = {"omni.invalid": passes}
    refused = (await preview(bench, routes=[route], include_assumed=False)).json()
    assert not refused["eligible"] and refused["excluded"][0]["reason"] == reason
    assert not await registry.eligible("heavy")  # not tested yet
    await finished(bench, await start(bench, routes=[route]))
    [item] = await registry.eligible("heavy")
    assert (item.key.model_id, item.assumed, item.paid) == (route["model_id"], True, free is False)
    key = RouteKey(**route)
    await registry.records.set_stopped(key, True)
    assert not await registry.eligible("heavy")
    assert (await preview(bench, routes=[route])).json()["excluded"][0]["reason"] == "You stopped this route."
    await registry.records.set_stopped(key, False)
    assert len(await registry.eligible("heavy")) == 1


def test_answers_to_the_tasks_are_read_leniently_and_the_last_one_counts():
    assert right_answers("light", "1: 12\nWait.\n**1:** `16`\n2) .PDF\n3. 9") == 3
    assert right_answers("light", "16, pdf, 9") == 0
    assert all(right_answers(tier, solutions([{"content": question(tier)}])) == 3 for tier in TASKS)


@pytest.mark.parametrize("wrong, chosen, passed", [(1, False, True), (2, False, False), (2, True, True)])
async def test_a_route_that_fails_the_tasks_of_its_tier_does_not_pass(bench, wrong, chosen, passed):
    def answer(request):
        messages = json.loads(request.content)["messages"]
        solved = solutions(messages, wrong)
        return sse({"content": solved}) if solved else passes(request)

    model = MODEL["omni.invalid"]
    await give_tier(bench.registry, "omniroute", model, "heavy", assumed=True)
    if chosen:
        await bench.registry.names.set_tier("alpha", "heavy")
    bench.answers = dict.fromkeys(MODEL, answer)
    state = await finished(bench, await start(bench, routers=["omniroute"]))
    [row] = state["results"]
    assert (row["passed"], row["tasks"], row["attempts"]) == (passed, 3 - wrong, 3)
    assert row["error"] == (None if passed else "Solved 1 of 3 small tasks for Heavy; 2 are needed.")


async def test_a_route_that_gives_no_answer_to_the_tasks_still_passes(bench):
    def answer(request):
        return httpx.Response(500) if solutions(json.loads(request.content)["messages"]) else passes(request)

    await give_tier(bench.registry, "omniroute", MODEL["omni.invalid"], "heavy", assumed=True)
    bench.answers = dict.fromkeys(MODEL, answer)
    [row] = (await finished(bench, await start(bench, routers=["omniroute"])))["results"]
    assert row["passed"] and row["tasks"] is None
