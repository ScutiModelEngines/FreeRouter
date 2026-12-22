"""The saved provider connections (/api/connections) and their test."""
from __future__ import annotations

import asyncio
from urllib.parse import urlparse

import httpx
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Route

from ..auth import Auth
from ..errors import RouterError
from ..providers import PROVIDERS
from ..registry import Registry
from ..settings_db import SecretKeyError
from ..sources import SourceStore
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


def routes(auth: Auth, sources: SourceStore, registry: Registry, http: httpx.AsyncClient) -> list[Route]:
    async def view(request: Request) -> Response:
        await auth.require_admin(request)
        return JSONResponse(await asyncio.to_thread(sources.view))

    async def save(request: Request) -> Response:
        require_ui(request)
        await auth.require_admin(request)
        provider_id = _provider_id(request)
        body = await body_fields(request, {"url", "key"}, {"url"})
        _check_address(body["url"], body.get("key"))
        try:
            await asyncio.to_thread(sources.save, provider_id, body["url"], body.get("key"))
        except ValueError as error:
            raise RouterError(400, str(error)) from None
        except SecretKeyError as error:
            raise RouterError(503, str(error)) from None
        registry.invalidate_discovery()
        return Response(status_code=204)

    async def test(request: Request) -> Response:
        require_ui(request)
        await auth.require_admin(request)
        provider_id = _provider_id(request)
        try:
            usable = await asyncio.to_thread(sources.load)
        except SecretKeyError:
            return _result(False, "The saved keys cannot be read. Restore the right secret.key file.")
        source = next((item for item in usable if item.name == provider_id), None)
        if source is None:
            return _result(False, "Save a valid address and a key for this provider first.")
        try:
            async with asyncio.timeout(TEST_TIMEOUT):
                async with http.stream("GET", f"{source.url}/v1/models", follow_redirects=False,
                                       headers={"Authorization": f"Bearer {source.key}"}) as response:
                    status = response.status_code
                    text = await read_limited(response, MAX_MODEL_LIST) if status == 200 else ""
        except (TimeoutError, httpx.TimeoutException):
            return _result(False, f"No answer within {TEST_TIMEOUT:.0f} seconds.")
        except (httpx.HTTPError, httpx.InvalidURL, OSError, ValueError):
            # The exception text can quote the address or a header, so it is not passed on.
            return _result(False, "The provider could not be reached.")
        if status in (401, 403):
            return _result(False, f"The provider refused the key (HTTP {status}).")
        if status != 200:
            return _result(False, f"The provider answered HTTP {status}.")
        data = parse_json(text)
        if isinstance(data, dict):
            data = data.get("data", data.get("models"))
        if not isinstance(data, list):
            return _result(False, "The address did not answer with a model list.")
        return _result(True, f"Connected. {len(data)} models listed.")

    return [
        Route("/api/connections", view, methods=["GET"]),
        Route("/api/connections/{provider_id}", save, methods=["PUT"]),
        Route("/api/connections/{provider_id}/test", test, methods=["POST"]),
    ]
