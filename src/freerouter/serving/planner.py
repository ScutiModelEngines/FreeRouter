"""Checks a request and lines up the routes to try for it."""
from __future__ import annotations

from collections.abc import Callable

from ..choices import choice_label, choice_of_public
from ..errors import RouterError
from ..protocol import to_chat, trailing_tool_results
from ..registry import TIERS, Registry, RouteEvidence, RouteKey
from ..registry.records import window_name
from .live import LiveRoutes
from .pins import PinStore
from .record import Trace
from .relay import Turn
from .request_facts import estimate_tokens, has_images, tool_ids
from .wire import Wire

FAILOVER_ROUTES = 16  # routes tried per request before the error reaches the client; limits fail fast, timeouts take 10-30 s
# Only routes without an exact ID still depend on an assignment that can expire.
EXPIRED_HINT = (" Some tier assignments have expired;"
                " give those routes a tier again on FreeRouter's Models page.")


def _builder(body: dict, mapping: dict[str, str]) -> Callable[..., dict]:
    def build(item: RouteEvidence, images: bool = True) -> dict:
        try:
            return to_chat(body, model_id=item.key.model_id, upstream_tool_ids=mapping, images=images)
        except RouterError:
            raise RouterError(400, "The FreeModels request contains unsupported or malformed messages or tools.",
                              final=True) from None

    return build


def _trailing_ids(body: dict) -> list[str]:
    """The tool calls that the user messages at the end answer."""
    trailing: list[str] = []
    messages = body.get("messages")
    try:
        if isinstance(messages, list):
            for message in reversed(messages):
                if not isinstance(message, dict) or message.get("role") != "user":
                    break
                trailing.extend(trailing_tool_results({"messages": [message]}))
    except RouterError:
        raise RouterError(400, "Malformed tool result.", final=True) from None
    return trailing


def _pinned_route(pins: list[dict]) -> tuple[RouteKey, str] | None:
    """The route and connection fingerprint that gave the answered tool calls."""
    if not pins:
        return None
    route, fingerprint = pins[0]["route"], pins[0]["connection_fingerprint"]
    if any(pin["route"] != route or pin["connection_fingerprint"] != fingerprint for pin in pins[1:]):
        raise RouterError(400, "The tool results belong to different pinned routes.", final=True)
    return RouteKey(**route), fingerprint


class TurnPlanner:
    def __init__(self, registry: Registry, pins: PinStore, live: LiveRoutes) -> None:
        self._registry = registry
        self._pins = pins
        self._live = live

    async def turn(self, body: object, scope: str, trace: Trace, wire: Wire) -> Turn:
        if not isinstance(body, dict):
            raise RouterError(400, "The request body must be a JSON object.", final=True)
        tier = choice_of_public(body.get("model"))
        if tier is None:
            raise RouterError(400, "Unknown FreeModels selection.", final=True)
        tier = self._registry.names.resolve(tier)
        # An ID without a pin goes upstream unchanged.
        records = await self._pins.get_many(scope, tool_ids(body))
        pinned_to = _pinned_route([records[item_id] for item_id in _trailing_ids(body) if item_id in records])
        prefer = self._live.answered_route(scope, body["model"])  # one steady route per session and tier
        # A smart tier with nothing left to try moves up: the routes of the tiers above it follow its own.
        # The top tier has none above it, so it moves down one.
        tiers = TIERS[TIERS.index(tier):] if tier in TIERS else (tier,)
        if tier == TIERS[-1]:
            tiers += (TIERS[-2],)
        eligible = await self._registry.eligible(*tiers, prefer=prefer)
        # Routes known to have rejected a prompt this size go last, so a big request meets a larger window first.
        size = estimate_tokens(body)
        try:
            limits = await self._registry.records.window_limits()
        except Exception:
            limits = {}
        eligible.sort(key=lambda item: limits.get(window_name(item.key), size + 1) <= size)
        # The pinned route goes first; when it is cooled or no longer eligible the turn moves to the next route.
        # A paid one waits for the free routes, or one fallback would bill the whole tool loop.
        free_left = any(not item.paid for item in eligible)
        if pinned_to is not None:
            eligible.sort(key=lambda item: not (item.key == pinned_to[0] and not (item.paid and free_left)
                                                and item.connection_fingerprint == pinned_to[1]))
        if not eligible:
            message = f"The {choice_label(tier)} FreeModels tier is unavailable; no eligible route was found."
            if any(row["assignment_expired"] for row in await self._registry.list_candidates(cached=True)):
                message += EXPIRED_HINT
            raise RouterError(503, message, final=True)
        candidates = eligible[:FAILOVER_ROUTES]
        build = _builder(body, {item_id: record["upstream_tool_id"] for item_id, record in records.items()})
        first_payload = build(candidates[0])
        return Turn(body["model"], scope, candidates, build, first_payload, tiers, size, has_images(body), trace,
                    wire, pinned_to and pinned_to[0])
