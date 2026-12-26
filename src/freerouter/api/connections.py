"""The saved provider connections (/api/connections), their accounts and their test."""
from __future__ import annotations

import asyncio
from collections.abc import Callable
from urllib.parse import urlparse

import httpx
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Route

from ..accounts import Accounts
from ..auth import Auth
from ..errors import RouterError
from ..providers import PROVIDERS
from ..registry import Registry
from ..settings_db import SecretKeyError
from ..sources import FIRST, SourceStore
from ..streaming import parse_json, read_limited
from ..web_request import body_fields, require_ui

TEST_TIMEOUT = 10.0
MAX_MODEL_LIST = 8 * 1024 * 1024  # large gateways list thousands of models
MAX_URL = 2048
MAX_KEY = 4096


def _provider_id(request: Request) -> str:
    provider_id = request.path_params["provider_id"]
    if provider_id not in PROVIDERS:
        raise RouterError(404, "Unknown provider.")
    return provider_id


def _check_address(url: object, key: object) -> None:
    """What SourceStore.save does not check: size, and an address httpx or a port parser rejects."""
    if isinstance(key, str) and len(key) > MAX_KEY:
        raise RouterError(400, "The key is too long.")
    if not isinstance(url, str) or len(url) > MAX_URL or not url.strip().isprintable():
        raise RouterError(400, "Enter a valid http or https address.")
    try:
        urlparse(url.strip()).port
        httpx.URL(url.strip())
    except (ValueError, httpx.InvalidURL):
        raise RouterError(400, "Enter a valid http or https address.") from None


def _result(ok: bool, message: str) -> Response:
    return JSONResponse({"ok": ok, "message": message})


async def _change(work: Callable, *values: object) -> object:
    """A blocking change of the saved connections, its errors in words for the UI."""
    try:
        return await asyncio.to_thread(work, *values)
    except ValueError as error:
        raise RouterError(400, str(error)) from None
    except SecretKeyError as error:
        raise RouterError(503, str(error)) from None


async def _try_key(http: httpx.AsyncClient, url: str, key: str) -> tuple[bool, str]:
    try:
        async with asyncio.timeout(TEST_TIMEOUT):
            async with http.stream("GET", f"{url}/v1/models", follow_redirects=False,
                                   headers={"Authorization": f"Bearer {key}"}) as response:
                status = response.status_code
                text = await read_limited(response, MAX_MODEL_LIST) if status == 200 else ""
    except (TimeoutError, httpx.TimeoutException):
        return False, f"No answer within {TEST_TIMEOUT:.0f} seconds."
    except (httpx.HTTPError, httpx.InvalidURL, OSError, ValueError):
        # The exception text can quote the address or a header, so it is not passed on.
        return False, "The provider could not be reached."
    if status in (401, 403):
        return False, f"The provider refused the key (HTTP {status})."
    if status != 200:
        return False, f"The provider answered HTTP {status}."
    data = parse_json(text)
    if isinstance(data, dict):
        data = data.get("data", data.get("models"))
    if not isinstance(data, list):
        return False, "The address did not answer with a model list."
    return True, f"Connected. {len(data)} models listed."


def routes(auth: Auth, sources: SourceStore, registry: Registry, http: httpx.AsyncClient,
           accounts: Accounts, wake: Callable[[str], None]) -> list[Route]:
    def rows() -> list[dict]:
        found = sources.view()
        for row in found:
            try:
                saved = sources.accounts(row["id"])
            except SecretKeyError:
                saved = []  # the page must open, so that the test can name the problem
            row["accounts"] = [{"id": item.id, "name": item.name, "resting": accounts.resting(row["id"], item.key)}
                               for item in saved]
        return found

    async def view(request: Request) -> Response:
        await auth.require_admin(request)
        return JSONResponse(await asyncio.to_thread(rows))

    async def remove_key(provider_id: str, work: Callable, *values: object) -> object:
        """Removing the first of several accounts keeps the tiers of the provider."""
        before = await registry.catalog.connection_fingerprint(provider_id)
        done = await _change(work, *values)
        after = await registry.catalog.connection_fingerprint(provider_id)
        if before and after and before != after:
            await registry.records.rebind(before, after)
        registry.catalog.invalidate()
        return done

    async def add(request: Request) -> Response:
        require_ui(request)
        await auth.require_admin(request)
        provider_id = _provider_id(request)
        body = await body_fields(request, {"name", "key"}, {"key"})
        if isinstance(body["key"], str) and len(body["key"]) > MAX_KEY:
            raise RouterError(400, "The key is too long.")
        await _change(sources.add_account, provider_id, body["key"], body.get("name", ""))
        await registry.records.wake(provider_id)
        wake(provider_id)
        registry.catalog.invalidate()
        return Response(status_code=204)

    async def remove(request: Request) -> Response:
        require_ui(request)
        await auth.require_admin(request)
        provider_id = _provider_id(request)
        if not await remove_key(provider_id, sources.remove_account, provider_id, request.path_params["account_id"]):
            raise RouterError(404, "Unknown account.")
        return Response(status_code=204)

    async def save(request: Request) -> Response:
        require_ui(request)
        await auth.require_admin(request)
        provider_id = _provider_id(request)
        body = await body_fields(request, {"url", "key"}, {"url"})
        _check_address(body["url"], body.get("key"))
        await _change(sources.save, provider_id, body["url"], None if body.get("key") == "" else body.get("key"))
        if body.get("key") == "":
            await remove_key(provider_id, sources.remove_account, provider_id, FIRST)
        registry.catalog.invalidate()
        return Response(status_code=204)

    async def put_free_models(request: Request) -> Response:
        """The OpenLLM models that count as free although OpenLLM lists no price for them."""
        require_ui(request)
        await auth.require_admin(request)
        body = await body_fields(request, {"models"}, {"models"})
        await _change(sources.save_free_models, body["models"])
        registry.catalog.invalidate()
        return Response(status_code=204)

    async def test(request: Request) -> Response:
        require_ui(request)
        await auth.require_admin(request)
        provider_id = _provider_id(request)
        try:
            usable = await asyncio.to_thread(sources.load)
            saved = await asyncio.to_thread(sources.accounts, provider_id)
        except SecretKeyError:
            return _result(False, "The saved keys cannot be read. Restore the right secret.key file.")
        source = next((item for item in usable if item.name == provider_id), None)
        if source is None:
            return _result(False, "Save a valid address and a key for this provider first.")
        results = await asyncio.gather(*(_try_key(http, source.url, key) for key in source.keys))
        if len(results) == 1:
            return _result(*results[0])
        failed = [f"{account.name}: {message}" for account, (ok, message) in zip(saved, results) if not ok]
        return _result(not failed, " ".join(failed) or f"{len(results)} accounts work. {results[0][1]}")

    return [
        Route("/api/connections", view, methods=["GET"]),
        Route("/api/connections/openllm/free-models", put_free_models, methods=["PUT"]),
        Route("/api/connections/{provider_id}", save, methods=["PUT"]),
        Route("/api/connections/{provider_id}/accounts", add, methods=["POST"]),
        Route("/api/connections/{provider_id}/accounts/{account_id}", remove, methods=["DELETE"]),
        Route("/api/connections/{provider_id}/test", test, methods=["POST"]),
    ]
