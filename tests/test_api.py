"""The /api routes: sign-in, client keys, connections, overview and the FreeModels admin API."""
import json
import time

import pytest
from seed import give_tier
from api_site import GEMINI, PASSWORD

from freerouter.api import freemodels
from freerouter.events import Events
from freerouter.provider_checks.history import ProviderHistory
from freerouter.provider_checks.watch import ProviderWatch
from freerouter.providers import PROVIDER_IDS
from freerouter.registry import RouteEvidence, RouteKey
from freerouter.route_names import RouteNames
from freerouter.settings_db import SettingsDb
from freerouter.tier_watch import TierWatch


@pytest.mark.parametrize("up", [True, False])
async def test_a_hosted_provider_is_healthy_when_its_model_list_loads(site, up):
    site.openllm_up = up
    await site.sign_in()
    saved = await site.client.put("/api/connections/openllm", json={"url": "https://www.openllm.sh", "key": "mock-key"})
    assert saved.status_code == 204
    tiles = {tile["id"]: tile for tile in (await site.client.get("/api/overview")).json()["providers"]}
    assert tiles["openllm"]["healthy"] is up


async def test_the_watch_saves_connected_providers_only(site, tmp_path):
    await site.sign_in()
    await site.connect_omniroute()
    saved = await site.client.put("/api/connections/freeclaudecode", json={"url": "http://fcc:80", "key": "mock-key"})
    assert saved.status_code == 204
    history, settings = ProviderHistory(tmp_path), SettingsDb(tmp_path)
    await ProviderWatch(site.registry, site.sources.load, site.http, history, TierWatch(settings, Events(settings))).run_once()
    found = {item["name"]: item for item in history.series(0, 1e12, 1)["providers"]}
    assert set(found) == {"omniroute", "freeclaudecode"}
    assert (found["omniroute"]["healthy"], found["omniroute"]["cooled"]) == ([1], [0])
    assert (found["freeclaudecode"]["healthy"], found["freeclaudecode"]["cooled"]) == ([0], [None])


async def test_the_dashboard_warns_only_after_a_connected_provider_was_down_for_a_while(site):
    async def down_since():
        tiles = (await site.client.get("/api/overview")).json()["providers"]
        return {tile["id"]: tile["down_since"] for tile in tiles if tile["down_since"]}

    now = time.time()
    await site.sign_in()
    site.checks.add(now - 1200, [("freeclaudecode", False, None), ("omniroute", False, 0)])
    assert await down_since() == {}  # not connected
    site.checks.add(now - 1200, [("freeclaudecode", True, 0)])
    site.checks.add(now - 600, [("freeclaudecode", False, None), ("omniroute", False, 0)])
    fcc = {"url": "http://fcc:80", "key": "mock-key"}
    assert (await site.client.put("/api/connections/freeclaudecode", json=fcc)).status_code == 204
    await site.connect_omniroute()  # answers again, so its old failures do not count
    assert await down_since() == {}
    site.checks.add(now - 1200, [("freeclaudecode", False, None)])
    assert await down_since() == {"freeclaudecode": now - 1200}


async def test_every_other_route_needs_a_session_and_the_ui_header(site):
    open_routes = {"/api/auth", "/api/auth/setup", "/api/auth/login"}
    await site.sign_in()
    cookies = dict(site.client.cookies)
    checked = 0
    for route in site.app.routes:
        path = route.path.replace("{client_id}", "x").replace("{provider_id}", "omniroute")
        for method in route.methods - {"HEAD"}:
            if path not in open_routes:
                site.client.cookies.clear()
                assert (await site.client.request(method, path, json={})).status_code == 401, (method, path)
                checked += 1
            if method != "GET":
                site.client.cookies.update(cookies)
                answer = await site.client.request(method, path, json={}, headers={"X-FreeRouter-UI": "0"})
                assert answer.status_code == 403, (method, path)
    assert checked == 24


async def test_first_password_then_sign_in_and_out(site):
    get = site.client.get
    assert (await get("/api/auth")).json() == {"setup": True, "signed_in": False}
    await site.sign_in()
    assert (await get("/api/auth")).json() == {"setup": False, "signed_in": True}
    assert (await site.client.post("/api/auth/logout")).status_code == 204
    assert (await get("/api/auth")).json()["signed_in"] is False
    assert (await site.client.post("/api/auth/login", json={"password": "wrong password"})).status_code == 401
    assert (await site.client.post("/api/auth/login", json={"password": PASSWORD})).status_code == 204
    assert (await get("/api/auth")).json()["signed_in"] is True


async def test_client_key_is_shown_once_and_can_be_revoked(site):
    await site.sign_in()
    for bad in ({"name": " "}, {"name": 1}, {"name": "a", "rate": 0}, {"name": "a", "rate": True},
                {"name": "a", "expires_days": 1.5}):
        assert (await site.client.post("/api/clients", json=bad)).status_code == 400
    made = (await site.client.post("/api/clients", json={"name": "bridge", "rate": 5})).json()
    assert made["token"].startswith("fr_") and "hash" not in made
    listed = await site.client.get("/api/clients")
    assert [row["name"] for row in listed.json()] == ["bridge"]
    assert "hash" not in listed.text and made["token"] not in listed.text
    assert (await site.client.delete(f"/api/clients/{made['id']}")).status_code == 204
    assert (await site.client.delete(f"/api/clients/{made['id']}")).status_code == 404


async def test_client_key_can_be_edited_and_rotated(site):
    await site.sign_in()
    made = (await site.client.post("/api/clients", json={"name": "bridge", "rate": 5, "expires_days": 10})).json()
    path = f"/api/clients/{made['id']}"
    for bad in ({"name": " "}, {"name": None}, {"rate": 0}, {"expires_days": 1.5}, {"hash": "x"}):
        assert (await site.client.put(path, json=bad)).status_code == 400, bad
    renamed = (await site.client.put(path, json={"name": "laptop"})).json()
    assert renamed == {**{name: made[name] for name in made if name != "token"}, "name": "laptop"}
    assert (await site.client.put(path, json={"rate": 9, "expires_days": 30})).json()["rate"] == 9

    turned = await site.client.post(f"{path}/rotate")
    key = turned.json()
    assert (key["id"], key["name"], key["rate"]) == (made["id"], "laptop", 9) and "hash" not in key
    assert key["token"] != made["token"] and turned.headers["cache-control"] == "no-store"
    assert abs(key["expires"] - key["created"] - 30 * 86400) <= 2
    assert site.auth.clients.lookup(made["token"]) is None
    assert site.auth.clients.lookup(key["token"])["id"] == made["id"]
    assert key["token"] not in (await site.client.get("/api/clients")).text

    open_ended = (await site.client.put(path, json={"rate": None, "expires_days": None})).json()
    assert "rate" not in open_ended and "expires" not in open_ended
    for method, unknown in (("PUT", "/api/clients/x"), ("POST", "/api/clients/x/rotate")):
        assert (await site.client.request(method, unknown, json={})).status_code == 404


async def test_connection_is_saved_tested_and_never_shows_its_key(site):
    await site.sign_in()
    test = "/api/connections/omniroute/test"
    assert (await site.client.post(test)).json()["ok"] is False
    await site.connect_omniroute()
    assert (await site.client.post(test)).json() == {"ok": True, "message": "Connected. 1 models listed."}
    listed = await site.client.get("/api/connections")
    assert "mock-key" not in listed.text
    assert {row["id"]: row["has_key"] for row in listed.json()}["omniroute"] is True

    put = site.client.put
    await put("/api/connections/omniroute", json={"url": "http://omniroute:20128", "key": "mock-wrong"})
    refused = (await site.client.post(test)).json()
    assert refused["ok"] is False and "mock-wrong" not in refused["message"]
    for url in ("ftp://a", "http://u:p@a", "http://a:99999999", "", None, 5):
        assert (await put("/api/connections/omniroute", json={"url": url})).status_code == 400, url
    assert (await put("/api/connections/nobody", json={"url": "http://a"})).status_code == 404


async def test_accounts_are_added_tested_apart_and_removed_without_losing_tiers(site):
    await site.sign_in()
    await site.connect_omniroute()
    path = "/api/connections/omniroute"
    key = RouteKey("omniroute", GEMINI, "provider")
    await site.registry.records.put_evidence(RouteEvidence(
        key=key, tier="light", connection_fingerprint=await site.registry.catalog.connection_fingerprint("omniroute"),
        free_verified_until=time.time() + 3600))
    await site.registry.records.cooldown(key, until=time.time() + 600)
    assert (await site.client.post(f"{path}/accounts", json={"key": "mock-two", "name": "Work"})).status_code == 204
    assert not (await site.registry.state_file.snapshot())["cooldowns"]
    for body in ({"key": "mock-two"}, {"key": " "}, {"key": "a\nb"}, {"key": "x", "name": "n" * 41}, {"key": 5}):
        assert (await site.client.post(f"{path}/accounts", json=body)).status_code == 400, body

    listed = await site.client.get("/api/connections")
    assert "mock-" not in listed.text
    accounts = {row["id"]: row for row in listed.json()}["omniroute"]["accounts"]
    assert [(item["name"], item["resting"]) for item in accounts] == [("Account 1", 0), ("Work", 0)]
    tested = (await site.client.post(f"{path}/test")).json()
    assert tested == {"ok": False, "message": "Work: The provider refused the key (HTTP 401)."}

    assert (await site.client.delete(f"{path}/accounts/nobody")).status_code == 404
    assert (await site.client.delete(f"{path}/accounts/first")).status_code == 204
    assert [source.keys for source in site.sources.load()] == [("mock-two",)]
    evidence = (await site.registry.state_file.snapshot())["evidence"].values()
    assert [item["connection_fingerprint"] for item in evidence] == [
        await site.registry.catalog.connection_fingerprint("omniroute")]


async def test_overview_shows_unknown_as_null_and_survives_a_dead_provider(site):
    await site.sign_in()
    data = (await site.client.get("/api/overview")).json()
    tiles = {tile["id"]: tile for tile in data["providers"]}
    assert tuple(tiles) == PROVIDER_IDS
    assert tiles["freeclaudecode"]["healthy"] is False and tiles["openllm"]["healthy"] is None
    assert tiles["omniroute"]["healthy"] is True and tiles["omniroute"]["connected"] is False
    assert tiles["omniroute"]["available"] is None
    assert data["routes"] == {"free": None, "qualified": None, "expired_assignments": None}
    assert data["recent"] == {"success_rate": None, "first_token_ms": None}

    await site.connect_omniroute()
    data = (await site.client.get("/api/overview")).json()
    tile = next(tile for tile in data["providers"] if tile["id"] == "omniroute")
    assert (tile["connected"], tile["available"], tile["disabled"], tile["cooled"]) == (True, 1, 0, 0)
    health = [call for call in site.calls if call.url.path == "/health"]
    assert len(health) == len(PROVIDER_IDS) - 1  # the second call used the cache
    assert all("authorization" not in call.headers for call in health)


async def test_models_page_shows_a_ready_route(site):
    await site.sign_in()
    await site.connect_omniroute()
    await give_tier(site.registry, "omniroute", GEMINI)
    state = (await site.client.get("/api/freemodels")).json()
    ready = {tier["id"]: [route["model_id"] for route in tier["routes"]] for tier in state["tiers"] if tier["routes"]}
    assert ready == {"freemodels-extreme": [GEMINI]}
    assert state["sources"] == [{"router": "omniroute", "available": 1, "disabled": 0}]
    named = next(model for model in state["named_models"] if model["id"] == "freemodels-gemini-4-neon")
    assert named["routes"][0]["status"] == "Ready" and named["strategy"]
    overview_data = (await site.client.get("/api/overview")).json()
    assert overview_data["recent"]["success_rate"] == 1 and overview_data["routes"]["qualified"] == 1


async def test_the_models_page_can_start_with_the_last_list(site):
    await site.sign_in()
    await site.connect_omniroute()
    lists = lambda: sum(call.url.path == "/v1/models" for call in site.calls)
    first = (await site.client.get("/api/freemodels?cached=1")).json()
    before = lists()
    assert before and first["sources"] == [{"router": "omniroute", "available": 1, "disabled": 0}]
    await give_tier(site.registry, "omniroute", GEMINI)
    before = lists()
    assert (await site.client.get("/api/freemodels?cached=1")).json() == first  # as it was, and no provider is asked
    assert lists() == before
    fresh = (await site.client.get("/api/freemodels")).json()
    assert lists() > before and fresh != first
    assert (await site.client.get("/api/freemodels?cached=1")).json() == fresh
    assert (await site.client.get("/api/freemodels?cached=1", headers={"accept-encoding": "identity"})).json() == fresh
    site.client.cookies.clear()
    assert (await site.client.get("/api/freemodels?cached=1")).status_code == 401


async def test_the_admin_sets_the_tier_of_a_named_model(site):
    await site.sign_in()
    await site.client.put("/api/connections/omniroute", json={"url": "http://omniroute:20128", "key": "mock-key"})
    await give_tier(site.registry, "omniroute", GEMINI)
    own, moved = "freemodels-gemini-4-neon", "freemodels-qwen4"

    async def put(model, tier):
        return (await site.client.put("/api/freemodels/tier", json={"id": model, "tier": tier})).status_code

    async def serving():
        return [tier for tier in ("light", "standard", "heavy", "extreme") if await site.registry.eligible(tier)]

    async def shown(model):
        named = (await site.client.get("/api/freemodels")).json()["named_models"]
        return next((item["tier"], item["chosen_tier"]) for item in named if item["id"] == model)

    before = await serving()
    assert before and before != ["standard"]
    assert await put(own, "standard") == 200
    assert await serving() == ["standard"] and await shown(own) == ("standard", "standard")
    assert RouteNames(site.folder).tier("gemini-4-neon") == "standard"  # saved
    await site.client.put("/api/freemodels/name", json={"router": "omniroute", "model_id": GEMINI, "to": moved})
    assert await put(moved, "light") == 200
    assert await serving() == ["light"]  # a moved route takes the tier of its new model
    await site.client.put("/api/freemodels/name", json={"router": "omniroute", "model_id": GEMINI, "to": None})
    assert await serving() == ["standard"]
    assert await put(own, None) == 200
    assert await serving() == before and (await shown(own))[1] is None
    assert [await put(own, "best"), await put("freemodels-light", "heavy")] == [400, 400]


async def test_a_route_and_a_whole_model_can_move(site):
    await site.sign_in()
    await site.client.put("/api/connections/omniroute", json={"url": "http://omniroute:20128", "key": "mock-key"})
    await give_tier(site.registry, "omniroute", GEMINI)
    route, own = {"router": "omniroute", "model_id": GEMINI}, "freemodels-gemini-4-neon"

    async def move(**body):
        answer = await site.client.put("/api/freemodels/name", json=body)
        return answer.status_code

    async def where():
        """The models that list the route, and those it answers for."""
        named = (await site.client.get("/api/freemodels")).json()["named_models"]
        return [[model["id"][11:] for model in named if model[kind]] for kind in ("routes", "smart_routes")]

    assert await where() == [["gemini-4-neon"], ["gemini-4-neon"]]
    assert await move(**route, to="freemodels-qwen4") == 200
    assert await where() == [["qwen4"], ["qwen4"]]
    assert len(await site.registry.eligible("qwen4")) == 1 and not await site.registry.eligible("gemini-4-neon")
    assert RouteNames(site.folder).is_moved("omniroute", GEMINI)  # saved
    assert await move(**route, to=None) == 200
    assert await where() == [["gemini-4-neon"], ["gemini-4-neon"]]

    assert await move(id=own, to="freemodels-qwen4") == 200
    assert await move(id="freemodels-qwen4", to="freemodels-qwen4-max") == 200  # both move on
    assert await where() == [["qwen4-max"], ["qwen4-max"]]
    assert site.registry.names.resolve("gemini-4-neon") == "qwen4-max"
    models = (await site.client.get("/api/freemodels")).json()["models"]
    assert [model["pinned"] for model in models if model["id"] == "freemodels-qwen4-max"] == [True]
    assert own not in [model["id"] for model in models]
    assert await move(id=own, to=None) == 200
    assert await where() == [["gemini-4-neon"], ["gemini-4-neon"]]

    assert [await move(id=own, to=own), await move(id=own, to="freemodels-light"), await move(to=own),
            await move(**{**route, "router": "nobody"}, to=own)] == [400] * 4


async def test_pins_and_the_freellmapi_switch(site):
    await site.sign_in()
    pin = {"id": "freemodels-gemini-4-neon", "pinned": True}
    models = (await site.client.put("/api/freemodels/pinned", json=pin)).json()["models"]
    assert next(model for model in models if model["id"] == pin["id"])["pinned"] is True
    assert (await site.client.put("/api/freemodels/pinned", json={**pin, "id": "freemodels-light"})).status_code == 400
    replies = [await site.client.put("/api/freemodels/pinned", json={**pin, "id": f"freemodels-extra-{i}"}) for i in range(20)]
    assert replies[0].status_code == 200 and replies[-1].status_code == 400
    models = (await site.client.put("/api/freemodels/pinned", json={**pin, "pinned": True})).json()["models"]
    assert sum(model["pinned"] for model in models) == 20

    assert (await site.client.get("/api/freemodels/admin")).json() == {"admin_login": False}
    enable = {"router": "freellmapi", "model_id": "m1"}
    assert (await site.client.post("/api/freemodels/enable", json=enable)).status_code == 409
    await site.client.put("/api/connections/freellmapi", json={"url": "http://freellmapi:3001", "key": "mock-key"})
    login = {"email": "a@b.invalid", "password": "mock-pass"}
    assert (await site.client.put("/api/freemodels/admin", json=login)).json() == {"admin_login": True}
    assert (await site.client.post("/api/freemodels/enable", json=enable)).json() == {"result": "enabled"}
    state = await site.client.get("/api/freemodels")
    assert state.json()["admin_login"] is True and "mock-pass" not in state.text
    assert state.headers["content-encoding"] == "gzip"
    plain = await site.client.get("/api/freemodels", headers={"accept-encoding": "identity"})
    assert "content-encoding" not in plain.headers and plain.json().keys() == state.json().keys()


def test_the_models_page_data_is_the_same_json_when_encoded_row_by_row():
    data = {"candidates": [{"id": "é/\"x", "at": 1.5, "tier": None}, {}], "models": [], "admin_login": False}
    assert json.loads(freemodels._encoded(data)) == data


async def test_the_free_list_of_openllm_decides_which_of_its_models_are_free(site):
    await site.sign_in()
    assert (await site.client.put("/api/connections/openllm", json={"url": "https://www.openllm.sh", "key": "mock-key"})
            ).status_code == 204
    path = "/api/connections/openllm/free-models"

    async def free():
        routes = (await site.registry.catalog.discover()).routes.values()
        return [route.free_state for route in routes if route.router == "openllm"]

    assert await free() == [None]
    assert (await site.client.put(path, json={"models": ["openllm/some-model"]})).status_code == 204
    assert await free() == ["yes"]
    row = next(row for row in (await site.client.get("/api/connections")).json() if row["id"] == "openllm")
    assert row["free_models"] == ["openllm/some-model"]
    for bad in ("openllm/some-model", [""], [1], ["a "], ["a"] * 201):
        assert (await site.client.put(path, json={"models": bad})).status_code == 400, bad
    assert (await site.client.put(path, json={"models": []})).status_code == 204
    assert await free() == [None]
