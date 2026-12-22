"""/admin/*: FreeClaudeCode's admin page, which has no sign-in, behind FreeRouter's admin session.

The proxy in front of it (providers/freeclaudecode) sets the loopback Host, Origin and Referer it expects,
so none of the browser's are sent. Cookies and credentials never pass in either direction.
"""
from __future__ import annotations

from urllib.parse import unquote, urljoin, urlsplit

import anyio
import httpx
from starlette.requests import ClientDisconnect, Request
from starlette.responses import Response
from starlette.routing import Route

from .auth import Auth
from .errors import RouterError
from .web_request import same_origin

_METHODS = ["GET", "HEAD", "POST", "PUT", "PATCH", "DELETE"]
_REQUEST_HEADERS = ("accept", "accept-language", "cache-control", "content-length", "content-type",
                    "if-modified-since", "if-none-match", "last-event-id", "user-agent")
_RESPONSE_HEADERS = {"cache-control", "content-disposition", "content-encoding", "content-length",
                     "content-security-policy", "content-type", "etag", "expires", "last-modified",
                     "retry-after", "vary"}
# The admin app builds absolute redirects from the Host its proxy sends.
_UPSTREAM_HOSTS = ("127.0.0.1:8082",)


def _admin_path(path: str) -> bool:
    while (decoded := unquote(path)) != path:
        path = decoded
    if ".." in path or "\\" in path or any(ord(char) < 32 or 127 <= ord(char) < 160 for char in path):
        return False
    return path == "/admin" or path.startswith("/admin/")


def _location(value: str, url: httpx.URL) -> str | None:
    """A redirect as a path on this site, or None when it leaves /admin."""
    try:
        target = urlsplit(urljoin(str(url), value))
    except ValueError:
        return None
    if target.netloc not in (url.netloc.decode("ascii"), *_UPSTREAM_HOSTS) or not _admin_path(target.path):
        return None
    return target.path + (f"?{target.query}" if target.query else "")


class _Relay(Response):
    """Streams the upstream answer and closes it as soon as the browser leaves, also between events."""

    def __init__(self, upstream: httpx.Response) -> None:
        self.upstream = upstream
        self.status_code = upstream.status_code
        self.background = None
        headers = [(name, value) for name, value in upstream.headers.multi_items()
                   if name in _RESPONSE_HEADERS]
        location = upstream.headers.get("location")
        if location and (location := _location(location, upstream.request.url)):
            headers.append(("location", location))
        headers.append(("x-content-type-options", "nosniff"))
        self.raw_headers = [(name.encode("latin-1"), value.encode("latin-1")) for name, value in headers]

    async def __call__(self, scope, receive, send) -> None:
        try:
            async with anyio.create_task_group() as group:
                async def watch() -> None:
                    while (await receive())["type"] != "http.disconnect":
                        pass
                    group.cancel_scope.cancel()

                group.start_soon(watch)
                try:
                    await send({"type": "http.response.start", "status": self.status_code,
                                "headers": self.raw_headers})
                    async for chunk in self.upstream.aiter_raw():
                        await send({"type": "http.response.body", "body": chunk, "more_body": True})
                    await send({"type": "http.response.body", "body": b""})
                except (httpx.HTTPError, OSError):
                    pass  # left unfinished, so the server drops the connection instead of faking a full answer
                group.cancel_scope.cancel()
        finally:
            with anyio.CancelScope(shield=True):
                await self.upstream.aclose()


def routes(auth: Auth, http: httpx.AsyncClient, target: str) -> list[Route]:
    base = httpx.URL(target)

    async def proxy(request: Request) -> Response:
        await auth.require_admin(request)
        if request.method not in ("GET", "HEAD") and (
                not same_origin(request)
                or ("origin" not in request.headers and request.headers.get("sec-fetch-site") == "cross-site")):
            raise RouterError(403, "Requests from another site are not allowed.")
        # As received, so an encoded "/" inside a segment stays encoded.
        raw_path = request.scope.get("raw_path") or request.url.path.encode()
        if not raw_path.startswith(b"/") or not _admin_path(raw_path.decode("latin-1")):
            raise RouterError(404, "Not found.")
        headers = {name: request.headers[name] for name in _REQUEST_HEADERS if name in request.headers}
        headers["accept-encoding"] = "identity"
        has_body = "content-length" in request.headers or "transfer-encoding" in request.headers
        read = None if "text/event-stream" in headers.get("accept", "") else 300.0
        query = request.scope.get("query_string", b"")
        try:
            url = base.copy_with(raw_path=raw_path + (b"?" + query if query else b""))
            # Built here, not with http.build_request, which would add the client's cookies and default headers.
            upstream = await http.send(
                httpx.Request(request.method, url, headers=headers,
                              content=request.stream() if has_body else None,
                              extensions={"timeout": httpx.Timeout(10.0, read=read, write=60.0).as_dict()}),
                stream=True, follow_redirects=False)
        except httpx.InvalidURL:
            raise RouterError(404, "Not found.") from None
        except ClientDisconnect:
            return Response(status_code=400)
        except httpx.HTTPError:
            raise RouterError(502, "FreeClaudeCode's admin page cannot be reached.") from None
        return _Relay(upstream)

    return [Route("/admin", proxy, methods=_METHODS),
            Route("/admin/{path:path}", proxy, methods=_METHODS)]
