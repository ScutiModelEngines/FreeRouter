"""The admin API with fake providers."""

import httpx
import pytest
from starlette.applications import Starlette
from starlette.responses import JSONResponse

from freerouter.accounts import Accounts
from freerouter.api import account, connections, freemodels, overview
from freerouter.auth import Auth
from freerouter.errors import RouterError
from freerouter.pinned import PinnedModels
from freerouter.provider_checks.history import ProviderHistory
from freerouter.registry import Registry
from freerouter.settings_db import SettingsDb
from freerouter.sources import SourceStore

PASSWORD = "correct horse battery"
GEMINI = "provider/google/gemini-4-neon:free"
UI = {"X-FreeRouter-UI": "1"}


class Site:
    """The API over fake providers. Only OmniRoute and FreeLLMAPI answer."""

    def __init__(self, folder):
        self.calls = []
        self.folder = folder
        self.openllm_up = True
        self.auth = Auth(folder)
        self.sources = SourceStore(SettingsDb(folder))
        transport = httpx.MockTransport(self.upstream)
        registry = self.registry = Registry(folder, self.sources.load, transport)
        self.http = httpx.AsyncClient(transport=transport)
        self.accounts = Accounts()
        self.checks = ProviderHistory(folder)
        app = Starlette(routes=[
            *account.routes(self.auth), *connections.routes(self.auth, self.sources, registry, self.http,
                                                           self.accounts, lambda provider: None),
            *overview.routes(self.auth, registry, self.sources, self.http, self.checks),
            *freemodels.routes(self.auth, registry, PinnedModels(folder), self.sources),
        ], exception_handlers={RouterError: lambda _, error: JSONResponse(error.body(), error.status)})
        self.client = httpx.AsyncClient(transport=httpx.ASGITransport(app), base_url="http://box:29659", headers=UI)
        self.app = app

    def upstream(self, request):
        self.calls.append(request)
        host, path = request.url.host, request.url.path
        if host == "www.openllm.sh":
            return httpx.Response(200, json={"data": [{"id": "openllm/some-model"}]}) if self.openllm_up else httpx.Response(503)
        if path == "/health":
            if host == "fcc":
                raise httpx.ConnectError("down")
            return httpx.Response(200)
        if host == "freellmapi":
            return self.freellmapi(request, path)
        if host == "omniroute" and path == "/v1/models":
            if request.headers["authorization"] != "Bearer mock-key":
                return httpx.Response(401, text="mock-wrong")
            return httpx.Response(200, json={"data": [
                {"id": GEMINI, "owned_by": "provider", "free": True, "tier": "light"}]})
        if path == "/api/combos":
            return httpx.Response(200, json={"combos": [], "total": 0})
        return httpx.Response(404)

    @staticmethod
    def freellmapi(request, path):
        if path == "/api/auth/login":
            return httpx.Response(200, json={"token": "t"})
        if path == "/api/models":
            return httpx.Response(200, json=[{"id": 7, "modelId": "m1", "enabled": False}])
        if path == "/api/models/7" and request.method == "PATCH":
            return httpx.Response(200, json={})
        return httpx.Response(200, json={"data": []})

    async def sign_in(self):
        answer = await self.client.post("/api/auth/setup",
                                        json={"code": self.auth.admin._issue_code(), "password": PASSWORD})
        assert answer.status_code == 204

    async def connect_omniroute(self):
        answer = await self.client.put("/api/connections/omniroute",
                                       json={"url": "http://omniroute:20128", "key": "mock-key"})
        assert answer.status_code == 204


@pytest.fixture
async def site(tmp_path):
    made = Site(tmp_path)
    yield made
    await made.client.aclose()
    await made.http.aclose()
