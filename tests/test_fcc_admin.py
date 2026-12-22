"""The proxy in front of FreeClaudeCode's admin page, which has no sign-in of its own."""
import asyncio

import httpx
import pytest
from starlette.applications import Starlette
from starlette.responses import JSONResponse

from freerouter import fcc_admin
from freerouter.auth import COOKIE, Auth
from freerouter.errors import RouterError


class Site:
    def __init__(self, folder):
        self.asked = []
        self.answer = lambda request: httpx.Response(200, text="page")
        self.auth = Auth(folder)

        async def upstream(request):
            await request.aread()
            self.asked.append(request)
            answer = self.answer(request)
            # A body given as text counts as already read; the proxy streams it.
            if answer.is_stream_consumed:
                return httpx.Response(answer.status_code, headers=answer.headers, stream=httpx.ByteStream(answer.content))
            return answer
        self.http = httpx.AsyncClient(transport=httpx.MockTransport(upstream), headers={"x-shared": "1"})
        self.app = Starlette(routes=fcc_admin.routes(self.auth, self.http, "http://fcc:8081"), exception_handlers={
            RouterError: lambda _, error: JSONResponse(error.body(), error.status)})


@pytest.fixture
async def site(tmp_path):
    made = Site(tmp_path)
    token = await made.auth.setup(made.auth.admin._issue_code(), "correct horse battery")
    made.token = token
    made.browser = httpx.AsyncClient(transport=httpx.ASGITransport(made.app), base_url="http://box",
                                     cookies={COOKIE: token})
    yield made
    await made.browser.aclose()
    await made.http.aclose()


async def test_only_a_signed_in_admin_from_this_site(site):
    post = site.browser.post
    assert (await post("/admin/api/x", headers={"origin": "http://evil.invalid"})).status_code == 403
    assert (await post("/admin/api/x", headers={"sec-fetch-site": "cross-site"})).status_code == 403
    assert (await post("/admin/api/x", content=b"abc", headers={"origin": "http://box"})).status_code == 200
    assert site.asked[-1].content == b"abc"
    site.browser.cookies.clear()
    for path in ("/admin", "/admin/api/x"):
        assert (await site.browser.get(path)).status_code == 401
    assert len(site.asked) == 1


async def test_no_cookie_or_credential_passes_either_way(site):
    site.answer = lambda _: httpx.Response(200, headers={"set-cookie": f"{COOKIE}=x", "x-odd": "1", "etag": "e"}, text="a")
    answer = await site.browser.get("/admin/a%2Fb?q=1", headers={"authorization": "Bearer mock", "accept": "text/html"})
    sent = site.asked[0]
    assert str(sent.url) == "http://fcc:8081/admin/a%2Fb?q=1" and sent.headers["accept"] == "text/html"
    assert not {"cookie", "authorization", "origin", "referer", "x-shared"} & set(sent.headers)
    assert "set-cookie" not in answer.headers and "x-odd" not in answer.headers and answer.headers["etag"] == "e"


async def test_paths_and_redirects_stay_inside_admin(site):
    for path in ("/admin/../v1/models", "/admin/%2e%2e/v1", "/admin/%252e%252e/v1", "/admin/..%5cx", "/admin/%0d%0ax"):
        request = site.browser.build_request("GET", "http://box/admin")
        request.url = request.url.copy_with(raw_path=path.encode())
        assert (await site.browser.send(request)).status_code == 404, path
    assert not site.asked
    for given, passed in (("/admin/login?a=1", "/admin/login?a=1"), ("http://127.0.0.1:8082/admin/", "/admin/"),
                          ("/v1/models", None), ("http://evil.invalid/admin", None), ("//evil.invalid/admin", None)):
        site.answer = lambda _, given=given: httpx.Response(302, headers={"location": given})
        assert (await site.browser.get("/admin")).headers.get("location") == passed, given


async def test_unreachable_page_is_a_short_502(site):
    def down(_):
        raise httpx.ConnectError("secret detail")
    site.answer = down
    answer = await site.browser.get("/admin")
    assert answer.status_code == 502 and "secret" not in answer.text


async def test_an_idle_event_stream_closes_when_the_browser_leaves(site):
    closed = asyncio.Event()

    class Events(httpx.AsyncByteStream):
        async def __aiter__(self):
            yield b"data: 1\n\n"
            await asyncio.sleep(30)

        async def aclose(self):
            closed.set()
    site.answer = lambda _: httpx.Response(200, headers={"content-type": "text/event-stream"}, stream=Events())
    first, sent = asyncio.Event(), []

    async def receive():
        await first.wait()
        return {"type": "http.disconnect"}

    async def send(message):
        sent.append(message)
        if message.get("body"):
            first.set()
    scope = {"type": "http", "method": "GET", "scheme": "http", "path": "/admin/events", "raw_path": b"/admin/events",
             "query_string": b"", "root_path": "", "http_version": "1.1",
             "headers": [(b"host", b"box"), (b"cookie", f"{COOKIE}={site.token}".encode()),
                         (b"accept", b"text/event-stream")]}
    await asyncio.wait_for(site.app(scope, receive, send), 5)
    assert closed.is_set() and sent[1]["body"] == b"data: 1\n\n"
    assert site.asked[0].extensions["timeout"]["read"] is None
