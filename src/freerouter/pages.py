"""The web UI: index.html with a relative <base> for the depth of the address, the built files and their headers.

It is the router's fallback, so it only sees addresses that no route matches.
"""
from __future__ import annotations

import base64
import hashlib
import re
from pathlib import Path

from starlette.exceptions import HTTPException
from starlette.requests import Request
from starlette.responses import FileResponse, HTMLResponse, PlainTextResponse, Response

from .media import KINDS
from .providers import PROVIDER_IDS

_NOT_PAGES = ("/api", "/v1", "/admin")  # JSON 404 below these, never the page
_ROUTES = {"/dashboard", "/models", "/routes", "/routes/cooldowns", "/media", "/playground", "/playground/chat", "/connections", "/keys", "/backups", "/more", "/login", "/setup", "/sessions",
           "/analysis", "/analysis/speed", "/analysis/reliability", "/analysis/tokens", "/analysis/benchmarks",
           "/analysis/requested-models", "/analysis/client-keys", "/analysis/fastest-models",
           "/analysis/slowest-models", "/analysis/failing-models", "/analysis/token-models",
           "/benchmark", "/benchmark/plan", "/benchmark/results", "/benchmark/history",
           *(f"/playground/{kind}" for kind in KINDS),
           *(f"/dashboard/{provider_id}" for provider_id in PROVIDER_IDS)}
_SESSION_PAGE = re.compile(r"/sessions/[A-Za-z0-9_-]+")  # one session, by its ID
_INLINE_SCRIPT = re.compile(r"<script(?![^>]*\bsrc=)[^>]*>(.*?)</script>", re.S)
_HEAD = re.compile(r"<head[^>]*>")


def _policy(index: str, frame_ancestors: str) -> str:
    hashes = " ".join(f"'sha256-{base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()}'"
                      for script in _INLINE_SCRIPT.findall(index))
    ancestors = " ".join(frame_ancestors.replace(";", " ").replace(",", " ").split())
    return "; ".join((
        "default-src 'self'",
        f"script-src 'self' {hashes}".rstrip(),
        "style-src 'self' 'unsafe-inline'",  # index.html's <style> and Vue's style bindings
        "img-src 'self' data:",
        "media-src 'self' blob:",  # the sound or video of a test
        "frame-src 'self' http: https:",  # the providers' own pages, on their own ports
        f"frame-ancestors 'self' {ancestors}".rstrip(),
        "base-uri 'self'",  # main.ts makes the relative <base> absolute
        "object-src 'none'",
        "form-action 'self'",
    ))


class Pages:
    def __init__(self, web_dir: Path, frame_ancestors: str) -> None:
        # Only the files listed here are ever served, so no address can reach outside the folder.
        self._files = ({path.relative_to(web_dir).as_posix(): path for path in web_dir.rglob("*") if path.is_file()}
                       if web_dir.is_dir() else {})
        index = self._files.pop("index.html", None)
        # Universal newlines: the browser hashes an inline script with "\n" line ends, so serve it that way.
        self._index = index.read_text(encoding="utf-8") if index else None
        self._policy = _policy(self._index or "", frame_ancestors)

    async def __call__(self, request: Request) -> Response:
        path = request.url.path
        if any(path == prefix or path.startswith(prefix + "/") for prefix in _NOT_PAGES):
            raise HTTPException(404)
        if request.method not in ("GET", "HEAD"):
            raise HTTPException(405, headers={"allow": "GET, HEAD"})
        if file := self._files.get(path[1:]):
            cache = "public, max-age=31536000, immutable" if path.startswith("/assets/") else "no-cache"
            return FileResponse(file, headers={"cache-control": cache, "x-content-type-options": "nosniff"})
        if self._index is None:
            return PlainTextResponse("The web UI is not built. Run `pnpm build` in frontend/ and restart.", 503)
        # The raw path: an encoded "/" is not a level to the browser.
        depth = (request.scope.get("raw_path") or path.encode()).split(b"?")[0].count(b"/") - 1
        base = f'<base href="{"../" * depth or "./"}">'
        page = _HEAD.sub(lambda head: head[0] + base, self._index, count=1)
        address = path.rstrip("/")
        return HTMLResponse(page, 200 if address in _ROUTES or _SESSION_PAGE.fullmatch(address) else 404,
                            headers={"cache-control": "no-store", "content-security-policy": self._policy,
                                     "x-content-type-options": "nosniff"})
