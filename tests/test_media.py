"""Everything that is not chat, through the whole app: which route answers, what the app gets, and what is kept."""
import asyncio
import json
import sqlite3
import time

import httpx
import pytest
from starlette.testclient import TestClient

from freerouter.app import build_app
from freerouter.auth import COOKIE, Auth
from freerouter.media import KINDS
from freerouter.media.catalog import MediaCatalog
from freerouter.settings_db import SettingsDb
from freerouter.sources import Source, SourceStore

LISTS = {
    "image": [{"id": "a/paid", "type": "image", "pricing": {"prompt": "0.1", "completion": "0"}},
              {"id": "a/image:free", "type": "image", "free": True}, {"id": "a/unknown", "type": "image"},
              {"id": "a/zero", "type": "image", "free": True, "pricing": {"prompt": "0", "completion": "0"}}],
    "audio": [{"id": "a/voice", "type": "audio", "subtype": "speech", "free": True},
              {"id": "a/ears", "type": "audio", "subtype": "transcription", "free": True}],
    "video": [{"id": "a/film:free", "type": "video", "free": True}],
    "embedding": [{"id": "a/vectors", "type": "embedding", "free": True}],
}


class Providers:
    def __init__(self):
        self.asked = []
        self.answers = {}  # (host, path): a response, an exception, or a function of the request

    def __call__(self, request):
        host, path = request.url.host.split(".")[0], request.url.path
        if request.method == "GET":
            return httpx.Response(200, json={"data": LISTS.get(request.url.params.get("kind"), [])})
        self.asked.append((host, request))
        answer = self.answers.get(host, httpx.Response(500))
        if isinstance(answer, Exception):
            raise answer
        return answer(request) if callable(answer) else answer


@pytest.fixture
def site(tmp_path):
    sources = SourceStore(SettingsDb(tmp_path))
    sources.save("freellmapi", "http://free.invalid", "k1")
    sources.save("omniroute", "http://omni.invalid", "k2")
    auth = Auth(tmp_path)
    key = auth.clients.create("app")["token"]
    asyncio.run(auth._sessions.add("signed-in"))
    providers = Providers()
    app = build_app(tmp_path, transport=httpx.MockTransport(providers), web_dir=tmp_path / "web")
    with TestClient(app, raise_server_exceptions=False, headers={"authorization": f"Bearer {key}"}) as client:
        client.providers = providers
        client.folder = tmp_path
        yield client


def choose(site, kind, router, model_id):
    SettingsDb(site.folder).set(f"media.{kind}", json.dumps([router, model_id]))


def models(site):
    return [(host, json.loads(request.content).get("model")) for host, request in site.providers.asked]


def test_a_failed_route_moves_to_the_next_free_one_and_rests(site):
    site.providers.answers = {"free": httpx.Response(429, headers={"retry-after": "600"}),
                              "omni": httpx.Response(200, json={"data": [{"b64_json": "x"}]})}
    answer = site.post("/v1/images/generations", json={"prompt": "a cat", "model": "freemodels-image"})
    assert answer.json()["data"][0]["b64_json"] == "x" and answer.headers["x-freerouter-provider"] == "omniroute"
    site.post("/v1/images/generations", json={"prompt": "a cat"})
    # The paid and the unknown-price model are never tried; the limited route is left alone.
    assert models(site) == [("free", "auto"), ("omni", "a/image:free"), ("omni", "a/image:free")]
    assert json.loads(site.providers.asked[0][1].content)["response_format"] == "b64_json"


def test_a_model_without_a_known_price_is_used_only_when_chosen(site):
    choose(site, "image", "omniroute", "a/unknown")
    site.providers.answers = {"omni": httpx.Response(200, json={"data": []})}
    assert site.post("/v1/images/generations", json={"prompt": "a cat"}).status_code == 200
    choose(site, "image", "omniroute", "a/paid")
    site.providers.answers["free"] = httpx.Response(200, json={"data": []})
    site.post("/v1/images/generations", json={"prompt": "a cat"})
    assert models(site)[0] == ("omni", "a/unknown") and ("omni", "a/paid") not in models(site)


def test_embeddings_need_a_choice_and_never_change_model(site):
    unset = site.post("/v1/embeddings", json={"input": "hi"})
    assert unset.status_code == 503 and "Choose a model" in unset.json()["error"]["message"]
    choose(site, "embedding", "freellmapi", "bge-m3")
    site.providers.answers = {"free": httpx.ConnectError("down"), "omni": httpx.Response(200, json={"data": []})}
    assert site.post("/v1/embeddings", json={"input": "hi"}).status_code == 502
    assert models(site) == [("free", "bge-m3")]
    assert site.post("/v1/embeddings", json={"input": "hi"}).status_code == 429  # it rests


def test_uploads_and_binary_answers_pass_through(site):
    site.providers.answers = {"free": httpx.Response(200, json={"text": "hello"})}
    sent = {"files": {"file": ("a.wav", b"RIFFsound", "audio/wav")}, "data": {"model": "", "language": "en"}}
    assert site.post("/v1/audio/transcriptions", **sent).json() == {"text": "hello"}
    form = site.providers.asked[0][1].content
    assert b"RIFFsound" in form and b'name="language"' in form and b"auto" in form
    assert site.post("/v1/audio/transcriptions", json={"file": "x"}).status_code == 400

    site.providers.answers = {"free": httpx.Response(200, content=b"\x00mp3", headers={"content-type": "audio/mpeg"})}
    sound = site.post("/v1/audio/speech", json={"input": "hi", "voice": "alloy"})
    assert sound.content == b"\x00mp3" and sound.headers["content-type"] == "audio/mpeg"


def test_ocr_takes_a_file_like_localrouter_and_answers_in_text(site):
    choose(site, "ocr", "omniroute", "mistral/mistral-ocr-latest")
    site.providers.answers = {"omni": httpx.Response(200, json={"pages": [{"markdown": "one"}, {"markdown": "two"}]})}
    answer = site.post("/v1/ocr", files={"file": ("page.png", b"png", "image/png")})
    assert answer.json()["text"] == "one\n\ntwo"
    sent = json.loads(site.providers.asked[0][1].content)
    assert sent["document"] == {"type": "image_url", "image_url": "data:image/png;base64,cG5n"}


def test_a_provider_without_a_model_field_picks_its_own(site):
    site.providers.answers = {"free": httpx.Response(200, json={"results": []})}
    site.post("/v1/rerank", json={"query": "q", "documents": ["d"]})
    assert models(site) == [("free", None)]


def test_search_asks_omniroute_first_and_answers_in_one_form(site):
    site.providers.answers = {
        "omni": httpx.Response(200, json={"results": []}),
        "free": httpx.Response(200, json={"results": [{"title": "T", "url": "https://a.invalid/", "content": "words"},
                                                      {"title": "no address"}]})}
    answer = site.post("/v1/search", json={"query": "q", "topic": "news"})
    assert answer.json() == {"results": [{"title": "T", "url": "https://a.invalid/", "snippet": "words"}]}
    assert [(host, json.loads(request.content)) for host, request in site.providers.asked] == [
        ("omni", {"query": "q", "max_results": 5, "search_type": "news", "time_range": "day"}),
        ("free", {"query": "q", "max_results": 5, "topic": "news"})]

    site.providers.answers["free"] = httpx.Response(200, json={"results": []})
    assert site.post("/v1/search", json={"query": "q"}).status_code == 422  # nothing found, and nobody rests
    assert site.get("/v1/models?kind=search").json()["data"][0]["available"]


@pytest.mark.parametrize("path, body, message", [
    ("/v1/search", {"query": "x", "max_results": 11}, "max_results"),
    ("/v1/search", {"query": "x", "topic": "sport"}, "topic"),
    ("/v1/images/generations", {}, "prompt is required"),
    ("/v1/images/generations", {"prompt": "x", "model": "gpt-image"}, 'Use "freemodels-image"'),
    ("/v1/videos/generations", [], "JSON object"),
])
def test_bad_requests_never_reach_a_provider(site, path, body, message):
    answer = site.post(path, json=body)
    assert answer.status_code == 400 and message in answer.json()["error"]["message"] and not site.providers.asked


def test_a_client_key_is_needed_and_the_admin_api_needs_a_sign_in(site):
    assert site.post("/v1/images/generations", json={"prompt": "x"}, headers={"authorization": ""}).status_code == 401
    for method, path in (("GET", "/api/media"), ("GET", "/api/media/image/models"), ("PUT", "/api/media/image"),
                         ("POST", "/api/media/image/test")):
        assert site.request(method, path).status_code == 401


def test_a_slow_video_is_not_tried_again_elsewhere(site):
    site.providers.answers = {"free": httpx.ReadTimeout("slow"), "omni": httpx.Response(200, content=b"mp4")}
    assert site.post("/v1/videos/generations", json={"prompt": "x"}).status_code == 504
    assert [host for host, _ in site.providers.asked] == ["free"]


def test_the_plain_model_list_stays_chat_only(site):
    assert not any("image" in row["id"] for row in site.get("/v1/models").json()["data"])
    rows = {row["kind"]: row["available"] for row in site.get("/v1/models?kind=all").json()["data"]}
    assert len(rows) == 9 and rows["image"] and not rows["embedding"] and not rows["ocr"]
    assert site.get("/v1/models?kind=smell").status_code == 400


def test_requests_are_counted_but_their_content_is_not_kept(site):
    site.providers.answers = {"free": httpx.Response(200, json={"data": []})}
    site.post("/v1/images/generations", json={"prompt": "very private"})
    with sqlite3.connect(site.folder / "sessions.db") as db:
        for _ in range(100):  # the writer runs beside the answer
            if rows := db.execute("SELECT model, failed FROM turn_stats").fetchall():
                break
            time.sleep(0.05)
        assert rows == [("freemodels-image", 0)]
        assert not db.execute("SELECT 1 FROM turns").fetchall() and not db.execute("SELECT 1 FROM sessions").fetchall()
    assert not any(b"very private" in path.read_bytes() for path in site.folder.glob("sessions.db*"))


def test_the_page_chooses_a_model_and_tests_it(site):
    site.cookies.set(COOKIE, "signed-in")
    ui = {"X-FreeRouter-UI": "1"}
    states = {kind["id"]: kind["state"] for kind in site.get("/api/media").json()["kinds"]}
    assert states["image"] == "ready" and states["embedding"] == "choose" and states["ocr"] == "choose"
    listed = site.get("/api/media/image/models").json()["models"]
    assert [(row["model_id"], row["free"]) for row in listed] == [("auto", True), ("a/image:free", True), ("a/unknown", False),
                                                              ("a/zero", False)]

    paid = {"model": {"router": "omniroute", "model_id": "a/paid"}}
    assert site.put("/api/media/image", json=paid, headers=ui).status_code == 400
    free = {"model": {"router": "omniroute", "model_id": "a/image:free"}}
    assert site.put("/api/media/image", json=free).status_code == 403
    assert site.put("/api/media/image", json=free, headers=ui).json()["current"]["model_id"] == "a/image:free"

    site.providers.answers = {"omni": httpx.Response(503), "free": httpx.Response(503)}
    assert site.post("/api/media/image/test", json={"prompt": "x"}, headers=ui).status_code == 502
    assert site.get("/api/media").json()["kinds"][4]["state"] == "resting"
    site.providers.answers["omni"] = httpx.Response(200, json={"data": []})
    assert site.post("/api/media/image/test", json={"prompt": "x"}, headers=ui).status_code == 200  # tests ignore the rest
    after = site.get("/api/media").json()["kinds"][4]
    assert after["state"] == "ready" and after["last"]["ok"]
    assert site.put("/api/media/image", json={"model": None}, headers=ui).json()["chosen"] is None


def test_pages_answer_from_an_old_list_while_a_request_waits_for_the_new_one(monkeypatch):
    async def run():
        gate, asked = asyncio.Event(), []
        gate.set()

        async def upstream(request):
            asked.append(request)
            await gate.wait()
            return httpx.Response(200, json={"data": [{"id": f"a/{len(asked)}:free", "type": "image"}]})

        async with httpx.AsyncClient(transport=httpx.MockTransport(upstream)) as http:
            catalog, sources = MediaCatalog(http), [Source("omniroute", "http://omni.invalid", "k")]
            names = lambda routes: [route.model_id for route in routes]  # noqa: E731
            monkeypatch.setattr("freerouter.media.catalog.TTL", 0)
            assert names(await catalog.routes(KINDS["image"], sources, stale=True)) == ["a/1:free"]
            await asyncio.sleep(0)
            gate.clear()
            assert names(await catalog.routes(KINDS["image"], sources, stale=True)) == ["a/1:free"]  # at once
            waiting = [asyncio.create_task(catalog.routes(KINDS["image"], sources)) for _ in range(2)]
            await asyncio.sleep(0.01)
            waiting[0].cancel()  # an app that leaves does not stop the list for the other one
            await asyncio.sleep(0)
            assert not waiting[1].done()
            gate.set()
            assert names(await waiting[1]) == ["a/2:free"] and len(asked) == 2
            gate.clear()
            await catalog.routes(KINDS["image"], sources, stale=True)
            await catalog.stop()
            assert not catalog._loading

    asyncio.run(run())


def test_a_limited_account_hands_over_before_another_provider_is_asked(site):
    SourceStore(SettingsDb(site.folder)).add_account("freellmapi", "k3")
    site.providers.answers = {"free": lambda request: httpx.Response(
        200, json={"data": [{"b64_json": "x"}]}) if request.headers["authorization"] == "Bearer k3"
        else httpx.Response(429, headers={"retry-after": "600"})}
    for _ in range(2):
        answer = site.post("/v1/images/generations", json={"prompt": "a cat"})
        assert answer.headers["x-freerouter-provider"] == "freellmapi"
    keys = [request.headers["authorization"] for _, request in site.providers.asked]
    assert keys == ["Bearer k1", "Bearer k3", "Bearer k3"]
