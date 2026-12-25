"""Moving in from ClaudeBridge: the API, its rollback, and the script against a real local server."""
import ctypes
import importlib.util
import json
import sys
import threading
import time
from ctypes import wintypes
from pathlib import Path

import httpx
import pytest
import uvicorn
from starlette.applications import Starlette
from starlette.responses import JSONResponse

from freerouter.accounts import Accounts
from freerouter.api import account, connections, move
from freerouter.auth import COOKIE, Auth
from freerouter.errors import RouterError
from freerouter.pinned import PinnedModels
from freerouter.pins import PinStore
from freerouter.providers import PROVIDERS
from freerouter.registry import Registry, RouteEvidence, RouteKey, connection_fingerprint
from freerouter.settings_db import SettingsDb
from freerouter.sources import Source, SourceStore

PASSWORD = "correct horse battery"
OLD = Source("omniroute", "http://old.invalid:29651", "mock-key")
NEW = Source("omniroute", PROVIDERS["omniroute"].default_url, "mock-key")
SCRIPT = Path(__file__).parents[1] / "tools" / "move_from_claudebridge.py"


class Site:
    def __init__(self, folder):
        self.folder = folder
        self.auth = Auth(folder)
        self.sources = SourceStore(SettingsDb(folder))
        self.registry = Registry(folder, self.sources.load, httpx.MockTransport(lambda _: httpx.Response(404)))
        self.pins, self.pinned = PinStore(folder), PinnedModels(folder)
        self.client_id = self.auth.clients.create("bridge")["id"]
        self.app = Starlette(routes=[
            *account.routes(self.auth), *connections.routes(self.auth, self.sources, self.registry, httpx.AsyncClient(),
                                                           Accounts(), lambda provider: None),
            *move.routes(self.auth, self.sources, self.registry, self.pins, self.pinned),
        ], exception_handlers={RouterError: lambda _, error: JSONResponse(error.body(), error.status)})


async def saved_files(folder):
    """What ClaudeBridge keeps in its freemodels folder."""
    evidence = RouteEvidence(key=RouteKey("omniroute", "provider/m:free", "provider"), tier="light",
                             connection_fingerprint=connection_fingerprint(OLD), free_verified_until=time.time() + 3600)
    await Registry(folder, list).put_evidence(evidence)
    await PinStore(folder).put("s1", evidence, [("toolu_1", "up_1")], time.time() + 3600)
    await PinnedModels(folder).set("gemini-4-neon", True)
    return {name: json.loads((folder / f"freemodels_{name}.json").read_text()) for name in ("registry", "pins", "pinned")}


@pytest.fixture
async def site(tmp_path):
    made = Site(tmp_path / "data")
    token = await made.auth.setup(made.auth.admin._issue_code(), PASSWORD)
    made.api = httpx.AsyncClient(transport=httpx.ASGITransport(made.app), base_url="http://box",
                                 headers={"X-FreeRouter-UI": "1"}, cookies={COOKIE: token})
    made.body = {"client_id": made.client_id, "connections": {"omniroute": {"url": OLD.url + "/v1", "key": OLD.key}},
                 "admin_login": {"email": "a@b.invalid", "password": "mock-pass"},
                 **await saved_files(tmp_path / "old")}
    yield made
    await made.api.aclose()


async def state(site):
    found = (await site.registry._snapshot())["evidence"]
    pins = await site.pins.get_many(f"{site.client_id}:s1", ["toolu_1"])
    return [item["connection_fingerprint"] for item in found.values()], pins, await site.pinned.get()


async def test_move_keeps_history_under_the_new_address(site):
    answer = await site.api.post("/api/move", json=site.body)
    assert answer.json() == {"connections": ["omniroute"], "admin_login": True, "evidence": 1, "pins": 1,
                             "pinned": len(site.body["pinned"]["pinned"])}
    assert site.sources.load() == [NEW] and site.sources.login() == ("a@b.invalid", "mock-pass")
    fingerprints, pins, pinned = await state(site)
    assert fingerprints == [connection_fingerprint(NEW)] == [pins["toolu_1"]["connection_fingerprint"]]
    assert "gemini-4-neon" in pinned
    assert (await site.api.post("/api/move", json=site.body)).status_code == 409
    assert (await site.api.post("/api/move", json={**site.body, "replace": True})).status_code == 200


async def test_bad_moves_change_nothing_and_quote_nothing(site):
    key = {"url": OLD.url, "key": "mock-key"}
    for change, status in (({"client_id": "nope"}, 404), ({"client_id": ["x"]}, 404),
                           ({"connections": {}}, 400), ({"connections": {"deepseek": key}}, 400),
                           ({"connections": {"omniroute": {**key, "url": "ftp://x"}}}, 400),
                           ({"connections": {"omniroute": {**key, "key": "mock-\u00e9"}}}, 400),
                           ({"registry": {"version": 9}}, 400), ({"pins": []}, 400),
                           ({"pinned": {"pinned": ["light"]}}, 400), ({"replace": 1}, 400), ({"extra": 1}, 400)):
        answer = await site.api.post("/api/move", json={**site.body, **change})
        assert answer.status_code == status, change
        assert "mock-" not in answer.text
    assert site.sources.load() == [] and (await state(site))[:2] == ([], {})
    site.api.cookies.clear()
    assert (await site.api.post("/api/move", json=site.body)).status_code == 401


async def test_a_failure_halfway_puts_everything_back(site, monkeypatch):
    before = Source("omniroute", "http://before.invalid", "mock-before")
    site.sources.save("omniroute", before.url, before.key)
    await site.pinned.set("gemini-4-neon", False)
    old = await state(site)

    def fail(_):
        raise OSError("disk full mock-key")
    monkeypatch.setattr(site.pinned, "_write_sync", fail)
    answer = await site.api.post("/api/move", json={**site.body, "replace": True})
    assert answer.status_code == 500 and "mock-key" not in answer.text
    assert site.sources.load() == [before] and site.sources.login() is None
    assert await state(site) == old


def protect(text):
    """A DPAPI blob as ClaudeBridge saves it."""
    class Blob(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("data", ctypes.POINTER(ctypes.c_byte))]
    raw = text.encode("utf-16-le")
    source, made = Blob(len(raw), (ctypes.c_byte * len(raw)).from_buffer_copy(raw)), Blob()
    assert ctypes.WinDLL("crypt32").CryptProtectData(ctypes.byref(source), None, None, None, None, 0, ctypes.byref(made))
    return ctypes.string_at(made.data, made.size).hex()


@pytest.mark.skipif(sys.platform != "win32", reason="DPAPI")
@pytest.mark.parametrize("typed", ["yes", "y"])
async def test_script_moves_only_after_a_typed_yes(site, tmp_path, monkeypatch, capsys, typed):
    folder = tmp_path / "bridge"
    (folder / "freemodels").mkdir(parents=True)
    entry = {"url": OLD.url, "key": protect("mock-key")}
    (folder / "routers.json").write_text(json.dumps({"omniroute": entry, "deepseek": entry}), "utf-8")
    for name in ("registry", "pins", "pinned"):
        (folder / "freemodels" / f"freemodels_{name}.json").write_text(json.dumps(site.body[name]), "utf-8")
    monkeypatch.setenv("BRIDGE_AUTH_DIR", str(folder))

    server = uvicorn.Server(uvicorn.Config(site.app, host="127.0.0.1", port=0, log_level="error"))
    thread = threading.Thread(target=server.run)
    thread.start()
    try:
        while not server.started:
            time.sleep(0.02)
        port = server.servers[0].sockets[0].getsockname()[1]
        spec = importlib.util.spec_from_file_location("move_script", SCRIPT)
        script = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(script)
        answers = iter([f"http://127.0.0.1:{port}/", "n", typed])
        monkeypatch.setattr("builtins.input", lambda _="": next(answers))
        monkeypatch.setattr(script.getpass, "getpass", lambda _: PASSWORD)
        monkeypatch.setattr(sys, "argv", ["move"])
        code = script.main()
    finally:
        server.should_exit = True
        thread.join(10)
    printed = capsys.readouterr().out
    assert "mock-key" not in printed and PASSWORD not in printed
    names = [row["name"] for row in site.auth.clients.list()]
    if typed == "yes":
        assert code == 0 and site.sources.load() == [NEW] and names == ["bridge", "ClaudeBridge"]
        assert printed.count("fr_") == 1
    else:
        assert code == 1 and site.sources.load() == [] and names == ["bridge"]
    assert len(site.auth._sessions._expires) == 1  # the script signed its own session out
