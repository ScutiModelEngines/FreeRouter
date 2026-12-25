"""The whole app through its public face: pages, headers, errors, first run and one chat."""
import asyncio
import json
import re
import time

import httpx
import pytest
from seed import give_tier
from starlette.testclient import TestClient
from serving_site import CATALOG, MODEL, TOOL, sse

from freerouter.app import build_app
from freerouter.auth import COOKIE
from freerouter.registry import Registry
from freerouter.sources import Source

UI = {"X-FreeRouter-UI": "1"}
PASSWORD = "correct horse battery"
INDEX = ('<!doctype html><html><head><meta charset="utf-8"><script>\n  let a = 1;\n</script>'
         '<script type="module" src="./assets/index-AbCd1234.js"></script></head><body></body></html>')


class Upstream:
    """Every provider answers through here; down until told otherwise."""
    def __init__(self):
        self.asked = []
        self.answers = {}

    async def __call__(self, request):
        host, path = request.url.host, request.url.path
        self.asked.append((host, path))
        if host in self.answers:
            if path.endswith("/chat/completions"):
                return self.answers[host](request)
            if path == "/api/combos":
                return httpx.Response(200, json={"combos": [], "total": 0})
            if path.endswith("/models"):
                return httpx.Response(200, json={"data": [CATALOG["omni.invalid"]]})
            return httpx.Response(404)
        raise httpx.ConnectError("down mock-secret")


@pytest.fixture
def site(tmp_path, capfd, caplog):
    web = tmp_path / "web"
    (web / "assets").mkdir(parents=True)
    (web / "index.html").write_text(INDEX, "utf-8")
    (web / "assets" / "index-AbCd1234.js").write_text("let b", "utf-8")
    (tmp_path / "private.txt").write_text("private", "utf-8")
    upstream = Upstream()
    caplog.set_level("INFO")
    app = build_app(tmp_path / "data", transport=httpx.MockTransport(upstream), ping_interval=0.05, web_dir=web)
    with TestClient(app, follow_redirects=False, raise_server_exceptions=False) as client:
        client.upstream = upstream
        client.logged = lambda: "".join(capfd.readouterr()) + "\n".join(
            record.getMessage() for phase in ("setup", "call") for record in caplog.get_records(phase))
        client.folder = tmp_path
        yield client


def set_up(site):
    codes = re.findall(r"setup code: (\S+)", site.logged())
    assert len(codes) == 1
    return site.post("/api/auth/setup", json={"code": codes[0], "password": PASSWORD}, headers=UI)


def test_health_answers_without_asking_a_provider(site):
    assert site.get("/health").json() == {"status": "ok"} and not site.upstream.asked


def test_pages_have_a_base_that_fits_their_depth(site):
    start = site.get("/")
    assert start.is_redirect and start.headers["location"].lstrip("./") == "dashboard"
    for path, base in (("/dashboard", "./"), ("/login", "./"), ("/dashboard/omniroute", "../"), ("/routes/cooldowns", "../"), ("/playground/rerank", "../"), ("/playground/chat", "../")):
        page = site.get(path)
        assert page.status_code == 200 and page.headers["cache-control"] == "no-store"
        assert re.search(r"<head>\s*<base href=\"([^\"]+)\"", page.text).group(1) == base, path
        assert page.headers["x-content-type-options"] == "nosniff"
        policy = page.headers["content-security-policy"]
        assert "frame-ancestors 'self'" in policy and "base-uri 'self'" in policy
        assert "sha256-" in policy and "script-src" in policy
        assert "'unsafe-inline'" not in re.search(r"script-src[^;]*", policy).group()


def test_static_files_are_cached_and_never_leave_the_folder(site):
    script = site.get("/assets/index-AbCd1234.js")
    assert script.text == "let b" and "immutable" in script.headers["cache-control"]
    for path in ("/../private.txt", "/%2e%2e/private.txt", "/assets/..%2f..%2fprivate.txt", "/..%5cprivate.txt",
                 "/data/secret.key"):
        assert "private" not in site.get(path).text or site.get(path).status_code != 200, path


def test_unknown_calls_are_json_and_need_no_guessing(site):
    for method, path in (("GET", "/api/nope"), ("GET", "/v1/nope"), ("GET", "/api"), ("PUT", "/api/auth"),
                         ("GET", "/v1/messages")):
        answer = site.request(method, path)
        assert answer.status_code in (401, 404, 405), path
        assert answer.json()["error"]["message"], path
    assert site.get("/assets/missing.js").status_code == 404


def test_first_run_sign_in_and_sign_out(site):
    assert site.get("/api/auth").json() == {"setup": True, "signed_in": False}
    assert site.get("/api/overview").status_code == 401
    assert site.get("/api/stalls").status_code == 401
    answer = set_up(site)
    assert answer.is_success and "httponly" in answer.headers["set-cookie"].lower()
    assert site.get("/api/auth").json() == {"setup": False, "signed_in": True}
    assert site.get("/api/stalls").json() == {"stalls": []}
    overview = site.get("/api/overview")
    assert overview.status_code == 200 and len(overview.json()["providers"]) == 4
    assert "mock-secret" not in overview.text
    assert site.get("/admin").status_code == 502
    assert site.post("/api/auth/logout", headers=UI).is_success
    assert site.get("/api/overview").status_code == 401
    assert site.get("/admin").status_code == 401


def test_one_chat_from_a_saved_connection_and_no_secret_in_the_log(site):
    set_up(site)
    key = site.post("/api/clients", json={"name": "bridge"}, headers=UI).json()["token"]
    saved = site.put("/api/connections/omniroute", json={"url": "https://omni.invalid", "key": "mock-secret"}, headers=UI)
    assert saved.is_success
    site.upstream.answers["omni.invalid"] = lambda _: sse({"content": "hello-answer"})
    # The registry is one file, so a second one can prepare it.
    source = Source("omniroute", "https://omni.invalid", "mock-secret")
    asyncio.run(give_tier(Registry(site.folder / "data", lambda: [source], httpx.MockTransport(site.upstream)),
                          "omniroute", MODEL["omni.invalid"]))
    body = {"model": "freemodels-light", "max_tokens": 9, "messages": [{"role": "user", "content": "hidden-prompt"}],
            "tools": [TOOL]}
    assert site.post("/v1/messages", json=body).status_code == 401
    answer = site.post("/v1/messages", json=body, headers={"x-api-key": key, "x-claude-code-session-id": "s1"})
    assert answer.json()["content"] == [{"type": "text", "text": "hello-answer"}]
    bearer = {"authorization": f"Bearer {key}"}
    assert site.get("/v1/route?session=s1", headers=bearer).json()["route"]["model"] == MODEL["omni.invalid"]
    light = next(row for row in site.get("/v1/models", headers=bearer).json()["data"] if row["id"] == "freemodels-light")
    assert light["available"]
    site.upstream.answers["omni.invalid"] = lambda _: httpx.Response(500, text="mock-secret hidden-prompt")
    assert site.post("/v1/messages", json=body, headers=bearer).status_code >= 500
    log = site.logged()
    for secret in ("mock-secret", key, PASSWORD, "hidden-prompt", site.cookies[COOKIE], "hello-answer"):
        assert secret not in log


def test_a_lost_key_file_is_a_clear_error_and_keeps_the_data(site):
    set_up(site)
    site.put("/api/connections/omniroute", json={"url": "https://omni.invalid", "key": "mock-secret"}, headers=UI)
    (site.folder / "data" / "secret.key").unlink()
    answer = site.get("/api/freemodels")
    assert answer.status_code == 500 and "secret.key" in json.dumps(answer.json())
    assert "Traceback" not in answer.text and not (site.folder / "data" / "secret.key").exists()
    assert site.get("/health").status_code == 200


def test_missing_build_is_a_message(tmp_path):
    with TestClient(build_app(tmp_path / "d", web_dir=tmp_path / "none")) as client:
        assert client.get("/health").status_code == 200
        page = client.get("/dashboard")
        assert page.status_code in (500, 503) and page.text


def test_a_chat_shows_up_in_sessions_and_probes_can_be_turned_off(site):
    set_up(site)
    key = site.post("/api/clients", json={"name": "bridge"}, headers=UI).json()["token"]
    body = {"model": "nope", "messages": [{"role": "user", "content": "password=hunter2hunter2"}]}
    assert site.post("/v1/messages", json=body, headers={"x-api-key": key}).status_code == 400
    for _ in range(100):
        rows = site.get("/api/sessions").json()["sessions"]
        if rows:
            break
        time.sleep(0.02)
    detail = site.get(f"/api/sessions/{rows[0]['id']}")
    assert detail.status_code == 200 and "hunter2" not in detail.text
    item = detail.json()["items"][0]
    label = f"/api/sessions/turns/{item['id']}/label"
    assert site.put(label, json={"label": "bad"}).status_code == 403  # no UI header
    assert site.put(label, json={"label": "bad", "note": "x"}, headers=UI).status_code == 204
    export = site.get("/api/sessions/export?labelled=1")
    assert export.headers["content-disposition"].startswith("attachment") and '"label":"bad"' in export.text
    assert site.get("/api/sessions/settings").json()["limit_gb"] == 20
    assert site.put("/api/sessions/settings", json={"limit_gb": 0}, headers=UI).status_code == 400
    assert site.delete(f"/api/sessions/{rows[0]['id']}", headers=UI).status_code == 204
    assert site.get(f"/api/sessions/{rows[0]['id']}").status_code == 404
    page = site.get("/sessions/0af3")
    assert page.status_code == 200 and '<base href="../">' in page.text
    off = site.put("/api/autoprobe", json={"enabled": False, "daily_requests": 10}, headers=UI)
    assert off.json() == {"enabled": False, "daily_requests": 10, "used_today": 0, "results": []}
