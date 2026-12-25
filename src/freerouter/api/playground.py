"""/api/playground/chat: a chat from the UI, with the admin session in place of a client key. Nothing of it is kept."""
from __future__ import annotations

from typing import Any

from starlette.requests import Request
from starlette.responses import Response
from starlette.routing import Route

from ..auth import Auth
from ..errors import RouterError
from ..serving.service import Serving
from ..serving.record import Trace
from ..streaming import event_frame
from ..web_request import require_ui
from ..serving.wire import AnthropicWire


class PlaygroundWire(AnthropicWire):
    """The Anthropic stream, which also tells which routes failed and which one is asked or answered."""

    def __init__(self, body: object, trace: Trace) -> None:
        if not isinstance(body, dict) or set(body) != {"model", "messages"}:
            raise RouterError(400, "Send model and messages.", final=True)
        super().__init__({**body, "stream": True})
        self._trace = trace

    def event(self, event: dict[str, Any]) -> bytes:
        return (self._progress() if event["type"] == "message_stop" else b"") + super().event(event)

    def ping(self) -> bytes:
        return self._progress()

    def error(self, error: RouterError) -> bytes:
        return self._progress() + super().error(error)

    def _progress(self) -> bytes:
        route = self._trace.route
        return event_frame({
            "type": "route", "route": route and {"router": route.router, "model_id": route.model_id},
            "failed": [{"router": item.router, "model_id": item.model_id, "outcome": item.outcome, "ms": round(item.ms)}
                       for item in self._trace.ended]})


def routes(auth: Auth, serving: Serving) -> list[Route]:
    async def chat(request: Request) -> Response:
        await auth.require_admin(request)
        require_ui(request)
        trace = Trace(None, "", "")
        return await serving.routed(request, lambda body: PlaygroundWire(body, trace), trace, "")

    return [Route("/api/playground/chat", chat, methods=["POST"])]
