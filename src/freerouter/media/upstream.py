"""Sends one non-chat request to one route and checks its answer."""
from __future__ import annotations

import asyncio
import json
import time
from typing import Any

import httpx
from starlette.responses import Response

from ..errors import RouterError
from ..limits import cooldown_until, is_exhaustion, rate_error
from ..registry.model import _base_url
from ..sources import Source
from ..streaming import parse_json, read_limited
from . import search
from .body import Body
from .catalog import MediaRoute
from .kinds import AUTO, Kind

MAX_ANSWER = 200 * 1024 * 1024
REQUEST_FAULT = (400, 413, 415, 422)  # may be the request's own fault, so the route does not rest


async def _read_answer(response: httpx.Response) -> bytes:
    content = bytearray()
    async for chunk in response.aiter_bytes():
        content += chunk
        if len(content) > MAX_ANSWER:
            raise RouterError(502, "The answer is too large.")
    return bytes(content)


def _with_text(content: bytes, data: dict) -> bytes:
    """LocalRouter's OCR answers in `text`; the providers answer in pages."""
    pages = data.get("pages")
    if "text" in data or not isinstance(pages, list):
        return content
    found = [page.get("markdown") for page in pages if isinstance(page, dict)]
    return json.dumps({**data, "text": "\n\n".join(text for text in found if isinstance(text, str))}).encode()


class MediaUpstream:
    def __init__(self, http: httpx.AsyncClient) -> None:
        self._http = http

    async def ask(self, kind: Kind, source: Source, key: str, route: MediaRoute, body: Body) -> Response:
        if kind.id == "search":
            body = Body(search.request(body.fields, route.router))
        model = None if route.model_id == AUTO and not kind.names_auto else route.model_id
        try:
            async with asyncio.timeout(kind.timeout):
                async with self._http.stream(
                        "POST", f"{_base_url(source.url)}{kind.path}", **body.request(model),
                        headers={"authorization": f"Bearer {key}"}, timeout=kind.timeout) as response:
                    if response.status_code != 200:
                        raise self._refusal(route, response, parse_json(await read_limited(response)))
                    return self._reply(kind, route, response, await _read_answer(response))
        except (TimeoutError, httpx.TimeoutException):
            error = RouterError(504, f"The {route.router} route did not finish within {kind.timeout:.0f} seconds.")
            error.late = True  # type: ignore[attr-defined]
            raise error from None
        except httpx.HTTPError as error:
            raise RouterError(502, f"The {route.router} connection failed ({type(error).__name__}).") from None
        except (ValueError, TypeError, RecursionError):
            raise RouterError(400, "The request could not be encoded.", final=True) from None

    @staticmethod
    def _refusal(route: MediaRoute, response: httpx.Response, data: object) -> RouterError:
        status = response.status_code
        if is_exhaustion(status, data):
            return rate_error(route.router, cooldown_until(response.headers, data, time.time()))
        # The provider's own words can quote the request, and this message is logged.
        said = (f"could not serve the request (HTTP {status}). Check its keys and its request log."
                if status >= 500 else f"refused the request (HTTP {status}).")
        refusal = RouterError(status if status in REQUEST_FAULT else 502, f"The {route.router} route {said}")
        refusal.key_refused = status in (401, 403)  # type: ignore[attr-defined]
        return refusal

    @staticmethod
    def _reply(kind: Kind, route: MediaRoute, response: httpx.Response, content: bytes) -> Response:
        media_type = response.headers.get("content-type", "application/octet-stream")
        plain = media_type.split(";")[0].strip().lower()
        if plain == "application/json":
            data: Any = parse_json(content)
            if not isinstance(data, dict) or data.get("error"):
                raise RouterError(502, f"The {route.router} route sent an unusable answer.")
            if kind.id == "ocr":
                content = _with_text(content, data)
            elif kind.id == "search":
                content = search.answer(data, route.router)
        elif not content or plain == "text/html":
            raise RouterError(502, f"The {route.router} route sent an unusable answer.")
        return Response(content, headers={"content-type": media_type, "cache-control": "no-store",
                                          "x-freerouter-provider": route.router})
