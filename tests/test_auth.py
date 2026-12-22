"""Admin sign-in, client keys, request checks and previews."""
import json

import pytest
from starlette.requests import Request

from freerouter import auth as auth_module
from freerouter import admin_sessions as sessions_module
from freerouter.auth import COOKIE, Auth
from freerouter.errors import RouterError
from freerouter.previews import MAX_PREVIEWS, Previews
from freerouter.web_request import body_fields, require_ui

PASSWORD = "correct horse battery"


def request(headers=None, body=b""):
    sent = []

    async def receive():
        sent.append(1)
        return {"type": "http.request", "body": body, "more_body": len(sent) < 1000}

    raw = [(name.lower().encode(), value.encode()) for name, value in {"host": "box:29659", **(headers or {})}.items()]
    made = Request({"type": "http", "method": "POST", "scheme": "http", "path": "/", "query_string": b"",
                    "headers": raw}, receive)
    made.state.sent = sent
    return made


def cookie(token, **headers):
    return request({"cookie": f"{COOKIE}={token}", **headers})


@pytest.fixture
def auth(tmp_path):
    return Auth(tmp_path)


async def refused(status, awaitable):
    with pytest.raises(RouterError) as caught:
        await awaitable
    assert caught.value.status == status
    return caught.value


async def test_setup_code_works_once_and_signs_in(auth):
    code = auth.admin._issue_code()
    await refused(422, auth.setup(code, "short"))
    await refused(401, auth.setup("x" * 32, PASSWORD))
    await auth.require_admin(cookie(await auth.setup(code, PASSWORD)))
    await refused(409, auth.setup(code, PASSWORD))


async def test_wrong_passwords_are_limited_even_for_the_right_one_after(auth):
    await auth.setup(auth.admin._issue_code(), PASSWORD)
    for _ in range(5):
        await refused(401, auth.sign_in("wrong password here"))
    error = await refused(429, auth.sign_in(PASSWORD))
    assert error.retry_after == "60" and PASSWORD not in str(error)


async def test_session_ends_on_sign_out_expiry_and_foreign_origin(auth, monkeypatch):
    token = await auth.setup(auth.admin._issue_code(), PASSWORD)
    await auth.require_admin(cookie(token, origin="http://box:29659"))
    await refused(403, auth.require_admin(cookie(token, origin="http://evil.example")))
    await refused(403, auth.require_admin(cookie(token, origin="null")))
    await refused(401, auth.require_admin(cookie("made-up")))
    await refused(401, auth.require_admin(request()))

    now = sessions_module.time.time()
    with monkeypatch.context() as patch:
        patch.setattr(sessions_module.time, "time", lambda: now + auth_module.SESSION_TTL + 1)
        await refused(401, auth.require_admin(cookie(token)))
    token = await auth.sign_in(PASSWORD)
    await auth.sign_out(token)
    await refused(401, auth.require_admin(cookie(token)))


async def test_sessions_survive_a_restart_until_sign_out_or_a_new_password(auth, tmp_path):
    token = await auth.setup(auth.admin._issue_code(), PASSWORD)
    assert token not in (tmp_path / "admin_sessions.json").read_text()
    await Auth(tmp_path).require_admin(cookie(token))

    other = await auth.sign_in(PASSWORD)
    await auth.sign_out(token)
    await refused(401, Auth(tmp_path).require_admin(cookie(token)))
    await Auth(tmp_path).require_admin(cookie(other))

    await auth.setup(auth.admin.reset_password(), PASSWORD)
    await refused(401, Auth(tmp_path).require_admin(cookie(other)))


async def test_client_keys(auth, tmp_path):
    row = auth.clients.create("bridge", rate=2)
    key = row["token"]
    assert key.startswith("fr_") and key not in (tmp_path / "tokens.json").read_text()

    found = await auth.require_client(request({"authorization": f"Bearer {key}"}))
    assert found["id"] == row["id"] and "hash" not in found
    await auth.require_client(request({"x-api-key": key}))
    assert (await refused(429, auth.require_client(request({"x-api-key": key})))).retry_after

    await refused(401, auth.require_client(request()))
    await refused(401, auth.require_client(request({"x-api-key": "fr_wrong"})))
    auth.clients.revoke(row["id"])
    await refused(401, auth.require_client(request({"x-api-key": key})))


def test_require_ui():
    require_ui(request({"x-freerouter-ui": "1"}))
    for headers in ({}, {"x-freerouter-ui": "1", "origin": "http://evil.example"}):
        with pytest.raises(RouterError) as caught:
            require_ui(request(headers))
        assert caught.value.status == 403


async def test_body_limit_stops_reading_and_fields_are_checked():
    big = request(body=b"x" * 1000)
    await refused(413, body_fields(big, {"a"}, limit=2500))
    assert len(big.state.sent) == 3

    async def fields(body, **options):
        made = request(body=body)
        made._receive = _once(body)
        return await body_fields(made, {"a", "b"}, **options)

    assert await fields(json.dumps({"a": 1}).encode(), required={"a"}) == {"a": 1}
    for bad in (b"{", b"[]", b'{"c": 1}', b'{"b": 1}', b"[" * 200_000):
        await refused(400, fields(bad, required={"a"}))


def _once(body):
    async def receive():
        return {"type": "http.request", "body": body, "more_body": False}
    return receive


def test_previews_are_single_use_typed_and_bounded():
    previews = Previews()
    first = previews.store("import", {"rows": 1})
    with pytest.raises(RouterError):
        previews.take(first, "benchmark")
    assert previews.take(first, "import")["rows"] == 1
    with pytest.raises(RouterError):
        previews.take(first, "import")

    ids = [previews.store("import", {"n": n}) for n in range(MAX_PREVIEWS + 1)]
    with pytest.raises(RouterError):
        previews.take(ids[0], "import")
    assert previews.take(ids[-1], "import")["n"] == MAX_PREVIEWS
