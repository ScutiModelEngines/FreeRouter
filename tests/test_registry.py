"""The route registry: catalogs, tiers, cooldowns, and renewal."""
import time

import httpx
import pytest
from seed import give_tier

from freerouter.choices import NAMED, catalog_name_choice, choice_of_public, exact_names, named_tier, order_by_strategy, public_id
from freerouter.pinned import PinnedModels
from freerouter.registry import SIBLING_COOLDOWN_CAP, Registry, RouteKey
from freerouter.registry.catalog import _parse_catalog
from freerouter.registry.history import recent_stats, still_works
from freerouter.registry.labels import RouteLabels
from freerouter.settings_db import SecretKeyError
from freerouter.sources import Source
from freerouter.views import _sorted_routes

OMNI = Source("omniroute", "https://omni.invalid", "mock-key")
FREE = Source("freellmapi", "https://free.invalid", "mock-key")
GEMINI = "provider/google/gemini-4-neon:free"


def make(folder, sources, catalogs, down=()):
    """A registry over fake providers. Anything but a catalog GET fails the test."""
    def upstream(request):
        assert request.method == "GET"
        if request.url.host in down:
            raise httpx.ConnectError("down")
        if request.url.path == "/api/combos":
            return httpx.Response(200, json={"combos": [], "total": 0})
        if request.url.path == "/v1/models":
            return httpx.Response(200, json={"data": catalogs.get(request.url.host, [])})
        return httpx.Response(404)
    return Registry(folder, sources if callable(sources) else lambda: sources, httpx.MockTransport(upstream))


async def tier_models(registry, tier):
    registry.catalog.invalidate()
    return [item.key.model_id for item in await registry.eligible(tier)]


@pytest.mark.parametrize("hard, expected", [(True, {"a", "b"}), (False, {"a"})])
async def test_freellmapi_account_quota_skips_only_matching_routes(tmp_path, hard, expected):
    registry = make(tmp_path, [FREE], {"free.invalid": [
        {"id": name, "owned_by": "custom", "free": True, "metadata": {"keyLabel": label}}
        for name, label in (("a", "one"), ("b", "one"), ("c", "two"), ("d", ""))]})
    key = RouteKey("freellmapi", "a", "custom")
    until = time.time() + 86400
    await registry.records.cooldown(key, until=until, account_quota=hard)
    rows, approvals = await registry.benchmark_candidates(include_assumed=True)
    assert {row["model_id"] for row in rows if row["cooled"]} == expected
    assert {route.model_id for route in approvals} == set("abcd") - expected
    assert all(row["cooldown_until"] == until for row in rows if row["cooled"])
    await registry.records.wake("freellmapi")
    assert len((await registry.benchmark_candidates(include_assumed=True))[1]) == 4


async def test_a_named_model_keeps_its_own_tier(tmp_path):
    registry = make(tmp_path, [OMNI], {"omni.invalid": [
        {"id": GEMINI, "owned_by": "provider", "free": True, "tier": "light"}]})
    assert await tier_models(registry, "extreme") == []  # not probed yet
    await give_tier(registry, "omniroute", GEMINI, "light")
    assert await tier_models(registry, "extreme") == [GEMINI]
    assert await tier_models(registry, "light") == []
    assert await tier_models(registry, "gemini-4-neon") == [GEMINI]


async def test_an_assumed_free_route_leaves_its_tier_while_cooled(tmp_path):
    live = "googlegemini-4-neon"
    registry = make(tmp_path, [FREE], {"free.invalid": [
        {"id": live, "name": "google/gemini-4-neon", "owned_by": "gateway", "available": True}]})
    await give_tier(registry, "freellmapi", live, "extreme", assumed=True)
    assert await tier_models(registry, "extreme") == [live]
    await registry.records.cooldown(RouteKey("freellmapi", live, "gateway"), until=time.time() + 600)
    assert await tier_models(registry, "extreme") == []


async def test_a_moved_route_keeps_its_tier_when_its_price_changes(tmp_path, monkeypatch):
    model = "provider/org/plain-model:free"
    row = {"id": model, "owned_by": "provider", "free": True}
    registry = make(tmp_path, [OMNI], {"omni.invalid": [row]})
    await give_tier(registry, "omniroute", model)
    real = time.time
    monkeypatch.setattr(time, "time", lambda: real() + 2 * 24 * 3600)
    assert await tier_models(registry, "light") == [model]
    row.pop("free")
    assert await tier_models(registry, "light") == [model]
    assert [(item["pricing"], item["assignment_expired"]) for item in await registry.list_candidates()] == [("assumed", False)]
    row["free"] = False
    assert await tier_models(registry, "light") == [model]
    assert [item["pricing"] for item in await registry.list_candidates()] == ["paid"]


async def test_paid_routes_follow_the_free_ones_of_every_tier(tmp_path):
    rows = [{"id": f"provider/org/{name}", "owned_by": "provider", "tier": tier, **price} for name, tier, price in (
        ("paid", "light", {"free": False}), ("unknown", "light", {}), ("free", "light", {"free": True}),
        ("heavy", "heavy", {"free": True}))]
    registry = make(tmp_path, [OMNI], {"omni.invalid": rows})
    for row in rows:
        await registry.records.record_probe(RouteKey("omniroute", row["id"], "provider"), passed=True, first_ms=1, total_ms=1)
    assert [item.key.model_id.rsplit("/", 1)[-1] for item in await registry.eligible("light", "heavy")] == [
        "free", "unknown", "heavy", "paid"]


async def test_an_expired_assignment_of_a_route_that_works_without_it_needs_no_renewal(tmp_path, monkeypatch):
    model = "openrouter/org/plain-model:free"
    registry = make(tmp_path, [OMNI], {"omni.invalid": [
        {"id": model, "owned_by": "openrouter", "free": True, "tier": "light"}]})
    await give_tier(registry, "omniroute", model)
    real = time.time
    monkeypatch.setattr(time, "time", lambda: real() + 2 * 24 * 3600)
    registry.catalog.invalidate()
    [item] = await registry.list_candidates()
    assert item["free_verified"] and not item["assignment_expired"]


async def test_cooldown_scope(tmp_path):
    registry = make(tmp_path, [FREE], {"free.invalid": [
        {"id": name, "owned_by": "freellmapi", "available": True} for name in ("model-a", "model-b")]})
    await registry.records.cooldown(RouteKey("freellmapi", "model-a", "freellmapi"), until=time.time() + 600)
    assert {row["model_id"]: row["cooled"] for row in await registry.list_candidates()} == {
        "model-a": True, "model-b": False}

    now = time.time()
    await registry.records.cooldown(RouteKey("omniroute", "xkiro/model-a", "xkiro"), until=now + 86400)
    cooldowns = (await registry.state_file.snapshot())["cooldowns"]
    assert cooldowns["route:omniroute:xkiro:xkiro/model-a"] == now + 86400
    assert cooldowns["upstream:omniroute:xkiro"] <= time.time() + SIBLING_COOLDOWN_CAP


async def test_one_provider_down_leaves_the_others(tmp_path):
    registry = make(tmp_path, [OMNI, FREE], {"free.invalid": [{"id": "model-a", "owned_by": "x"}]}, down=("omni.invalid",))
    assert [row["router"] for row in await registry.list_candidates()] == ["freellmapi"]


async def test_a_broken_key_file_is_not_shown_as_no_sources(tmp_path):
    def broken():
        raise SecretKeyError("secret.key is missing")
    with pytest.raises(SecretKeyError):
        await make(tmp_path, broken, {}).list_candidates()


def test_catalog_rules_per_provider():
    fcc = _parse_catalog("freeclaudecode", {"data": [{"id": "groq/some-model"}]}, set())["groq/some-model"]
    assert (fcc.upstream_id, fcc.exact, fcc.free_state) == ("groq", True, None)
    names = ["anthropic/atlascloud/bytedance/doubao", "claude-3-freecc-no-thinking/groq/some-model", "claude-opus-5-6"]
    listed = _parse_catalog("freeclaudecode", {"data": [
        {"id": name, "owned_by": "free-claude-code"} for name in names]}, set())
    assert [(listed[name].upstream_id, listed[name].exact) for name in names] == [
        ("atlascloud", True), ("groq", True), ("free-claude-code", True)]
    omni = _parse_catalog("omniroute", {"data": [
        {"id": name, "owned_by": "freemodel-dev"} for name in ("fmd/gpt-5.5", "auto/best", "my-combo")]}, {"my-combo"})
    assert [(name, route.upstream_id, route.exact) for name, route in omni.items()] == [
        ("fmd/gpt-5.5", "freemodel-dev", True)]


def test_named_models_and_strategies():
    assert exact_names("omniroute", "gateway/anthropic/claude-opus-5.5:free") == {"claude-opus-5-5"}
    assert exact_names("omniroute", "gateway/anthropic/claude-opus-5") == {"claude-opus-5"}
    assert not exact_names("freellmapi", "claude-opus-5.5")
    assert not exact_names("freeclaudecode", "claude-opus-5-6")  # a shortcut: another model answers
    assert exact_names("freeclaudecode", "anthropic/groq/qwen4") == {"qwen4"}
    assert named_tier("googlegemini-4-neon", "google/gemini-4-neon") == "extreme" and "gemini-4-neon" in NAMED
    data = {"steady": (1.0, 900.0, 300.0, 300.0), "quick": (0.8, 200.0, 100.0, 100.0),
            "twin": (0.95, 1000.0, 50.0, 40.0), "slow": (1.0, 9000.0, 10.0, 10.0)}
    order = lambda strategy: order_by_strategy(strategy, list(data), data.__getitem__)
    assert order("reliable") == ["steady", "slow", "twin", "quick"]
    assert order("fastest")[0] == "quick"
    assert order("balanced")[:2] == ["twin", "steady"]


def test_new_ids_and_old_ones_select_the_same_choice():
    assert public_id("light") == "light" and public_id("qwen4") == "freerouter-qwen4"
    assert choice_of_public("light") == "light" and choice_of_public("freemodels-light") == "light"
    assert choice_of_public("freerouter-qwen4") == "qwen4" == choice_of_public("freemodels-qwen4")


@pytest.mark.parametrize("spelling, choice", [
    ("deepseek/deepseek-v4.1-flash-261214", "deepseek-v4-1-flash-1214"),
    ("deepseek-v4p1-flash-1214", "deepseek-v4-1-flash-1214"),
    ("deepseek-flash", "deepseek-v4-1-flash-1214"),
    ("deepseekdeepseek-v4-flash-0731", "deepseek-v4-flash-0731"),
    ("deepseek-v4-flash-0731free", "deepseek-v4-flash-0731"),
    ("deepseekdeepseek-v4-flash-20260423", "deepseek-v4-flash-0423"),
    ("minimax-minimax-m2", "minimax-m2"),
    ("openaigpt-oss-20bfree", "gpt-oss-20b"),
    ("openai-gpt-oss-20b", "gpt-oss-20b"),
    ("z-aiglm-5.3", "glm-5-3"),
    ("meta-llamallama-3.3-70b-instruct", "llama-3-3-70b-instruct"),
    ("meta-llama-3.1-8b-instruct", "llama-3-1-8b-instruct"),
    ("gemma4-31b", "gemma-4-31b"),
    ("qwen-3-8-27b", "qwen3-8-27b"),
    ("0g-deepseek-v4-flash", "deepseek-v4-flash"),
    # not the same model, or not known to be
    ("gateway/deepseek/deepseek-v4.1-flash", "deepseek-v4-1-flash"),
    ("deepseek-v4.1-flash-1214-fast", "deepseek-v4-1-flash-1214-fast"),
    ("deepseek-v4.1-flash-1017", "deepseek-v4-1-flash-1017"),
    ("gpt-4o-2024-05-13", "gpt-4o-2024-05-13"),
    ("video-1080p", "video-1080p"),
    ("openrouter/free", "free"),
    ("qwen-72b", "qwen-72b"),
    ("freepik-mystic", "freepik-mystic"),
])
def test_spellings_of_one_release_share_a_name(spelling, choice):
    assert catalog_name_choice(spelling) == choice == choice_of_public(f"freerouter-{choice}") == choice_of_public(f"freemodels-{choice}")
    slug = spelling.rsplit("/", 1)[-1].replace(".", "-")
    assert choice_of_public(f"freerouter-{slug}") == choice and choice_of_public(f"freemodels-{slug}") == choice


async def test_a_pin_under_an_old_spelling_moves(tmp_path):
    (tmp_path / "freemodels_pinned.json").write_text(
        '{"pinned": ["deepseek-flash", "qwen4", "deepseek-v4-1-flash-1214"]}', encoding="utf-8")
    assert await PinnedModels(tmp_path).get() == ["deepseek-v4-1-flash-1214", "qwen4"]


async def test_few_passes_rank_below_many_and_a_timeout_keeps_the_route(tmp_path):
    rows = [{"id": f"provider/org/{name}:free", "owned_by": "provider", "free": True, "tier": "light"}
            for name in ("new", "proven")]
    registry = make(tmp_path, [OMNI], {"omni.invalid": rows})
    for row in rows:
        await give_tier(registry, "omniroute", row["id"])
    new, proven = (RouteKey("omniroute", row["id"], "provider") for row in rows)
    for _ in range(20):
        await registry.records.record_chat(proven, passed=True, first_ms=100, total_ms=200)
    await registry.records.record_chat(new, passed=True, first_ms=100, total_ms=200)
    assert (await registry.eligible("light", prefer=None))[0].key in (new, proven)
    await registry.records.record_timeout(new, 30000)
    assert new in [item.key for item in await registry.eligible("light")]
    assert (await registry.records.observations(new))[-1]["kind"] == "timeout"
    reread = make(tmp_path, [OMNI], {"omni.invalid": rows})
    assert (await reread.records.observations(new))[-1]["kind"] == "timeout"


async def test_the_start_time_falls_back_to_the_answer_time(tmp_path):
    registry = make(tmp_path, [OMNI], {"omni.invalid": [
        {"id": "provider/org/one:free", "owned_by": "provider", "free": True, "tier": "light"}]})
    await give_tier(registry, "omniroute", "provider/org/one:free")
    key = (await registry.eligible("light"))[0].key
    assert registry.use.first_token_hint(key) == 1500  # the probe knew only its whole answer
    await registry.records.record_chat(key, passed=True, first_ms=400, total_ms=9000)
    await registry.eligible("light")
    assert registry.use.first_token_hint(key) == 400


async def test_several_tiers_at_once_give_the_routes_of_each_in_turn(tmp_path):
    rows = [{"id": f"provider/org/{tier}-{name}:free", "owned_by": "provider", "free": True, "tier": tier}
            for name in ("one", "two") for tier in ("extreme", "light", "heavy")]
    registry = make(tmp_path, [OMNI], {"omni.invalid": rows})
    for row in rows:
        await give_tier(registry, "omniroute", row["id"], row["tier"])
    prefer = RouteKey("omniroute", "provider/org/heavy-two:free", "provider")
    one_by_one = [item for tier in ("light", "standard", "heavy", "extreme")
                  for item in await registry.eligible(tier, prefer=prefer)]
    assert [item.tier for item in one_by_one] == ["light", "light", "heavy", "heavy", "extreme", "extreme"]
    at_once = await registry.eligible("light", "standard", "heavy", "extreme", prefer=prefer)
    assert [item.key for item in at_once] == [item.key for item in one_by_one]


async def test_the_startup_load_waits_for_a_provider_that_starts_later(tmp_path, monkeypatch):
    monkeypatch.setattr("freerouter.registry.registry._WARM_UP_RETRIES", (0.01,) * 5)
    rows = [{"id": "provider/org/one:free", "owned_by": "provider", "free": True, "tier": "light"}]
    loads = []

    def saved():
        loads.append(1)
        if len(loads) == 3:
            down.clear()
        return [OMNI, FREE]

    down = {"free.invalid"}
    registry = make(tmp_path, saved, {"omni.invalid": rows, "free.invalid": [
        {"id": "gemma", "name": "google/gemma", "owned_by": "gateway", "available": True}]}, down)
    await registry.warm_up()
    assert len(loads) == 3
    routers = {route.router for route in (await registry.catalog.discover(cached=True)).routes.values()}
    assert routers == {"omniroute", "freellmapi"} and len(loads) == 3  # the first request finds it loaded


async def test_a_session_keeps_its_route_only_while_it_is_among_the_best(tmp_path):
    rows = [{"id": f"provider/org/{name}:free", "owned_by": "provider", "free": True, "tier": "light"}
            for name in ("one", "two")]
    registry = make(tmp_path, [OMNI], {"omni.invalid": rows})
    for row in rows:
        await give_tier(registry, "omniroute", row["id"])
    one, two = (RouteKey("omniroute", row["id"], "provider") for row in rows)
    registry.use.note_pick(two)  # used last, so it would go second
    assert [item.key for item in await registry.eligible("light")] == [one, two]
    assert [item.key for item in await registry.eligible("light", prefer=two)] == [two, one]
    for _ in range(3):
        await registry.records.record_chat(two, passed=False, first_ms=None, total_ms=1)
    await registry.records.record_chat(two, passed=True, first_ms=None, total_ms=1500)
    assert [item.key for item in await registry.eligible("light", prefer=two)] == [one, two]


async def test_a_tier_passes_over_a_route_that_writes_slowly(tmp_path):
    rows = [{"id": f"provider/org/{name}:free", "owned_by": "provider", "free": True, "tier": "light"}
            for name in ("slow", "fast")]
    registry = make(tmp_path, [OMNI], {"omni.invalid": rows})
    for row in rows:
        await give_tier(registry, "omniroute", row["id"])
    slow, fast = (RouteKey("omniroute", row["id"], "provider") for row in rows)
    await registry.records.record_chat(slow, passed=True, first_ms=100, total_ms=9000, speed=27.0)
    await registry.records.record_chat(fast, passed=True, first_ms=100, total_ms=2000, speed=120.0)
    registry.use.note_pick(fast)  # used last, so only its speed can put it first
    assert [item.key for item in await registry.eligible("light", prefer=slow)] == [fast, slow]
    reread = make(tmp_path, [OMNI], {"omni.invalid": rows})
    assert (await reread.records.observations(slow))[-1]["tps"] == 27.0


def test_the_models_page_ranks_verified_routes_apart_from_assumed_and_cooled_ones():
    def route(name, first_ms, used, assumed=False, cooled=False, pricing="verified"):
        return {"router": "omniroute", "model_id": name, "upstream_id": name, "assumed": assumed, "cooled": cooled, "pricing": pricing,
                "first_token_ms": first_ms, "median_latency_ms": None, "last_used_at": used, "last_success_at": 0,
                "recent_success_rate": 1.0, "tokens_per_s": 0.0, "score": 0.9}

    # Fast routes of the other groups must not push verified ones out of their balanced band.
    routes = [route("slow", 9000, 2), route("slower", 10000, 1),
              route("paid", 50, 0, assumed=True, pricing="paid"), route("assumed", 100, 0, assumed=True), route("cooled", 100, 0, cooled=True)]
    assert [item["model_id"] for item in _sorted_routes(routes, "light")] == [
        "slower", "slow", "assumed", "paid", "cooled"]


def results(*marks, kind="probe", at=0.0):
    return [{"kind": kind, "passed": passed, "at": at, "first_ms": None, "total_ms": None} for passed in marks]


def test_only_results_make_a_route_useless_never_the_age_of_its_pass():
    assert not still_works([]) and not still_works(results(True, kind="learning"))
    assert still_works(results(True)) and still_works(results(True, False, False))
    assert not still_works(results(True, False, False, False))
    assert still_works(results(True, False, False, False, True))
    assert still_works(results(True) + results(*[False] * 9, kind="timeout"))
    assert not still_works(results(True) + results(*[False] * 10, kind="timeout"))


def test_a_route_nobody_used_lately_is_ranked_by_its_latest_results():
    now = 100 * 24 * 3600.0
    old = results(False, *[True] * 5)
    assert recent_stats(old, now)[1] == 1.0
    assert recent_stats(old + results(False, at=now), now)[1] == 0.0


def test_labels_count_for_the_route_that_answered():
    key, now = RouteKey("omniroute", "m", "u"), 100 * 24 * 3600.0
    labels = RouteLabels()
    labels.load([(key, "bad", 1.0), (key, "good", 0.5)])
    passed = results(*[True] * 6, at=now)
    assert recent_stats(labels.added_to(passed, key), now)[1] == 9 / 12
    assert labels.added_to(passed, RouteKey("omniroute", "other", "u")) is passed
    assert still_works(labels.added_to(passed, key))
